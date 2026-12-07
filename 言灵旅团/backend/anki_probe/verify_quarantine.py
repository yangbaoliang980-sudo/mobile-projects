"""Fresh isolated native reviewer experiment. Supply the installed Anki packages and a fresh output directory."""
import json,os,shutil,sqlite3,subprocess,sys,tempfile,zipfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from observer_loader import pair

src=Path(__file__).resolve().parent
out=Path(sys.argv[2]).resolve()
out.mkdir(parents=True,exist_ok=False)
env=dict(os.environ,YL_ANKI_PACKAGES=sys.argv[1],QT_QPA_PLATFORM="offscreen",QTWEBENGINE_CHROMIUM_FLAGS="--disable-gpu")
lab=Path(tempfile.mkdtemp(prefix="yl-s04-"))
def run(label,script,base,*args,journal=None):
    with (out/(label+".log")).open("wb") as log:
        subprocess.run([sys.executable,"-B","-X","utf8",str(src/script),str(base),*map(str,args)],
                       env=dict(env,YL_S04_PHASE=label,YL_PAIRED_JOURNAL=str(journal or "")),
                       stdout=log,stderr=subprocess.STDOUT,check=True,timeout=145)
def install(base):
    with zipfile.ZipFile(src/"YLTT-P10-Observer.ankiaddon") as z:
        z.extractall(base/"addons21/yl_p10_observer")
def exercise(base,phase,journal):
    run(phase,"driver.py",base,journal=journal)
    shutil.copy2(base/("driver-"+phase+".jsonl"),out/(phase+".jsonl"))
def facts(journal):
    with sqlite3.connect(journal) as db:
        return {"held":db.execute("select held from source").fetchone()[0],
                "accepted":db.execute("select count(*) from outbox").fetchone()[0],
                "quarantine":db.execute("select kind,reason,record from quarantine order by rowid").fetchall()}
base=lab/"original"; run("prepare","prepare.py",base)
off=lab/"offline";shutil.copytree(base,off)
main=out/"paired.sqlite"; pair(main,base);install(base)
exercise(base,"enabled",main)
clone=lab/"clone";shutil.copytree(base,clone);exercise(clone,"single-cloned",main)
cloned=facts(main)
assert cloned["held"] is None and cloned["accepted"]==6 and any(k=="ANSWER" and r=="UNPAIRED_BRANCH" for k,r,_ in cloned["quarantine"])
run("restore","restore_fixture.py",base,base,"--in-place")
exercise(base,"single-restored",main)
restored=facts(main)
assert restored["accepted"]==6 and restored["held"] and any(k=="ANSWER" and r==restored["held"] for k,r,_ in restored["quarantine"])
other=out/"offline.sqlite";pair(other,off)
exercise(off,"single-disabled",other);install(off);exercise(off,"single-reenabled",other)
offline=facts(other)
assert offline["accepted"]==0 and offline["held"] and {k for k,r,row in offline["quarantine"]}=={"OPEN","ANSWER"}
(out/"result.json").write_text(json.dumps(dict(cloned=cloned,restored=restored,offline=offline,formal_awards=False),indent=2))

