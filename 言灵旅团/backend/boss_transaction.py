"""Local approved P14 transaction extension, using original P16 graph and frozen intents."""
from enemy_ai import Charge, resolve_intent, publish_intent
from enemy_ai.phases import propose_phases
from enemy_ai.types import PhaseCheckpoint
from upstream.P16.examples.fixture_inputs import context
from upstream.P14.battle_core.resolver import Transaction, bounded, checked
from upstream.P14.battle_core.model import Action, Effect
from upstream.P14.battle_core.ports import CandidateRejected
from boss_summons import active_units, build_unit, override_for


class BossEnemy:
    def __init__(self, catalog):
        self.catalog = catalog
        self.announcement = None

    def committed(self):
        for trace in reversed(self.core.resolution_traces()):
            for step in reversed(trace.value['steps']):
                if step['kind'] == 'BOSS_BEHAVIOR_COMMITTED':
                    return step['fields']
        return {}

    def context(self, snap, fields):
        values = dict(fields)
        if not values and getattr(self,'profile',{}).get('frost_core_percent') and snap.value['boss_states'][0]['current_phase_id']=='MOCK_P06_PHASE_1':
            values['state_id']='MOCK_P06_PHASE_1:1'  # The existing frost charge -> locked release sequence.
        if values.get('charge'):
            values['charge'] = Charge.from_value(values['charge'])
        return context(snap, **values)

    def open_frost_core(self, turn):
        if not getattr(self,'profile',{}).get('frost_core_percent'):
            return 0
        for trace in reversed(self.core.resolution_traces()):
            for step in reversed(trace.value['steps']):
                if step['kind']=='FROST_CORE_HIT':
                    return 0
                if step['kind']=='FROST_CORE_OPEN':
                    return step['damage'] if turn<=step['through_turn'] else 0
        return 0

    def authored_rules(self):
        return getattr(self,"profile",{}).get("authored_rules",[])

    def authored_history(self):
        if not self.authored_rules():
            return []
        return [step for trace in self.core.resolution_traces() for step in trace.value['steps']
                if step['kind']=='CONTENT_BOSS_RULE']

    def modifier(self, effect, turn, local=()):
        return sum(step['amount'] for step in [*self.authored_history(),*local]
                   if step['effect']==effect and step['turn']<=turn<step['expires'])

    def boosted(self, action, snapshot):
        profile=getattr(self,'profile',{})
        phase=int(snapshot.value['boss_states'][0]['current_phase_id'][-1])
        from boss_pressure import boosted_amount, skill_base
        action=dict(action)
        for key in ('base_amount_per_hit','future_release_base_amount'):
            if action.get(key,0)>0:
                turn=snapshot.value['turn_number'] + (key=='future_release_base_amount')
                base=skill_base(profile,action[key])
                pct=self.modifier('attack_bonus',turn,getattr(self,'local_modifiers',()))
                action[key]=boosted_amount(profile,base,phase,turn)*(100+pct)//100
        return action

    def preview(self, snapshot):
        if self.authored_rules():
            unit=next(u for u in snapshot.value['units'] if u['unit_id']=='enemy1')
            if unit['hp']==0:
                live=sorted((u for u in snapshot.value['units'] if u['side']=='PLAYER' and u['hp']>0),key=lambda u:u['slot'])
                adds=active_units(snapshot.value['units'],self.profile)
                if live and adds:
                    override=override_for(self.profile,adds[0]['unit_id']) or {}
                    amount=override.get("amount",max(1,self.profile['base_attack']//2))
                    return dict(skill_id=self.catalog.enemy(unit['definition_id'])['states'][0]['skill_id'],
                        kind='NORMAL',actor_id=adds[0]['unit_id'],target_ids=[live[0]['unit_id']],base_amount_per_hit=amount,hit_count=1)
        decision = publish_intent(snapshot, self.context(snapshot, self.committed()), self.catalog)
        self.announcement = decision.announcement
        return self.boosted(decision.view.value['action'], snapshot)


class BossTransaction(Transaction):
    def __init__(self, *args):
        super().__init__(*args)
        self.fields = self.enemy.committed() if self.enemy else {}
        self.authored_turn=[]
        self.applied_rules={step['rule_index'] for step in self.enemy.authored_history()} if hasattr(self.enemy,'authored_history') else set()
        self.defeat_receipts={step['unit_id'] for trace in self.enemy.core.resolution_traces() for step in trace.value['steps']
                              if step['kind']=='CONTENT_SUMMON_DEFEAT'} if getattr(self.enemy,'profile',{}).get('authored_rules') else set()

    def apply_authored(self, timing):
        rules=self.enemy.authored_rules() if hasattr(self.enemy,'authored_rules') else []
        if not rules:
            return
        boss=self.units['enemy1']
        if boss['hp']<=0:
            return
        turn=self.s['turn_number']
        for index,rule in enumerate(rules):
            if index in self.applied_rules:
                continue
            t,threshold=rule['trigger'],rule['threshold']
            matched=(t=='turn' and timing=='turn' and turn>=threshold
                     or t=='hp_below' and boss['hp']*100<=boss['max_hp']*threshold
                     or t=='adds_defeated' and sum(u['hp']==0 for u in self.units.values() if u['unit_id'].startswith('content-add-'))>=threshold)
            if not matched:
                continue
            self.applied_rules.add(index)
            effect,amount=rule['effect'],rule['amount']
            data=dict(rule_index=index,effect=effect,amount=amount,turn=turn,expires=turn+rule.get('turns',1))
            self.authored_turn.append(data)
            self.note('CONTENT_BOSS_RULE',**data)
            if effect in ('shield','heal'):
                if effect=='shield' and self.rules.shield_cap is not None:
                    amount=max(0,min(amount,self.rules.shield_cap-boss['shield']))
                if amount:
                    self.effect('enemy1','enemy1',Effect(60+index,'HEAL' if effect=='heal' else 'SHIELD',amount))
            elif effect=='summon':
                room=max(0,4-sum(u['side']=='ENEMY' and u['hp']>0 for u in self.units.values()))
                for j in range(min(amount,room)):
                    unit=build_unit(boss,self.enemy.profile,index,j)
                    self.s['units'].append(unit)
                    self.units[unit['unit_id']]=unit

    def authored_adds_attack(self):
        profile=self.enemy.profile
        for unit in active_units(self.units.values(),profile):
            uid=unit['unit_id']
            setting=override_for(profile,uid) or {}
            if (self.s['turn_number']-1)%setting.get('every',1):
                continue
            living=sorted((u for u in self.units.values() if u['side']=='PLAYER' and u['hp']>0), key=lambda u:u['slot'])
            if not living:
                return
            kind=setting.get("action","attack")
            amount=setting.get("amount",max(1,profile['base_attack']//2))
            if kind=="attack":
                self.effect(uid,living[0]['unit_id'],Effect(0,'DAMAGE',amount))
            else:
                allies=[ally for ally in self.units.values() if ally['side']=='ENEMY' and ally['hp']]
                target=min(allies,key=lambda ally:(ally['hp']*100//ally['max_hp'],ally['slot']))
                self.summon_support(uid,target,kind,amount)
            self.drain()

    def summon_support(self,uid,target,kind,amount):
        if kind=="shield" and self.rules.shield_cap is not None:
            amount=max(0,min(amount,self.rules.shield_cap-target["shield"]))
        if amount:
            self.effect(uid,target["unit_id"],Effect(0,'HEAL' if kind=="heal" else 'SHIELD',amount))

    def summon_defeats(self):
        profile=getattr(self.enemy,'profile',{})
        boss=self.units.get('enemy1')
        if not profile.get('authored_rules') or not boss or not boss['hp']:
            return
        for uid,unit in self.units.items():
            if unit["hp"] or uid in self.defeat_receipts:
                continue
            response=(override_for(profile,uid) or {}).get("defeat")
            if response:
                self.defeat_receipts.add(uid)
                self.note('CONTENT_SUMMON_DEFEAT',unit_id=uid)
                self.summon_support(uid,boss,response["action"],response["amount"])
                self.drain()

    def checkpoint(self, before):
        self.summon_defeats()
        self.apply_authored('damage')
        if super().checkpoint(before):
            return True
        boss = self.s['boss_states'][0]
        uid = boss['unit_id']
        if not self.units[uid]['hp'] or self.units[uid]['hp'] >= before[uid]:
            return False
        basis = dict(self.s, last_event_seq=self.start_seq + len(self.events))
        snap = checked(basis, 'BattleSnapshot')
        ctx = self.enemy.context(snap, self.fields)
        plan = propose_phases(snap, ctx, self.enemy.catalog,
                              PhaseCheckpoint(self.c['command_id'], before[uid], basis['last_event_seq']))
        if plan.proposals:
            req = plan.evidence.value['acceptance_requirements']
            core_pct=getattr(self.enemy,'profile',{}).get('frost_core_percent')
            if core_pct:
                declared=next((state['skill_id'] for state in self.enemy.catalog.enemy(self.units[uid]['definition_id'])['states']
                               if state['state_id']==ctx.state_id),None)
                if ctx.charge or (not ctx.entry_wait_pending and declared=='MOCK_P06_SKILL_B_CHARGE' and not ctx.heavy_cooldown):
                    self.note('FROST_CORE_OPEN',damage=max(1,self.units[uid]['max_hp']*core_pct//100),
                              through_turn=self.s['turn_number']+1,interrupted='RELEASE' if ctx.charge else 'CHARGE')
            for proposal in plan.proposals:
                p = proposal.value
                self.emit('BOSS_PHASE_PROPOSED', unit_id=uid, proposal_id=p['proposal_id'],
                          from_phase_id=p['from_phase_id'], to_phase_id=p['to_phase_id'])
            boss['current_phase_id'] = req['final_phase_id']
            self.fields.update(phase_epoch=ctx.phase_epoch+1, state_id=req['initial_state_id'],
                               charge=None, entry_wait_pending=True,
                               heavy_cooldown=2 if ctx.charge else ctx.heavy_cooldown)
            self.note('BOSS_BEHAVIOR_COMMITTED', fields=dict(self.fields))
        return False

    def enemy_turn(self):
        if self.owner_entry('ENEMY'):
            return
        self.apply_authored('turn')
        if not self.units['enemy1']['hp'] and self.enemy.authored_rules():
            before=self.before_hp()
            self.authored_adds_attack()
            if not self.checkpoint(before):
                self.emit('TURN_ENDED',side='ENEMY',turn_number=self.s['turn_number'])
                self.s['turn_number']=bounded(self.s['turn_number']+1)
                self.s['phase']='PLAYER_TURN_PENDING'
            return
        snap = checked(self.s, 'BattleSnapshot')
        ctx = self.enemy.context(snap, self.fields)
        if self.enemy.authored_rules():
            self.enemy.announcement=publish_intent(snap,ctx,self.enemy.catalog).announcement
        decision = resolve_intent(snap, ctx, self.enemy.catalog, self.enemy.announcement)
        if decision.disposition != 'ACTION_CANDIDATE':
            raise CandidateRejected('P16_ACTION_NOT_EXECUTABLE')
        self.enemy.local_modifiers=self.authored_turn
        try:
            a = self.enemy.boosted(decision.view.value['action'], snap)
        finally:
            self.enemy.local_modifiers=()
        targets = a['target_ids']
        effects = tuple(Effect(i, 'DAMAGE', a['base_amount_per_hit']) for i in range(a['hit_count'])
                        if a['base_amount_per_hit'] > 0)
        action = Action(a['skill_id'], 'PLAYER', len(targets), effects)
        self.targets(action, self.units[ctx.actor_id], targets)
        self.inputs.append({'port':'P16', 'basis_sha256':snap.sha256, 'candidate':decision.intent.value})
        self.note('ENEMY_ACTION_STARTED', actor_id=ctx.actor_id, intent_id=decision.intent.value['intent_id'],
                  skill_id=a['skill_id'])
        before = self.before_hp()
        custom = any(step.get("kind") == "STUDIO_STEP" and step.get("actor_id") == ctx.actor_id
                     and step.get("round") == self.s["turn_number"]
                     for trace in self.enemy.core.resolution_traces() for step in trace.value["steps"])
        if not custom:
            self.root_effects(ctx.actor_id, action, targets)
        if self.enemy.authored_rules():self.authored_adds_attack()
        if self.checkpoint(before):
            return
        self.fields.update(decision.behavior_candidate.value['proposed_fields'])
        self.note('BOSS_BEHAVIOR_COMMITTED', fields=dict(self.fields))
        self.emit('TURN_ENDED', side='ENEMY', turn_number=self.s['turn_number'])
        self.s['turn_number'] = bounded(self.s['turn_number']+1)
        self.s['phase'] = 'PLAYER_TURN_PENDING'
