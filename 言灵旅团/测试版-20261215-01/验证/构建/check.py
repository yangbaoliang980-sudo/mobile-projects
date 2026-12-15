"""Extracted official release, installed test game. Does not open or compare any Save data."""
import json,sys,hashlib,gzip
from pathlib import Path
original,game=[Path(k).resolve(strict=True) for k in sys.argv[1:]]
def h(f):
    with f.open('rb') as r:return hashlib.file_digest(r,'sha256').hexdigest()
p=Path(__file__).resolve().parents[2]/'Windows'
index=json.loads(gzip.decompress((p/'base.json.gz').read_bytes()))
assert __debug__ and len(index)==6006
changed=[]
for name,digest in index.items():
    assert name.split('/')[0].lower()!='save'
    assert h(original/name)==digest
    if h(game/name)!=digest:changed.append(name)
assert sorted(changed)==sorted(['Start-Yanling.cmd','README-中文.txt','Player/Backend/backend-manifest.json',
    'Player/Backend/study_adventure.py','Player/Backend/dawn_encounters.py','Player/Brigade_Data/Managed/Assembly-CSharp.dll'])
print('base files verified',len(index),'changed',changed)
manifest=json.loads((game/'Player/Backend/backend-manifest.json').read_text())
assert manifest['channel']=='test' and manifest['release']=='20261215-01' and manifest['isolated_candidate']
assert (game/'Start-Yanling.cmd').read_text().count('set "YL_CANDIDATE_DEMO_ONLY=1"')==1
assert 'YL_CANDIDATE_DEMO_ONLY' not in (original/'Start-Yanling.cmd').read_text()
assert all(h(i)==h(game/'Player/Backend'/i.name) for i in (p/'patch').glob('*.py'))
assert not (game/'Save').exists()
for name,digest in manifest['files'].items():
    assert h(game/'Player/Backend'/name)==digest
print('backend',len(manifest['files']),manifest['backend_version'])
print('DLL',h(game/'Player/Brigade_Data/Managed/Assembly-CSharp.dll'))
sys.path.insert(0,str(p))
import install
try:install.prepare(original)
except FileExistsError:print('PASS existing destination refused')
else:raise AssertionError()
print('PASS no Save, demo-only, changes contained')
