"""Fetch official Qwen artifacts, verify hashes, and prepare an isolated HF cache."""
import concurrent.futures, hashlib, json, os, pathlib, sys, threading, time, urllib.parse, urllib.request

from settings import MODELS as CACHE, ROOT
CHUNK = 32 * 1024 * 1024
LOCK = threading.Lock()

def log(message):
    with LOCK:
        print(time.strftime('%H:%M:%S'), message, flush=True)

def sha(path, kind='sha256'):
    h = hashlib.new(kind)
    with path.open('rb') as f:
        for block in iter(lambda: f.read(8*1024*1024), b''): h.update(block)
    return h.hexdigest()

def fetch_range(url, path, start, end, total):
    expected = end-start+1
    if path.exists() and path.stat().st_size == expected: return
    for attempt in range(5):
        try:
            request_url=url
            if attempt in (1,2) and 'modelscope.cn/models/' in url:
                tail=url.split('https://modelscope.cn/models/',1)[1]
                repo, filename=tail.split('/resolve/master/',1)
                request_url='https://modelscope.cn/api/v1/models/'+repo+'/repo?Revision=master&FilePath='+urllib.parse.quote(filename,safe='')
            elif attempt >= 3 and 'modelscope.cn/models/' in url:
                request_url=url.replace('https://modelscope.cn/models/','https://huggingface.co/').replace('/resolve/master/','/resolve/main/')
            req = urllib.request.Request(request_url, headers={'Range':f'bytes={start}-{end}','User-Agent':'LocalVoice/1.0'})
            with urllib.request.urlopen(req, timeout=90) as r:
                content_range = r.headers.get('Content-Range', '')
                if r.status != 206 or content_range != f'bytes {start}-{end}/{total}':
                    raise RuntimeError(f'Unexpected range response {r.status}: {content_range}')
                with path.open('wb') as f:
                    while block := r.read(1024*1024): f.write(block)
            if path.stat().st_size != expected: raise RuntimeError('Incomplete range')
            return
        except Exception as e:
            if attempt == 4: raise
            log(f'Retry part {start}: {type(e).__name__}: {str(e)[:160]}')
            time.sleep(2*(attempt+1))

def large_file(url, target, size, expected_hash):
    if target.exists() and target.stat().st_size == size and sha(target) == expected_hash: return
    parts = target.parent / (target.name + '.parts')
    parts.mkdir(parents=True, exist_ok=True)
    jobs = [(i, min(size-1, i+CHUNK-1)) for i in range(0,size,CHUNK)]
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        pending = {pool.submit(fetch_range,url,parts/str(a),a,b,size):(a,b) for a,b in jobs}
        completed = 0
        last = time.monotonic()
        for future in concurrent.futures.as_completed(pending):
            future.result(); a,b = pending[future]; completed += b-a+1
            if time.monotonic()-last > 20 or completed == size:
                log(f'{target.name[:12]} {completed/size:.0%} ({completed/1e9:.2f}/{size/1e9:.2f} GB)'); last=time.monotonic()
    tmp = target.with_suffix('.assembling')
    with tmp.open('wb') as f:
        for a,b in jobs:
            with (parts/str(a)).open('rb') as p:
                while block:=p.read(8*1024*1024): f.write(block)
    actual = sha(tmp)
    if actual != expected_hash: raise RuntimeError(f'SHA256 mismatch for {target.name}: {actual}')
    os.replace(tmp,target)
    # Delete only the exact range files created in this function, after verification.
    for a,b in jobs: (parts/str(a)).unlink()
    parts.rmdir()

def repo_download(name):
    metadata = json.loads((ROOT/'model-manifests'/(name+'.json')).read_text(encoding='utf-8'))
    repo, revision = metadata['repo'], metadata['revision']
    cache = CACHE / ('models--'+repo.replace('/','--'))
    blobs = cache/'blobs'; blobs.mkdir(parents=True,exist_ok=True)
    snapshot = cache/'snapshots'/revision; snapshot.mkdir(parents=True,exist_ok=True)
    log('Model '+repo)
    for f in metadata['files']:
        filename = f['rfilename']
        if filename == '.gitattributes': continue
        lfs = f.get('lfs'); key = lfs['sha256'] if lfs else f.get('blobId', hashlib.sha256(filename.encode()).hexdigest())
        blob = blobs/key
        if lfs:
            # All four official checkpoints share exactly this codec artifact.
            if not blob.exists() and filename.startswith('speech_tokenizer/'):
                for shared in CACHE.glob('models--Qwen--*/blobs/'+key):
                    if shared.stat().st_size == f['size']:
                        os.link(shared,blob); break
            if not blob.exists():
                url='https://modelscope.cn/models/'+repo+'/resolve/master/'+urllib.parse.quote(filename)
                large_file(url,blob,f['size'],key)
            if blob.stat().st_size != f['size'] or sha(blob)!=key: raise RuntimeError('Invalid cached weight '+filename)
        elif not blob.exists():
            url='https://huggingface.co/'+repo+'/resolve/'+revision+'/'+urllib.parse.quote(filename)
            data=urllib.request.urlopen(url,timeout=60).read()
            if len(data)!=f['size']: raise RuntimeError('Small artifact size mismatch '+filename)
            if f.get('blobId') and hashlib.sha1(b'blob '+str(len(data)).encode()+b'\0'+data).hexdigest()!=f['blobId']:
                raise RuntimeError('Git object mismatch '+filename)
            blob.write_bytes(data)
        dest=snapshot/filename;dest.parent.mkdir(parents=True,exist_ok=True)
        if not dest.exists(): os.link(blob,dest)
    (cache/'refs').mkdir(exist_ok=True);(cache/'refs'/'main').write_text(revision)
    log('Verified '+repo)
    return {'repo':repo,'revision':revision,'snapshot':str(snapshot),'weights_sha256_verified':True}

if __name__=='__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    names=sys.argv[1:] or ['Qwen3-TTS-12Hz-0.6B-CustomVoice','Qwen3-TTS-12Hz-0.6B-Base']
    results=[]
    for name in names:
        results.append(repo_download(name))
        (ROOT/'logs').mkdir(exist_ok=True)
        (ROOT/'logs'/'downloaded-models.json').write_text(json.dumps(results,indent=2),encoding='utf-8')
