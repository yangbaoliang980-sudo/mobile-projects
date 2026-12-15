"""GAME PACKAGES [single|pair|fault]. Separate transient saves and processes. No global timing changes."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import os,sys,time,subprocess,random,queue,tempfile,json,sqlite3
from contextlib import closing
from unittest.mock import patch
g=Path(sys.argv[1]).resolve()
packages=Path(sys.argv[2]).resolve()
mode=sys.argv[3]
if mode=='pair':
    def cold(i):
        return subprocess.run([sys.executable,'-B','-X','utf8',__file__,str(g),str(packages),'single'],check=True,capture_output=True,encoding='utf8').stdout
    with ThreadPoolExecutor(2) as pool:
        for i,line in enumerate(pool.map(cold,range(2))):print('session',i,line)
    sys.exit()
t0=time.perf_counter()
sys.path.insert(0,str(g/'Player/Backend'))
os.environ.update(YL_CANDIDATE_DEMO_ONLY='1', YL_GAME_PYTHON=sys.executable,YL_ANKI_PYTHON=sys.executable,YL_ANKI_PACKAGES=str(packages), YL_CONTENT_PACK=str(g/json.loads((g/'unity-build.json').read_text())['content_pack']), YL_CONTENT_HISTORY=str(g/'content-studio/releases'))
import card_duel as game,study_adventure as api
from native_worker import NativeWorker
from launch import App
if sys.platform=='linux':
    import types,fcntl
    sys.modules['msvcrt']=types.SimpleNamespace(locking=lambda fd,mode,n:fcntl.flock(fd,mode),LK_NBLCK=fcntl.LOCK_EX|fcntl.LOCK_NB,LK_UNLCK=fcntl.LOCK_UN)
def stamp(*args):print(round(time.perf_counter()-t0,3),*args,flush=True)
orig_call=NativeWorker.call
orig_probe=api.native_runtime
def runtime(*a,**kw):
    t=time.perf_counter()
    result=orig_probe(*a,**kw)
    stamp('preflight',round(time.perf_counter()-t,3))
    return result
errors=['timeout','busy'] if mode=='fault' else []
def observe(self,req):
    assert req.get('demo')
    kind=req['op']
    stamp('worker',kind)
    if kind=='duelPool' and errors:
        reason=errors.pop(0)
        if reason=='timeout':
            # Force a timeout at the queue boundary after dispatch. Keep the actual child and 45 s policy.
            def lose(*,timeout):
                assert timeout==45
                raise queue.Empty()
            with patch.object(self.responses,'get',lose):
                return orig_call(self,req)
        raise ValueError('Anki already open')
    out=orig_call(self,req)
    stamp('response',kind)
    return out
with tempfile.TemporaryDirectory() as temp,patch.object(game,'RNG',random.Random(6)),patch.object(api,'native_runtime',runtime),patch.object(NativeWorker,'call',observe):
    root=Path(temp).resolve()/'sample'
    app=App(root)
    try:
        def send(action,**kw):
            return api.handle(app,dict(op='cardDuel',unity_view=True,action=action,**kw))
        board=send('prepare',deck='逐潮突进',opponent='星墨研社')['match']
        board=send('opening',indices=[],revision=board['revision'])['match']
        def play():return send('play',index=2,target='leader',revision=board['revision'])
        def reviews():
            db=root/'study-adventure/demo/collection.anki2'
            if not db.exists():return 0
            with closing(sqlite3.connect(db.resolve().as_uri()+'?mode=ro',uri=True)) as c:
                return c.execute('select count(*) from revlog where ease>0').fetchone()[0]
        for cause in list(errors):
            try:play()
            except ValueError as e:
                stamp('injected',cause,str(e))
                assert '未下单' in str(e)
            else:raise AssertionError('expected fault')
            s=send('open')
            assert not s.get('purchase') and s['match']==board and reviews()==0
            assert app.native_worker is None or app.native_worker.process.poll() is not None
        order=play()['purchase']['id']
        stamp('play returned')
        assert reviews()==0
        assert send('flip',request=order)['purchase']['face']
        paid=send('rate',request=order,rating=3)
        new=paid['match']
        assert send('rate',request=order,rating=3)['match']==new and reviews()==1
        for b in [board,new]:
            p=b['sides']['player']
            print('revision',b['revision'],'hand',len(p['hand']),'PP',p['pp'])
        assert new['revision']==board['revision']+1 and new['sides']['player']['pp']==0
        stamp('PASS one order, one review, duplicate acknowledged')
    finally:app.close()
