"""Offline inventory. No backend import, file contents or model loading."""
import json
import shutil
from pathlib import Path
from settings import MODELS, PYTHON, ROOT, UPSTREAM, ffmpeg_path


def inspect_model(metadata, cache):
    folder = cache / ('models--' + metadata['repo'].replace('/', '--')) / 'snapshots' / metadata['revision']
    missing, wrong = [], []
    for item in metadata['files']:
        name = item['rfilename']
        if name == '.gitattributes':
            continue
        path = folder / name
        if not path.is_file():
            missing.append(name)
        elif path.stat().st_size != item['size']:
            wrong.append(name)
    return {'model': metadata['repo'], 'revision': metadata['revision'],
            'size_check': not missing and not wrong, 'missing': missing, 'wrong_size': wrong}


def report():
    try:
        ffmpeg = ffmpeg_path().is_file()
    except FileNotFoundError:
        ffmpeg = False
    return {'python_found': bool(shutil.which(PYTHON)), 'ffmpeg_found': ffmpeg,
            'backend_entry': (UPSTREAM / 'backend/app.py').is_file(),
            'models': [inspect_model(json.loads(path.read_text('utf-8')), MODELS)
                       for path in sorted((ROOT / 'model-manifests').glob('*.json'))],
            'not_tested': ['weights integrity', 'backend startup', 'synthesis', 'audio output']}


if __name__ == '__main__':
    print(json.dumps(report(), indent=2))
