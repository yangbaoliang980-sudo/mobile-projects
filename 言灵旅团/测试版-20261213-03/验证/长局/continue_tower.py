"""Windows command-line continuation after the first 1-6 rating on an explicitly disposable copy."""
from pathlib import Path
from contextlib import closing
import sys,os,sqlite3,time,json,uuid
g=Path(sys.argv[1]).resolve(strict=True)
assert __debug__ and (g/'isolated-tower-only').read_text()=='tower-old-forward'
root=g/'Save'
assert root.resolve().is_relative_to(g)
demo=root/'study-adventure/demo/collection.anki2'
assert demo.resolve().is_relative_to(g)
def load():
    with closing(sqlite3.connect((root/'study-adventure/session.sqlite').resolve().as_uri()+'?mode=ro',uri=True)) as db:
        s=json.loads(db.execute("select v from items where k='active'").fetchone()[0])
        assert s['source']['demo'] and Path(s['source']['file']).resolve()==demo
        assert s['admission']['stage_id']=='MOCK_P07_STAGE_005'
        return s
first=load()
assert first.get('single_strike') and len(first['log']) in range(1,25)
print('demo-only tower, resume at rating',len(first['log']),flush=True)
t0=time.monotonic()
sys.path.insert(0,str(g/'Player/Backend'))
os.environ.update(YL_GAME_PYTHON=sys.executable,YL_ANKI_PYTHON=sys.executable,
    YL_ANKI_PACKAGES=str(g/'Runtime/AnkiPackages'),YL_CANDIDATE_DEMO_ONLY='1',
    YL_CONTENT_PACK=str(g/json.loads((g/'unity-build.json').read_text())['content_pack']),
    YL_CONTENT_HISTORY=str(g/'content-studio/releases'))
from launch import App
import study_adventure as api
def native_counts():
    with closing(sqlite3.connect(demo.resolve().as_uri()+'?mode=ro',uri=True)) as db:
        return db.execute("select ease,count(*) from revlog where ease>0 group by ease order by ease").fetchall()
def show(s):
    print('elapsed',round(time.monotonic()-t0,2),'turn',s['frame']['turn'],'reviews',len(s['log']),'actions',len(s['action_log']),'hand',len(s['hand']),'hp',[u['hp'] for u in s['frame']['units']],s['frame']['outcome'],flush=True)
def call(op,**args):
    return api.handle(app,dict(op=op,battle=first['id'],unity_view=True,**args))
def play(op,**args):
    return call(op,**args)['session']
def drain(s):
    for _ in range(32):
        if not any(q['state']=='queued' for q in s.get('ub_requests',[])) and not any(s.get(k) for k in ('pending','pending_action','pending_end','timeline','sentry_wait','overlay_exit')):return s
        t=s.get('timeline')
        s=play('timelineStep',request=t['cast'],frame=t['duration']) if t else play('recover')
    raise AssertionError('drain')
show(first)
assert native_counts()==[(3,69+len(first['log']))]
app=App(root)
try:
    s=drain(play('status'))
    for iteration in range(90):
        state=load()
        show(state)
        if s['frame']['outcome']!='ONGOING':break
        alive=[u for u in s['frame']['units'] if u['side']=='PLAYER' and u['hp']>0]
        charged=next((u['unit_id'] for u in alive if s['charge'][u['unit_id']]>=10),None)
        if charged and not s.get('selected'):
            prev=len(state['log'])
            s=drain(play('ub',actor=charged,request=uuid.uuid4().hex))
            assert len(load()['log'])==prev
            continue
        if not s['hand']:
            print('empty',s.get('draw_issue'),flush=True)
            for _ in range(2):
                x=call('refreshEmpty')
                print('refresh count',x['refresh_count'],flush=True)
            break
        assert len(s['hand'])==1 and s['action']['required']==1 and len(state['log'])<24
        foe=min((u for u in s['frame']['units'] if u['side']=='ENEMY' and u['hp']>0),key=lambda u:u['slot'])
        args=dict(target=foe['unit_id'],token=s['hand'][0]['token'],revision=s['frame']['revision'])
        args['request']=call('front',**args)['selected']['request']
        assert call('back',rating=0,**args)['back_display']
        s=drain(play('rate',rating=3,**args))
    else:raise AssertionError('too many steps')
finally:
    app.close()
last=load()
print('revlog ease > 0',native_counts())
assert native_counts()==[(3,len(last['log'])+69)]
assert all(a['action']['ratings']==([3] if a['action']['kind']=='normal' else []) for a in last['action_log'])
assert len(set(x['request'] for x in last['log']))==len(last['log'])
print('PASS committed reviews, actions, native count')
