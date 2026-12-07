"""Run using matching CPython + installed Anki app_packages. Only synthetic bases."""
import argparse, hashlib, json, os, shutil, subprocess, sys, tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from summarize_observations import export
ROOT=Path(__file__).resolve().parent
def records(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--anki-packages",type=Path,required=True)
    parser.add_argument("--output",type=Path,required=True)
    args=parser.parse_args()
    out=args.output.resolve()
    out.mkdir(parents=True,exist_ok=False)
    root=Path(tempfile.mkdtemp(prefix="yl-s04-"))
    env=dict(os.environ,YL_ANKI_PACKAGES=str(args.anki_packages.resolve()),QT_QPA_PLATFORM="offscreen",
             QTWEBENGINE_CHROMIUM_FLAGS="--disable-gpu",PYTHONIOENCODING="utf-8")
    commands=[]
    def run(label,script,*params,phase="prepare"):
        argv=[sys.executable,"-B",str(ROOT/script),*map(str,params)]
        with (out/(label+".log")).open("wb") as f:
            result=subprocess.run(argv,env=dict(env,YL_S04_PHASE=phase),stdout=f,stderr=subprocess.STDOUT,timeout=150)
        commands.append(dict(label=label,args=argv,exit=result.returncode))
        (out/"commands.json").write_text(json.dumps(commands,indent=2),encoding="utf-8")
        result.check_returncode()
    run("prepare","prepare.py",root/"on")
    shutil.copytree(root/"on",root/"off")
    addon=root/"on"/"addons21"/"yl_p10_observer"
    addon.mkdir(parents=True);shutil.copy2(ROOT/"observer"/"__init__.py",addon)
    shutil.copy2(ROOT/"observer"/"continuity.py",addon)
    from observer_loader import pair
    pair(out/"paired.sqlite",root/"on")
    env["YL_PAIRED_JOURNAL"]=str(out/"paired.sqlite")
    for phase,sub in [("enabled","on"),("control","off"),("restart","on"),("restored","restored")]:
        if phase=="restored":
            run("native-backup-import","restore_fixture.py",root/"on",root/"restored")
        run(phase+"-launch","driver.py",root/sub,phase=phase)
        shutil.copy2(root/sub/("driver-"+phase+".jsonl"),out)
        shot=root/sub/("reviewer-"+phase+".png")
        if shot.exists():shutil.copy2(shot,out)
    export(root/"on",out)
    enabled=records(out/"driver-enabled.jsonl"); control=records(out/"driver-control.jsonl")
    def kind(log,name): return [r for r in log if r["kind"]==name]
    scored=kind(enabled,"SCORED")
    assert [s["ease"] for s in scored]==[1,2,3,4,3]
    for log in [enabled,control]:
        assert [r["button"][1] for r in kind(log,"DOM_CLICK") if r["step"]=="rating"]==["1","2","3","4","3"]
    assert [s["row"][1:] for s in scored]==[s["row"][1:] for s in kind(control,"SCORED")]
    assert not (root/"off"/"p10-observed.jsonl").exists()
    final=kind(enabled,"FINISHED")[0]["rows"]
    reopened=kind(records(out/"driver-restart.jsonl"),"PERSISTED")[0]["rows"]
    restored=kind(records(out/"driver-restored.jsonl"),"PERSISTED")[0]["rows"]
    assert reopened==final and restored==[s["row"] for s in scored[:3]]
    assert (root/"on"/"yl-s04-test.json").read_bytes()==(root/"restored"/"yl-s04-test.json").read_bytes()
    result=dict(runtime="Anki 26.09.3 installed aqt._run / QtWebEngine offscreen",scope="Native synthetic test profile",
      four_native_buttons="PASS",undo_target_and_reanswer="PASS",restart_preserves_revlog_ids="PASS",
      same_profile_restored_backward="PASS",automatic_generation_detection="BLOCKED",
      enabled_control_same_cid_ease_ivl_lastIvl_type="PASS",formal_awards=0,
      case_status="QUARANTINED",temp_base=str(root),observer_sha256=hashlib.sha256((addon/"__init__.py").read_bytes()).hexdigest(),
      native_packages=str(args.anki_packages.resolve()))
    (out/"verification.json").write_text(json.dumps(result,indent=2),encoding="utf-8")
    print(json.dumps(result,ensure_ascii=False))
if __name__=="__main__":main()


