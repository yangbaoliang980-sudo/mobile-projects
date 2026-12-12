"""More isolated boundary cases on the installed backend. No game or user data."""
import copy,json,sys
from pathlib import Path
from tempfile import TemporaryDirectory
sys.path[:0]=sys.argv[1:]
import study_volley as v
row=[456,97,1]
entry=dict(request='r',action_id='a',rating=1,review=dict(review=row),card=dict(id=97,token='card',new=False),hand_index=1)
session=dict(id='example',source={'demo':True},scope='scope',log=[entry],undo_available_request='r',frame=dict(outcome='ONGOING',revision=7),
             action=dict(id='a',actor='p',kind='normal',correct=0,ratings=[1],required=4),charge={'p':1},hand=[dict(id=n) for n in range(3)],used=0,
             pending_action=None,review_rules='manual-v1',admission=dict(party=dict(study_mode='volley-v3')))
def native(op,**kw):
    assert op=='undoStatus' and kw==dict(source={'demo':True},scope='scope',review=row)
    return dict(state='removed',review=row)
def never():raise AssertionError('unexpected write or battle lookup')
def run(d):
    folder=d/'example';folder.mkdir()
    for ext,data in [('json',dict(review=row)),('undoing',row),('undone',dict(undone=row))]:
        (folder/('r.'+ext)).write_text(json.dumps(data))
    s=copy.deepcopy(session)
    saved=[]
    v.recover_undo(s,d,native,never,lambda:saved.append(copy.deepcopy(s)))
    assert s['hand'][1]==entry['card'] and s['used']==0 and s['action']['correct']==0 and s['charge']['p']==0 and len(saved)==1
    print('PASS first card Again restored at original slot, no battle call')
    s=copy.deepcopy(session)
    s['pending_action']=dict(command_id='attack')
    try:v.recover_undo(s,d,native,lambda:dict(revision=8),never)
    except ValueError:pass
    else:raise AssertionError('advanced battle was overwritten')
    assert s['log']==[entry] and s['pending_action']
    print('PASS changed combat revision kept')
    def interrupted():raise OSError('simulated interruption before saving')
    try:v.recover_undo(copy.deepcopy(session),d,native,never,interrupted)
    except OSError:pass
    else:raise AssertionError('unexpected successful save')
    s=copy.deepcopy(session)
    v.recover_undo(s,d,native,never,lambda:saved.append(copy.deepcopy(s)))
    assert len(saved)==2 and saved[0]==saved[1]
    print('PASS retry after local save interruption matches one successful recovery')
    for mismatch in ('wrong','missing','bool'):
        current=copy.deepcopy(session)
        malformed={'wrong':dict(state='removed',review=[457,97,1]),'missing':{},'bool':dict(state='removed',review=[456,97,True])}
        try:v.recover_undo(current,d,lambda *args,**kw:malformed[mismatch],never,never)
        except ValueError:pass
        else:raise AssertionError(mismatch)
        assert current==session
        print('PASS rejected native response:',mismatch)
with TemporaryDirectory() as d:run(Path(d))
