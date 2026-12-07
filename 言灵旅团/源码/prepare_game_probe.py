"""Bundle only recorded backend source/configuration, never saves or personal decks."""
import argparse
import hashlib
import json
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
GAME = ROOT / 'backend'
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--output', type=Path, default=ROOT / 'engine-probe/app/src/main/assets/game-probe.zip')
parser.add_argument('--receipt', type=Path, default=ROOT / 'game-probe-manifest.json')
args = parser.parse_args()
baseline_manifest = json.loads((GAME / 'backend-baseline-manifest.json').read_text(encoding='utf-8'))
baseline = baseline_manifest['files']
names = {n for n in baseline if Path(n).suffix in {'.py', '.json', '.jsonl', '.tsv', '.csv', '.sql', '.txt', '.html', '.css'}}
names.update(['mobile_runtime.py', 'mobile_tests.py', 'mobile_recovery_tests.py', 'mobile_ub_tests.py', 'test_ub_overlay.py'])
names.add('mobile_account.py')
names.add('mobile_queue.py')
names.add('mobile_acceptance.py')
names.add('mobile-release.json')
release = json.loads((GAME / 'mobile-release.json').read_text(encoding='utf-8'))
content_revision = release.get('content_revision')
published_content = {}
if content_revision:
    publication = Path(r'D:\拓展使用\言灵旅团-学习成长体验版')
    current = json.loads((publication / 'unity-build.json').read_text(encoding='utf-8-sig'))
    if current.get('content_revision') != content_revision:
        raise ValueError('Windows published content revision changed; verify the Android release baseline')
    document = Path(current['content_pack']).resolve()
    expected = publication / 'content-studio' / 'releases' / content_revision / 'document.json'
    if document != expected.resolve():
        raise ValueError('Unexpected published content path')
    from sys import path as import_path
    import_path.insert(0, str(GAME))
    from content_runtime import read, validate
    content = read(document)
    validate(content, document.parent, hashes=True)
    published_content['published-content/document.json'] = document
    for asset in content['assets'].values():
        filename = asset['file']
        published_content['published-content/blobs/' + filename] = document.parent / 'blobs' / filename
destination = args.output
destination.parent.mkdir(parents=True, exist_ok=True)
records = []
with zipfile.ZipFile(destination, 'w', zipfile.ZIP_DEFLATED) as archive:
    for name in sorted(names):
        path = GAME / name
        if not path.resolve().is_relative_to(GAME.resolve()):
            raise ValueError('Invalid source path')
        with path.open('rb') as stream:
            digest = hashlib.file_digest(stream, 'sha256').hexdigest()
        archive.write(path, name)
        records.append({'path': name, 'sha256': digest, 'baseline_sha256': baseline.get(name)})
    for name, path in sorted(published_content.items()):
        data = path.read_bytes()
        archive.writestr(name, data)
        records.append({'path': name, 'sha256': hashlib.sha256(data).hexdigest(), 'baseline_sha256': None})
    archive.writestr('mobile-probe-manifest.json', json.dumps(records, ensure_ascii=False, indent=2))
with destination.open('rb') as stream:
    zip_digest = hashlib.file_digest(stream, 'sha256').hexdigest()
args.receipt.write_text(json.dumps({'baseline': baseline_manifest.get('release', '20261116-022951'),
    'scope': 'recorded backend source/config plus isolated mobile fixture tests',
    'personal_decks_or_saves': False, 'zip_sha256': zip_digest,
    'files': records}, ensure_ascii=False, indent=2), encoding='utf-8')
print(f'Bundled {len(records)} backend source/config files, {destination.stat().st_size} compressed bytes')

