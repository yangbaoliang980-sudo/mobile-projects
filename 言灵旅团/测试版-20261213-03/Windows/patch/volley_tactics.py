"""Attack strength comes from the battle command. Amounts are pinned on admission."""
from chapter_tactics import NormalTactics, BossTactics, effect_amount
from native_fixture import support
from upstream.P14.battle_core.ports import CandidateRejected

MULTIPLIERS = (70, 110, 120, 130, 140)
UB_PERCENT = 200

def growth_amount(enemy,base,level):
    from character_skills import GROWTH_VERSION,scaled_skill_amount
    if getattr(enemy,'skill_growth_version',None)==GROWTH_VERSION:return scaled_skill_amount(base,level)
    return base*(100+2*(level-1))//100

def damage_amount(base, correct, kind='normal', ub_percent=UB_PERCENT):
    if type(correct) is not int or not 0 <= correct <= 4 or kind not in ('normal', 'ub'):
        raise ValueError('INVALID_VOLLEY')
    return max(0, (base * (ub_percent if kind == 'ub' else 100) * MULTIPLIERS[correct] + 5000) // 10000)

class VolleyActions:
    def series_action_state(self):
        if not hasattr(self,'_series_action_state'):
            self._series_action_state={'actions':0,'wind':0}
            for trace in self.enemy.core.resolution_traces():
                for step in trace.value['steps']:
                    if step.get('kind')=='LABYRINTH_SERIES_STATE':
                        self._series_action_state={'actions':step['actions'],'wind':step['wind']}
        return self._series_action_state

    def series_dots(self,source,relics):
        if relics.get('build_version')!='series-actions-v2':return
        state=self.series_action_state();state['actions']+=1
        points=relics.get('series_points',{});weak=points.get('weakness',0)
        if self.volley_kind=='ub' and points.get('acceleration',0)>=9:state['wind']=min(99,state['wind']+1)
        self.note('LABYRINTH_SERIES_STATE',**state)
        if state['actions']%relics.get('dot_interval',1):return
        kinds=[]
        if relics.get('poison'):kinds.append(('poison',weak))
        if relics.get('curse'):kinds.append(('curse',weak))
        if weak>=4:kinds.append(('black_flame',10+(state['actions']-1)*10*5/100))
        base=sum(self.enemy.volley_attacks.values())//max(1,len(self.enemy.volley_attacks))
        boost=1+(10 if weak>=9 else 0)+(10 if weak>=15 else 0)
        for target,u in self.units.items():
            if u['side']!='ENEMY':continue
            for kind,pct in kinds:
                if u['hp']<=0:break
                amount=min(max(1,u['max_hp']*5//100),max(1,int(base*pct*boost*getattr(self.enemy,"profile",{}).get("dot_taken_percent",100)//10000)))
                # Direct damage: cap is final and must not be amplified a second time.
                super().damage(source,target,amount)
                self.note('LABYRINTH_RELIC_TRIGGER',effect=kind,amount=amount,unit_id=target,source='weakness')

    def guard_spirits(self):
        if not hasattr(self,'_guard_spirits'):
            self._guard_spirits={}
            for trace in self.enemy.core.resolution_traces():
                for step in trace.value['steps']:
                    if step.get('kind')=='LABYRINTH_GUARD_SPIRIT':
                        self._guard_spirits[step['unit_id']]=step['stacks']
        return self._guard_spirits

    def add_guard_spirit(self,target,reason):
        if not getattr(self.enemy,'labyrinth_effects',{}).get('guard_spirit'):return
        stacks=self.guard_spirits()
        before=stacks.get(target,0)
        if before>=50:return
        stacks[target]=before+1
        self.note('LABYRINTH_GUARD_SPIRIT',unit_id=target,stacks=stacks[target],reason=reason)

    def effect(self,source,target,effect,depth=0):
        before=self.units[target]['shield']
        result=super().effect(source,target,effect,depth)
        if (effect.kind=='SHIELD' and self.units[target]['shield']>before
                and self.units[target]['side']=='PLAYER'
                and source in self.units and self.units[source]['side']=='PLAYER'):
            self.add_guard_spirit(target,'ALLY_SHIELD')
        return result

    def guard_recoveries(self):
        # Transaction-local working set. Only published resolution traces grant
        # durable usage, so a rejected command cannot consume the recovery.
        if not hasattr(self,'_guard_recovered'):
            self._guard_recovered={step['unit_id']
                for trace in self.enemy.core.resolution_traces()
                for step in trace.value['steps']
                if step.get('kind')=='LABYRINTH_GUARD_RECOVERY'}
        return self._guard_recovered

    def damage(self,source,target,amount,depth=0):
        relics=getattr(self.enemy,'labyrinth_effects',{})
        unit=self.units[target]
        if unit['side']=='PLAYER':
            if source in self.units and self.units[source]['side']=='ENEMY':
                spec=getattr(self.enemy,'enemy_profiles',{}).get(source)
                if spec and not self.s.get('boss_states'):
                    from dawn_encounters import attack_amount
                    actor=self.units[source]
                    amount=attack_amount(spec,self.s['turn_number'],actor['hp'],actor['max_hp'],unit['hp'],unit['max_hp'])
                amount=amount*100//(100+max(0,getattr(self.enemy,'defenses',{}).get(target,0)))
                # D01 承受伤害倍率（affinity_modifier 的第 1 项）。
                # 开关关闭时该字典为空，这一行不改变任何数值。
                taken=getattr(self.enemy,'affinity_taken',{}).get(target)
                if taken:amount=amount*taken//100
            if unit['hp']>0 and amount>0 and source in self.units and self.units[source]['side']=='ENEMY':
                self.add_guard_spirit(target,'ENEMY_HIT')
            amount=amount*(100-relics.get('guard_reduction',0))//100
            if (relics.get('guard_recovery') and unit['hp']>0
                    and amount>=unit['shield']+unit['hp']
                    and target not in self.guard_recoveries()):
                self.guard_recoveries().add(target)
                absorbed=unit['shield'];lost=unit['hp']
                unit['shield']=0;unit['hp']=0
                seq=self.emit('DAMAGE_APPLIED',source_unit_id=source,target_unit_id=target,
                    raw=amount,absorbed=absorbed,hp_loss=lost,overkill=amount-absorbed-lost,
                    hp_after=0,shield_after=0)
                # The observed effect restores HP before inability to fight.
                # Do not emit UNIT_DIED or enqueue ON_DEATH for this hit.
                unit['hp']=unit['max_hp']
                self.emit('HEAL_APPLIED',source_unit_id=target,target_unit_id=target,
                    amount=unit['max_hp'],hp_after=unit['hp'])
                self.note('LABYRINTH_GUARD_RECOVERY',unit_id=target)
                self.enqueue('ON_DAMAGED',target,source,seq,depth+1)
                return
        elif source in self.units and self.units[source]['side']=='PLAYER':
            profile=getattr(self.enemy,'profile',{})
            opening=getattr(self.enemy,'opening',False)
            if profile.get('pressure_version') in ('boss-pressure-v1','boss-pressure-v2','boss-pressure-v3') and self.s.get('boss_states'):
                phase=self.s['boss_states'][0]['current_phase_id']
                from boss_pressure import armour_percent
                armour=armour_percent(profile,int(phase[-1]),opening)
                if armour:
                    reduction=0
                    if relics.get('build_version')=='series-actions-v2':
                        pts=relics.get('series_points',{}).get('strength',0)
                        reduction=10*sum(pts>=threshold and self.s['turn_number']>=turn for threshold,turn in ((4,2),(9,4),(15,6)))
                    amount=amount*(100-max(0,armour-reduction))//100
                if opening and not phase.endswith('_1'):
                    amount=amount*(100+profile.get('fracture_bonus',0))//100
            if relics.get('build_version')=='series-actions-v2':
                points=relics.get('series_points',{})
                if points.get('weakness',0)>=15:
                    kinds=int(bool(relics.get('poison')))+int(bool(relics.get('curse')))+1
                    amount=amount*(100+30*kinds)//100
                if points.get('guard',0)>=15:
                    actor=self.units[source];amount=amount*(100+60*actor['hp']//actor['max_hp'])//100
                amount=amount*(100+self.series_action_state()['wind'])//100
            amount=amount*(100+relics.get('all_damage_boost',0))//100
            if relics.get('guard_spirit'):amount=amount*(100+3*self.guard_spirits().get(source,0))//100
            spec=getattr(self.enemy,'enemy_profiles',{}).get(target)
            if spec and not self.s.get('boss_states'):amount=amount*(100-spec.get('armour_percent',0))//100
            if target=='enemy1' and profile.get('guard_threshold') and self.s.get('boss_states'):
                # All direct hits of this command share a single allowance. Calculate
                # the delta of cumulative damage to avoid extra rounding per proc.
                # Poison and other series DoTs already have independent caps.
                from boss_pressure import guarded_total,ub_retaliation_percent
                if profile.get('counter_enrage'):
                    amount=amount*ub_retaliation_percent(profile,self.s['turn_number'],getattr(self,'volley_kind',None))//100
                threshold=profile['guard_threshold']
                if opening and getattr(self,'volley_kind',None)=='ub':
                    threshold*=2
                cap=max(1,unit['max_hp']*threshold//100)
                excess=profile['guard_excess']
                before=getattr(self,'_guard_input',0)
                self._guard_input=before+amount
                amount=guarded_total(self._guard_input,cap,excess)-guarded_total(before,cap,excess)
            elif profile.get('soft_cap_percent'):
                cap=max(1,unit['max_hp']*profile['soft_cap_percent']//100)
                if amount>cap:amount=cap+(amount-cap)//4
            if (target=='enemy1' and amount>0 and profile.get('frost_core_percent')
                    and not getattr(self,'_frost_core_spent',False)):
                bonus=self.enemy.open_frost_core(self.s['turn_number'])
                if bonus:
                    self._frost_core_spent=True
                    self.note('FROST_CORE_HIT',source=source,damage=bonus)
                    amount+=bonus
        return super().damage(source,target,amount,depth)

    def deck_patch(self, action=None, instance=None):
        # No legacy energy, hand zones or POS actions in this version.
        self.s['energy'] = 0

    def play_inputs(self):
        p = self.c['payload']
        parts = p['card_instance_id'].split('.')
        if len(parts) != 3 or parts[0] != 'volley' or parts[1] not in ('normal','ub') or parts[2] not in '01234' or len(parts[2]) != 1:
            raise CandidateRejected('INVALID_VOLLEY')
        actor = self.units.get(p['actor_id'])
        if not actor or actor['side'] != 'PLAYER' or actor['hp'] <= 0:
            raise CandidateRejected('ACTOR_INVALID')
        base = self.enemy.volley_attacks[actor['unit_id']]
        action = support.Action('volley.' + parts[1], 'ENEMY', 1, (support.Effect(0,'DAMAGE',base),))
        self.targets(action, actor, p['target_ids'])
        self.volley_kind, self.volley_correct = parts[1], int(parts[2])
        return actor, None, action

    def root_effects(self, source, action, targets):
        if self.units[source]['side'] != 'PLAYER':
            return super().root_effects(source, action, targets)
        relics=getattr(self.enemy,'labyrinth_effects',{})
        dealt=0
        for target in targets:
            base = effect_amount(action.action_id,'DAMAGE',action.effects[0].amount,
                                 self.units[target],self.s,self.enemy.marked,self.enemy.opening)
            amount = damage_amount(base,self.volley_correct,self.volley_kind,self.enemy.ub_percent)
            if self.volley_kind=='ub':amount=growth_amount(self.enemy,amount,getattr(self.enemy,'skill_levels',{}).get(source,{}).get('ub',1))
            if self.volley_kind=='normal':amount=amount*(10000+relics.get('normal',0)*100+relics.get('money_normal_bp',0))//10000
            amount=amount*(100+relics.get('damage_boost',0))//100
            if relics.get('build_version')=='series-actions-v2':
                points=relics.get('series_points',{});crit=points.get('critical',0);strength=points.get('strength',0);accel=points.get('acceleration',0)
                if crit>=4 and self.volley_correct==4:
                    pct=crit*(15 if crit>=9 else 10);amount=amount*(100+pct)//100
                    self.note('LABYRINTH_RELIC_TRIGGER',effect='critical',amount=pct,unit_id=source,source='series')
                field=sum(pct for threshold,turn,pct in ((4,2,30),(9,4,50),(15,6,70)) if strength>=threshold and self.s['turn_number']>=turn)
                amount=amount*(100+field)//100
                if accel>=15 and self.volley_kind=='ub' and self.s['turn_number']>=3:amount*=2
            if target=='enemy1' and hasattr(self.enemy,'authored_rules') and self.enemy.authored_rules():
                turn=self.s['turn_number']
                boost=self.enemy.modifier('break',turn,self.authored_turn)
                armour=min(90,self.enemy.modifier('armour',turn,self.authored_turn))
                amount=amount*(100+boost)*(100-armour)//10000
            before=self.units[target]['hp']
            self.effect(source,target,support.Effect(0,'DAMAGE',amount))
            additional=amount*relics.get('additional_damage',0)//100
            if additional and self.units[target]['hp']>0:
                self.effect(source,target,support.Effect(4,'DAMAGE',additional))
                self.note('LABYRINTH_RELIC_TRIGGER',effect='additional_damage',amount=additional,unit_id=target,source='series')
            if relics.get('build_version')=='series-actions-v2' and relics.get('series_points',{}).get('acceleration',0)>=4 and self.volley_kind=='normal' and self.units[target]['hp']>0:
                self.effect(source,target,support.Effect(5,'DAMAGE',amount*30//100))
                self.note('LABYRINTH_RELIC_TRIGGER',effect='acceleration_echo',amount=amount*30//100,unit_id=target,source='series')
            dealt+=max(0,before-self.units[target]['hp'])
        if getattr(self.enemy,'character_skills',None)=='learning-skills-v1':
            from character_skills import skill
            actor=self.units[source]
            definitions=getattr(self.enemy,'managed_characters',{})
            move=skill(actor['definition_id'],self.s['turn_number'],definitions)
            # UB preserves the original double damage and adds the role's support identity.
            if self.volley_kind=='ub':
                from character_skills import PROFILES
                profile=PROFILES.get(actor['definition_id'])
                move=dict(effect=profile[2]) if profile else None
            if move:
                base=self.enemy.volley_attacks[source]
                amount=max(1,damage_amount(base,self.volley_correct)//2)
                definition=definitions.get(actor['definition_id'])
                if definition:
                    amount=max(1,amount*definition['skill_power']//100)
                skill_key='ub' if self.volley_kind=='ub' else 'skill'+str(move['step'])
                amount=growth_amount(self.enemy,amount,getattr(self.enemy,'skill_levels',{}).get(source,{}).get(skill_key,1))
                unique=getattr(self.enemy,'unique_skills',{}).get(source)
                if unique and self.volley_kind=='normal' and move.get('step')==1:
                    before_unique=amount
                    amount=amount*(100+unique['bonus_percent'])//100
                    self.note('UNIQUE_SKILL_ENHANCED',unit_id=source,name=unique['name'],
                              effect=unique['effect'],bonus_percent=unique['bonus_percent'],
                              before=before_unique,after=amount,version=unique['version'])
                allies=[u for u in self.units.values() if u['side']=='PLAYER' and u['hp']>0]
                kind=move['effect']
                if kind in ('heal','self_heal'):
                    amount=amount*(100+relics.get('healing',0))//100
                    recipients=allies if self.volley_kind=='ub' and kind=='heal' else [actor if kind=='self_heal' else min(allies,key=lambda u:u['hp']/u['max_hp'])]
                    for u in recipients:self.effect(source,u['unit_id'],support.Effect(1,'HEAL',amount))
                elif kind in ('party_shield','self_shield'):
                    for u in (allies if kind=='party_shield' else [actor]):
                        cap=self.rules.shield_cap
                        grant=amount if cap is None else max(0,min(amount,cap-u['shield']))
                        if grant:self.effect(source,u['unit_id'],support.Effect(1,'SHIELD',grant))
                elif self.volley_kind!='ub':
                    for target in targets:self.effect(source,target,support.Effect(1,'DAMAGE',amount))
        if relics and self.units[source]['hp']>0:
            heal=dealt*relics.get('lifesteal',0)//100 if self.volley_kind=='normal' else 0
            if heal:
                self.effect(source,source,support.Effect(2,'HEAL',heal))
                self.note('LABYRINTH_RELIC_TRIGGER',effect='lifesteal',amount=heal,unit_id=source,source='relic')
            shield=self.enemy.volley_attacks[source]*relics.get('shield',0)//100
            if self.rules.shield_cap is not None:shield=min(shield,max(0,self.rules.shield_cap-self.units[source]['shield']))
            if shield:
                self.effect(source,source,support.Effect(3,'SHIELD',shield))
                self.note('LABYRINTH_RELIC_TRIGGER',effect='shield',amount=shield,unit_id=source,source='relic')
        self.series_dots(source,relics)
        companion=getattr(self.enemy,'companion',None)
        if companion and self.volley_kind=='normal' and not any(
                step['kind']=='PAPER_LANTERN' for trace in self.enemy.core.resolution_traces() for step in trace.value['steps']):
            front=min((u for u in self.units.values() if u['side']=='PLAYER' and u['hp']>0),key=lambda unit:unit['slot'],default=None)
            if front:
                cap=self.rules.shield_cap
                grant=companion['shield'] if cap is None else max(0,min(companion['shield'],cap-front['shield']))
                self.note('PAPER_LANTERN',actor_id=source,target_unit_id=front['unit_id'],amount=grant)
                if grant:self.effect(source,front['unit_id'],support.Effect(6,'SHIELD',grant))
        self.drain()
        profile=getattr(self.enemy,'profile',{})
        if (profile.get('recoil') and self.s.get('boss_states')
                and self.units['enemy1']['hp']>0 and self.units[source]['hp']>0):
            # Settle after support and relics, before the phase change. A lethal
            # command never retaliates. A queued command uses its actual window.
            from boss_pressure import recoil_amount
            raw=recoil_amount(profile,getattr(self,'_guard_input',0),self.units[source]['max_hp'],
                              self.volley_kind,getattr(self.enemy,'opening',False))
            if raw:
                self.note('DAWN_RECOIL',target_unit_id=source,base=raw)
                self.effect('enemy1',source,support.Effect(7,'DAMAGE',raw))
                self.drain()

class VolleyTactics(VolleyActions, NormalTactics):
    pass

class VolleyBossTactics(VolleyActions, BossTactics):
    pass
