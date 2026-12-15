"""Windows command-line continuation of two explicitly marked demo samples, only at their original locations."""
from pathlib import Path
from contextlib import closing
import sys,os,sqlite3,time,json,uuid
g=Path(sys.argv[1]).resolve(strict=True)
d=Path(sys.argv[2]).resolve(strict=True)
tower=d.name=='Base'
assert __debug__
if tower:
    assert (d/'isolated-tower-only').read_text()=='tower-old-forward'
else:
    assert d.name=='W16-fixture' and (d/'sample-only.marker').read_text()=='manual04-full'
root=d/'Save' if tower else d
demo=root/'study-adventure/demo/collection.anki2'
assert demo.resolve().is_relative_to(d)
def load():
    with closing(sqlite3.connect((root/'study-adventure/session.sqlite').resolve().as_uri()+'?mode=ro',uri=True)) as db:
        s=json.loads(db.execute("select v from items where k='active'").fetchone()[0])
        assert s['source']['demo'] and Path(s['source']['file']).resolve()==demo
        assert s['admission']['stage_id']==('MOCK_P07_STAGE_005' if tower else 'CONTENT_STAGE_KILNWORK-DUEL.TARGET')
        return s
first=load()
resume='continue' in sys.argv
if not resume:assert len(first['log'])==(24 if tower else 93) and not first['hand']
print('demo-only, resume at rating',len(first['log']),flush=True)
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
def count():return sum(x[1] for x in native_counts())
print('initial real reviews',count())
assert count()==len(first['log'])+(69 if tower else 0)>=93
app=App(root)
try:
    s=play('status')
    if not resume:
        print('preflight',call('preflight')['notes'],'stored message',s.get('draw_issue'),flush=True)
        def tokens(s):return [x['token'] for x in s['hand']]
        for i in range(2):
            x=call('refreshEmpty')
            s=x['session']
            print('refresh',x['refresh_count'],'available',len(s['hand']),s.get('draw_issue'),flush=True)
            if not i:ids=tokens(s)
            else:assert ids==tokens(s) and x['refresh_count']==0
        app.close()
        app=App(root)
        s=play('status')
        assert ids and ids==tokens(s) and count()==93
        print('stable after restart',flush=True)
        if 'probe' in sys.argv:sys.exit(0)
    s=drain(s)
    for iteration in range(130):
        state=load()
        show(state)
        if s['frame']['outcome']!='ONGOING':
            a=play('settle')['settlement']
            def ledger():
                with closing(sqlite3.connect(app.ui_db)) as c:
                    return [c.execute('select * from '+table+' order by 1').fetchall() for table in
                        ('equipment_inventory','equipment_materials','equipment_receipts','player_exp_receipts')]
            ledger1=ledger()
            b=play('settle')['settlement']
            print('settlement fields',list(a),list(b),'diff',[x for x in a if a[x]!=b.get(x)])
            assert all(a.get(k)==b.get(k) for k in ('transaction','decision','credited','drops','player_exp'))
            assert ledger()==ledger1
            print('equipment and experience receipts',list(map(len,ledger1[2:])))
            print('settled twice, same receipt',a['decision'],a['credited'])
            break
        alive=[u for u in s['frame']['units'] if u['side']=='PLAYER' and u['hp']>0]
        charged=next((u['unit_id'] for u in alive if s['charge'][u['unit_id']]>=10),None)
        if tower and charged and not s.get('selected'):
            prev=len(load()['log'])
            s=drain(play('ub',actor=charged,request=uuid.uuid4().hex))
            assert len(load()['log'])==prev
            continue
        if not s['hand']:
            print('empty',s.get('draw_issue'),flush=True)
            break
        if tower:assert len(s['hand'])==1 and s['action']['required']==1
        foe=min((u for u in s['frame']['units'] if u['side']=='ENEMY' and u['hp']>0),key=lambda u:u['slot'])
        args=dict(target=foe['unit_id'],token=s['hand'][0]['token'],revision=s['frame']['revision'])
        args['request']=call('front',**args)['selected']['request']
        assert call('back',rating=0,**args)['back_display']
        prev=len(load()['log'])
        s=play('rate',rating=3,**args)
        try:play('rate',rating=3,**args)
        except ValueError as e:print('stale',str(e)[:45])
        s=drain(play('status'))
        assert len(load()['log'])==prev+1
    else:raise AssertionError('too many steps')
finally:
    app.close()
last=load()
print('revlog ease > 0',native_counts())
assert count()==len(last['log'])+(69 if tower else 0)>93
assert len(set(x['request'] for x in last['log']))==len(last['log'])
print('PASS unique committed reviews, duplicate requests, native count')
