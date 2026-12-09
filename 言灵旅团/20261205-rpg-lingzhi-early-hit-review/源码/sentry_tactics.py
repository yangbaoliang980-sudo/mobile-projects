"""The corridor sentry reacts within the first friendly volley."""
from character_skills import PROFILES
from native_fixture import support
from volley_tactics import VolleyTactics


def progress(core):
    attacks, resolution = 0, None
    for trace in core.resolution_traces():
        for step in trace.value['steps']:
            if step['kind']=='SENTRY_FRIENDLY_ACTION':
                attacks+=1
            elif step['kind']=='SENTRY_RESOLVED':
                resolution=step
    return attacks,resolution


def front(units):
    return min((unit for unit in units if unit['hp']>0 and unit['side']=='PLAYER'),
               key=lambda unit:unit['slot'],default=None)


class SentryTactics(VolleyTactics):
    def play_inputs(self):
        payload=self.c["payload"]
        card=payload["card_instance_id"]
        if not card.startswith("review.sentry."):
            return super().play_inputs()
        import os
        from upstream.P14.battle_core.ports import CandidateRejected
        frame=self.enemy.sentry.get("reviewFrame")
        actor=front(self.units.values())
        if (os.environ.get("YL_CANDIDATE_DEMO_ONLY")!="1" or frame not in (3,22)
                or card!=f"review.sentry.{frame}" or actor is None
                or actor["unit_id"]!=payload["actor_id"] or self.s["turn_number"]!=1
                or payload["target_ids"]!=[actor["unit_id"]] or progress(self.enemy.core)[1]):
            raise CandidateRejected("INVALID_TIMELINE_STEP")
        self.review_frame=frame
        return actor,None,support.Action("review-sentry","PLAYER",1,())

    def strike(self):
        target=front(self.units.values())
        enemy=next((unit for unit in self.units.values() if unit['side']=='ENEMY' and unit['hp']>0),None)
        if enemy is None or target is None:
            return
        self.note('SENTRY_RESOLVED',outcome='strike',actor_id=enemy['unit_id'],target_unit_id=target['unit_id'])
        self.note('ENEMY_ACTION_STARTED',actor_id=enemy['unit_id'],intent_id='sentry.first-charge',
                  skill_id='MOCK_P06_SKILL_N_STRIKE')
        self.effect(enemy['unit_id'],target['unit_id'],support.Effect(0,'DAMAGE',self.enemy.sentry['damage']))
        self.drain()

    def root_effects(self,source,action,targets):
        if hasattr(self,"review_frame"):
            self.note("REVIEW_SENTRY_TIMING",frame=self.review_frame,target_unit_id=source)
            self.strike()
            return
        super().root_effects(source,action,targets)
        self.sentry_after_volley(source)

    def sentry_after_volley(self,source):
        if self.s['turn_number']!=1 or self.units[source]['side']!='PLAYER':
            return
        attacks,resolution=progress(self.enemy.core)
        if resolution:
            return
        trigger=self.enemy.sentry['trigger']
        if self.volley_kind=='ub':
            role=PROFILES.get(self.units[source]['definition_id'],('','',''))[2]
            if attacks==trigger-1 and role in ('blast','strike'):
                self.note('SENTRY_RESOLVED',outcome='interrupted',actor_id=source)
            return
        self.note('SENTRY_FRIENDLY_ACTION',actor_id=source)
        if attacks+1==trigger:
            self.strike()

    def enemy_turn(self):
        if self.s['turn_number']!=1:
            return super().enemy_turn()
        if self.owner_entry('ENEMY'):
            return
        before=self.before_hp()
        if not progress(self.enemy.core)[1]:
            self.strike()
        if self.checkpoint(before):
            return
        self.emit('TURN_ENDED',side='ENEMY',turn_number=1)
        self.s['turn_number']=2
        self.s['phase']='PLAYER_TURN_PENDING'
