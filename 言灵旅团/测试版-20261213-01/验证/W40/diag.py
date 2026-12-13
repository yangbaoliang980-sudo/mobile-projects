import os,sys,json,time,cProfile,pstats,tempfile,subprocess
from pathlib import Path
g=Path(sys.argv[1]); b=g/'Player/Backend'
sys.path.insert(0,str(b))
assert sys.platform=="linux" and sys.flags.dont_write_bytecode and __debug__
os.environ.update(YL_CONTENT_PACK=str(g/json.loads((g/'unity-build.json').read_text())['content_pack']),YL_CONTENT_HISTORY=str(g/'content-studio/releases'),YL_CANDIDATE_DEMO_ONLY='1', YL_ANKI_PYTHON=sys.executable,YL_GAME_PYTHON=sys.executable,YL_ANKI_PACKAGES=str(Path(sys.argv[2]).resolve(strict=True)))
import fcntl,types
sys.modules['msvcrt']=types.SimpleNamespace(locking=lambda fd,mode,n:fcntl.flock(fd,mode),LK_NBLCK=fcntl.LOCK_EX|fcntl.LOCK_NB,LK_UNLCK=fcntl.LOCK_UN)
def check(name,fn):
 print('start',name,flush=True)
 p=cProfile.Profile();t=time.monotonic();p.enable()
 try:r=fn()
 finally:
  p.disable(); print('ELAPSED',name,time.monotonic()-t,flush=True);pstats.Stats(p).strip_dirs().sort_stats('cumtime').print_stats(25)
 return r
check('imports',lambda:__import__('launch'))
from launch import App
from study_adventure import handle
with tempfile.TemporaryDirectory() as tmp:
 app=check('App',lambda:App(Path(tmp)))
 try:
  for i in range(2):check('state',app.state)
  check('party',app.party_view)
  check('status',lambda:handle(app,dict(op='status',unity_view=True)))
  s=check('start',lambda:handle(app,dict(op='start',unity_view=True)))['session']
  b=dict(battle=s['id'],revision=s['frame']['revision'],target='enemy1',token=s['hand'][0]['token'],unity_view=True)
  b['request']=check('front',lambda:handle(app,dict(op='front',**b)))['selected']['request']
  check('back',lambda:handle(app,dict(op='back',rating=0,**b)))
  check('rate',lambda:handle(app,dict(op='rate',rating=3,**b)))
 finally:app.close()
