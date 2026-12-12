"""Synthetic legacy actions and undo-window availability checks. No Anki or personal saves."""
from pathlib import Path
from tempfile import TemporaryDirectory
import json,sqlite3,sys,os
from contextlib import closing
from types import SimpleNamespace
from unittest.mock import patch
sys.path[:0]=sys.argv[1:]
os.environ['YL_CANDIDATE_DEMO_ONLY']='1'
import study_adventure as sa
import equipment_system as es
def exercise(d):
    app=SimpleNamespace(directory=d,ui_db=d/'navigation.sqlite3',campaign=SimpleNamespace(status=lambda:dict(stages=[])))
    base=d/'study-adventure';(base/'session').mkdir(parents=True)
    src={'demo':True,'file':str(base/'demo/collection.anki2')}
    frame=dict(outcome='ONGOING',revision=0,energy=0,turn=2)
    active=dict(id='session',cfg=dict(sa.DEFAULT),source=src,scope='sim',frame=frame,hand=[],admission=dict(party={}),
                pending=None,used=0,selected=None,log=[],charge={'p':1})
    card=dict(id=20,new=False,token='token',summary='example')
    row=[333,20,1]
    proof=base/'session/task.json'
    intent=proof.with_suffix('.intent')
    def write(s):
        with db:db.execute("insert or replace into items values('active',?)",(json.dumps(s),))
    def read():
        return json.loads(db.execute("select v from items where k='active'").fetchone()[0])
    def recover():
        return sa.locked(app,dict(op='recover',battle='session',unity_view=True))['session']
    ops=[]
    def mock(owner,name,python,script,req,env):
        if name=='native_worker':
            ops.append(req['op'])
            if req['op']=='audit':return {'333':'已核对'}
            if req['op']=='check':
                assert json.loads(intent.read_text())==row
                result={'review':row,'queue':1}
                proof.write_text(json.dumps(result))
                return result
            if req['op']=='searchCount':return dict(notes=1,review=1,learning=0)
            raise AssertionError(req['op'])
        assert name=='study_worker'
        ops.append('battle')
        return dict(receipt={},frame=dict(frame,revision=1))
    with closing(sqlite3.connect(base/'session.sqlite')) as db, patch.object(sa,'native_runtime',return_value=('x','x',None)),patch.object(sa,'reused_worker',mock),patch.object(es,'sync_session_learning',lambda *a:None),patch.object(es,'player_snapshot',lambda *a:{}):
        db.execute("create table items(k text primary key,v text not null)")
        pending=dict(request='task',rating=1,card=card,command=dict(id='a'),before=frame,target='e')
        for name,plan,record,expected in [
            ('legacy without intent',None,row,['audit','battle']),
            ('legacy wrong grade',row,[333,20,3],['check','battle']),
            ('legacy bad intent',[333,21,1],row,[]),
        ]:
            ops.clear()
            if plan:intent.write_text(json.dumps(plan))
            proof.write_text(json.dumps(dict(review=record)))
            write(dict(active,pending=pending,hand=[card]))
            try:s=recover()
            except ValueError:
                assert not expected and read()['pending']==pending and not read()['log']
            else:
                assert s['pending'] is None and read()['log'][0]['review']['review']==row
                recover()
            assert ops==expected,(ops,expected)
            print('PASS',name)
        start=dict(active,admission=dict(party=dict(study_mode='volley-v3')),log=[dict(request='task',action_id='action',card=card)],
                   undo_available_request='task',action=dict(id='action',ratings=[1],actor='p'))
        write(start)
        dying=SimpleNamespace(undo_proof=str(proof),process=SimpleNamespace(poll=lambda:1))
        live=SimpleNamespace(undo_proof=str(proof),process=SimpleNamespace(poll=lambda:None))
        for name,worker,expected in [('reopened',None,None),('exited',dying,None),('live',live,'task')]:
            app.native_worker=worker
            assert recover()['undo_review']==expected and read()==start
            print('PASS',name)
        sa.locked(app,dict(op='preflight',battle='session',unity_view=True))
        assert recover()['undo_review'] is None
        print('PASS another native query closes undo window')
        app.native_worker=None
        for marker in ['.undoing','.undone']:
            proof.with_suffix(marker).touch()
            assert recover()['undo_review']=='task' and read()==start
            proof.with_suffix(marker).unlink()
            print('PASS recover interrupted undo',marker)
with TemporaryDirectory() as temp:exercise(Path(temp))
