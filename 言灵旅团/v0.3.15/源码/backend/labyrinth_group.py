"""Versioned normal-enemy batch for labyrinth encounters.

Uses the existing P16 single-actor proposals, validating each proposal against
the post-action snapshot. One BattleCore transaction publishes the full enemy
round; no partial round is saved. Bound by the host only for group-v1 encounters.
"""
from enemy_ai import publish_intent, bundled_catalog
from enemy_ai.p14_adapter import P14SingleSlotAdapter
from upstream.P16.examples.fixture_inputs import context
from upstream.P14.battle_core.resolver import bounded, checked
from upstream.P14.battle_core.ports import CandidateRejected
import json


class LabyrinthEnemyGroup:
    def __init__(self,catalog=None):
        self.catalog=catalog or bundled_catalog()
        self.slot=-1
        self.marked=()
        self.opening=False
        self.actor_catalogs={}

    def previous_target_slot(self,actor):
        for trace in reversed(self.core.resolution_traces()):
            for step in reversed(trace.value['steps']):
                if step.get('kind')=='LABYRINTH_ENEMY_ACTION' and step['actor_id']==actor:
                    return step['target_slot']
        return -1

    def proposal(self,snapshot,actor):
        unit=next(u for u in snapshot.value['units'] if u['unit_id']==actor)
        # Each member owns its share of the encounter HP budget. Compile the
        # matching content view before P16 validates the actor's stats.
        key=(unit['definition_id'],unit['max_hp'])
        if key not in self.actor_catalogs:
            raw=self.catalog.spec.value
            entry=next(e for e in raw['enemies'] if e['enemy_id']==unit['definition_id'])
            entry['max_hp']=unit['max_hp']
            self.actor_catalogs[key]=type(self.catalog).from_bytes(json.dumps(raw).encode(),self.catalog.graph.raw)
        catalog=self.actor_catalogs[key]
        spec=catalog.enemy(unit['definition_id'])
        if spec['tier']!='NORMAL':raise CandidateRejected('LABYRINTH_NORMAL_GROUP_ONLY')
        behavior=context(snapshot,actor_id=actor,state_id=spec['initial_state_id'],
                         last_successful_single_target_slot=self.previous_target_slot(actor),
                         enemy_slot=snapshot.value['turn_number'])
        offer=publish_intent(snapshot,behavior,catalog)
        adapter=P14SingleSlotAdapter(catalog,behavior,offer.announcement,
                    rejection_type=CandidateRejected,scope='ONE_SLOT_CONTRACT_TEST_ONLY')
        return offer.view.value['action'],adapter

    def preview(self,snapshot):
        actors=sorted((u for u in snapshot.value['units'] if u['side']=='ENEMY' and u['hp']>0),
                      key=lambda u:(u['slot'],u['unit_id']))
        if not actors:raise CandidateRejected('LABYRINTH_NO_LIVING_ENEMY')
        return self.proposal(snapshot,actors[0]['unit_id'])[0]

    def propose(self,snapshot):
        actors=sorted((u for u in snapshot.value['units'] if u['side']=='ENEMY' and u['hp']>0),key=lambda u:u['slot'])
        if not actors:raise CandidateRejected('LABYRINTH_NO_LIVING_ENEMY')
        return self.proposal(snapshot,actors[0]['unit_id'])[1].propose(snapshot)

    def previews(self,snapshot):
        result=[]
        for unit in sorted(snapshot.value['units'],key=lambda u:u['slot']):
            if unit['side']!='ENEMY' or unit['hp']<=0:continue
            action=self.proposal(snapshot,unit['unit_id'])[0]
            result.append(dict(actor_id=unit['unit_id'],target_ids=action['target_ids'],
                label=self.catalog.skill(action['skill_id'])['display_name'],
                skill_id=action['skill_id'],base_amount=action['base_amount_per_hit'],hit_count=action['hit_count']))
        return result


class LabyrinthGroupRound:
    """Resolve one group round, with deterministic stage waves when configured."""
    def checkpoint(self,before):
        waves=self.enemy.authored_waves
        if (waves and any(u['side']=='PLAYER' and u['hp']>0 for u in self.units.values())
                and not any(u['side']=='ENEMY' and u['hp']>0 for u in self.units.values())):
            current=max((i for i,wave in enumerate(waves)
                         if any(spec['id'] in self.units for spec in wave)),default=0)
            if current+1<len(waves):
                old_enemies=[u for u in self.units.values() if u['side']=='ENEMY']
                template=old_enemies[0]
                slot=max(u['slot'] for u in old_enemies)+1
                for i,spec in enumerate(waves[current+1]):
                    u=dict(template,unit_id=spec['id'],slot=slot+i,hp=spec['hp'],
                           max_hp=spec['max_hp'],shield=0,statuses=[])
                    self.s['units'].append(u)
                    self.units[u['unit_id']]=u
                self.note('CONTENT_WAVE_ENTERED',wave=current+2)
        return super().checkpoint(before)

    def enemy_turn(self):
        if self.owner_entry('ENEMY'):return
        if self.s['boss_states']:raise CandidateRejected('LABYRINTH_BOSS_GROUP_UNBOUND')
        actors=sorted((u['unit_id'] for u in self.s['units'] if u['side']=='ENEMY' and u['hp']>0),
                      key=lambda uid:(self.units[uid]['slot'],uid))
        for actor in actors:
            if self.units[actor]['hp']<=0:continue
            basis=checked(dict(self.s,last_event_seq=self.start_seq+len(self.events)),'BattleSnapshot')
            _,adapter=self.enemy.proposal(basis,actor)
            candidate=adapter.propose(basis)
            intent=checked(candidate,'EnemyIntent');p=intent.value
            if (p['battle_id'],p['expected_revision'],p['content_version'],p['actor_id'])!=(
                    self.s['battle_id'],self.s['revision'],self.rules.content_version,actor):
                raise CandidateRejected('ENEMY_INTENT_BINDING_MISMATCH')
            action=self.skills.get(p['skill_id'])
            if action is None:raise CandidateRejected('CONTENT_UNAVAILABLE')
            self.inputs.append(dict(port='P16',basis_sha256=basis.sha256,candidate=p))
            self.note('ENEMY_ACTION_STARTED',actor_id=actor,intent_id=p['intent_id'],skill_id=p['skill_id'])
            before=self.before_hp()
            try:self.targets(action,self.units[actor],p['target_ids'])
            except CandidateRejected as exc:
                if exc.code!='TARGET_INVALID' or p['no_valid_target']!='SKIP':raise
                self.emit('ENEMY_ACTION_SKIPPED',unit_id=actor,reason_code='NO_VALID_TARGET')
            else:
                self.root_effects(actor,action,p['target_ids'])
                slot=self.units[p['target_ids'][0]]['slot'] if len(p['target_ids'])==1 else -1
                self.note('LABYRINTH_ENEMY_ACTION',actor_id=actor,target_slot=slot)
            if self.checkpoint(before):return
        self.emit('TURN_ENDED',side='ENEMY',turn_number=self.s['turn_number'])
        self.s['turn_number']=bounded(self.s['turn_number']+1)
        self.s['phase']='PLAYER_TURN_PENDING'
