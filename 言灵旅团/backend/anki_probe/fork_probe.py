"""Run on fresh synthetic Anki bases only; do not substitute a personal profile."""
import argparse,json,os,shutil,subprocess,sys,tempfile
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument("--anki-packages",required=True);p.add_argument("--output",type=Path,required=True);a=p.parse_args()
out=a.output.resolve();out.mkdir(parents=True,exist_ok=False)
src=Path(__file__).resolve().parent
env=dict(os.environ,YL_ANKI_PACKAGES=a.anki_packages,QT_QPA_PLATFORM="offscreen",QTWEBENGINE_CHROMIUM_FLAGS="--disable-gpu",PYTHONIOENCODING="utf-8")
def run(script,base,phase):
    with (out/(base.name+"-"+phase+".log")).open("wb") as log:
        subprocess.run([sys.executable,"-B",str(src/script),str(base)],env=dict(env,YL_S04_PHASE=phase),stdout=log,stderr=subprocess.STDOUT,check=True,timeout=150)
def observe(base):
    dest=base/"addons21/yl_p10_observer";dest.mkdir(parents=True);shutil.copy2(src/"observer/__init__.py",dest)
def records(path):
    return [json.loads(line) for line in path.read_text(encoding="utf8").splitlines()]
root=Path(tempfile.mkdtemp(prefix="yl-forks-"))
one,two,off=[root/s for s in ("original","clone","disabled")]
run("prepare.py",one,"prepare")
shutil.copytree(one,two);shutil.copytree(one,off)
for base in (one,two,off):
    if base!=off:observe(base)
    run("driver.py",base,"control")
    shutil.copy2(base/"driver-control.jsonl",out/(base.name+"-reviews.jsonl"))
assert not (off/"p10-observed.jsonl").exists()
observe(off);run("driver.py",off,"restart")
history=lambda base:next(x["rows"] for x in records(base/"driver-control.jsonl") if x["kind"]=="FINISHED")
h=[history(b) for b in (one,two,off)]
assert all([r[1:] for r in rows]==[r[1:] for r in h[0]] for rows in h)
assert not {r[0] for r in h[0]}.intersection(r[0] for r in h[1])
assert len({(b/"yl-s04-test.json").read_bytes() for b in (one,two,off)})==1
assert next(x["rows"] for x in records(off/"driver-restart.jsonl") if x["kind"]=="PERSISTED")==h[2]
for b in (one,two,off):shutil.copy2(b/"p10-observed.jsonl",out/(b.name+"-hooks.jsonl"))
assert not any(x["kind"]=="reviewer_did_answer_card" for x in records(off/"p10-observed.jsonl"))
(out/"result.json").write_text(json.dumps(dict(cloned_marker_equal=True,native_rows_per_branch=list(map(len,h)),disabled_reviews_survived_reopen=True,disabled_review_hooks=0,clone_ids_disjoint=True,formal_awards=0,scope="fresh synthetic profiles"),indent=2))
