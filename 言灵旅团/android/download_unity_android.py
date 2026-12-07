"""Download official pinned Unity Android module and NDK; install separately."""
import base64
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import urllib.request
import zipfile

ROOT = Path(__file__).resolve().parent
metadata = json.loads((ROOT / 'unity-release-metadata.json').read_text(encoding='utf-8-sig'))
modules = {}
def walk(value):
    if isinstance(value, dict):
        if 'id' in value and 'integrity' in value: modules[value['id']] = value
        for child in value.values(): walk(child)
    elif isinstance(value, list):
        for child in value: walk(child)
walk(metadata)
records = []
for key in ['android', 'android-ndk-r27c']:
    module = modules[key]
    size = module['downloadSize']['value']
    url = module['url']
    path = ROOT / 'downloads' / url.rsplit('/', 1)[1]
    algorithm, expected = module['integrity'].split('-', 1)
    def digest(file):
        hasher = hashlib.new(algorithm)
        with file.open('rb') as source:
            for chunk in iter(lambda: source.read(1024 * 1024), b''): hasher.update(chunk)
        return base64.b64encode(hasher.digest()).decode()
    if not path.exists() or digest(path) != expected:
        parts = ROOT / 'downloads' / (key + '-parts')
        parts.mkdir(exist_ok=True)
        chunk_size = 32 * 1024 * 1024
        count = (size + chunk_size - 1) // chunk_size
        def fetch(index):
            start, end = index * chunk_size, min(size, (index + 1) * chunk_size) - 1
            piece = parts / str(index)
            if piece.exists() and piece.stat().st_size == end - start + 1: return piece
            for attempt in range(3):
                try:
                    request = urllib.request.Request(url, headers={'Range': f'bytes={start}-{end}'})
                    with urllib.request.urlopen(request, timeout=45) as source, piece.open('wb') as target:
                        assert source.status == 206
                        assert source.getheader('Content-Range') == f'bytes {start}-{end}/{size}'
                        while data := source.read(1024 * 1024): target.write(data)
                    assert piece.stat().st_size == end - start + 1
                    print(f'{key}: {index + 1}/{count}', flush=True)
                    return piece
                except Exception:
                    if attempt == 2: raise
        with ThreadPoolExecutor(max_workers=6) as executor: files = list(executor.map(fetch, range(count)))
        with path.open('wb') as target:
            for piece in files:
                with piece.open('rb') as source:
                    while data := source.read(1024 * 1024): target.write(data)
        assert digest(path) == expected, 'Official integrity mismatch'
    records.append({'id': key, 'file': str(path), 'integrity': module['integrity'], 'verified': True})
    (ROOT / 'unity-android-downloads.json').write_text(json.dumps(records, indent=2), encoding='utf-8')
    if key == 'android-ndk-r27c':
        with zipfile.ZipFile(path) as package: package.extractall(ROOT / 'tools')
    print(key + ': verified', flush=True)
