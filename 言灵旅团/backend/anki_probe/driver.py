"""Test harness separate from observer. Clicks actual reviewer DOM buttons and native Undo."""
import json,os,sys,site,traceback,time
from pathlib import Path
site.addsitedir(os.environ["YL_ANKI_PACKAGES"])
import aqt
from aqt.qt import QTimer
base=Path(sys.argv[1]).resolve()
if not (base/"yl-s04-test.json").is_file():raise RuntimeError("unmarked base")
phase=os.environ["YL_S04_PHASE"]
original_streams=(sys.stdout,sys.stderr)
app=aqt._run(["anki","-b",str(base),"-p","YL-S04"],exec=False)
if not app: raise RuntimeError("No isolated app created")
mw=aqt.mw
began=time.monotonic()
stage="open"
count=0
waiting=False
last_click=0.0
target=0
grades={'three-good':[3]*3,'relearn':[1]+[4]*7+[3,3],'empty-queue':[4]*8}.get(phase,[1,2,3,4,3])
out=base/("driver-"+phase+".jsonl")
def write(kind,**data):
    with out.open("a",encoding="utf-8") as f: f.write(json.dumps(dict(kind=kind,**data))+"\n")
def history():
    return mw.col.db.all("select id,cid,ease,ivl,lastIvl,type from revlog order by id")
def stop(ok):
    global stage
    stage="done"
    global test_ok
    test_ok=ok
    QTimer.singleShot(0,mw.unloadProfileAndExit)
def press(selector,kind):
    global waiting
    waiting=True
    js="(()=>{const el=document.querySelector("+json.dumps(selector)+"); if(!el||!el.getClientRects().length) return false; const desc=[el.id,el.dataset.ease||'',el.textContent]; el.click(); return desc;})()"
    def done(info):
        global waiting,last_click
        waiting=False
        if info:
            write("DOM_CLICK",step=kind,button=info)
            last_click=time.monotonic()
    mw.reviewer.bottom.web.evalWithCallback(js,done)
def tick():
    global stage,count,waiting,target,last_click
    if stage=="done":return
    try:
        if time.monotonic()-began>100:raise TimeoutError(f"{stage}, {mw.state}, reviewer={mw.reviewer.state}")
        if waiting or time.monotonic()-last_click<0.45:return
        if stage=="open":
            if mw.col is None or mw.state not in ("deckBrowser","overview"): return
            from aqt.qt import qVersion
            write("START",version=aqt.appVersion,qt=qVersion(),base=base.name,phase=phase,initial=history())
            if phase in ("restart","restored"):
                write("PERSISTED",rows=history());stop(True);return
            target=len(history())
            mw.moveToState("review"); stage="review";return
        rows=history()
        if stage=="wait-empty":
            if mw.state=="review":return
            write("FINISHED",rows=rows,remaining=list(mw.col.sched.counts()));stop(True);return
        if stage=="undo":
            if len(rows)!=(8 if phase=="relearn" else 3):return
            write("UNDONE",remaining=rows)
            target=len(rows); count=9 if phase=="relearn" else 4
            # Start the reviewer on the restored scheduler queue after native Undo.
            mw.moveToState("deckBrowser");stage="reenter";last_click=time.monotonic();return
        if stage=="reenter":
            mw.moveToState("review");stage="review";last_click=time.monotonic();return
        if len(rows)>target:
            write("SCORED",ease=grades[count],row=rows[-1],total=len(rows))
            if phase.startswith("single") or (phase=="three-good" and count==2):
                write("FINISHED",rows=rows);stop(True);return
            count+=1; target=len(rows)
            if count==3 and phase=="enabled":
                folder=base/"probe-backups";folder.mkdir(exist_ok=True)
                write("BACKUP",created=mw.col.create_backup(backup_folder=str(folder),force=True,wait_for_completion=True))
            if phase=="empty-queue":
                if count==8:stage="wait-empty"
                return
            if phase=="relearn":
                if count==9:
                    assert rows[-1][1]==rows[0][1]
                    mw.form.actionUndo.trigger();stage="undo";last_click=time.monotonic()
                elif count==10:
                    assert rows[-1][1]==rows[0][1]
                    write("FINISHED",rows=rows);stop(True)
                return
            if count==4:
                write("UNDO_ACTION",before=rows[-1],enabled=mw.form.actionUndo.isEnabled())
                mw.form.actionUndo.trigger(); target=3; stage="undo";last_click=time.monotonic();return
            if count==5:
                write("FINISHED",rows=rows);stop(True);return
        if mw.state!="review":return
        if mw.reviewer.state=="question":
            press("#ansbut","show_answer")
        elif mw.reviewer.state=="answer":
            if count==0:
                mw.grab().save(str(base/("reviewer-"+phase+".png")))
            press('[data-ease="'+str(grades[count])+'"]',"rating")
    except Exception:
        write("FAILED",trace=traceback.format_exc());stop(False)
timer=QTimer(); timer.timeout.connect(tick); timer.start(140)
test_ok=False
qt_exit=app.exec()
sys.stdout,sys.stderr=original_streams
sys.exit(qt_exit if test_ok else 1)



