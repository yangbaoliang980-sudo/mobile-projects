"""Build a real prior-version save, copy it, and compare P21/P17/P18 projections."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from zipfile import ZipFile
ROOT=Path(__file__).resolve().parent
p=argparse.ArgumentParser()
p.add_argument("baseline",type=Path)
p.add_argument("output",type=Path)
args=p.parse_args()
out=args.output.resolve()
out.mkdir(parents=True,exist_ok=False)
snapshot_code="""
import json,sys
from pathlib import Path
from economy.service import Economy
from interop.service import EVENT_ID
d=Path(sys.argv[1]);e=Economy(d);s=e.store.snapshot()
print(json.dumps(dict(head=e.status(),party=e.party(),receipt=e.query(EVENT_ID)['receipt'],
                      stage=s.records['stage'].value),sort_keys=True))
"""
with tempfile.TemporaryDirectory(prefix="yl-upgrade-") as td:
    work=Path(td)
    code=work/"old"
    with ZipFile(args.baseline) as z:z.extractall(code)
    scratch=work/"tmp";scratch.mkdir()
    old=subprocess.run([sys.executable,"-B","-X","utf8","verify_route.py"],cwd=code,
               env=dict(os.environ,TMP=str(scratch),TEMP=str(scratch)),capture_output=True)
    (out/"old-run.log").write_bytes(old.stdout+old.stderr)
    old.check_returncode()
    marks=list(scratch.rglob("store_marker.json"));assert len(marks)==1
    before=marks[0].parent.parent
    copy=work/"upgrade";shutil.copytree(before,copy)
    def inspect(version,d):
        return json.loads(subprocess.check_output([sys.executable,"-B","-X","utf8","-c",snapshot_code,str(d)],cwd=version))
    original=inspect(code,before)
    upgraded=inspect(ROOT,copy)
    assert original==upgraded
    assert upgraded["head"]["balance"]==3 and len(upgraded["stage"]["first_clears"])==1 and upgraded["receipt"]
    sys.path.insert(0,str(ROOT))
    from economy.service import Economy
    e=Economy(copy);party=e.party();rev=party["revision"]
    ids=[m["character_id"] for m in party["members"]][::-1]
    by_id={m["character_id"]:m["p03_link"] for m in party["members"]}
    first=e.set_party(ids,"migration.swap",rev); retry=e.set_party(ids,"migration.swap",rev)
    assert retry["duplicate"] and first["receipt"]==retry["receipt"]
    for bad,r in [(ids,rev),([ids[0]]*3,e.party()["revision"]),([ids[0],ids[1],"unknown"],e.party()["revision"])]:
        old_head=e.status()["state_sha256"]
        try:e.set_party(bad,"bad.swap",r)
        except ValueError:pass
        else:raise AssertionError("unexpected accepted party")
        assert e.status()["state_sha256"]==old_head
    final=inspect(ROOT,copy)
    assert [m["character_id"] for m in final["party"]["members"]]==ids
    assert {m["character_id"]:m["p03_link"] for m in final["party"]["members"]}==by_id
    assert final["stage"]==original["stage"] and final["receipt"]==original["receipt"] and final["head"]["balance"]==3
    assert inspect(code,before)==original
    art_dir=ROOT/"s03/art"
    art=json.loads((art_dir/"reviewed_asset.json").read_text(encoding="utf-8-sig"))
    assert hashlib.sha256((art_dir/art["artifact"]).read_bytes()).hexdigest()==art["sha256"]
    assert art["canonical_character_id"] is None and not art["production_allowed"]
    for name,data in [("old",original),("opened-in-candidate",upgraded),("after-party-change",final)]:
        (out/(name+".json")).write_text(json.dumps(data,indent=2,ensure_ascii=False),encoding="utf8")
    result=dict(baseline_sha256=hashlib.sha256(args.baseline.read_bytes()).hexdigest(),identical_on_open=True,
       balance=3,first_clear_count=1,party_reordered=True,retry_deduplicated=True,negative_requests_rejected=3,
       old_save_unmodified=True,art_scope=art["permitted_context"],art_sha256=art["sha256"])
    (out/"result.json").write_text(json.dumps(result,indent=2,ensure_ascii=False),encoding="utf8")
    print(json.dumps(result))
