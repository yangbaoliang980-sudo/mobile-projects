"""Replay intercepted proof variants against a synthetic volley. No external writes."""
import copy,json,sys,tempfile
from pathlib import Path
sys.path[:0]=sys.argv[1:]
import study_volley as sv
ROW=[4000,17,3]
CASES=[
    ('intent with intact receipt',ROW,ROW,True,True),
    ('repair absent receipt',ROW,None,True,True),
    ('repair bad encoding',ROW,b'\xff',True,True),
    ('repair broken json',ROW,b'{',True,True),
    ('repair wrong card',ROW,[4000,18,3],True,True),
    ('repair wrong rating',ROW,[4000,17,1],True,True),
    ('repair wrong id',ROW,[4001,17,3],True,True),
    ('repair invalid bool',ROW,[True,17,3],True,True),
    ('repair invalid type',ROW,[4000.0,17,3],True,True),
    ('repair wrong shape',ROW,b'[1]',True,True),
    ('deny forged pair',ROW,ROW,False,False),
    ('deny unmatched intent',[4000,18,3],ROW,True,False),
    ('deny corrupt intent',b'{',ROW,True,False),
    ('deny missing native result',ROW,None,False,False),
    ('deny both files absent',None,None,False,False),
    ('legacy receipt confirmed',None,ROW,True,True),
    ('legacy receipt unconfirmed',None,ROW,False,False),
    ('legacy receipt wrong target',None,[4000,18,3],True,False),
    ('deny fake repair echo',ROW,[4000,18,3],'fake',False),
]
def one(root,title,plan,proof,stored,ok):
    pending=dict(request='q',card=dict(token='c',new=False,id=17),rating=3,target='e',before={})
    s=dict(id='battle',pending=pending,source={},scope='temp',frame={},log=[],hand=[pending['card']],
        charge={'p':0},used=0,action=dict(actor='p',id='a',kind='normal',ratings=[],correct=0))
    prev=copy.deepcopy(s)
    f=root/'battle/q.json'
    f.parent.mkdir()
    if proof is not None:f.write_bytes(proof if isinstance(proof,bytes) else json.dumps(dict(review=proof)).encode())
    if plan is not None:f.with_suffix('.intent').write_bytes(plan if isinstance(plan,bytes) else json.dumps(plan).encode())
    calls=[]
    def native(op,**kwargs):
        assert op in ('check','audit'),op
        calls.append(op)
        if op=='audit':
            return {'4000':'已核对' if stored is True else '当前库未找到相符评分，保留原战果待核对'}
        if plan!=ROW or not stored:raise ValueError('No matching native result')
        output=dict(review=ROW if stored is True else [4001,17,3],queue=2)
        f.write_text(json.dumps(output))
        return output
    try:
        sv.handle(s,dict(op='recover'),root,native,None,lambda:None,lambda:None)
        return ok and s['pending'] is None and s['log'][0]['review']['review']==ROW and s['action']['ratings']==[3] and len(calls)==1
    except (UnicodeError,json.JSONDecodeError,TypeError,KeyError,IndexError,OSError):return False
    except ValueError:
        return not ok and all(s[k]==prev[k] for k in ['log','charge','hand','pending']) and not s['action']['ratings']
fail=0
for p in CASES:
    with tempfile.TemporaryDirectory() as d:
        result=one(Path(d),*p)
        fail+=not result
        print('PASS' if result else 'FAIL',p[0])
print('total',len(CASES),'failed',fail)
if fail:sys.exit(1)
