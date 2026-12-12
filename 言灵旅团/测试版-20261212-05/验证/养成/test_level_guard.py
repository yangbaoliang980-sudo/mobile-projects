"""Deterministic training response stubs for 04 persisted jobs reopened in 05."""
from pathlib import Path
from contextlib import closing
import sys,sqlite3,tempfile
from types import SimpleNamespace as NS
from unittest.mock import patch
from importlib.util import module_from_spec,spec_from_file_location
if len(sys.argv)!=3 or not __debug__:
    raise SystemExit('python -B -X utf8 test_level_guard.py BACKEND04 PATCHED_MODULE_DIR')
sys.path[:0]=sys.argv[1:][::-1]
import equipment_system as eq
import auto_growth as ag
assert Path(ag.__file__).resolve().parent==Path(sys.argv[-1]).resolve()
spec=spec_from_file_location('old_auto',Path(sys.argv[1])/'auto_growth.py')
source=module_from_spec(spec)
spec.loader.exec_module(source)
cid='MOCK_P04_CHAR_001'
other='MOCK_P04_CHAR_002'
stale='队员等级已变化，请刷新后重试。'
cases=[
    ('different member advanced',1,2,stale,False),
    ('another member well above',1,8,stale,False),
    ('intended member removed',None,5,stale,False),
    ('invalid member level','2',1,stale,False),
    ('malformed step',3,1,stale,False),
    ('resource shortage',1,1,'训练代币不足',False),
    ('different error',2,1,'训练代币不足',False),
    ('unrecognized response',2,1,'请刷新',False),
    ('manual exact',2,1,stale,True),
    ('manual advanced',3,1,stale,True)]
print(sys.platform,sys.version.split()[0])
for label,level,alt,error,complete in cases:
    with tempfile.TemporaryDirectory(prefix='guard-') as t:
        path=Path(t)/'nav.sqlite'
        with closing(sqlite3.connect(path)) as db,db:
            eq.schema(db)
        members=[dict(character_id=cid,level=1),dict(character_id=other,level=1)]
        amount=8
        calls=[]
        def train(*args):
            calls.append(args)
            if len(calls)==1:
                raise OSError('force restart before charge')
            raise ValueError(error)
        app=NS(ui_db=path,eco=NS(roster=lambda:members,status=lambda:dict(balance=amount),train=train))
        plan=dict(character_id=cid,only_training=False,selection=['level'],revision=0,
                  level=dict(before=1,after=3 if label=='malformed step' else 2,cost=4),
                  equipment=dict(fills=[],upgrades=[],skills=[],cost=0),can_execute=True)
        plan['fingerprint']=source.digest(plan)
        command=dict(character_id=cid,selection=['level'],fingerprint=plan['fingerprint'],request_id='auto.guard.1')
        try:
            with patch.object(source,'current_plan',return_value=plan):
                source.execute(app,command)
        except OSError:
            pass
        else:
            raise AssertionError('injection did not occur')
        members[0]['level']=level
        members[1]['level']=alt
        if level is None:
            members.pop(0)
        p=ag.preview(app,dict(character_id=other))
        assert p['completed_stage']==1
        assert p['character_id']==cid
        if label in ('manual exact','manual advanced','different member advanced','another member well above'):
            assert (p['level'] is None)==complete
        try:
            result=ag.execute(app,command)
        except ValueError as exc:
            assert str(exc)==error and not complete,label
            assert ag.preview(app,dict(character_id=other))['pending_request']==command['request_id']
        else:
            assert complete and result['complete'] and ag.execute(app,command)['replayed'],label
        assert calls==[(cid,'auto.guard.1.level',1)]*2
        with closing(sqlite3.connect(path)) as db:
            row=db.execute('SELECT stage,done FROM auto_growth_jobs').fetchone()
            assert row==((2,1) if complete else (1,0))
        print('PASS',label,'stage',row[0],'done',row[1])
