"""Isolated volley states. No game files or Anki are changed."""
import tempfile,json,copy,sys,os
from pathlib import Path
sys.path[:0]=sys.argv[1:]
import study_volley as v
row=[777,14,3]
last=dict(request='fourth',action_id='A',card=dict(id=14,token='original',new=True),rating=3,hand_index=0,review=dict(review=row))
active=dict(id='sample',source={'demo':True},scope='original-sample',log=[last],undo_available_request='fourth',frame=dict(outcome='ONGOING',revision=3),
            action=dict(id='A',actor='p',kind='normal',correct=4,ratings=[3,3,3,3],required=4),charge={'p':4},hand=[],used=4,
            pending_action=dict(command_id='attack'),review_rules='manual-v1',admission=dict(party=dict(study_mode='volley-v3')))
cases=[
 ('post-undo/pre-save',row,dict(undone=row),'removed','rolled back'),
 ('post-undo/pre-marker',row,None,'removed','rolled back'),
 ('pre-undo restart',row,None,'present','preserved'),
 ('wrong row',row,dict(undone=[778,14,3]),'removed','blocked'),
 ('stale marker',row,dict(undone=row),'present','blocked'),
 ('missing intent',None,dict(undone=row),'removed','blocked'),
 ('invalid intent',[777,14,1],None,'removed','blocked'),
 ('unconfirmed',row,None,'unknown','blocked'),
 ('native conflict',row,None,'conflict','blocked'),
 ('no undo requested',None,None,'untouched','preserved'),
 ('empty undo record','broken',None,'present','blocked')]
def check(name,intent,marker,state,expected,d):
    s=copy.deepcopy(active)
    folder=d/s['id'];folder.mkdir()
    proof=folder/'fourth.json'
    proof.write_text(json.dumps(dict(review=row)))
    proof.with_suffix('.intent').write_text(json.dumps(row))
    if intent is not None:proof.with_suffix('.undoing').write_text('{' if intent=='broken' else json.dumps(intent))
    if marker is not None:proof.with_suffix('.undone').write_text(json.dumps(marker))
    calls=[];saves=[]
    def native(op,**kw):
        assert op=='undoStatus' and kw==dict(source=s['source'],scope=s['scope'],review=row)
        calls.append(op)
        if state=='conflict':raise ValueError('conflicting row')
        return dict(state=state,review=row)
    def battle():return dict(revision=3)
    def save():saves.append(copy.deepcopy(s))
    try:
        if hasattr(v,'recover_undo'):v.recover_undo(s,d,native,battle,save)
    except ValueError:actual='blocked'
    else:actual='rolled back' if not s['pending_action'] else 'preserved'
    if actual=='rolled back':
        assert not s['log'] and s['used']==3 and s['hand']==[last['card']] and s['charge']=={'p':3}
        assert s['action']['ratings']==[3,3,3] and s['action']['correct']==3 and s['last_review_undo']=='fourth'
        assert s['action']['charge']==3 and len(saves)==1 and s==saves[0]
        v.recover_undo(s,d,native,battle,save)
        assert len(saves)==1 and len(calls)==1
    else:
        assert s==active and not saves
        if state=='untouched':assert not calls
    print('PASS' if expected==actual else 'FAIL',name,actual,flush=True)
    return actual==expected
results=[]
for c in cases:
    with tempfile.TemporaryDirectory() as d:results.append(check(*c,Path(d)))
print(sum(results),'of',len(results),'passed')
assert all(results)
