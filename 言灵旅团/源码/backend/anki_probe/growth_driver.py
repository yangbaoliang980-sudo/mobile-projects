"""Native reviewer handshake: one real answer, spend externally, Undo, same-card reanswer."""
import os,sys,site,json,time,traceback
from pathlib import Path
site.addsitedir(os.environ['YL_ANKI_PACKAGES'])
import aqt
from aqt.qt import QTimer
base=Path(sys.argv[1]).resolve();assert (base/'yl-s04-test.json').is_file()
control=base/'growth-control.json';result=base/'growth-probe.json'
app=aqt._run(['anki','-b',str(base),'-p','YL-S04'],exec=False);assert app
mw=aqt.mw;stage='open';waiting=False;began=time.monotonic();last=0;observations=[];first=None
def rows():return mw.col.db.all('select id,cid,ease,ivl,lastIvl,type from revlog order by id')
def record(kind,**data):
 observations.append(dict(kind=kind,**data));result.write_text(json.dumps(observations,indent=2),encoding='utf8')
 mw.grab().save(str(base/('growth-'+kind+'.png')))
def stop(ok):
 global stage
 stage='done';record('PASS' if ok else 'FAIL');QTimer.singleShot(0,mw.unloadProfileAndExit)
def click(selector):
 global waiting
 waiting=True
 def done(ok):
  global waiting,last
  waiting=False;last=time.monotonic()
 mw.reviewer.bottom.web.evalWithCallback("(()=>{const e=document.querySelector("+json.dumps(selector)+");if(!e||!e.getClientRects().length)return false;e.click();return true})()",done)
def tick():
 global stage,first,last
 if stage=='done':return
 try:
  if time.monotonic()-began>180:raise TimeoutError(stage)
  if waiting or time.monotonic()-last<.4:return
  if stage=='open':
   if mw.col is None or mw.state not in ('deckBrowser','overview'):return
   assert not rows();mw.moveToState('review');stage='answer';return
  command=json.loads(control.read_text()) if control.exists() else {}
  data=rows()
  if stage=='hold':
   if command.get('action')=='undo':
    assert mw.form.actionUndo.isEnabled();mw.form.actionUndo.trigger();stage='undo';last=time.monotonic()
   return
  if stage=='undo':
   if data:return
   record('UNDONE',rows=data);stage='hold-reanswer';return
  if stage=='hold-reanswer':
   if command.get('action')=='reanswer':stage='reanswer'
   else:return
  if data and stage in ('answer','reanswer'):
   if stage=='answer':first=data[-1];record('ANSWERED',row=first);stage='hold'
   else:
    assert data[-1][1]==first[1] and data[-1][0]!=first[0];record('REANSWERED',row=data[-1],same_card=True);stop(True)
   return
  if mw.state!='review':mw.moveToState('review');return
  if mw.reviewer.state=='question':click('#ansbut')
  elif mw.reviewer.state=='answer':click('[data-ease="3"]')
 except Exception:
  record('ERROR',trace=traceback.format_exc());stop(False)
timer=QTimer();timer.timeout.connect(tick);timer.start(140)
app.exec()
raise SystemExit(0 if observations[-1]['kind']=='PASS' else 1)
