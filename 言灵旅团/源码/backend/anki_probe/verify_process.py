"""Check real process exits on both sides of the P21 commit, replays and an existing save copy."""
from pathlib import Path
import hashlib,json,shutil,sqlite3,subprocess,sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from native_delivery import collect,history
src,out=map(Path,sys.argv[1:]);out.mkdir(parents=True,exist_ok=False)
old=out/"legacy"
shutil.copytree(src,old,ignore=shutil.ignore_patterns("native-anki-test"))
before=history(old)
assert collect(old)==[] and history(old)==before
save=out/"new";save.mkdir()
shutil.copy2(src/"paired.sqlite",save/"paired.sqlite")
with sqlite3.connect(save/"paired.sqlite") as c:c.execute("DELETE FROM delivery")
def child(code,expected):
    process=subprocess.run([sys.executable,"-B","-X","utf8","-c",code,str(save)],capture_output=True)
    if process.returncode!=expected:raise RuntimeError(process.stderr.decode())
    return process.stdout
child("import os,sys;from interop.native import StudyLedger; from native_delivery import collect; StudyLedger.handle=lambda *args:os._exit(73);collect(sys.argv[1])",73)
assert all(r["status"]=="PENDING" for r in history(save)["rows"])
child("import os,sys;from native_delivery import collect\ntry:collect(sys.argv[1],drop_after_commit=True)\nexcept OSError:os._exit(74)",74)
h=history(save)
assert h["balance"]==4 and h["rows"][0]["status"]=="APPLIED" and not h["rows"][0]["acknowledged"]
child("from native_delivery import collect; import sys;print(collect(sys.argv[1]))",0)
after=history(save)
assert [r["balance"] for r in after["rows"]]==[4,8,12,16,12,16]
assert h["rows"][0]["receipt"]==after["rows"][0]["receipt"]
assert all(r["acknowledged"] for r in after["rows"]) and collect(save)==[]
assert json.loads(child("from native_delivery import history;import json,sys;print(json.dumps(history(sys.argv[1])))",0))==after
(out/"result.json").write_text(json.dumps(dict(precommit_exit=73,aftercommit_exit=74,legacy=before,
       after_ack_loss=h,reopened=after,source_sha256=hashlib.sha256((src/"paired.sqlite").read_bytes()).hexdigest()),indent=2))

