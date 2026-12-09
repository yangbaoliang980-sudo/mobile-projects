"""Fault injection around real native scheduler commits, on fresh sample decks."""
import json,os,sys,uuid
from pathlib import Path
sys.path.insert(0,os.environ['YL_ANKI_PACKAGES'])
from mobile_runtime import MobileRuntime,EmbeddedWorkers
from anki.collection import Collection
from anki.scheduler.v3 import Scheduler

def run_fault(when):
    directory=Path(__file__).resolve().parent/'mobile-tests'/('recovery-'+when+'-'+uuid.uuid4().hex)
    r=MobileRuntime(directory)
    def op(name,**body):return r.dispatch('studyAdventure',dict(op=name,**body))
    s=op('start')['session'];bid=s['id'];card=s['hand'][0]
    args=dict(battle=bid,revision=s['frame']['revision'],token=card['token'],target='enemy1',rating=3)
    args['request']=op('front',**args)['selected']['request'];op('back',**args)
    original=Scheduler.answer_card
    prepare=EmbeddedWorkers.prepare_review
    def fail(self,answer):
        if when=='after-native-commit':original(self,answer)
        raise OSError('ISOLATED_FAULT_'+when)
    if when=='before-request-journal':
        def fail_prepare(*args,**kwargs):raise OSError('ISOLATED_FAULT_before-request-journal')
        EmbeddedWorkers.prepare_review=fail_prepare
    else:Scheduler.answer_card=fail
    try:
        try:op('rate',**args)
        except OSError:pass
        else:raise AssertionError('Fault was not reached')
    finally:Scheduler.answer_card=original;EmbeddedWorkers.prepare_review=prepare;r.close()
    r=MobileRuntime(directory)
    try:
        s=op('recover',battle=bid)['session']
        assert len(s['log'])==1
        assert op('recover',battle=bid)['session']['log']==s['log']
        assert op('rate',**args)['session']['log']==s['log']
        audit=op('audit',id=bid);assert len(audit)==1 and list(audit.values())==['已核对']
        return {'boundary':when,'reviews':1,'recovery_retries':2,'duplicate_rating':True,'directory':str(directory)}
    finally:r.close()

if __name__=='__main__':
    result={'evidence_kind':'Windows automated isolated fixture, not device acceptance',
            'tests':[run_fault('before-request-journal'),run_fault('before-native-commit'),run_fault('after-native-commit')]}
    target=Path(__file__).resolve().parent/'mobile-tests'/'recovery-verification.json'
    target.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
    print(json.dumps(result,ensure_ascii=False,indent=2))
