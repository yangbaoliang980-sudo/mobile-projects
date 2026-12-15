"""Create a short-lived COPY for GUI input testing. Never modifies the supplied installation.
An isolated demo worker reports exactly one duelPool timeout. Assembly remains byte-identical.
"""
import sys,shutil,json,hashlib,os
from pathlib import Path
src=Path(sys.argv[1]).resolve(strict=True)
out=Path(sys.argv[2]).resolve()
assert __debug__ and not out.exists() and not out.is_relative_to(src)
db='Player/Backend'
manifest='backend-manifest.json'
data=json.loads((src/db/manifest).read_text())
assert data['release']=='20261215-01' and data['isolated_candidate']
# Use only the distributed file list, excluding any profiles, authoring or saved data.
import gzip
index=Path(__file__).resolve().parents[2]/'Windows/base.json.gz'
for name in json.loads(gzip.decompress(index.read_bytes())):
    assert not name.startswith('Save/') and (src/name).resolve().is_relative_to(src)
    dst=out/name
    dst.parent.mkdir(parents=True,exist_ok=True)
    if name in (db+'/'+manifest,db+'/native_worker.py',db+'/card_duel.py'):shutil.copyfile(src/name,dst)
    else:
        try:os.link(src/name,dst)
        except OSError:shutil.copyfile(src/name,dst)
for name in ['native_worker.py','card_duel.py']:
    f=out/db/name
    code=f.read_text()
    code=code.replace("RNG = random.SystemRandom()","RNG = random.Random(6)")
    code=code.replace('        with self.lock:\n            try:', """        if request.get('op')=='duelPool' and not getattr(NativeWorker,'injected',False):
            assert request.get('demo')
            NativeWorker.injected=True
            self.close()
            raise ValueError('本地处理请求超时，请重新核对本次操作。')
        with self.lock:
            try:""",1)
    f.write_text(code)
    data['files'][name]=hashlib.sha256(f.read_bytes()).hexdigest()
data['backend_version']=hashlib.sha256(json.dumps(data['files'],sort_keys=True).encode()).hexdigest()
(out/db/manifest).write_text(json.dumps(data))
