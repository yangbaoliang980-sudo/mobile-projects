"""Run with the portable runtime. Compare two clean installs, then pack only the official tree."""
from pathlib import Path
from hashlib import file_digest,sha256
import json,shutil,sys,zipfile

version='20261213-03'
parent='正式版-'+version
def digest(f):
    with f.open('rb') as stream:
        return file_digest(stream,'sha256').hexdigest()

def inspect(root):
    files={}
    if (root/'Save').exists():
        raise ValueError('Use a fresh installation without Save')
    for file in root.rglob('*'):
        if file.is_symlink():
            raise ValueError('Unexpected symlink')
        if file.is_file():
            name=file.relative_to(root).as_posix()
            files[name]=digest(file)
    assert len(files)==6006
    return files

a,b=map(lambda x: Path(x).resolve(strict=True),sys.argv[1:3])
if not __debug__:
    raise RuntimeError('Checks require assertions')
before=inspect(a)
after=inspect(b)
assert before.keys()==after.keys()
manifest='Player/Backend/backend-manifest.json'
changes=sorted(n for n in before if before[n]!=after[n])
assert changes==[manifest,'README-中文.txt','Start-Yanling.cmd'],changes
assert after['Start-Yanling.cmd']=='d76ac4c5466a1eb5bd381898eb961b48fdba0314a860cf69b37d7ae4ff9769af'
assert b'YL_CANDIDATE_DEMO_ONLY' not in (b/'Start-Yanling.cmd').read_bytes()
test=json.loads((a/manifest).read_bytes())
release=json.loads((b/manifest).read_bytes())
assert test['channel']=='test' and test['isolated_candidate']
base=test.pop('test_base')
assert base=='20261202-230324'
test.update(release_base=base,channel='release',isolated_candidate=False,
            promoted_from='daccaa38b8bb6591064056a4c315dcb66c1b7ed3')
assert test==release
assert release['release']==version
assert len(release['files'])==695
assert release['backend_version']=='e3e5ed9f6528d9f897877d845e1c90cd14c2e2f65aca561594c1aa23464922ab'
assert all(after['Player/Backend/'+name]==expected for name,expected in release['files'].items())
assert after['Player/Brigade_Data/Managed/Assembly-CSharp.dll']=='65a3ef221635394d4fbfedc77a8d56d04a516318f0bafe8838644495654e5670'
assert json.loads((b/'unity-build.json').read_bytes())['content_revision']=='d31d9dd5c33159ca'
print('6006 files, identical except',changes,flush=True)
tree=sha256(json.dumps(after,sort_keys=True).encode()).hexdigest()
print('Game tree SHA256',tree,flush=True)
if sys.argv[3:]==['--compare-only']:
    sys.exit(0)
package=Path('YanlingBrigade-Windows-'+version+'.zip')
with zipfile.ZipFile(package,'x') as z:
    for name in sorted(after):
        info=zipfile.ZipInfo(parent+'/'+name,(2026,12,13,0,0,0))
        info.create_system=0
        info.external_attr=32
        info.compress_type=zipfile.ZIP_DEFLATED
        info.file_size=(b/name).stat().st_size
        with z.open(info,'w') as out, (b/name).open('rb') as source:
            shutil.copyfileobj(source,out,1024*1024)
with zipfile.ZipFile(package) as z:
    assert z.namelist()==[parent+'/'+n for n in sorted(after)]
    for name in sorted(after):
        with z.open(parent+'/'+name) as stream:
            assert file_digest(stream,'sha256').hexdigest()==after[name],name
print('Verified all 6006 ZIP entries',package.stat().st_size,digest(package),flush=True)
