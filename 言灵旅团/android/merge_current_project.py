"""Import the current PC project into the isolated Android workspace."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys

MOBILE = Path(__file__).resolve().parents[1]
SOURCE = MOBILE.parent / '言灵旅团-学习成长体验版'
OUT = MOBILE / 'android/migration-20261125'
BACKUP = OUT / 'previous-mobile-sources'
BASE = MOBILE / 'android/migration-20261116/upstream-backend'
TEXT = {'.py', '.json', '.jsonl', '.tsv', '.csv', '.sql', '.txt', '.html', '.css'}


def read_json(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def backup(path):
    target = BACKUP / path.relative_to(MOBILE)
    if path.is_file() and not target.exists():
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, target)
    return target


def merge_backend():
    player = Path(read_json(SOURCE / 'unity-build.json')['player'])
    frozen = player.parent / 'Backend'
    old = read_json(MOBILE / 'backend-baseline-manifest.json')
    manifest = read_json(frozen / 'backend-manifest.json')
    for name, sha in manifest['files'].items():
        path = (frozen / name).resolve()
        assert path.is_relative_to(frozen.resolve()) and digest(path) == sha, name
    inputs = {n: SOURCE / n if (SOURCE / n).is_file() else frozen / n
              for n in manifest['files'] if Path(n).suffix in TEXT}
    for path in SOURCE.glob('*.py'):
        inputs.setdefault(path.name, path)
    templates = SOURCE / 'UnityProject/Assets/Resources/StudioTemplates'
    for path in templates.rglob('*'):
        if path.is_file() and path.suffix in TEXT:
            inputs[str(path.relative_to(SOURCE)).replace('\\', '/')] = path
    next_files = {name: digest(path) for name, path in inputs.items()}
    conflicts, merged, changed = [], [], []
    for name, source in inputs.items():
        target = MOBILE / name
        sha = next_files[name]
        prior = old['files'].get(name)
        if target.is_file() and (digest(target) == sha or prior == sha):
            continue
        original = backup(target)
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.is_file() and prior and digest(original) != prior:
            base = BASE / name
            assert digest(base) == prior, name
            result = subprocess.run(['git', 'merge-file', '-p', '--diff3',
                                     '-L', 'ANDROID 0.3.2', '-L', 'PREVIOUS DESKTOP',
                                     '-L', 'CURRENT PROJECT', str(original), str(base), str(source)],
                                    capture_output=True)
            if result.returncode:
                assert result.stdout and result.returncode < 128, result.stderr
                conflicts.append(name)
            target.write_bytes(result.stdout)
            merged.append(name)
        else:
            shutil.copy2(source, target)
        changed.append(name)
    backup(MOBILE / 'backend-baseline-manifest.json')
    new = dict(manifest, files={**manifest['files'], **next_files}, release=player.parent.name,
               input='Current working project with verified published snapshot fallback',
               published_backend_version=manifest['backend_version'],
               backend_version=hashlib.sha256(json.dumps(next_files, sort_keys=True).encode()).hexdigest(),
               ub_continuity=True, actor_capabilities=['summon-overrides-v1'])
    (MOBILE / 'backend-baseline-manifest.json').write_text(json.dumps(new, ensure_ascii=False, indent=2), encoding='utf8')
    return dict(published=player.parent.name, verified_published_files=len(manifest['files']),
                backend_updated=changed, three_way_merged=merged, conflicts=conflicts,
                working_updates=[n for n, sha in next_files.items() if manifest['files'].get(n) != sha])


def copy_unity():
    source_root = SOURCE / 'UnityProject/Assets'
    target_root = MOBILE / 'UnityProject/Assets'
    modified = []
    for source in source_root.rglob('*'):
        if not source.is_file() or 'Newtonsoft.Json.dll' in source.name:
            continue
        relative = source.relative_to(source_root)
        target = target_root / relative
        if target.is_file() and target.stat().st_size == source.stat().st_size and digest(target) == digest(source):
            continue
        if source.suffix in ('.cs', '.json', '.meta', '.asmdef', '.asset'):
            backup(target)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)
        modified.append(str(relative))
    packages = MOBILE / 'UnityProject/Packages/manifest.json'
    backup(packages)
    value = read_json(SOURCE / 'UnityProject/Packages/manifest.json')
    value['dependencies'].update({'com.unity.modules.androidjni': '1.0.0',
                                  'com.unity.nuget.newtonsoft-json': '3.2.1'})
    packages.write_text(json.dumps(value, indent=2), encoding='utf8')
    return modified


if __name__ == '__main__':
    OUT.mkdir(exist_ok=True)
    result = merge_backend()
    result['unity_updated'] = copy_unity()
    (OUT / 'merge.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf8')
    print(json.dumps({k: (len(v) if k in ('backend_updated', 'unity_updated') else v)
                      for k, v in result.items()}, ensure_ascii=False, indent=2))
