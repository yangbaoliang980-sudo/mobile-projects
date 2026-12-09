"""Download pinned official build tools without modifying the shared Unity editor."""
import base64
import hashlib
import json
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CACHE = ROOT / 'downloads'
TOOLS = ROOT / 'tools'
CACHE.mkdir(exist_ok=True)
TOOLS.mkdir(exist_ok=True)
metadata = json.loads((ROOT / 'unity-release-metadata.json').read_text(encoding='utf-8-sig'))
modules = {}

def walk(value):
    if isinstance(value, dict):
        if 'id' in value and 'integrity' in value:
            modules[value['id']] = value
        for child in value.values():
            walk(child)
    elif isinstance(value, list):
        for child in value:
            walk(child)

walk(metadata)
selected = {
    'android-open-jdk-17.0.18+8': 'jdk',
    'android-sdk-platform-tools-37.0.1': 'sdk',
    'android-sdk-build-tools-36.0.0': 'sdk/build-tools',
    'android-sdk-platforms-36': 'sdk/platforms',
    'android-sdk-command-line-tools-16.0': 'sdk/cmdline-tools',
}
records = []
for key, destination in selected.items():
    item = modules[key]
    archive = CACHE / (key + '.zip')
    algorithm, expected = item['integrity'].split('-', 1)
    def verified(path):
        if not path.exists():
            return False
        digest = hashlib.new(algorithm)
        with path.open('rb') as source:
            for chunk in iter(lambda: source.read(1024 * 1024), b''):
                digest.update(chunk)
        return base64.b64encode(digest.digest()).decode() == expected
    if not verified(archive):
        temporary = archive.with_suffix('.partial')
        print('Downloading ' + key, flush=True)
        with urllib.request.urlopen(item['url'], timeout=45) as source, temporary.open('wb') as target:
            while chunk := source.read(1024 * 1024):
                target.write(chunk)
        if not verified(temporary):
            raise ValueError('Integrity mismatch: ' + key)
        temporary.replace(archive)
    target = TOOLS / destination
    target.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(archive) as package:
        for member in package.infolist():
            resolved = (target / member.filename).resolve()
            if not resolved.is_relative_to(target.resolve()):
                raise ValueError('Unsafe archive path')
        package.extractall(target)
    records.append({'id': key, 'url': item['url'], 'integrity': item['integrity'], 'verified': True, 'destination': str(target)})
    (ROOT / 'tool-installation.json').write_text(json.dumps(records, indent=2), encoding='utf-8')
    print('Verified and extracted ' + key, flush=True)
print('Local tool preparation complete', flush=True)
