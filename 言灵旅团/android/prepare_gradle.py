"""Fetch immutable Gradle distribution from official origin with SHA256 check."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
URL = 'https://downloads.gradle.org/distributions/gradle-8.13-bin.zip'
SIZE = 136983045
parts = ROOT / 'downloads/gradle-parts'
parts.mkdir(exist_ok=True)
expected = urllib.request.urlopen(URL + '.sha256', timeout=30).read().decode().strip()

def fetch(index):
    start = index * SIZE // 8
    end = (index + 1) * SIZE // 8 - 1
    path = parts / str(index)
    if path.exists() and path.stat().st_size == end - start + 1:
        return path
    request = urllib.request.Request(URL, headers={'Range': f'bytes={start}-{end}'})
    with urllib.request.urlopen(request, timeout=40) as source, path.open('wb') as target:
        assert source.status == 206
        assert source.getheader('Content-Range') == f'bytes {start}-{end}/{SIZE}'
        while chunk := source.read(1024 * 1024):
            target.write(chunk)
    assert path.stat().st_size == end - start + 1
    print(f'Gradle chunk {index + 1}/8 complete', flush=True)
    return path

with ThreadPoolExecutor(max_workers=8) as executor:
    files = list(executor.map(fetch, range(8)))
archive = ROOT / 'downloads/gradle-8.13-verified.zip'
with archive.open('wb') as target:
    for path in files:
        target.write(path.read_bytes())
assert hashlib.sha256(archive.read_bytes()).hexdigest() == expected
with zipfile.ZipFile(archive) as package:
    package.extractall(ROOT / 'tools')
print('Gradle 8.13 verified and extracted', flush=True)
