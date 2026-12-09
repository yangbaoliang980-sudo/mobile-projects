"""Executable P16 proposal vectors. Does not grant phase-commit authority."""
from battle_worker import bundled_catalog
from upstream.P16.examples.fixture_inputs import snapshot,context,BOSS,P1,P2,P3
from enemy_ai.phases import propose_phases
from enemy_ai.types import PhaseCheckpoint
import json
def run():
    catalog=bundled_catalog()
    max_hp=catalog.enemy(BOSS)["max_hp"]
    cases=[]
    for name,hp,expected in [("above",max_hp,[]),("one",max_hp*3//5,[P2]),("two",max_hp*3//10,[P2,P3]),("lethal",0,[])]:
        snap=snapshot(enemy_id=BOSS,phase_id=P1,hp=hp)
        args=(snap,context(snap),catalog,PhaseCheckpoint("fixture.threshold",max_hp,snap.value["last_event_seq"]))
        plan=propose_phases(*args)
        values=[p.value for p in plan.proposals]
        assert [v["to_phase_id"] for v in values]==expected
        assert [p.value for p in propose_phases(*args).proposals]==values
        assert snap.value["boss_states"][0]["current_phase_id"]==P1
        if name=="lethal":assert plan.reason=="TERMINAL_PREEMPTS_PHASE"
        cases.append(dict(name=name,before=max_hp,after=hp,reason=plan.reason,proposals=values,contract=plan.evidence.value["acceptance_requirements"]))
    print(json.dumps(cases,indent=2))
if __name__=="__main__":run()
