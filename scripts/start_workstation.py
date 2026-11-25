"""Start the local Voicebox backend and optionally open its desktop UI."""
import argparse,json,os,pathlib,subprocess,sys,time,urllib.request,msvcrt

from settings import BASE, PORT, PYTHON, ROOT, UPSTREAM, ffmpeg_path

def health():
    try:
        with urllib.request.urlopen(BASE+'/health',timeout=2) as r: status=json.load(r)
    except Exception:return None
    try:
        with urllib.request.urlopen(BASE+'/localvoice/status',timeout=2) as r:identity=json.load(r)
    except Exception as error:raise RuntimeError(f'Port {PORT} has a different service. Select a free LOCAL_VOICE_PORT.') from error
    if identity.get('workstation')!='personal-local-voice' or pathlib.Path(identity.get('root','')).resolve()!=ROOT:
        raise RuntimeError(f'Port {PORT} belongs to another voice workstation.')
    return {**status,'workstation':identity['workstation']}

def ensure_started():
    status=health()
    if status:return status
    # Agent calls and the desktop shortcut can arrive together. Starting two
    # backends also lets a late startup mark an in-flight DB job interrupted.
    lockfile=ROOT/'data'/'startup.lock';lockfile.parent.mkdir(exist_ok=True)
    with lockfile.open('a+b') as lock:
        if lock.tell()==0:lock.write(b'0');lock.flush()
        deadline=time.monotonic()+240
        while True:
            lock.seek(0)
            try:msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1);break
            except OSError:
                status=health()
                if status:return status
                if time.monotonic()>deadline:raise TimeoutError('Another local voice startup is still running; inspect backend.log')
                time.sleep(0.5)
        try:
            status=health()
            return status if status else _launch_backend()
        finally:
            lock.seek(0);msvcrt.locking(lock.fileno(),msvcrt.LK_UNLCK,1)

def _launch_backend():
    env=os.environ.copy();env.update({'PYTHONUTF8':'1','PYTHONUNBUFFERED':'1'})
    try:
        ffmpeg = ffmpeg_path()
    except FileNotFoundError:
        pass
    else:
        env['PATH'] = str(ffmpeg.parent) + os.pathsep + env.get('PATH', '')
    if not (UPSTREAM / 'backend/app.py').is_file():
        raise FileNotFoundError('Clone the pinned Voicebox checkout as documented in README.md')
    flags=getattr(subprocess,'CREATE_NO_WINDOW',0)|getattr(subprocess,'BELOW_NORMAL_PRIORITY_CLASS',0)
    logs=ROOT/'logs';logs.mkdir(exist_ok=True)
    with (logs/'backend.log').open('ab') as out:
        proc=subprocess.Popen([PYTHON,str(ROOT/'scripts'/'run_backend.py')],cwd=UPSTREAM,env=env,stdin=subprocess.DEVNULL,stdout=out,stderr=out,creationflags=flags)
    (logs/'backend-process.json').write_text(json.dumps({'pid':proc.pid,'script':str(ROOT/'scripts'/'run_backend.py')}),encoding='utf-8')
    deadline=time.monotonic()+180
    while time.monotonic()<deadline:
        if proc.poll() is not None:raise RuntimeError('Voicebox did not start; inspect logs/backend.log')
        status=health()
        if status:return status
        time.sleep(1)
    raise TimeoutError('Voicebox startup timed out; inspect logs/backend.log')

def open_ui():
    candidates=[pathlib.Path(os.environ['LOCALAPPDATA'])/'Programs'/'Voicebox'/'Voicebox.exe',pathlib.Path(os.environ['LOCALAPPDATA'])/'Voicebox'/'Voicebox.exe',pathlib.Path(r'C:\Program Files\Voicebox\Voicebox.exe')]
    exe=next((p for p in candidates if p.is_file()),None)
    if exe is None:raise FileNotFoundError('Voicebox desktop installation not found')
    subprocess.Popen([str(exe)],cwd=exe.parent)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--ui',action='store_true');a=p.parse_args()
    status=ensure_started()
    if a.ui:open_ui()
    if sys.stdout:print(json.dumps(status,ensure_ascii=False))
