"""Monitor a private demo window after the first lead-in battle, never a personal collection."""
from pilot import *
import json,sqlite3
from contextlib import closing
def state():
 db=Path(tag)/'Save/study-adventure/session.sqlite'
 with closing(sqlite3.connect(db.absolute().as_uri()+'?mode=ro',uri=True,timeout=4)) as conn:
  return json.loads(conn.execute("select v from items where k='active'").fetchone()[0])
def gate(f,timeout=200):
 begin=time.time()
 while time.time()-begin<timeout:
  s=state()
  if f(s):return s
  time.sleep(.43)
 raise TimeoutError
def entered(s):
 return s.get("hand") and s.get('action') and s['action']['kind']=='normal' and s.get('single_strike') and not any(s.get(k) for k in ['pending_action','pending','pending_end','timeline','overlay_exit','suspended'])
def card():
 s=gate(entered)
 n=len(s['log'])
 assert len(s['hand'])==1 and s['action']['required']==1 and len(s['action_log'])==n
 log('input '+str(n+1)+' hp '+str([u['hp'] for u in s['frame']['units']])+' TP '+str(list(s['charge'].values())))
 waitfor(tag+'normal'+str(n),'front05',(932,754,1124,775),8)
 time.sleep(.7);key('space')
 waitfor(tag+'back'+str(n),'flip05',(924,789,1131,808),8)
 time.sleep(.5);key('1')
 gate(lambda x:len(x['log'])==n+1)
 return n+1
def burst():
 s=gate(entered)
 n=len(s['log'])
 waitfor(tag+'readyUB','front05',(932,754,1124,775),8)
 token=s['hand'][0]['token']
 first=next(u for u in s['frame']['units'] if u['side']=='PLAYER')
 hero=first['unit_id']
 assert s['charge'][hero]>=10
 time.sleep(.85);save(tag+'charge')
 log('before UB '+str(n)+' ratings, '+str(s['charge'][hero])+' TP')
 tap(594,685)
 observations={}
 for j in range(450):
  x=state()
  assert len(x['log'])==n
  a=x.get('action') or {}
  flag=tuple((r['state'] for r in x['ub_requests'])) if x.get('ub_requests') else ()
  event=str(flag)+' '+str(bool(x.get('timeline')))+' '+str(bool(x.get('overlay_exit')))
  if event not in observations:
   observations[event]=j
   log('frame '+str(j)+' '+event+' TP='+str(x['charge'][hero])+' held='+str(len(x['hand']))+' ratings='+str(n))
  if 'active' in flag:
   assert not x['hand'] and a.get('required')==0 and not a.get('ratings')
  if j<140 or j%5==0:shot().save(tag+'ub%03d.jpg'%j,quality=88)
  if 'completed' in flag and entered(x):
   assert x['charge'][hero]==s['charge'][hero]-10 and x['hand'][0]['token']==token
   assert len(x['action_log'])==len(s['action_log'])+1 and x['action_log'][-1]['action']['kind']=='ub'
   waitfor(tag+'restored','front05',(932,754,1124,775),8)
   time.sleep(1);save(tag+'restore');log('PASS same token, one UB, no rating, -10 TP')
   return
  time.sleep(.3)
 raise TimeoutError('UB')
if 'charge' in sys.argv:
 while len(state()['log'])<7:card()
if 'burst' in sys.argv:burst()
