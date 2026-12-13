"""Isolated review date hints. Uses in-memory fake data, no player DB."""
import sys, os, sqlite3, datetime
from types import SimpleNamespace as NS
from pathlib import Path
from contextlib import closing
os.environ['YL_ANKI_PACKAGES']=str(Path(sys.argv[2]).resolve(strict=True))
os.environ['YL_CANDIDATE_DEMO_ONLY']='1'
sys.path.insert(0,str(Path(sys.argv[1]).resolve(strict=True)/'anki_probe'))
import study_queue as api

decks={'旅团示例':1,'旅团示例::日常':2,'旅团示例::光影':3,'别处':4}
def check(label,rows,expected='',*,selected=('旅团示例',),children=True,query='',excluded=False,
          demo=True,isolated=True,blocked=False,cutoff='2026-12-13 04:00:00',today=0):
    calls=[]
    os.environ['YL_CANDIDATE_DEMO_ONLY']='1' if isolated else '0'
    cfg=dict(decks=list(selected),children=children,due_only=True,battle_search=query)
    req=dict(demo=demo,op='pool',excluded_notes=[98] if excluded else [],excluded_cards=[])
    with closing(sqlite3.connect(':memory:')) as conn:
        conn.execute('create table cards(did integer, queue integer, due integer)')
        conn.executemany('insert into cards values (?,?,?)',rows)
        conn.execute('pragma query_only=on')
        def first(q,*args):
            calls.append(q)
            assert q.lower().lstrip().startswith('select')
            return conn.execute(q,args).fetchone()
        def timing():
            t=int(datetime.datetime.fromisoformat(cutoff).timestamp()) if cutoff else 0
            return NS(days_elapsed=today, next_day_at=t)
        col=NS(find_cards=lambda q:[],db=NS(first=first),_backend=NS(sched_timing_today=timing))
        result=api.empty_queue_reason(col,decks,cfg,req)
        if blocked:assert not calls,'unexpected date lookup'
        if expected:
            ok=expected in result and '刷新' in result
        else:
            ok=result=='没有可用词卡。当前牌组没有到期词卡。可等下次到期后刷新并续战。'
        print('PASS' if ok else 'FAIL',label,result)
        return ok

base=[(2,2,3),(2,2,4),(3,2,4),(4,2,1)]
ok=[
    check('earliest review in selected descendants',base,'2026-12-15'),
    check('selected subdeck only',base,'2026-12-16',selected=('旅团示例::光影',)),
    check('non-default Anki cutoff',base,'2026-12-13',today=2,cutoff='2026-12-13 11:00:00'),
    check('new year',base,'2027-01-02',cutoff='2026-12-31 04:00:00'),
    check('no children',base,children=False),
    check('missing deck',base,selected=('gone',)),
    check('learning in seconds',base+[(2,1,999999999)]),
    check('relearning by day',base+[(3,3,1)]),
    check('suspended',base+[(3,-1,0)]),
    check('buried',base+[(2,-2,4)]),
    check('new cards',base+[(1,0,1)]),
    check('currently due',base,today=3),
    check('stale due',base,today=4),
    check('missing cutoff',base,cutoff=None),
    check('bad date',[(2,2,999999999)]),
    check('non-demo',base,demo=False,blocked=True),
    check('unrestricted application',base,isolated=False,blocked=True),
    check('search restriction',base,blocked=True,query='tag:test'),
    check('reserved notes',base,blocked=True,excluded=True),
    check('empty collection',[]),
]
print(sum(ok),'of',len(ok),'passed')
sys.exit(0 if all(ok) else 1)
