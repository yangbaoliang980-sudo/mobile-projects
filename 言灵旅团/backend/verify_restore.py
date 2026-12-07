"""Verify loss of first ACK, concurrent retry, and native same-location backup restoration."""
import argparse,os,sys,json,sqlite3,subprocess,tempfile
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from native_delivery import Economy,collect
p=argparse.ArgumentParser()
p.add_argument("output",type=Path)
p.add_argument("--anki-python",required=True)
p.add_argument("--anki-packages",required=True)
a=p.parse_args();out=a.output.resolve();out.mkdir(parents=True,exist_ok=False)
env=dict(os.environ,YL_ANKI_PACKAGES=a.anki_packages,QT_QPA_PLATFORM="offscreen",QTWEBENGINE_CHROMIUM_FLAGS="--disable-gpu",PYTHONIOENCODING="utf-8")
def run(name,script,args,extra=None):
    with (out/(name+".log")).open("wb") as log:
        subprocess.run([a.anki_python,"-B","-X","utf8","anki_probe/"+script,*map(str,args)],check=True,stdout=log,stderr=subprocess.STDOUT,env=dict(env,**(extra or {})),timeout=180)
run("new-session","run_probe.py",["--anki-packages",a.anki_packages,"--output",out/"native"])
base=Path(json.loads((out/"native/verification.json").read_text())["temp_base"])/"on"
save=out/"native";journal=save/"paired.sqlite"
with sqlite3.connect(journal) as db:
    eid=db.execute("select event_id from outbox where seq=1").fetchone()[0]
# Crash after durable P21 write, before local ACK. The next worker sees no ACK.
fault="from economy.service import Economy;import os,sys;Economy(sys.argv[1]).deliver(sys.argv[2],'Again');os._exit(77)"
proc=subprocess.run([sys.executable,"-B","-X","utf8","-c",fault,str(save),eid]);assert proc.returncode==77
assert Economy(save).status()["balance"]==4
with ThreadPoolExecutor(2) as pool: lists=list(pool.map(collect,[save,save]))
assert sum(map(len,lists))==6 and Economy(save).status()["balance"]==16
with sqlite3.connect(journal) as db:
    receipts=db.execute("select seq,tx,balance from delivery order by seq").fetchall()
assert [r[2] for r in receipts]==[4,8,12,16,12,16]
identity=(base.stat().st_ino,(base/"yl-s04-test.json").read_bytes())
run("restore-original-path","restore_fixture.py",[base,base,"--in-place"])
for i in range(2):
    run("open-after-restore-"+str(i),"driver.py",[base],{"YL_S04_PHASE":"restored","YL_PAIRED_JOURNAL":str(journal)})
    with sqlite3.connect(journal) as db:
        assert db.execute("select held from source").fetchone()[0]=="UNEXPLAINED_HISTORY_CHANGE"
        assert db.execute("select seq,tx,balance from delivery order by seq").fetchall()==receipts
    assert collect(save)==[] and Economy(save).status()["balance"]==16
assert identity==(base.stat().st_ino,(base/"yl-s04-test.json").read_bytes())
(out/"result.json").write_text(json.dumps(dict(crash_exit=77,balances=[r[2] for r in receipts],receipts=receipts,concurrent_retry_count=sum(map(len,lists)),same_path_restore="HELD",balance_after_two_reopens=16),indent=2))
