"""Windows demo only. Run with bundled Python, a new temporary workspace and an optional candidate source directory."""
import json,os,sqlite3,sys,tempfile,uuid
from contextlib import closing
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
    issues=[]
    def verify(ok,name):
        print('PASS' if ok else 'FAIL',name,flush=True)
        if not ok:issues.append(name)
    def call(op,**kw):
        return sa.handle(app,dict(op=op,unity_view=True,**kw))
    def reopen():
        nonlocal app
        app.close();app=App(folder)
        return call('status')['session']
    def select(s):
        unit=min((u for u in s['frame']['units'] if u['side']=='ENEMY' and u['hp']>0),key=lambda u:u['slot'])
        payload=dict(battle=s['id'],revision=s['frame']['revision'],token=s['hand'][0]['token'],target=unit['unit_id'])
        payload['request']=call('front',**payload)['selected']['request']
        assert call('back',**payload,rating=0)['back_display']
        return payload
    raw=sa.reused_worker
    calls={}
    def intercept(app,name,python,script,req,env):
        result=raw(app,name,python,script,req,env)
        if name=='native_worker':
            calls[req['op']]=calls.get(req['op'],0)+1
            if req['op']=='rate':
                p=Path(req['proof']);assert p.resolve().is_relative_to(folder.resolve())
                original=p.read_bytes();payload=json.loads(original)
                assert payload['review']==json.loads(p.with_suffix('.intent').read_bytes())
                if calls['rate']==3:
                    payload['review'][1]+=1
                    p.write_text(json.dumps(payload),encoding='utf8')
                elif calls['rate']==4:
                    p.write_text('{',encoding='utf8')
                elif calls['rate']==5:
                    p.unlink()
                    raise OSError('simulated interruption after native write')
        return result
    try:
        with patch.object(sa,'reused_worker',intercept):
            assert call('status')['demo']
            s=call('start',stage='CONTENT_STAGE_KILNWORK-DUEL.TARGET',request=uuid.uuid4().hex)['session']
            assert s['review_rules']=='manual-v1'
            bid=s['id']
            payload=select(s)
            s=call('rate',rating=1,**payload)['session']
            verify(s['undo_review']==payload['request'],'live undo visible')
            s=call('undoReview',battle=bid,request=payload['request'])['session']
            verify(len(s['hand'])==4 and not s['action']['ratings'],'live undo restores hand')
            payload=select(s)
            s=call('rate',rating=3,**payload)['session']
            assert s['undo_review']==payload['request']
            s=reopen()
            verify(not s.get('undo_review') and not s.get('undo_card'),'expired undo hidden on reopen')
            try:call('undoReview',battle=bid,request=payload['request'])
            except ValueError as err:
                verify('撤回窗口已结束' in str(err),'old undo cannot modify native history')
            else:raise AssertionError('unexpected undo')
            for n,problem in [(3,'wrong card'),(4,'truncated'),(5,'missing after interrupt')]:
                payload=select(s)
                try:s=call('rate',rating=3,**payload)['session']
                except OSError:
                    assert n==5
                    s=reopen();assert s['pending']
                    s=call('recover',battle=bid)['session']
                except json.JSONDecodeError:
                    verify(False,'truncated receipt escaped as a JSON parsing error')
                    raise AssertionError('unhandled truncated receipt') from None
                full=sa.handle(app,{'op':'status'})['session']
                row=full['log'][-1]
                verify(row['review']['review'][1:]==[row['card']['id'],3],problem+' recovered exact review')
                verify(not s.get('undo_review'),problem+' recovery has no native undo')
                assert len(full['log'])==n-1
                repeated=call('rate',rating=3,**payload)['session']
                verify(repeated['action']==s['action'] and calls['rate']==n,'replay #'+str(n)+' no extra write')
            s=call('recover',battle=bid)['session']
            full=sa.handle(app,{'op':'status'})['session']
            verify(len(full['action_log'])==1 and len(full['log'])==4,'exactly one action after four committed cards')
            verify(calls['rate']==5 and calls['check']==3,'five writes incl. one undone, three read-only checks')
    finally:app.close()
    with closing(sqlite3.connect(folder/'study-adventure/demo/collection.anki2')) as con:
        rows=con.execute('select id,cid,ease from revlog where ease>0 order by id').fetchall()
    verify([tuple(x['review']['review']) for x in full['log']]==rows,'saved receipts match native log')
    print('native rows',len(rows),'failures',len(issues))
    assert not issues
with tempfile.TemporaryDirectory(dir=Path.cwd()) as d:main(Path(d))
