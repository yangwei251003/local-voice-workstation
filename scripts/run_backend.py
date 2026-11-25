"""Pinned Voicebox backend, CPU policy, one model at a time, idle unload."""
import asyncio
from contextlib import asynccontextmanager
import gc
import os
import sys
import time

from settings import MODELS, PORT, ROOT, UPSTREAM
print('LOCALVOICE: starting pinned CPU backend',flush=True)
os.environ.update({
    'VOICEBOX_MODELS_DIR': str(MODELS),
    'HF_HOME': str(ROOT/'hf-home'),
    'HF_HUB_OFFLINE': '1', 'TRANSFORMERS_OFFLINE': '1',
    'HF_HUB_DISABLE_TELEMETRY': '1', 'DO_NOT_TRACK': '1',
    'VOICEBOX_FORCE_CPU': '1', 'OMP_NUM_THREADS': '4', 'MKL_NUM_THREADS': '4',
    'TOKENIZERS_PARALLELISM': 'false',
})
sys.path.insert(0,str(UPSTREAM))
import torch
torch.set_num_threads(4)
torch.set_num_interop_threads(1)
from backend import config
config.set_data_dir(ROOT/'data')
import backend.backends as backends

original_load = backends.load_engine_model
load_lock = asyncio.Lock()

async def one_model_load(engine, model_size=None):
    async with load_lock:
        instances={'qwen':backends.get_tts_backend(),**backends._tts_backends}
        for name, instance in list(instances.items()):
            if name != engine and instance.is_loaded():
                instance.unload_model()
        gc.collect()
        result=await original_load(engine, model_size)
        return result

backends.load_engine_model = one_model_load
from backend.app import app
import backend.services.task_queue as queue

@app.get('/localvoice/status')
async def workstation_status():
    return {'workstation':'personal-local-voice','pid':os.getpid(),'root':str(ROOT),'cpu_threads':4,'idle_unload_seconds':180,'int8':False,'large_model_dtype':'bfloat16','direct_generation_active':direct_busy}

last_activity = time.monotonic()
direct_busy = False
direct_lock = asyncio.Lock()

@app.middleware('http')
async def activity(request, call_next):
    global last_activity,direct_busy
    from starlette.responses import JSONResponse
    if request.method == 'POST' and request.url.path.startswith(('/generate','/speak','/v1/audio','/mcp')):
        last_activity=time.monotonic()
        if direct_busy:
            return JSONResponse({'error':{'message':'Local CPU engine is busy; retry after the current job.','type':'server_error'}},status_code=429)
    if request.method == 'POST' and request.url.path == '/v1/audio/speech':
        async with direct_lock:
            if queue._running_generation_tasks or queue._queued_generation_ids:
                return JSONResponse({'error':{'message':'A queued generation is active; retry after it finishes.','type':'server_error'}},status_code=429)
            direct_busy=True
            try:return await call_next(request)
            finally:direct_busy=False;last_activity=time.monotonic()
    return await call_next(request)

async def idle_unload():
    global last_activity
    while True:
        await asyncio.sleep(30)
        if direct_busy or queue._running_generation_tasks or queue._queued_generation_ids:
            last_activity=time.monotonic()
            continue
        if time.monotonic()-last_activity < 180: continue
        async with load_lock:
            for instance in [backends.get_tts_backend(),*backends._tts_backends.values()]:
                if instance.is_loaded(): instance.unload_model()
            gc.collect()

original_lifespan=app.router.lifespan_context
@asynccontextmanager
async def lifespan(application):
    async with original_lifespan(application):
        task=asyncio.create_task(idle_unload())
        try: yield
        finally:
            task.cancel()
            try: await task
            except asyncio.CancelledError: pass
app.router.lifespan_context=lifespan

if __name__=='__main__':
    import uvicorn
    uvicorn.run(app,host='127.0.0.1',port=PORT,log_level='info')
