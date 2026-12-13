"""Temporary, forced demo only. python -B single_native.py mode GAME ANKI_PACKAGES [CANDIDATE_MODULES].
Modes probe, new, legacy, legacy-ub. GAME must be the unmodified 01 install for legacy creation.
The worker scripts run unmodified. A module-only checkout uses GAME for worker paths.
"""
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from collections import Counter
from unittest.mock import patch
from copy import deepcopy
import json, sqlite3, subprocess, sys, uuid, os

mode,game,packages,*candidate=sys.argv[1:]
assert mode in ('probe','new','legacy','legacy-ub')
game=Path(game).resolve(strict=True)
base=game/'Player/Backend'
sys.path.insert(0,str(base))
if candidate:sys.path.insert(0,str(Path(candidate[0]).resolve(strict=True)))
os.environ.update(YL_GAME_PYTHON=sys.executable,YL_ANKI_PYTHON=sys.executable,
    YL_ANKI_PACKAGES=str(Path(packages).resolve(strict=True)),YL_CANDIDATE_DEMO_ONLY='1',
    YL_CONTENT_PACK=str(game/json.loads((game/'unity-build.json').read_text())['content_pack']),
    YL_CONTENT_HISTORY=str(game/'content-studio/releases'))
import study_adventure as api
from launch import App
if candidate:assert Path(api.__file__).parent==Path(candidate[0]).resolve() and Path(api.study_volley.__file__).parent==Path(candidate[0]).resolve()
if not (api.ROOT/'study_battle.py').exists():api.ROOT=base
if sys.platform=='linux':
    import types,fcntl
    sys.modules['msvcrt']=types.SimpleNamespace(locking=lambda fd,mode,n:fcntl.flock(fd,mode),
        LK_NBLCK=fcntl.LOCK_EX|fcntl.LOCK_NB,LK_UNLCK=fcntl.LOCK_UN)

