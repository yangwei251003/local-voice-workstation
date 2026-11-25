"""Configuration for an isolated, loopback-only Windows workstation."""
import os
from pathlib import Path
import shutil
import sys

ROOT = Path(__file__).resolve().parents[1]
UPSTREAM = Path(os.environ.get("LOCAL_VOICE_UPSTREAM", ROOT / "voicebox-source")).resolve()
MODELS = Path(os.environ.get("LOCAL_VOICE_MODELS", ROOT / "models")).resolve()
PORT = int(os.environ.get("LOCAL_VOICE_PORT", "17493"))
PYTHON = os.environ.get("LOCAL_VOICE_PYTHON", sys.executable)
if not 1024 <= PORT <= 65535:
    raise ValueError("LOCAL_VOICE_PORT must be between 1024 and 65535")
BASE = f"http://127.0.0.1:{PORT}"

def ffmpeg_path():
    candidate = os.environ.get("LOCAL_VOICE_FFMPEG") or shutil.which("ffmpeg")
    if not candidate or not Path(candidate).is_file():
        raise FileNotFoundError("Install FFmpeg or set LOCAL_VOICE_FFMPEG to the executable")
    return Path(candidate).resolve()
