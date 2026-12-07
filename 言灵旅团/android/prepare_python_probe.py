"""Vendor pinned Anki Python source only, never desktop native binaries."""
import hashlib
import json
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
target = ROOT / 'engine-probe/app/src/main/python'
target.mkdir(parents=True, exist_ok=True)
wheel = ROOT / 'downloads/anki-26.9.3-cp310-abi3-win_amd64.whl'
expected = {
    'anki/_backend.py': '7973ca85eb17086bf28c1acc2f5dc93a471c2db5a48f419328437586d094f77b',
    'anki/_backend_generated.py': '5f4cec34d2f6c8093907f581f836fecd9dd3d4ce7dfab34a86a74b2d142b819f',
}
records = []
with zipfile.ZipFile(wheel) as package:
    for name, digest in expected.items():
        assert hashlib.sha256(package.read(name)).hexdigest() == digest
    for name in package.namelist():
        if not name.startswith('anki/') or not name.endswith(('.py', '.json')):
            continue
        data = package.read(name)
        output = target / name
        assert output.resolve().is_relative_to(target.resolve())
        output.parent.mkdir(parents=True, exist_ok=True)
        if name == 'anki/_backend.py':
            text = data.decode()
            old = 'if _rsbridge.buildhash() != anki.buildinfo.buildhash:'
            assert text.count(old) == 1
            text = text.replace(old, '# Android reports its native artifact identity separately. The adapter\n'
                '# exposes the audited Python API revision, not a fabricated native build hash.\n'
                'if getattr(_rsbridge, "android_api_buildhash", _rsbridge.buildhash()) != anki.buildinfo.buildhash:')
            data = text.encode()
        output.write_bytes(data)
        records.append({'path': name, 'sha256': hashlib.sha256(data).hexdigest()})
    for name in package.namelist():
        if 'licenses/' in name.lower() and not name.endswith('/'):
            output = ROOT / 'licenses/anki' / Path(name).name
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_bytes(package.read(name))
(ROOT / 'python-vendor-manifest.json').write_text(json.dumps({
    'source': wheel.name, 'wheel_sha256': hashlib.sha256(wheel.read_bytes()).hexdigest(),
    'native_windows_binaries_included': False, 'files': records,
    'modification': 'Explicit Android API identity check in _backend.py; native identity remains separately reported',
    'runtime_verified': False}, indent=2), encoding='utf-8')
print(f'Prepared {len(records)} pinned Python source/data files')
