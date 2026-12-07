import json,tempfile,sys
from pathlib import Path
from uuid import uuid4
from battle_worker import Encounter

def run():
    admission=json.loads((Path(sys.argv[1]) if len(sys.argv)>1 else Path(__file__).parent/"evidence/boss-fixture-admission.json").read_text(encoding="utf-8"))
    admission['enemy_id']='MOCK_P06_ENEMY_003'
    directory=Path(tempfile.mkdtemp())
    fx=Encounter(admission,directory)
    for i in range(150):
        f=fx.read();s=f['snapshot']
        phase=s['boss_states'][0]['current_phase_id']
        if s['outcome']!='ONGOING':break
        c=next((c for c in f['context']['cards'] if c['enabled'] and c['category']=='ATTACK'),None)
        payload=dict(actor_id=c['actor_id'],card_instance_id=c['instance_id'],target_ids=c['allowed_target_sets'][0]) if c else {}
        cmd=dict(contract_version=s['contract_version'],dto_type='BattleCommand',battle_id=s['battle_id'],command_id='test.'+str(i),expected_revision=s['revision'],kind='PLAY_CARD' if c else 'END_TURN',payload=payload)
        rep=fx.submit(cmd)
        assert rep['result']=='COMMITTED',rep
        nxt=fx.core.snapshot(s['battle_id'])
        assert fx.submit(cmd)['result'] == 'DUPLICATE_NO_OP',fx.history[-1]
        assert nxt.sha256==fx.core.snapshot(s['battle_id']).sha256
        if nxt.value['boss_states'][0]['current_phase_id']!=phase:
            clone=Encounter(admission,directory)
            assert clone.core.snapshot(s['battle_id']).sha256==nxt.sha256 and clone.foe.committed()==fx.foe.committed()
            clone.journal.close()
            print('phase restored',nxt.value['boss_states'],fx.foe.committed())
    print('terminal',s['outcome'],s['revision'])
    assert s['outcome']=='WIN'
if __name__=='__main__':run()
