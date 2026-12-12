"""Fail after native undo, before battle save. Only creates a temporary demo."""
from contextlib import closing
import json,os,sqlite3,sys,tempfile,uuid
from pathlib import Path
from unittest.mock import patch
game=Path(sys.argv[1]).resolve(strict=True)
sys.path.insert(0,str(game/'Player/Backend'))
if len(sys.argv)>2:sys.path.insert(0,str(Path(sys.argv[2]).resolve(strict=True)))
os.environ.update(YL_CANDIDATE_DEMO_ONLY='1',YL_GAME_PYTHON=sys.executable,YL_ANKI_PYTHON=sys.executable,
    YL_ANKI_PACKAGES=str(game/'Runtime/AnkiPackages'),YL_CONTENT_PACK=str(game/json.loads((game/'unity-build.json').read_text())['content_pack']),
    YL_CONTENT_HISTORY=str(game/'content-studio/releases'))
import study_adventure as sa
from launch import App
def main(folder):
    app=App(folder)
    def call(op,**kw):
        return sa.handle(app,dict(op=op,unity_view=True,**kw))
    def full():
        return sa.handle(app,dict(op='status'))['session']
    def open_card(s):
        unit=min((u for u in s['frame']['units'] if u['side']=='ENEMY' and u['hp']>0),key=lambda u:u['slot'])
        data=dict(battle=s['id'],revision=s['frame']['revision'],token=s['hand'][0]['token'],target=unit['unit_id'])
        data['request']=call('front',**data)['selected']['request']
        assert call('back',**data,rating=0)['back_display']
        return data
    raw=sa.reused_worker
    counts={}
    def intercept(app,name,python,script,req,env):
        result=raw(app,name,python,script,req,env)
        if name=='native_worker':
            op=req['op']
            counts[op]=counts.get(op,0)+1
            if op=='undoReview' and counts[op]==1:
                assert result['undone']==last
                raise OSError('test interruption after native undo')
        return result
    def rows():
        with closing(sqlite3.connect(folder/'study-adventure/demo/collection.anki2')) as db:
            return db.execute('select id,cid,ease from revlog where ease>0 order by id').fetchall()
    try:
        with patch.object(sa,'reused_worker',intercept):
            assert call('status')['demo']
            s=call('start',stage='CONTENT_STAGE_KILNWORK-DUEL.TARGET',request=uuid.uuid4().hex)['session']
            bid=s['id']
            start=s['frame']
            for _ in range(4):
                payload=open_card(s)
                s=call('rate',rating=3,**payload)['session']
            s=full()
            assert len(s['log'])==4 and s['pending_action']
            last=s['log'][-1]['review']['review']
            request=payload['request']
            assert s['undo_review']==request
            try:call('undoReview',battle=bid,request=request)
            except OSError as e:assert 'test interruption' in str(e)
            else:raise AssertionError('interruption missing')
            app.close()
            assert len(rows())==3 and tuple(last) not in rows()
            app=App(folder)
            print('reopened after native undo; committed native rows 3',flush=True)
            call('recover',battle=bid)
            s=full()
            print('recovered battle log',len(s['log']),'actions',len(s['action_log']),'pending command',bool(s['pending_action']),'revision',s['frame']['revision'],'initial',start['revision'],flush=True)
            assert len(s['log'])==3 and not s['action_log'] and not s['pending_action'] and s['frame']==start, 'interrupted undo counted towards attack'
            assert s['hand'][0]['token']==payload['token'] and len(s['action']['ratings'])==3
            assert s['charge'][s['action']['actor']]==3
            call('recover',battle=bid)
            call('undoReview',battle=bid,request=request)
            try:call('rate',rating=3,**payload)
            except ValueError as e:assert '撤回' in str(e)
            else:raise AssertionError('revoked command replayed')
            assert counts['rate']==4 and len(full()['log'])==3
            print('PASS repeat recovery, undo replay and late original rating',flush=True)
            payload=open_card(full())
            s=call('rate',rating=1,**payload)['session']
            call('recover',battle=bid)
            s=full()
            assert len(s['log'])==4 and len(s['action_log'])==1 and counts['rate']==5
    finally:app.close()
    assert rows()==[tuple(x['review']['review']) for x in s['log']]
    print('PASS fourth card resubmitted as Again, 4 distinct reviews, 1 action')
with tempfile.TemporaryDirectory(dir=Path.cwd()) as d:main(Path(d))
