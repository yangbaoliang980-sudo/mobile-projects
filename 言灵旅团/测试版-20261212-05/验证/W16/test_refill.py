"""python -B test_refill.py PATH_TO_Player_Backend. Synthetic future Anki availability.
Uses the package's manual battle handler, temporary state, and fake future pool responses.
No clock change, no real notes, no network and no rating writes.
"""
import json, sys
from pathlib import Path
from copy import deepcopy
sys.path.insert(0,str(Path(sys.argv[1]).resolve(strict=True)))
import study_volley as volley

def verify(n):
    action=dict(kind='normal',actor='hero',ratings=[],correct=0,required=4)
    session=dict(id='test',review_rules='manual-v1',cfg={'limit':100,'decks':['A'],'due_only':True},
                 source={'demo':True},scope='sample',used=0,hand=[],charge={'hero':0},action=action,
                 frame=dict(outcome='ONGOING',revision=7),log=[],action_log=[])
    available=[]
    calls=[]
    def native(operation,**kwargs):
        assert operation=='pool' and kwargs['scope']=='sample'
        assert kwargs['cfg']['decks']==['A'] and kwargs['cfg']['due_only']
        calls.append(operation)
        return dict(cards=deepcopy(available),empty_reason='still waiting')
    def save():
        nonlocal archived
        archived=json.dumps(session)
    def battle(*args):raise AssertionError('refresh executed battle command')
    def refresh():
        return volley.handle(session,dict(op='refreshEmpty'),None,native,battle,save,lambda:dict(session=session))
    archived=''
    assert not refresh()['refresh_count'] and session['draw_issue']=='still waiting'
    session=json.loads(archived)
    available.extend(dict(id=i,note_id=i,new=False,token=str(i)) for i in range(n))
    assert refresh()['refresh_count']==n and session['action']['required']==n
    assert not session['draw_issue'] and not session['log'] and not session['action_log']
    assert session['frame']['revision']==7 and len(session['hand'])==n
    after=deepcopy(session)
    assert not refresh()['refresh_count'] and session==after and len(calls)==2
    print('PASS empty -> reload ->',n,'due -> repeat refresh unchanged')

for n in range(1,5):verify(n)
