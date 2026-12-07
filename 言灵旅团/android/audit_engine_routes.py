"""Compare shipped desktop dispatch IDs to pinned Android source artifact.

This is a static interface check, not proof of scheduling/data compatibility.
Run with the desktop-compatible Python and its installed Anki packages.
"""
import dis
import hashlib
import json
import re
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, r'D:\文档\anki\app_packages')
from anki._backend_generated import RustBackendGenerated

artifact = ROOT / 'downloads/anki-backend-core-sources.jar'
with zipfile.ZipFile(artifact) as package:
    source = package.read('GeneratedBackend.kt').decode()
android = {name: [int(service), int(method)] for name, service, method in re.findall(
    r'fun (\w+)Raw\(input: ByteArray\): ByteArray\s*\{\s*return runMethodRaw\((\d+), (\d+), input\)', source)}
matched, missing, mismatched = [], [], []
for name, function in vars(RustBackendGenerated).items():
    if not callable(function) or not hasattr(function, '__code__'):
        continue
    instructions = list(dis.get_instructions(function))
    indices = [i for i, instruction in enumerate(instructions) if instruction.argval == '_run_command']
    if not indices:
        continue
    i = indices[0]
    if instructions[i + 1].opname != 'LOAD_CONST' or instructions[i + 2].opname != 'LOAD_CONST':
        raise AssertionError('Unexpected dispatch bytecode: ' + name)
    desktop = [instructions[i + 1].argval, instructions[i + 2].argval]
    camel = re.sub(r'_([a-z])', lambda m: m[1].upper(), name.removesuffix('_raw'))
    if camel not in android:
        missing.append(name)
    elif desktop != android[camel]:
        mismatched.append({'name': name, 'desktop': desktop, 'android': android[camel]})
    else:
        matched.append({'name': name, 'route': desktop})
report = {'check': 'static command routing only', 'android_artifact': '0.1.76-anki26.09.3',
          'artifact_sha256': hashlib.sha256(artifact.read_bytes()).hexdigest(),
          'matched_count': len(matched), 'missing': missing, 'mismatched': mismatched,
          'matched': matched, 'android_runtime_tested': False}
(ROOT / 'engine-route-audit.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
print(json.dumps({k: v for k, v in report.items() if k != 'matched'}))
if missing or mismatched:
    raise SystemExit(1)
