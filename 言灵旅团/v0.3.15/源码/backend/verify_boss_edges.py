"""Exercise a two-edge hit and lethal hit inside isolated P14 transaction work copies."""
import json,tempfile
from pathlib import Path
from battle_worker import Encounter,support
from boss_transaction import BossTransaction
from enemy_ai import resolve_intent

admission=json.loads((Path(__file__).parent/'evidence/boss-fixture-admission.json').read_text())
admission['enemy_id']='MOCK_P06_ENEMY_003'
fx=Encounter(admission,Path(tempfile.mkdtemp()))
core=fx.core
s=core.snapshot(fx.context.battle_id)
cmd=support.message('BattleCommand',battle_id=fx.context.battle_id,command_id='qa.checkpoint',
                    expected_revision=s.value['revision'],kind='END_TURN',payload={})
for ending_hp in (30,0):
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
    assert [e['data']['to_phase_id'] for e in tx.events]==['MOCK_P06_PHASE_2','MOCK_P06_PHASE_3']
    assert tx.fields['phase_epoch']==1 and tx.fields['entry_wait_pending']
    tx.s['phase']='ENEMY_READY'
    snap=support.checked(tx.s,'BattleSnapshot')
    ctx=fx.foe.context(snap,tx.fields)
    decision=resolve_intent(snap,ctx,fx.foe.catalog,stale)
    assert decision.view.value['action']['kind']=='ENTRY_WAIT'
    tx.enemy_turn()
    assert tx.fields['enemy_slot']==2 and not tx.fields['entry_wait_pending']
    assert tx.before_hp()==dict(before,enemy1=30)
    print('125 -> 30: ordered two edges, epoch 1; stale attack replaced by one wait; HP unchanged')
assert core.snapshot(fx.context.battle_id).sha256==s.sha256
