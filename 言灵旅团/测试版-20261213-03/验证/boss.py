"""Package boss-only regression. No personal profiles, no native reviews."""
import json,sys,os,tempfile
from pathlib import Path
root=Path(sys.argv[1]).resolve(strict=True)
backend=root/'Player/Backend'
sys.path.insert(0,str(backend))
from launch import App
from battle_worker import Encounter, support
from boss_transaction import BossTransaction
from enemy_ai import resolve_intent
from dawn_encounters import profile,RULES
from boss_pressure import armour_percent,boosted_amount

def run(d):
    app=App(d/'app')
    try:
        admission=dict(battle_id='boss.test001',stage_id='MOCK_P07_STAGE_002',
                       enemy_id='MOCK_P06_ENEMY_003',profile_scope='study.local',
                       party=app.eco.party(),seed=12345)
    finally:app.close()
    print('preset party', len(admission['party']['members']), flush=True)
    (d/'boss').mkdir()
    fx=Encounter(admission,d/'boss')
    core=fx.core
    s=core.snapshot(fx.context.battle_id)
    cmd=support.message('BattleCommand',battle_id=fx.context.battle_id,command_id='qa.checkpoint',
                        expected_revision=s.value['revision'],kind='END_TURN',payload={})
    for ending_hp,expected in ((76,[]),(75,[2]),(38,[2]),(37,[2,3]),(0,[])):
        tx=BossTransaction(core.state(),cmd,core._rules,core._deck,fx.foe,None)
        before=tx.before_hp()
        assert before['enemy1']==125
        fx.foe.preview(s)
        stale=fx.foe.announcement
        tx.units['enemy1']['hp']=ending_hp
        terminal=tx.checkpoint(before)
        if ending_hp==0:
            assert terminal and not tx.fields and tx.events[-1]['event_type']=='BATTLE_FINISHED'
            print('125 -> 0: lethal preempts both phases')
            continue
        assert [e['data']['to_phase_id'] for e in tx.events]==['MOCK_P06_PHASE_'+str(i) for i in expected]
        if not expected:
            print('125 ->',ending_hp,'no transition')
            continue
        assert tx.fields['phase_epoch']==1 and tx.fields['entry_wait_pending']
        tx.s['phase']='ENEMY_READY'
        snap=support.checked(tx.s,'BattleSnapshot')
        ctx=fx.foe.context(snap,tx.fields)
        decision=resolve_intent(snap,ctx,fx.foe.catalog,stale)
        assert decision.view.value['action']['kind']=='ENTRY_WAIT'
        tx.enemy_turn()
        assert tx.fields['enemy_slot']==2 and not tx.fields['entry_wait_pending']
        assert tx.before_hp()==dict(before,enemy1=ending_hp)
        print('125 ->',ending_hp, 'phases',expected,'one wait, HP unchanged')
    assert core.snapshot(fx.context.battle_id).sha256==s.sha256
    fx.journal.close()
    for dlevel in (1,8,10):
        p=profile(dict(difficulty=dlevel,area=2),'boss','test',RULES)
        # Rerun the unmodified 01 expectation against a run with 01's locked
        # rules, then check both the break and the new defence restoration.
        prior=profile(dict(difficulty=dlevel,area=2),'boss','test',{k:v for k,v in RULES.items() if k!='boss_guard'})
        assert armour_percent(prior,1,False)>0 and armour_percent(prior,2,False)==0
        assert p['hp']==prior['hp'] and armour_percent(p,1,False)==armour_percent(prior,1,False)
        assert armour_percent(p,2,True)==armour_percent(p,3,True)==0
        restored={1:0,8:13,10:15}[dlevel]
        assert armour_percent(p,2,False)==armour_percent(p,3,False)==restored
        print('01 armour 0; 02 fracture 0 then',restored)
        assert boosted_amount(p,18,1,p['enrage_turn']-1)<boosted_amount(p,18,1,p['enrage_turn'])
        assert boosted_amount(p,18,1,100)==boosted_amount(p,18,1,101)
        print('Dawn difficulty',dlevel,'health',p['hp'],'initial armour',p['armour_percent'],'enrage on turn',p['enrage_turn'])
        for percent,expected in [(90,1),(60,2),(30,3)]:
            left=p['hp']*percent//100
            second=profile(dict(difficulty=dlevel,area=2,boss_encounter=p,remaining_hp=left),'boss','test',RULES)
            assert second['initial_hp']==left and second['initial_phase']==expected
            print('next team',left,'phase',expected)
    print('PASS')
with tempfile.TemporaryDirectory(dir=Path.cwd()) as tmp:run(Path(tmp))
