"""Small stdio tool bridge to the installed Voicebox service. Local files only."""
import asyncio
import json
from pathlib import Path
import wave
from fastmcp import FastMCP
from voice import ROOT,ensure_started,profiles,generate,clone,create_profile

mcp=FastMCP('Personal Local Voice')

@mcp.tool()
async def list_voices() -> list[dict]:
    """列出本机 Voicebox 音色；按需启动本地服务，不加载语音模型。"""
    await asyncio.to_thread(ensure_started)
    return await asyncio.to_thread(profiles)

@mcp.tool()
async def synthesize(text:str,voice:str='温柔女声',instruction:str|None=None,model_size:str='0.6B',speed:float=1.0) -> dict:
    """用本地 Qwen 生成音频，返回绝对文件路径、时长和耗时。预设的情绪/语气 instruction 自动使用1.7B；克隆不支持指令情绪。speed 为0.25至4倍语速，保留音高。默认0.6B。将返回的 WAV 用聊天音频播放器交付。"""
    if model_size not in ('0.6B','1.7B'):raise ValueError('model_size must be 0.6B or 1.7B')
    if instruction:model_size='1.7B'
    return await asyncio.to_thread(generate,text,voice,model_size,instruction,None,True,speed)

@mcp.tool()
async def clone_voice(name:str,reference_audio_path:str,reference_transcript:str) -> dict:
    """将用户提供的本地参考录音登记为可复用中文音色；录音仅送到本机 Voicebox。随后调用 synthesize。"""
    await asyncio.to_thread(ensure_started)
    return await asyncio.to_thread(clone,name,reference_audio_path,reference_transcript)

@mcp.tool()
async def design_voice(name:str,description:str) -> dict:
    """创建文字描述音色档案，例如成熟低沉男声或温柔年轻女声；实际生成使用1.7B VoiceDesign。"""
    await asyncio.to_thread(ensure_started)
    return await asyncio.to_thread(create_profile,{'name':name,'description':'Local Qwen VoiceDesign','language':'zh','voice_type':'designed','design_prompt':description,'default_engine':'qwen_voice_design'})

@mcp.tool()
async def dialogue(lines:list[dict],pause_ms:int=300) -> dict:
    """逐轮生成多角色对白；每项含 voice、text，可选 instruction 和 speed；pause_ms为轮次间停顿。返回逐句和合并 WAV 的绝对路径。"""
    if not lines or len(lines)>100:raise ValueError('Provide 1-100 dialogue turns')
    if not 0<=pause_ms<=10000:raise ValueError('pause_ms must be 0-10000')
    clips=[]
    for line in lines:
        clips.append(await synthesize(line['text'],line['voice'],line.get('instruction'),speed=line.get('speed',1.0)))
    import datetime
    dest=ROOT/'outputs'/('dialogue-'+datetime.datetime.now().strftime('%Y%m%d-%H%M%S')+'.wav')
    with wave.open(str(dest),'wb') as out:
        for i,clip in enumerate(clips):
            with wave.open(clip['file'],'rb') as source:
                if i==0:out.setparams(source.getparams())
                elif (source.getframerate(),source.getnchannels(),source.getsampwidth())!=(out.getframerate(),out.getnchannels(),out.getsampwidth()):raise ValueError('Mismatched audio formats')
                if i:out.writeframes(b'\0'*(int(source.getframerate()*pause_ms/1000)*source.getnchannels()*source.getsampwidth()))
                out.writeframes(source.readframes(source.getnframes()))
    result={'file':str(dest),'clips':clips,'pause_ms':pause_ms}
    dest.with_suffix('.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    return result

if __name__=='__main__':mcp.run(transport='stdio',show_banner=False)
