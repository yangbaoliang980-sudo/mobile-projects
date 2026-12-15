"""For a dedicated Xvfb running a single, disposable Windows demo game."""
from contextlib import closing
import sys,json,os,subprocess as sp,datetime,time,sqlite3,hashlib
from pathlib import Path
from PIL import ImageGrab
g=Path(sys.argv[1])
def log(*a):
 print(datetime.datetime.now(datetime.timezone.utc).strftime('%T.%f'),*a,flush=True)
def call(*a):return sp.check_output(['xdotool',*map(str,a)]).decode().strip()
wid=call('search','--onlyvisible','--name','^言灵旅团$').splitlines()[-1]
def pic(name):
 geo=dict(s.split('=') for s in call('getwindowgeometry','--shell',wid).splitlines())
 x,y,w,h=[int(geo[k]) for k in ('X','Y','WIDTH','HEIGHT')]
 im=ImageGrab.grab(bbox=(x,y,x+w,y+h),xdisplay=os.environ['DISPLAY'])
 im.save(name+'.jpg',quality=90);log('image',name,w,h)
def click(x,y):
 log('click',x,y)
 call('mousemove','--window',wid,x,y);time.sleep(.17);call('mousedown',1);time.sleep(.18);call('mouseup',1)
def key(k):
 log('key',k);call('key','--delay',105,k)
def state():
 try:return json.loads((g/'Save/card-duel/state.json').read_text())
 except (OSError,ValueError):return {}
def mark(x):
 return hashlib.sha256(str(x).encode()).hexdigest()[:9] if x else '-'
def report():
 s=state()
 if not s:return
 m=s.get("match")
 p=s.get('purchase')
 if m:
  a=m['sides']['player'];log(m['phase'],m.get('turn'),m.get('revision'),a.get("pp"),a.get("hp"),a.get("hand"),m['sides']['ai'].get('hp'))
  log('board',[[[u.get('attack'),u.get('hp')] for u in m['sides'][k]['board']] for k in ['player','ai']])
 log('purchase',mark(p['id']),p['index'],mark(p['card']['id']),bool(p.get('face')),p.get('rating')) if p else log('no order')
 q=g/'Save/study-adventure/demo/collection.anki2'
 if q.exists():
  with closing(sqlite3.connect(q.resolve().as_uri()+'?mode=ro',uri=True,timeout=2)) as db:
   log('completed',len(s['completed']),'revlog',db.execute("select ease,count(*) from revlog where ease>0 group by ease").fetchall())
def wait_for(name):
 start=time.time()
 while time.time()-start<68:
  s=state()
  m=s.get('match') or {}
  p=s.get('purchase') or {}
  ok={'front':bool(p.get("card")) and not p.get("face"),'back':bool(p.get('face')),'none':not p and bool(m),'player':m.get('phase') in ('battle','result'),'swap':m.get('phase')=='opening'}[name]
  if ok:log('reached',name);return
  time.sleep(.25)
 log('wait timeout',name);report();pic('timeout');sys.exit(3)
for token in sys.argv[2:]:
 if token.startswith('!'):wait_for(token[1:])
 elif token.startswith('#'):pic(token[1:])
 elif token=='?':report()
 elif token[0]=='+':time.sleep(float(token[1:]))
 elif ',' in token:click(*map(int,token.split(',')))
 else:key(token)
