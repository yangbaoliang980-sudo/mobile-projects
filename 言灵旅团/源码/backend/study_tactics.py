"""Native review actions use the existing P14 transaction and enemy turn path."""
from chapter_tactics import NormalTactics, BossTactics
from native_fixture import support
from upstream.P14.battle_core.ports import CandidateRejected
EFFECTS={'attack':('DAMAGE','ENEMY',8),'shield':('SHIELD','PLAYER',8),'heal':('HEAL','PLAYER',8)}
class StudyActions:
    def player_entry(self,starting=False):
        super().player_entry(starting)
        self.s['energy']=self.enemy.study_energy
    def play_inputs(self):
        p=self.c['payload'];key=p['card_instance_id'].split('.')[-1]
        if key not in EFFECTS or self.s['energy']<=0:raise CandidateRejected('INVALID_STUDY_ACTION')
        actor=self.units.get(p['actor_id'])
        if not actor or actor['side']!='PLAYER' or actor['hp']<=0:raise CandidateRejected('ACTOR_INVALID')
        kind,side,amount=EFFECTS[key]
        effects=() if '.miss.' in p['card_instance_id'] else (support.Effect(0,kind,amount),)
        action=support.Action('study.'+key,side,1,effects)
        self.targets(action,actor,p['target_ids'])
        return actor,None,action
    def deck_patch(self,action=None,instance=None):
        if action is None:return super().deck_patch()
        self.s['energy']-=1

class StudyTactics(StudyActions,NormalTactics):
    pass

class StudyBossTactics(StudyActions,BossTactics):
    pass
