"""Start an isolated native reviewer paired only to this game's test save."""
import argparse,json,os,shutil,site,sqlite3,subprocess,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from observer_loader import pair
root=Path(__file__).resolve().parent
p=argparse.ArgumentParser()
p.add_argument("--anki-packages",type=Path,required=True)
p.add_argument("--save-dir",type=Path,default=Path(os.environ["LOCALAPPDATA"])/"YanlingBrigade"/"isolated-v1")
p.add_argument("--prepare-only",action="store_true")
a=p.parse_args();save=a.save_dir.resolve();save.mkdir(parents=True,exist_ok=True)
base=save/"native-anki-test";journal=save/"paired.sqlite"
env=dict(os.environ,YL_ANKI_PACKAGES=str(a.anki_packages.resolve()),YL_PAIRED_JOURNAL=str(journal))
if not journal.exists():
    if base.exists():raise SystemExit("Unpaired existing test base. Choose a fresh test save.")
    subprocess.run([sys.executable,"-B",str(root/"prepare.py"),str(base)],env=env,check=True)
    dest=base/"addons21/yl_p10_observer";dest.mkdir(parents=True)

    pair(journal,base)
with sqlite3.connect(journal) as db:
    if db.execute("select base from source").fetchone()!=(str(base),):raise SystemExit("Pair mismatch")
if not (base/"yl-s04-test.json").is_file():raise SystemExit("Missing test marker")
dest=base/"addons21/yl_p10_observer"
dest.mkdir(parents=True,exist_ok=True)
for name in ("__init__.py","continuity.py","manifest.json"):
    source=root/"observer"/name
    target=dest/name
    if not target.exists() or source.read_bytes()!=target.read_bytes():
        temp=dest/(name+".new")
        shutil.copyfile(source,temp)
        os.replace(temp,target)
if not a.prepare_only:
    os.environ.update(YL_PAIRED_JOURNAL=str(journal))
    site.addsitedir(str(a.anki_packages.resolve()))
    import aqt
    app=aqt._run(["anki","-b",str(base),"-p","YL-S04"],exec=False)
    if not app:raise SystemExit("No isolated reviewer started")
    sys.exit(app.exec())


