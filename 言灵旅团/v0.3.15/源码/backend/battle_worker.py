"""Isolated combat process. P14/P15 and the P16 normal-enemy planner stay in their own import tree."""
import argparse
from copy import deepcopy
from asset_server import asset_route
from blade_growth import BLADE, EDGE_EFFECT, VERSION, edge_damage
from dataclasses import replace
import json
from pathlib import Path
import secrets
import sqlite3
import sys
import threading
from http.server import ThreadingHTTPServer
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "s03"))
from run_game import GameHandler


def combat_stat(m, key):
    """5 维口径兼容读取（5.1b 数据通路，不改变现有战斗数值）。

    投影层若输出 atk_phys/atk_magic/def_phys/def_magic，则按物魔合计取攻防；
    旧档只有 attack/defense 时原样回退。当前投影仍是 3 维，故战斗平衡零变化，
    也不编造任何属性字段。
    """
    s = m['stats']
    if key == 'attack' and ('atk_phys' in s or 'atk_magic' in s):
        return s.get('atk_phys', 0) + s.get('atk_magic', 0)
    if key == 'defense' and ('def_phys' in s or 'def_magic' in s):
        return s.get('def_phys', 0) + s.get('def_magic', 0)
    return s[key]
from training_fixture import GameFixture
from native_fixture import support
from enemy_ai import bundled_catalog, publish_intent
from enemy_ai.p14_adapter import P14SingleSlotAdapter
from enemy_ai.types import CONTENT_VERSION
from upstream.P16.examples.fixture_inputs import context as behavior_context


class EncounterEnemy:
    """The normal enemy has one rotating attack. Its last target comes from committed events."""
    def __init__(self):
        self.catalog = bundled_catalog()
        self.slot = -1
        self.ticket = None

    def preview(self, snapshot):
        behavior = behavior_context(snapshot, last_successful_single_target_slot=self.slot,
                                    enemy_slot=snapshot.value["turn_number"])
        offer = publish_intent(snapshot, behavior, self.catalog)
        self.ticket = P14SingleSlotAdapter(self.catalog, behavior, offer.announcement,
                            rejection_type=support.CandidateRejected, scope="ONE_SLOT_CONTRACT_TEST_ONLY")
        return offer.view.value["action"]

    def propose(self, snapshot):
        if self.ticket is None:
            raise support.CandidateRejected("NO_COMMITTED_TURN_WINDOW")
        return self.ticket.propose(snapshot)


