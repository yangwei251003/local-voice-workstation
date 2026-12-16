"""Local-only Agent CLI for Voicebox: speak, clone, design and dialogue."""
import argparse,datetime,json,pathlib,sys,time,urllib.request,uuid,wave,subprocess,os
from start_workstation import BASE,ROOT,ensure_started
from settings import ffmpeg_path

def request(path,body=None,method=None):
    data=json.dumps(body,ensure_ascii=False).encode() if body is not None else None
    req=urllib.request.Request(BASE+path,data=data,headers={'Content-Type':'application/json','X-Voicebox-Client-Id':'codex-local-voice'},method=method)
    with urllib.request.urlopen(req,timeout=60) as r:return json.load(r)

def profiles():return request('/profiles')

def find_profile(name):
    return next((v for v in profiles() if v['name'].casefold()==name.casefold() or v['id']==name),None)

def create_profile(body):
    existing=find_profile(body['name'])
    if existing:return existing
    return request('/profiles',body)

def generate(text,voice,size='0.6B',instruct=None,output=None,quiet=False,speed=1.0):
    if not 0.25<=speed<=4.0:raise ValueError('speed must be between 0.25 and 4.0')
    ensure_started()
    profile=find_profile(voice)
    if not profile:raise ValueError('Unknown voice. Run the voices command.')
    engine=profile.get('default_engine') or (profile.get('preset_engine') if profile['voice_type']=='preset' else 'qwen_voice_design' if profile['voice_type']=='designed' else 'qwen')
    if engine=='qwen_voice_design':size='1.7B'
    if instruct and engine=='qwen':
        raise ValueError('Qwen Base cloning has no native instruction control. Use an emotional reference, a preset, or a designed voice.')
    if instruct and engine=='qwen_custom_voice' and size=='0.6B':
        raise ValueError('Native instruction control requires --model-size 1.7B for this preset engine.')
    payload={'profile_id':profile['id'],'text':text,'language':profile['language'],'model_size':size,'engine':engine,'seed':42,'instruct':instruct,'personality':False,'max_chunk_chars':200,'crossfade_ms':30}
    t=time.monotonic();generation=request('/generate',payload);gid=generation['id']
    if not quiet:print(json.dumps({'generation_id':gid,'status':generation['status']},ensure_ascii=False),flush=True)
    req=urllib.request.Request(BASE+'/generate/'+gid+'/status')
    terminal=None;previous=None
    with urllib.request.urlopen(req,timeout=120) as stream:
        for line in stream:
            if not line.startswith(b'data: '):continue
            event=json.loads(line[6:]);status=event['status']
            if status!=previous:
                if not quiet:print(json.dumps({'generation_id':gid,'status':status},ensure_ascii=False),flush=True)
                previous=status
            if status in ('completed','failed','not_found'):terminal=event;break
    if not terminal or terminal['status']!='completed':raise RuntimeError(str(terminal))
    if output:dest=pathlib.Path(output).resolve()
    else:
        stamp=datetime.datetime.now().strftime('%Y%m%d-%H%M%S')
        dest=ROOT/'outputs'/(stamp+'-'+gid[:8]+'.wav')
    if dest.exists():raise FileExistsError(str(dest))
    dest.parent.mkdir(parents=True,exist_ok=True)
    with urllib.request.urlopen(BASE+'/audio/'+gid,timeout=60) as r:dest.write_bytes(r.read())
    if abs(speed-1.0)>0.001:
        ff = ffmpeg_path()
        factors=[];remaining=speed
        while remaining<0.5:factors.append('atempo=0.5');remaining/=0.5
        factors.append('atempo='+str(remaining))
        temp=dest.with_name(dest.stem+'.speed-'+uuid.uuid4().hex[:8]+'.wav')
        subprocess.run([str(ff),'-hide_banner','-loglevel','error','-nostdin','-i',str(dest),'-af',','.join(factors),str(temp)],check=True,timeout=120,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        os.replace(temp,dest)
    with wave.open(str(dest),'rb') as w:duration=w.getnframes()/w.getframerate();sample_rate=w.getframerate()
    elapsed=time.monotonic()-t
    result={'generation_id':gid,'voice':profile['name'],'engine':engine,'model_size':size,'text':text,'file':str(dest),'duration_seconds':round(duration,3),'elapsed_seconds':round(elapsed,3),'rtf':round(elapsed/duration,3),'sample_rate':sample_rate,'instruct':instruct,'speed':speed}
    dest.with_suffix('.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    return result

def clone(name,audio,transcript):
    p=pathlib.Path(audio).resolve()
    if not p.is_file():
        raise FileNotFoundError('Select an existing local reference file before creating a profile.')
    content=p.read_bytes()
    if not content:
        raise ValueError('The selected reference file is empty.')
    profile=create_profile({'name':name,'description':'Local reference voice; supplied to local service only.','language':'zh','voice_type':'cloned','default_engine':'qwen'})
    if profile['sample_count']:
        return {'profile':profile,'sample':None,'reused':True,'changed':False,
                'reason':'Existing sample retained. No new sample was added.'}
    boundary='LocalVoice'+uuid.uuid4().hex
    body=(f'--{boundary}\r\nContent-Disposition: form-data; name="reference_text"\r\n\r\n{transcript}\r\n--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="reference.wav"\r\nContent-Type: audio/wav\r\n\r\n').encode()+content+f'\r\n--{boundary}--\r\n'.encode()
    req=urllib.request.Request(BASE+'/profiles/'+profile['id']+'/samples',data=body,headers={'Content-Type':'multipart/form-data; boundary='+boundary},method='POST')
    with urllib.request.urlopen(req,timeout=120) as r:sample=json.load(r)
    return {'profile':profile,'sample':sample,'reused':False,'changed':True,'reason':'Sample added.'}

def main():
    p=argparse.ArgumentParser();sub=p.add_subparsers(dest='command',required=True)
    sub.add_parser('voices');sub.add_parser('start');sub.add_parser('stop');sub.add_parser('seed-presets')
    s=sub.add_parser('speak');s.add_argument('--voice',default='温柔女声');s.add_argument('--text',required=True);s.add_argument('--model-size',choices=['0.6B','1.7B'],default='0.6B');s.add_argument('--instruct');s.add_argument('--output');s.add_argument('--speed',type=float,default=1.0)
    c=sub.add_parser('clone');c.add_argument('--name',required=True);c.add_argument('--audio',required=True);c.add_argument('--transcript',required=True)
    d=sub.add_parser('design');d.add_argument('--name',required=True);d.add_argument('--description',required=True)
    g=sub.add_parser('dialogue');g.add_argument('--file',required=True);g.add_argument('--output',required=True)
    a=p.parse_args()
    if a.command=='stop':
        from start_workstation import health
        if not health():result={'status':'already_stopped'}
        else:
            active=request('/tasks/active')
            status=request('/localvoice/status')
            if active.get('generations') or active.get('downloads') or status.get('direct_generation_active'):raise RuntimeError('Voice jobs are active; wait for them before stopping the service.')
            result=request('/shutdown',{},'POST')
        print(json.dumps(result,ensure_ascii=False));return
    if a.command=='clone' and not pathlib.Path(a.audio).is_file():
        p.error("Select an existing local reference file.")
    ensure_started()
    if a.command=='voices' :result=profiles()
    elif a.command=='start':result=ensure_started()
    elif a.command=='seed-presets':
        builtins = {
            "温柔女声": ("Serena", "zh"),
            "清亮女声": ("Vivian", "zh"),
            "成熟男声": ("Uncle_Fu", "zh"),
            "北京男声": ("Dylan", "zh"),
            "四川男声": ("Eric", "zh"),
            "英文男声Ryan": ("Ryan", "en"),
            "英文男声Aiden": ("Aiden", "en"),
            "日语女声": ("Ono_Anna", "ja"),
            "韩语女声": ("Sohee", "ko"),
        }
        result = [
            create_profile({
                "name": name,
                "language": language,
                "voice_type": "preset",
                "preset_engine": "qwen_custom_voice",
                "preset_voice_id": speaker,
                "default_engine": "qwen_custom_voice",
            })
            for name, (speaker, language) in builtins.items()
        ]
    elif a.command=='speak':result=generate(a.text,a.voice,a.model_size,a.instruct,a.output,speed=a.speed)
    elif a.command=='clone':result=clone(a.name,a.audio,a.transcript)
    elif a.command=='design':result=create_profile({'name':a.name,'description':'Designed voice; identity is in design_prompt.','language':'zh','voice_type':'designed','design_prompt':a.description,'default_engine':'qwen_voice_design'})
    elif a.command=='dialogue':
        lines=json.loads(pathlib.Path(a.file).read_text(encoding='utf-8-sig'))
        clips=[generate(x['text'],x['voice'],x.get('model_size','0.6B'),x.get('instruct')) for x in lines]
        out=pathlib.Path(a.output).resolve()
        if out.exists():raise FileExistsError(str(out))
        out.parent.mkdir(parents=True,exist_ok=True)
        with wave.open(str(out),'wb') as writer:
            for i,clip in enumerate(clips):
                with wave.open(clip['file'],'rb') as reader:
                    if i==0:writer.setparams(reader.getparams())
                    else:
                        if reader.getframerate()!=writer.getframerate() or reader.getnchannels()!=writer.getnchannels():raise ValueError('Audio format mismatch')
                        writer.writeframes(b'\0'*(int(reader.getframerate()*0.3)*reader.getnchannels()*reader.getsampwidth()))
                    writer.writeframes(reader.readframes(reader.getnframes()))
        result={'file':str(out),'clips':clips};out.with_suffix('.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(result,ensure_ascii=False,indent=2))

if __name__=='__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    main()
