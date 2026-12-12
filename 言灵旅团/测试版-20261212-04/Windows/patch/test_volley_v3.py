"""Run with the configured Anki runtime; writes only a new isolated test directory."""
from contextlib import closing
import copy
import json
from pathlib import Path
import sqlite3
import sys
import tempfile
from launch import App
from study_adventure import handle
from study_battle import run
from study_volley import choose_hand
from volley_tactics import damage_amount

def main(directory, restart_each_card=False):
    directory=Path(directory)
    if directory.exists() and any(directory.iterdir()):raise ValueError('Use a fresh test directory')
    assert [damage_amount(100,n) for n in range(5)]==[70,110,120,130,140]
    assert [damage_amount(100,n,'ub') for n in range(5)]==[140,220,240,260,280]
    pool=[dict(id=i,new=True,token=str(i)) for i in range(4)]
    assert not choose_hand(dict(used=0,cfg={'limit':3}),pool)
    assert len(choose_hand(dict(used=0,cfg={'limit':4}),pool+pool))==4
    app=App(directory)
    def restart():
        nonlocal app
        # NativeWorker owns a live Anki collection until its parent closes it.
        app.close()
        app=App(directory)
        return app

    try:
        exercise(app, directory, restart, restart_each_card)
    finally:
        app.close()