class Encounter(GameFixture):
    def __init__(self, admission, directory):
        self.lock = threading.RLock()
        self.directory = directory
        self.admission = admission
        party = deepcopy(admission["party"])
        from equipment_system import apply
        apply(party)
        # D01 属性克制（原创设计，开关 affinity_enabled 控制）。
        # 开关为 0 时 party 不带 affinity 字段，下面两个字典恒为空，
        # 后续所有倍率分支都不进入，伤害数值与现网逐字节一致。
        self.affinity_made={};self.affinity_taken={}
        affinity=party.get('affinity') or {}
        enemy_affinity=affinity.get('enemy')
        affinity_characters=affinity.get('characters') or {}
        if enemy_affinity:
            from equipment_system import affinity_modifier
            for member in party.get('members',[]):
                own=affinity_characters.get(member.get('character_id'))
                if not own:continue
                modifier=affinity_modifier(own,enemy_affinity)
                self.affinity_made[member['unit_id']]=int(round(modifier[0]*100))
                self.affinity_taken[member['unit_id']]=int(round(modifier[1]*100))
        if party.get('labyrinth_stat_version')=='after-equipment-v1':
            multipliers=party['labyrinth_stat_percent']
            for member in party['members']:
                for stat in ('max_hp','attack'):
                    factor=multipliers[stat]
                    member['stats'][stat]=max(1,member['stats'][stat]*factor//100)
                    if stat=='attack':
                        # 5 维键同步缩放，保持 combat_stat 合计与 attack 一致；0 值不放大。
                        for k in ('atk_phys','atk_magic'):
                            if member['stats'].get(k,0)>0:
                                member['stats'][k]=max(1,member['stats'][k]*factor//100)
        self.catalog = json.loads(support.CATALOG_PATH.read_text(encoding="utf-8"))
        catalog = None
        if party.get("signature_growth_version") == VERSION:
            blade = next((m for m in party["members"] if m["character_id"] == BLADE),None)
            effect = next(e for e in self.catalog["effects"] if e["effect_id"] == EDGE_EFFECT)
            if blade is not None:effect["amount"] = edge_damage(combat_stat(blade, "attack"))
            catalog = support.compile_p03(json.dumps(self.catalog).encode(), content_version=CONTENT_VERSION, mode="isolated")
        expanded=party.get('roster_version')=='seven-v1'
        if expanded:
            for letter in 'EFGH':
                definition=deepcopy(self.catalog['fixture_only_character_slots'][0])
                definition.update(character_id='MOCK_P03_CHAR_'+letter,signature_card_id='MOCK_P03_CARD_MEMBER_'+letter)
                self.catalog['fixture_only_character_slots'].append(definition)
                card=deepcopy(next(c for c in self.catalog['cards'] if c['card_id']=='MOCK_P03_CARD_A_EDGE'))
                card.update(card_id=definition['signature_card_id'],owner_character_id=definition['character_id'])
                self.catalog['cards'].append(card)
            catalog=support.compile_p03(json.dumps(self.catalog).encode(),content_version=CONTENT_VERSION,mode='isolated')
        if party.get("managed_characters"):
            from managed_gameplay import configure_combat_catalog
            configure_combat_catalog(self.catalog,party["managed_characters"])
            catalog=support.compile_p03(json.dumps(self.catalog).encode(),content_version=CONTENT_VERSION,mode="isolated")
        self.context, self.recipe = support.inputs(catalog=catalog,battle_id=admission["battle_id"],
                                                  policy_changes={"content_version": CONTENT_VERSION})
        if catalog is not None:
            self.recipe = support.recipe_from_p03(json.dumps(self.catalog).encode(), support.RECIPE_PATH.read_bytes(),
                                                  common_owner_slots=tuple(card.owner_slot for card in self.recipe.common), mode="isolated")
        if expanded:
            from deck_runtime.builder import CommonCard
            count=len(party['members'])
            self.recipe=replace(self.recipe,common=tuple(CommonCard(c.card_id,c.owner_slot%count) for c in self.recipe.common))
        members = [{**{k:m[k] for k in ("unit_id","slot")}, "character_id":m["p03_link"]["character_id"],
                    **{k:m["stats"][k] for k in ("max_hp","attack","defense")}} for m in party["members"]]
        self.context = replace(self.context, party=support.message("PartySnapshot",
                               party_id=party["party_id"], revision=party["revision"],
                               content_version=CONTENT_VERSION, members=members))
        self.foe = EncounterEnemy()
        profile=party.get("encounter",{})
        if profile:
            catalog=self.foe.catalog
            spec=catalog.spec.value
            entry=next(row for row in spec["enemies"] if row["enemy_id"]==admission["enemy_id"])
            entry.update(max_hp=profile["hp"],display_name=profile["enemy"])
            self.foe.catalog=type(catalog).from_bytes(json.dumps(spec).encode(),catalog.graph.raw)
        enemy = self.foe.catalog.enemy(admission["enemy_id"])
        boss = enemy["tier"] == "BOSS"
        group=party.get('enemy_group_version')=='labyrinth-group-v1' and not boss
        if group:
            from labyrinth_group import LabyrinthEnemyGroup
            self.foe=LabyrinthEnemyGroup(self.foe.catalog)
            self.foe.authored_waves=profile.get("authored_waves",[])
        if boss:
            from candidate_boss_core import BattleCore
            from boss_transaction import BossEnemy
            self.foe = BossEnemy(self.foe.catalog)
        elif enemy["tier"] != "NORMAL":
            raise ValueError("BOSS_PHASE_COMMIT_UNBOUND")
        self.tactics = party.get("chapter_tactics") == "chapter-one-v1"
        if self.tactics:
            from candidate_boss_core import BattleCore
            from chapter_tactics import NormalTactics, BossTactics
            self.foe.transaction_type = BossTactics if boss else NormalTactics
            if party.get('study_mode') == 'volley-v3':
                from volley_tactics import VolleyTactics, VolleyBossTactics, UB_PERCENT
                self.foe.transaction_type = VolleyBossTactics if boss else VolleyTactics
                if not boss and profile.get('sentry'):
                    from sentry_tactics import SentryTactics
                    self.foe.transaction_type=SentryTactics
                    self.foe.sentry=profile['sentry']
                if group:
                    from labyrinth_group import LabyrinthGroupRound
                    class GroupVolley(LabyrinthGroupRound,VolleyTactics):pass
                    self.foe.transaction_type=GroupVolley
                self.foe.volley_attacks = {m['unit_id']:self.scaled_attack(combat_stat(m, 'attack'), m['unit_id']) for m in party['members']}
                self.foe.ub_percent = party.get('ub_percent', UB_PERCENT)
                self.foe.character_skills = party.get('character_skills')
                self.foe.skill_growth_version = party.get('skill_growth_version')
                from character_skills import UNIQUE_VERSION,unique_skill
                self.foe.unique_skills = ({m['unit_id']:unique_skill(m['p03_link']['character_id'],
                    party.get('equipment_growth',{}).get(m['character_id'],{}).get('unique'))
                    for m in party['members']} if party.get('unique_skill_version')==UNIQUE_VERSION else {})
                self.foe.skill_levels = {m['unit_id']:party.get('equipment_growth',{}).get(m['character_id'],{}).get('skills',{}) for m in party['members']}
                self.foe.defenses = {m['unit_id']:combat_stat(m, 'defense') for m in party['members']} if party.get('equipment_defense_version')=='mitigation-v1' else {}
                # 承受伤害倍率按目标分别作用：同一次敌方攻击命中不同属性的队员时倍率不同，
                # 因此在伤害结算处逐目标相乘，而不是在防御值上做整体缩放。
                self.foe.affinity_taken = dict(self.affinity_taken)
                self.foe.labyrinth_effects = party.get('labyrinth_effects',{})
                self.foe.companion=party.get('companion')
                self.foe.managed_characters=party.get('managed_characters',{})
            if party.get('study_mode') in ('queue-v1','swipe-v1','hand-v2'):
                self.foe.study_energy = 1 if party['study_mode']=='swipe-v1' else 2
                from study_tactics import StudyTactics, StudyBossTactics
                self.foe.transaction_type = StudyBossTactics if boss else StudyTactics
            self.foe.marked = ()
            self.foe.opening = False
            self.foe.opening_threat_only = party.get("normal_pressure") == "opening-v1"
        if boss:self.foe.profile=profile
        self.foe.enemy_profiles={e['id']:e for e in profile.get('enemies',[])}
        self.skill = self.foe.catalog.skill(enemy["states"][0]["skill_id"])
        self.enemy_name = profile.get("enemy",enemy["display_name"])
        raw = support.snapshot(self.context, self.recipe, ready=False, seed=admission["seed"],
                               enemy_hp=profile.get("hp",enemy["max_hp"])).value
        raw["units"][-1].update(definition_id=enemy["enemy_id"],shield=enemy["initial_shield"])
        if group:
            first=raw['units'][-1];total=first['max_hp'];count=len(self.foe.authored_waves[0] if self.foe.authored_waves else profile.get('enemies',[])) or 3
            first.update(max_hp=max(1,total//count),hp=max(1,total//count))
            for index in range(1,count):
                unit=deepcopy(first);hp=max(1,total//count+(total%count if index==count-1 else 0))
                unit.update(unit_id='enemy'+str(index+1),slot=index,max_hp=hp,hp=hp)
                raw['units'].append(unit)
            if profile.get('fixed_stats'):
                for unit in raw['units']:
                    if unit['side']=='ENEMY':
                        spec=self.foe.enemy_profiles[unit['unit_id']]
                        unit.update(max_hp=spec['max_hp'],hp=spec['hp'])
        if boss and profile.get("pressure_version") in ("boss-pressure-v1","boss-pressure-v2","boss-pressure-v3") and "initial_hp" in profile:
            raw["units"][-1]["hp"]=max(1,min(profile["hp"],profile["initial_hp"]))
        if boss:
            raw["boss_states"] = [dict(unit_id="enemy1", current_phase_id="MOCK_P06_PHASE_"+str(profile.get("initial_phase",1)), proposed_phase_ids=[])]
        rules = replace(support.rules_for(self.context), skills=(support.Action(self.skill["skill_id"],
                        "PLAYER",1,(support.Effect(0,"DAMAGE",self.skill["base_amount_per_hit"] * (2 if self.tactics and not boss and not self.foe.opening_threat_only else 1)),)),))
        if group:
            amount=max(1,self.skill['base_amount_per_hit']*2//3)
            rules=replace(rules,skills=(support.Action(self.skill['skill_id'],'PLAYER',1,(support.Effect(0,'DAMAGE',amount),)),))
            self.foe.group_damage=amount
        self.foe.studio_motion = party.get("studio_motion", {})
        if self.foe.studio_motion and party.get("study_mode") == "volley-v3":
            from motion_combat import MotionEffects, status_rules
            class StudioTransaction(MotionEffects, self.foe.transaction_type):
                pass
            self.foe.transaction_type = StudioTransaction
            rules = replace(rules, statuses=rules.statuses + tuple(status_rules(self.foe)))
        self.tick_amounts = {dot.status_id:dot.amount for dot in rules.statuses}
        self.planner = support.DeckPlanner(self.context)
        adapter = support.P14DeckAdapter(self.planner,rules,rejection_type=support.CandidateRejected)
        self.core = (BattleCore if boss or self.tactics else support.BattleCore)(support.message("BattleState",snapshot=raw,accepted_commands=[]),
                                      rules,stage_id=admission["stage_id"],profile_scope=admission["profile_scope"],
                                      deck_planner=adapter,enemy_planner=self.foe)
        self.foe.core = self.core
        self.contributing_roles = set()
        self.history = []
        self.user_submissions = []
        self._system("SYSTEM_START")
        self.cards = {c["card_id"]:c for c in self.catalog["cards"]}
        self.effects = {e["effect_id"]:e for e in self.catalog["effects"]}
        self.journal = sqlite3.connect(directory / "battle-inputs.sqlite", check_same_thread=False)
        self.journal.execute("PRAGMA synchronous=FULL")
        self.journal.execute("CREATE TABLE IF NOT EXISTS inputs (step INTEGER PRIMARY KEY, payload TEXT NOT NULL)")
        for (payload,) in self.journal.execute("SELECT payload FROM inputs ORDER BY rowid"):
            self._run(json.loads(payload))

    def scaled_attack(self,base,unit_id):
        """造成伤害倍率（affinity_modifier 的第 0 项，按百分比整数缩放）。
        开关关闭时 pct 为空，原值返回，数值路径与现网完全一致。"""
        pct=self.affinity_made.get(unit_id)
        if not pct:return base
        return max(1,(base*pct+50)//100)

    def _run(self, command):
        snap = self.core.snapshot(self.context.battle_id)
        if snap.value["phase"] == "PLAYER_READY" and (self.tactics or command.get("kind") == "END_TURN"):
            intent = self.foe.preview(snap)
            self.foe.marked = intent["target_ids"] if intent["base_amount_per_hit"] else ()
            self.foe.opening = intent["kind"] == "ENTRY_WAIT"
        before = len(self.history)
        reply = super().submit(command)
        slots = {u["unit_id"]:u["slot"] for u in snap.value["units"]}
        roles = {u["unit_id"]: u["definition_id"] for u in snap.value["units"] if u["side"] == "PLAYER"}
        for row in self.history[before:]:
            actor = row["command"]["payload"].get("actor_id")
            role = roles.get(actor) if row["command"]["kind"] == "PLAY_CARD" else None
            for event in (row["reply"].get("commit") or {}).get("events", []):
                data = event["data"]
                kind = event["event_type"]
                if role == "MOCK_P03_CHAR_B" and kind == "SHIELD_CHANGED" and data.get("delta", 0) > 0:
                    self.contributing_roles.add(role)
                if actor and data.get("source_unit_id") == actor:
                    if role == "MOCK_P03_CHAR_A" and kind == "DAMAGE_APPLIED" and data.get("hp_loss", 0) > 0:
                        self.contributing_roles.add(role)
                    if role == "MOCK_P03_CHAR_C" and kind == "HEAL_APPLIED" and data.get("amount", 0) > 0:
                        self.contributing_roles.add(role)
                if event["event_type"]=="DAMAGE_APPLIED" and str(data.get("source_unit_id","")).startswith("enemy"):
                    self.foe.slot = slots[data["target_unit_id"]]
        return reply

    def recap(self):
        snapshot = self.core.snapshot(self.context.battle_id).value
        heroes = {u["unit_id"]:u for u in snapshot["units"] if u["side"]=="PLAYER"}
        enemies = {u['unit_id']:u for u in snapshot['units'] if u['side']=='ENEMY'}
        finishing = None
        trained_edge = None
        instances = {c["instance_id"]:c["card_id"] for c in snapshot["card_instances"]}
        blade = next((m for m in self.admission["party"]["members"] if m["character_id"]==BLADE),None)
        for row in self.history:
            played = instances.get(row["command"]["payload"].get("card_instance_id"))
            for event in (row["reply"].get("commit") or {}).get("events", []):
                data = event["data"]
                if (blade is not None and event["event_type"]=="DAMAGE_APPLIED" and played=="MOCK_P03_CARD_A_EDGE"
                        and data["source_unit_id"]==blade["unit_id"] and self.admission["party"].get("signature_growth_version")==VERSION
                        and combat_stat(blade, "attack")>17):
                    trained_edge={"base":edge_damage(combat_stat(blade, "attack")),"attack":combat_stat(blade, "attack"),"loss":data["hp_loss"],"seq":event["seq"]}
                if event["event_type"]=="DAMAGE_APPLIED" and data["source_unit_id"] in heroes and data["target_unit_id"] in enemies and data["hp_after"]==0:
                    finishing = {"actor":heroes[data["source_unit_id"]]["definition_id"],"loss":data["hp_loss"],"seq":event["seq"]}
        last_hits=[]
        if snapshot['outcome']=='LOSS':
            traces={t.value['revision']:t.value['steps'] for t in self.core.resolution_traces()}
            for batch in self.core.committed_batches():
                terminal=batch.value
                turn=next((e['data']['turn_number'] for e in terminal['events'] if e['event_type']=='TURN_ENDED'),terminal['snapshot']['turn_number'])
                if turn!=snapshot['turn_number']:continue
                trace=traces.get(terminal['snapshot']['revision'],[])
                attacks=[t for t in trace if t['kind']=='ENEMY_ACTION_STARTED']
                pure_attack=len(attacks)==1 and not any(t['kind'] in ('STATUS_TICKED','REACTION_STARTED') for t in trace)
                for event in terminal['events']:
                    d=event['data']
                    if event['event_type']!='DAMAGE_APPLIED' or d['target_unit_id'] not in heroes:continue
                    source=None
                    group_actor=next((a for a in attacks if a['actor_id']==d['source_unit_id']),None)
                    if self.admission['party'].get('enemy_group_version')=='labyrinth-group-v1' and group_actor:
                        source=self.enemy_name+' '+str(enemies[d['source_unit_id']]['slot']+1)+' · '+self.foe.catalog.skill(group_actor['skill_id'])['display_name']
                    elif pure_attack and d['source_unit_id']==attacks[0]['actor_id']:
                        source=self.enemy_name+' · '+self.foe.catalog.skill(attacks[0]['skill_id'])['display_name']
                    elif any(t['kind']=='STATUS_TICKED' for t in trace) and not attacks and not any(t['kind']=='REACTION_STARTED' for t in trace):
                        source='持续状态'
                    last_hits.append(dict(target=heroes[d['target_unit_id']]['definition_id'],loss=d['hp_loss'],shield=d['absorbed'],hp=d['hp_after'],source=source,seq=event['seq']))
        return {"departure_training":self.admission["party"].get("training_at_departure", []),
                "last_hits":last_hits,"turn":snapshot["turn_number"],"survivors":[u["definition_id"] for u in heroes.values() if u["hp"]>0],"finishing":finishing,"trained_edge":trained_edge}
    
    def submit(self, raw):
        with self.lock:
            command = support.checked(raw,"BattleCommand").value
            if command["kind"] not in ("PLAY_CARD","END_TURN"):
                raise ValueError("USER_COMMAND_ONLY")
            payload = json.dumps(command, sort_keys=True, separators=(",",":"))
            with self.journal:
                self.journal.execute("INSERT INTO inputs(payload) VALUES(?)",(payload,))
            return self._run(command)

    def read(self):
        with self.lock:
            frame = super().read()
            frame["tick_amounts"] = self.tick_amounts
            frame["contributing_roles"] = sorted(self.contributing_roles)
            frame["departure_growth"] = self.admission["party"].get("training_at_departure",[])
            frame["first_defense_lesson"] = bool(self.admission["party"].get("first_lesson") and
                frame["snapshot"]["turn_number"]==1 and not self.user_submissions)
            if frame["context"]["intents"]:
                action = self.foe.preview(self.core.snapshot(self.context.battle_id))
                skill = self.foe.catalog.skill(action["skill_id"])
                frame["context"]["intents"][0].update(target_ids=action["target_ids"],label=skill["display_name"],
                    base_amount=action["base_amount_per_hit"],skill_id=action["skill_id"],action_kind=action["kind"],
                    provenance="P16_PREVIEW_CANDIDATE_ONLY")
                living_enemies=sorted((u for u in frame['snapshot']['units'] if u['side']=='ENEMY' and u['hp']>0),key=lambda u:u['slot'])
                if living_enemies:frame['context']['intents'][0]['actor_id']=living_enemies[0]['unit_id']
                intent = frame["context"]["intents"][0]
                intent["hit_count"] = action["hit_count"]
                boss_states=frame['snapshot']['boss_states']
                dawn_label=None
                if boss_states:
                    from dawn_encounters import boss_intent
                    dawn_label=boss_intent(self.admission['party'].get('encounter',{}),action,
                                           int(boss_states[0]['current_phase_id'][-1]))
                if dawn_label:
                    intent["label"]=dawn_label
                elif action["kind"]=="CHARGE":
                    intent["label"] += " · 本回合蓄势，下次敌方行动释放 · 每段基础伤害 "+str(action["future_release_base_amount"])
                if self.tactics and not frame["snapshot"]["boss_states"] and (not self.foe.opening_threat_only or frame["snapshot"]["turn_number"]==1):
                    intent["base_amount"] *= 2
                if self.tactics and boss_states and not dawn_label:
                    phase=frame["snapshot"]["boss_states"][0]["current_phase_id"]
                    if phase.endswith("_1"):
                        intent["label"] += " · "+("封印护层：本回合每次攻击少造成 2 点伤害" if frame["snapshot"]["turn_number"]%2 else "封印敞开：本回合攻击按原伤害结算")
                    elif phase.endswith("_2"):
                        intent["label"] += " · "+("裂解窗口：本回合每次攻击伤害 +2，回合结束关闭" if action["kind"]=="ENTRY_WAIT" else "裂解窗口已关闭，留意下一次攻击")
                    else:
                        intent["label"] += " · 终章：依照点名保护队员，或抢先击破"
                if self.tactics:
                    from chapter_tactics import CONDITIONS, effect_amount, signature_bonus
                    snapshot = frame["snapshot"]
                    instances = {x["instance_id"]:x["card_id"] for x in snapshot["card_instances"]}
                    units = {x["unit_id"]:x for x in snapshot["units"]}
                    for view in frame["context"]["cards"]:
                        view["name"] = view["name"].removeprefix("试验·")
                        card_id = instances[view["instance_id"]]
                        view["name"] = {"MOCK_P03_CARD_A_EDGE":"断句","MOCK_P03_CARD_B_WALL":"封缄","MOCK_P03_CARD_C_MEND":"续文"}.get(card_id,view["name"])
                        spec = self.cards[card_id]
                        effect = self.effects[spec["effect_ids"][0]]
                        kind = effect["effect_code"]
                        if kind not in ("DAMAGE","SHIELD","HEAL"):
                            continue
                        base = effect["amount"]
                        if card_id in CONDITIONS:
                            view["description"] += " · "+CONDITIONS[card_id]
                        for group in view["allowed_target_sets"]:
                            if len(group)!=1:continue
                            target=units[group[0]]
                            amount=effect_amount(card_id,kind,base,target,snapshot,
                                intent["target_ids"] if intent["base_amount"] else (),action["kind"]=="ENTRY_WAIT")
                            if kind=="HEAL":amount=min(amount,target["max_hp"]-target["hp"])
                            if kind=="DAMAGE":amount=min(target["hp"],max(0,amount-target["shield"]))
                            if kind=="DAMAGE" and snapshot["boss_states"] and snapshot["boss_states"][0]["current_phase_id"].endswith("_1") and 30*target["max_hp"] < 100*(target["hp"]-amount) <= 60*target["max_hp"]:
                                view["fracture_after_cost"]=snapshot["energy"]-view["cost"]
                            marked=intent["target_ids"] if intent["base_amount"] else ()
                            view.setdefault("target_effects",[]).append({"target_id":group[0],"kind":kind,"effective":amount,"conditional_bonus":signature_bonus(card_id,target,marked)})
                            label="敌方" if target["side"]=="ENEMY" else str(target["slot"]+1)+"号位"
                            view["description"]+=" · "+label+{"DAMAGE":"扣血","HEAL":"回血","SHIELD":"得盾"}[kind]+str(amount)
            instances={c['instance_id']:c['card_id'] for c in frame['snapshot']['card_instances']}
            for view in frame['context']['cards']:
                spec=self.cards[instances[view['instance_id']]]
                effect=self.effects[spec['effect_ids'][0]]
                if effect['effect_code']=='STATUS':
                    view['description']=f"敌回合开始：灼伤 {effect['amount']} 点 · 对敌施加灼印，持续 {effect['remaining_owner_turns']} 次，护盾可抵挡；生效期间不能重复施加"
            for u in frame["context"]["unit_labels"]:
                if u["unit_id"].startswith('enemy'):
                    u["name"]=self.foe.enemy_profiles.get(u['unit_id'],{}).get('name',self.enemy_name+(' '+u['unit_id'].removeprefix('enemy') if hasattr(self.foe,'previews') else ''))
            if hasattr(self.foe,'previews') and frame['snapshot']['outcome']=='ONGOING':
                frame['context']['intents']=self.foe.previews(self.core.snapshot(self.context.battle_id))
                for intent in frame['context']['intents']:intent['base_amount']=self.foe.group_damage
                if self.foe.enemy_profiles:
                    from dawn_encounters import attack_amount
                    for intent in frame['context']['intents']:
                        spec=self.foe.enemy_profiles[intent['actor_id']]
                        intent['label']=spec['name']+' · '+spec['role']
                        units={u['unit_id']:u for u in frame['snapshot']['units']}
                        actor=units[intent['actor_id']]
                        target=units.get(next(iter(intent.get('target_ids',[])),''),{})
                        intent['base_amount']=attack_amount(spec,frame['snapshot']['turn_number'],actor['hp'],actor['max_hp'],target.get('hp'),target.get('max_hp'))
            return frame


class WorkerHandler(GameHandler):
    def do_GET(self):
        if urlsplit(self.path).path.startswith("/assets/"):
            if not self.trusted_request():return
            asset_route(self,urlsplit(self.path).path)
            return
        if urlsplit(self.path).path == "/internal/result":
            if not self.trusted_request(): return
            if not secrets.compare_digest(self.headers.get("X-Result-Key",""), self.server.result_key):
                return self.send(403,{"code":"INTERNAL_ONLY"})
            fx=self.server.fixture
            with fx.lock:
                result=fx.core.result()
                return self.send(200,{"snapshot":fx.core.snapshot(fx.context.battle_id).value,
                                      "result":result.value if result else None,
                                      "recap":fx.recap() if result else None})
        return super().do_GET()


if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("directory",type=Path)
    args=ap.parse_args()
    control=json.loads(sys.stdin.readline())
    with ThreadingHTTPServer(("127.0.0.1",0),WorkerHandler) as server:
        server.fixture=Encounter(control["admission"],args.directory)
        server.token=secrets.token_urlsafe(32)
        server.result_key=control["secret"]
        print(json.dumps({"url":f"http://127.0.0.1:{server.server_port}"}),flush=True)
        server.serve_forever()




