from tempfile import TemporaryDirectory
from pathlib import Path
import sqlite3,uuid
from contextlib import closing
from mobile_runtime import MobileRuntime
with TemporaryDirectory() as tmp:
    base=Path(tmp)
    runtime=MobileRuntime(base)
    def op(cmd,**kw):
        return runtime.dispatch('studyAdventure',dict(op=cmd,unity_view=True,**kw))
    def count():
        with closing(sqlite3.connect((base/'study-adventure/demo/collection.anki2').as_uri()+'?mode=ro',uri=True)) as db:
            return db.execute('select count(*) from revlog where ease>0').fetchone()[0]
    def step(k,**kw):return op(k,battle=bid,**kw)['session']
    def advance(s):
        for _ in range(65):
            if s.get('timeline'):
                tl=s['timeline']
                s=step('timelineStep',request=tl['cast'],frame=tl['duration'])
            elif any(s.get(x) for x in ('pending','pending_action','overlay_exit','pending_end','sentry_wait')) or any(r['state']=='queued' for r in s.get('ub_requests',[])):
                s=step('recover')
            else:return s
        raise AssertionError('too many steps')
    try:
        assert op('status')['demo']
        for stage in (1,2,3):
            s=op('start',stage=f'MOCK_P07_STAGE_{stage:03}',request=uuid.uuid4().hex)['session']
            bid=s['id']
            assert s['single_strike']
            attacks=bursts=0
            print('start',stage,flush=True)
            for _ in range(70):
                s=advance(s)
                if s['frame']['outcome']!='ONGOING':break
                assert len(s['hand'])==s['action']['required']==1,s.get('draw_issue')
                actor=next((a for a,v in s['charge'].items() if v>=10 and any(u['unit_id']==a and u['hp']>0 for u in s['frame']['units'])),None)
                n=count()
                if actor:
                    token=s['hand'][0]['token']
                    req=uuid.uuid4().hex
                    s=step('ub',actor=actor,request=req)
                    s=step('ub',actor=actor,request=req)
                    s=advance(s)
                    assert count()==n and any(r['id']==req and r['state']=='completed' for r in s['ub_requests']),s['ub_requests']
                    if s['frame']['outcome']=='ONGOING':assert s['hand'][0]['token']==token
                    bursts+=1
                    print('UB',n,'ratings unchanged',flush=True)
                    continue
                actor=s['action']['actor'];v=s['charge'][actor]
                target=min((u for u in s['frame']['units'] if u['side']=='ENEMY' and u['hp']>0),key=lambda u:u['slot'])['unit_id']
                args=dict(battle=bid,revision=s['frame']['revision'],token=s['hand'][0]['token'],target=target,rating=1 if not attacks else 3)
                args['request']=op('front',**args)['selected']['request']
                op('back',**args)
                updated=op('rate',**args)['session']
                assert updated['pending_action'] and updated['charge'][actor]==v+4
                s=op('rate',**args)['session']
                assert count()==n+1 and updated['pending_action']==s['pending_action']
                if not attacks:
                    runtime.close()
                    runtime=MobileRuntime(base)
                    s=op('status')['session']
                attacks+=1
            print(stage,s['frame']['outcome'],attacks,'normal,',bursts,'UB, revlog',count(),flush=True)
            assert s['frame']['outcome']=='WIN'
            if stage==2:assert bursts
            assert step('settle')['settlement']==step('settle')['settlement']
    finally:runtime.close()
