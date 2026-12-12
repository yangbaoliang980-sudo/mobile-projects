"""python -B test_pinned.py PATH_TO_Player_Backend [patched_module_directory].
Synthetic preflight and persisted-scope tests only. No card collection or player save.
"""
from contextlib import closing
from copy import deepcopy
import os, json, sys, sqlite3
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch
sys.path.insert(0,str(Path(sys.argv[1]).resolve(strict=True)))
if len(sys.argv)>2:sys.path.insert(0,str(Path(sys.argv[2]).resolve(strict=True)))
os.environ['YL_CANDIDATE_DEMO_ONLY']='1'
import study_adventure as adventure

OUTSIDE='没有可用词卡。还有到期词卡，但在当前牌组或筛选条件之外。可调整牌组或搜索条件后刷新。'
NOT_DUE='没有可用词卡。当前牌组没有到期词卡。可等下次到期后刷新并续战。'
NEW='没有可用词卡。到期卡在本场范围外。可保存回营，等原范围有卡到期后刷新。换牌组或筛选条件从下一场生效。'
def exercise(directory):
    app=SimpleNamespace(directory=directory)
    base=directory/'study-adventure';base.mkdir()
    source={'file':str(base/'demo'/'collection.anki2'),'demo':True}
    before=dict(adventure.DEFAULT,combat_mode='volley-v3',due_only=True,sample_hand=True,
                decks=['A'],children=False,battle_search='tag:old',search_whole_collection=False)
    after=dict(adventure.DEFAULT,decks=['B'],children=True,battle_search='tag:new',search_whole_collection=True,draw=10)
    template=dict(id='demo-battle',cfg=before,source=source,scope='demo',review_rules='manual-v1',used=0,
                  admission={'party':{'study_mode':'volley-v3'}},action={'kind':'normal','ratings':[]},
                  frame={'outcome':'ONGOING','turn':8},hand=[],draw_issue=OUTSIDE)
    cases=[
        ('manual, empty after last rating',{},OUTSIDE,NEW),
        ('manual, no due in any deck',{},NOT_DUE,NOT_DUE),
        ('manual, service error',{},'临时错误','临时错误'),
        ('manual, scheduled again',{},'',''),
        ('legacy four-card battle',dict(review_rules=None),OUTSIDE,OUTSIDE),
        ('closed battle',dict(closed=True),OUTSIDE,None),
        ('other collection',dict(source={'file':'different_sample','demo':True}),OUTSIDE,None),
        ('non-demo source',dict(source={'file':'not_a_database','demo':False}),OUTSIDE,None),
    ]
    failures=[]
    with closing(sqlite3.connect(base/'session.sqlite')) as db:
        db.execute('CREATE TABLE items(k TEXT PRIMARY KEY, v TEXT NOT NULL)')
        for name,values,reason,expected in cases:
            active=deepcopy(dict(template,**values))
            with db:db.execute("INSERT OR REPLACE INTO items VALUES('active',?)",(json.dumps(active),))
            call=adventure.handle if sys.platform=='win32' else adventure.locked
            def op(action,**kw):return call(app,dict(op=action,unity_view=True,**kw))
            with patch.object(adventure,'native_runtime',return_value=('fixture','fixture',None)), patch.object(adventure,'reused_worker',return_value=dict(notes=0,learning=0,review=0,empty_reason=reason)) as worker:
                op('config',cfg=after,counts_only=True)
                fresh=op('preflight')
                assert fresh['decks']==after['decks'] and fresh['empty_reason']==reason
                worker.reset_mock()
                try:result=op('preflight',battle=active['id'])
                except ValueError:
                    assert expected is None and not worker.called
                    hint=None
                else:
                    assert result['decks']==before['decks'] and result['search']==before['battle_search']
                    hint=result['empty_reason']
                try:op('preflight',battle='different-battle')
                except ValueError:pass
                else:raise AssertionError('stale battle accepted')
            assert json.loads(db.execute("SELECT v FROM items WHERE k='active'").fetchone()[0])==active
            print('PASS' if hint==expected else 'FAIL',name)
            if hint!=expected:failures.append(name)
    print('checks',len(cases),'failed',len(failures))
    assert not failures,failures

with TemporaryDirectory(dir=Path.cwd()) as temp:exercise(Path(temp))