def test(root,create=False):
    assert (root/'isolated-sample.txt').read_text()=='temporary-single-strike'
    folder=root/'app'
    raw=api.reused_worker
    calls=Counter()
    fail_ub=False
    class Interrupted(OSError):pass
    def intercept(app,name,python,script,req,env):
        nonlocal fail_ub
        result=raw(app,name,python,script,req,env)
        if name=='study_worker' and req.get('command') and fail_ub:
            fail_ub=False
            raise Interrupted('committed combat command')
        if name!='native_worker':return result
        assert req['demo'] is True
        op=req['op'];calls[op]+=1
        if mode=='new':
            if op=='undoReview' and calls[op]==1:raise Interrupted('native undo')
            if op=='rate':
                proof=Path(req['proof']).resolve(strict=True)
                assert proof.is_relative_to(folder)
                original=json.loads(proof.read_bytes())
                assert original['review']==json.loads(proof.with_suffix('.intent').read_bytes())
                if calls[op]==3:
                    original['review'][1]+=1
                    proof.write_text(json.dumps(original))
                elif calls[op]==4:proof.write_text('{')
                elif calls[op]==5:
                    proof.unlink()
                    raise Interrupted('native rating')
        return result
    def call(operation,**data):return api.handle(app,dict(op=operation,unity_view=True,**data))
    def full():return api.handle(app,dict(op='status'))['session']
    def reopen():
        nonlocal app
        app.close();app=App(folder)
        return full()
    def current():return call('status')['session']
    def play(op,**data):return call(op,battle=bid,**data)['session']
    def submit(s,grade):
        foe=min((u for u in s['frame']['units'] if u['side']=='ENEMY' and u['hp']>0),key=lambda u:u['slot'])
        data=dict(target=foe['unit_id'],token=s['hand'][0]['token'],revision=s['frame']['revision'])
        data['request']=call('front',battle=bid,**data)['selected']['request']
        assert call('back',battle=bid,**data,rating=0)['back_display']
        return dict(data,rating=grade)
    def step(s):
        t=s.get('timeline')
        if t:return play('timelineStep',request=t['cast'],frame=t['duration'])
        return play('recover')
    def drain(s):
        for _ in range(12):
            if not any(s.get(k) for k in ('pending','pending_action','pending_end','timeline','sentry_wait','overlay_exit')):return s
            s=step(s)
        raise AssertionError('unresolved action')
    def verify(s):
        with closing(sqlite3.connect((folder/'study-adventure/demo/collection.anki2').as_uri()+'?mode=ro',uri=True)) as db:
            native=db.execute('select id,cid,ease from revlog where ease>0 order by id').fetchall()
        records=[]
        for row in s['log']:
            f=folder/'study-adventure'/s['id']/(row['request']+'.json')
            assert f.resolve().is_relative_to(folder)
            review=row['review']['review']
            assert review==json.loads(f.read_bytes())['review']==json.loads(f.with_suffix('.intent').read_bytes())
            assert review[1:]==[row['card']['id'],row['rating']]
            records.append(tuple(review))
        assert native==records and len(set(native))==len(native)
        print('PASS exact native log, receipts and intents',len(native))
    app=App(folder)
    try:
      with patch.object(api,'reused_worker',intercept):
        start=call('status')
        assert start['demo']
        if create or mode in ('new','probe'):
            assert not start['session']
            p=call('preflight')
            s=call('start',stage='CONTENT_STAGE_KILNWORK-DUEL.TARGET',request=uuid.uuid4().hex)['session']
            print('preflight, hand, required',p['first_group'],len(s['hand']),s['action']['required'])
        else:
            s=start['session']
            original=json.loads((root/'fingerprint.json').read_text())
            assert original=={k:s.get(k) for k in original}
            assert not s.get('single_strike') and s['review_rules']=='manual-v1'
            assert call('preflight',battle=s['id'])['first_group']==4
        bid=s['id']
        if mode in ('legacy','legacy-ub'):
            if create:
                assert not s.get('single_strike')
                for n in range(70):
                    if mode=='legacy-ub' and s['action']['kind']=='normal':
                        actor=next((u for u,c in s['charge'].items() if c>=10),None)
                        if actor:
                            play('ub',actor=actor,request='old')
                            s=play('recover')
                            assert s['action']['kind']=='ub' and len(s['hand'])==4
                    s=play('rate',**submit(s,3))
                    if (mode=='legacy' or s['action']['kind']=='ub') and len(s['action']['ratings'])==2:break
                    s=drain(s)
                else:raise AssertionError('could not create a genuine old save')
                fingerprint={k:s.get(k) for k in ('id','frame','action','hand','charge','suspended','ub_requests','used','cfg')}
                (root/'fingerprint.json').write_text(json.dumps(fingerprint))
                assert len(s['hand'])==2
                print('PASS saved 01',s['action']['kind'],'halfway')
                return
            before=full()
            assert len(s['action']['ratings'])==len(s['hand'])==2
            for i in range(2):
                s=play('rate',**submit(s,3))
                assert bool(s.get('pending_action'))==bool(i)
            s=drain(s)
            after=full()
            assert len(after['log'])==len(before['log'])+2
            assert len(after['action_log'])==len(before['action_log'])+1
            assert len(after['action_log'][-1]['action']['ratings'])==4
            if mode=='legacy-ub':
                assert not s.get('suspended') and s['hand']==before['suspended']['hand']
                assert s['ub_requests'][-1]['state']=='completed'
            print('PASS resumed 01',before['action']['kind'],'two outstanding cards, one original command')
            app.close();verify(after)
            return
        params=submit(s,3)
        initial=deepcopy(s)
        s=play('rate',**params)
        if mode=='probe':
            print('first rating, pending attack',bool(s.get('pending_action')))
            assert s.get('single_strike') and s.get('pending_action')
            return
        assert s.get('single_strike') and len(initial['hand'])==p['first_group']==1
        assert s['pending_action'] and s['undo_review']==params['request']
        try:play('undoReview',request=params['request'])
        except Interrupted as e:assert str(e)=='native undo'
        else:raise AssertionError('missed interruption')
        s=reopen()
        assert not s['log'] and not s.get('pending_action') and not s['action_log']
        assert all(s[k]==initial[k] for k in ('hand','charge','used','frame'))
        play('undoReview',request=params['request'])
        try:play('rate',**params)
        except ValueError as e:assert '撤回' in str(e)
        else:raise AssertionError('undone rating replayed')
        print('PASS native undo interruption, same card, no attack, original TP and frame, stale rating denied')
        for n in range(1,22):
            assert len(s['hand'])==s['action']['required']==1
            actor=s['action']['actor']
            tp=s['charge'][actor]
            params=submit(s,1 if n==1 else 3)
            try:s=play('rate',**params)
            except Interrupted as e:
                assert str(e)=='native rating' and n==4
                assert reopen()['pending']
                s=play('recover')
            assert s['pending_action'] and not s['hand']
            assert s['action']['ratings']==[params['rating']] and s['charge'][actor]==tp+4
            assert play('rate',**params)['pending_action']==s['pending_action']
            assert calls['rate']==n+1
            s=drain(s)
            detail=full()
            assert len(detail['log'])==len(detail['action_log'])==n
            a=detail['action_log'][-1]['action']
            assert a['ratings']==[params['rating']] and a['kind']=='normal' and a['id']==detail['log'][-1]['action_id']
            if n==4:
                assert calls['check']==3 and api.recent_volley_accuracy(detail)==.75
                print('PASS Again, Good x3, four actions, accuracy 3/4, 3 repaired receipts, retries made no extra writes')
            if n>=4 and s['charge'][actor]>=10:break
        else:raise AssertionError('no actor charged')
        assert s['charge'][actor]==12
        foe=min((u for u in s['frame']['units'] if u['side']=='ENEMY' and u['hp']>0),key=lambda u:u['slot'])
        front=call('front',battle=bid,target=foe['unit_id'],token=s['hand'][0]['token'],revision=s['frame']['revision'])['selected']
        held=full()
        native_before=calls.copy()
        for _ in range(2):s=play('ub',actor=actor,request='ub-first')
        assert len(s['ub_requests'])==1 and s['charge'][actor]==12
        s=play('recover')
        assert s['charge'][actor]==2 and not s['hand'] and not s.get('selected')
        assert s['action']['kind']=='ub' and s['action']['ratings']==[] and s['action']['required']==0
        assert s['pending_action'] and s['suspended']['selected']==front
        assert reopen()['pending_action']==s['pending_action']
        fail_ub=True
        try:
            for _ in range(4):s=step(s)
        except Interrupted as e:assert str(e)=='committed combat command'
        else:raise AssertionError('no interrupted UB')
        s=reopen()
        assert s.get('pending_action') and s['charge'][actor]==2
        s=drain(s)
        s=play('ub',actor=actor,request='ub-first')
        detail=full()
        assert detail['log']==held['log'] and detail['used']==held['used']
        assert len(detail['action_log'])==n+1 and not detail['action_log'][-1]['action']['ratings']
        assert detail['ub_requests'][0]['state']=='completed' and detail['charge'][actor]==2
        assert detail['hand']==held['hand'] and detail['selected']['request']==front['request']
        assert calls==native_before
        print('PASS TP 12 -> 2, closed after debit, interrupted after combat commit, one UB, same front selection, zero Anki calls')
        print('normal, UB, rating attempts, withdrawn, read-only repairs',n,1,calls['rate'],calls['undoReview'],calls['check'])
        app.close();verify(detail)
    finally:app.close()

if os.getenv('SINGLE_FIXTURE_CHILD') and mode.startswith('legacy'):
    test(Path(os.environ['SINGLE_FIXTURE_CHILD']).resolve(strict=True),create=True)
else:
    with TemporaryDirectory(dir=Path.cwd()) as d:
        root=Path(d)
        (root/'isolated-sample.txt').write_text('temporary-single-strike')
        if mode.startswith('legacy'):
            subprocess.run([sys.executable,'-B','-X','utf8',__file__,mode,str(game),packages],
                           env=dict(os.environ,SINGLE_FIXTURE_CHILD=str(root)),check=True)
        test(root)