def exercise(app, directory, restart, restart_each_card):
    s=handle(app,{'op':'start'})['session']
    assert s['source']['demo']
    # An isolated low-attack fixture makes the existing 24 HP enemy live long
    # enough to exercise natural charge accumulation for all three characters.
    for m in s['admission']['party']['members']:m['stats']['attack']=1
    s['cfg']['limit']=100
    dbpath=directory/'study-adventure/session.sqlite'
    with closing(sqlite3.connect(dbpath)) as db, db:db.execute('update items set v=? where k=?',(json.dumps(s),'active'))
    # The legacy mode remains replayable and consumes its original energy.
    legacy=copy.deepcopy(s['admission']);legacy['party']['study_mode']='hand-v2'
    with tempfile.TemporaryDirectory() as tmp:
        args=dict(admission=legacy,directory=tmp)
        frame=run(args);assert frame['energy']==2
        cmd=dict(command_id='legacy.test',kind='PLAY_CARD',expected_revision=frame['revision'],payload=dict(actor_id=s['action']['actor'],target_ids=['enemy1'],card_instance_id='study.test.attack'))
        legacy_result=run(dict(args,command=cmd))
        assert legacy_result['frame']['energy']==1
    ub_actions=0;seen_actors=[];normal_actors=[];resumes=0;resumed=0;card_restarts=0
    while s['frame']['outcome']=='ONGOING':
        if s.get('pending_action'):
            a=copy.deepcopy(s['action']);prior_hp=s['frame']['units'][-1]['hp']
            cmd=copy.deepcopy(s['pending_action'])
            # Simulate a process dying after the combat journal commit, before
            # the session cursor was updated. Recover must reuse this receipt.
            run(dict(admission=s['admission'],directory=str(directory/'study-adventure'/s['id']),command=cmd))
            app=restart();resumes+=1
            s=handle(app,{'op':'recover','battle':s['id']})['session']
            assert len(s['action_log'])==len(seen_actors)+1
            seen_actors.append(a['actor']);ub_actions+=a['kind']=='ub'
            raw=[e['data']['raw'] for e in s['action_log'][-1]['events'] if e['event_type']=='DAMAGE_APPLIED' and e['data']['source_unit_id']==a['actor']]
            assert raw==[3 if a['kind']=='ub' else 1],raw
            if a['kind']=='ub':
                assert s['overlay_exit']
                held=copy.deepcopy(s['suspended'])
                s=handle(app,{'op':'recover','battle':s['id']})['session']
                assert not s.get('suspended') and not s.get('overlay_exit')
                if s['frame']['outcome']=='ONGOING':
                    assert s['hand']==held['hand'] and s['selected']==held['selected']
                    assert s['action']['id']==held['action']['id']
                    assert s['action']['ratings']==held['action']['ratings']
                    resumed+=1
            else:
                normal_actors.append(a['actor'])
            # A second recover must not replay the same attack (it may advance
            # the enemy if this was the last party member).
            if s.get('pending_end'):
                s=handle(app,{'op':'recover','battle':s['id']})['session']
            state=handle(app,{'op':'recover','battle':s['id']})['session']
            assert len(state['action_log'])==len(s['action_log']);s=state
            continue
        assert s['hand'],s.get('draw_issue')
        a=s['action'];actor=a['actor']
        if a['can_ub'] and not a['ratings']:
            charge=s['charge'][actor];b=dict(op='ub',battle=s['id'],actor=actor,request=a['id'])
            s=handle(app,b)['session'];s=handle(app,b)['session']
            # The current UB contract queues the request, then charges on activation.
            assert s['charge'][actor]==charge and s['action']['kind']=='normal'
            s=handle(app,{'op':'recover','battle':s['id']})['session']
            assert s['charge'][actor]==charge-10
            assert s['action']['kind']=='ub' and s['action']['actor']==actor
            assert handle(app,b)['session']['charge']==s['charge']
        a=s['action'];card=s['hand'][0];revision=s['frame']['revision']
        b=dict(battle=s['id'],revision=revision,token=card['token'],target='enemy1',rating=3)
        b['request']=handle(app,dict(b,op='front'))['selected']['request']
        face=handle(app,dict(b,op='back'));assert face['html']
        count=len(s['log']);charge=s['charge'][actor]
        if count==0 or restart_each_card:
            app=restart();card_restarts+=1
        s=handle(app,dict(b,op='rate'))['session']
        duplicate=handle(app,dict(b,op='rate'))['session']
        assert len(duplicate['log'])==count+1
        assert duplicate['charge'][actor]==charge+1
        assert s['frame']['revision']==revision  # No per-card damage.
        assert len(s['action']['ratings'])<=4
        if len(s['action']['ratings'])<4:assert not s.get('pending_action')
        if s['action']['kind']=='normal' and s['charge'][actor]>=10:
            assert not s['action']['can_ub'] or len(s['action']['ratings'])>0
        if len(s['log'])>100:raise AssertionError('battle failed to terminate')
        print('review',len(s['log']),'round',s['frame']['turn'],'charge',s['charge'][actor],flush=True)
    assert s['frame']['outcome']=='WIN'
    assert ub_actions>=3 and len(s['turn_log'])>=3
    actors=[u['unit_id'] for u in sorted(s['frame']['units'],key=lambda u:u['slot']) if u['side']=='PLAYER']
    # A UB interrupts a normal turn; it does not advance the normal slot.
    assert normal_actors==[actors[i%3] for i in range(len(normal_actors))]
    assert len(seen_actors)==len(normal_actors)+ub_actions and resumed>=3
    assert len(s['log'])==len(s['action_log'])*4
    audit=handle(app,{'op':'audit','id':s['id']});assert all(v=='已核对' for v in audit.values())
    assert len(audit)==len(s['log'])
    report=dict(card_restarts=card_restarts,ub_resumes=resumed,outcome=s['frame']['outcome'],rounds=s['frame']['turn'],reviews=len(s['log']),actions=len(s['action_log']),ub_actions=ub_actions,enemy_turns=len(s['turn_log']),crash_recoveries=resumes,anki_receipts=len(audit),multipliers='PASS',legacy='PASS',duplicate_review='PASS',duplicate_ub='PASS',actor_order='PASS')
    (directory/'verification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
    print(json.dumps(report,ensure_ascii=False),flush=True)

if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory')
    parser.add_argument('--restart-each-card', action='store_true')
    args=parser.parse_args()
    main(args.directory,args.restart_each_card)
