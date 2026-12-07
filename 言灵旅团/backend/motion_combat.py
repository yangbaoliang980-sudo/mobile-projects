"""Authoritative timeline steps, journalled by the existing battle worker."""
from upstream.P14.battle_core.model import Action, Dot, Effect
from upstream.P14.battle_core.ports import CandidateRejected
from motion_rules import EFFECTS, recipients
from ub_sequence import ROLE_EFFECTS


def status_id(actor, skill_index, event_index):
    return f"studio-dot.{actor}.{skill_index}.{event_index}"


def status_rules(foe):
    for actor, entry in foe.studio_motion.items():
        for skill_index, skill in enumerate(entry["skills"]):
            for event_index, event in enumerate(skill["events"]):
                if event["kind"] == "status":
                    yield Dot(status_id(actor, skill_index, event_index),
                              max(1, studio_base(foe, actor, skill) * event["value"] // 100), event["turns"])


def studio_base(foe, actor, skill):
    if actor != "enemy1":
        return foe.volley_attacks.get(actor, 1)
    return max(1, foe.profile.get("base_attack", 18) + foe.profile.get("bonus", 0))


class MotionEffects:
    def active_modifier(self, unit, effect):
        if not hasattr(self,"studio_modifier_cache"):
            self.studio_modifier_cache = {}
            turn = self.s["turn_number"]
            for trace in self.enemy.core.resolution_traces():
                for step in trace.value["steps"]:
                    if step["kind"]=="STUDIO_MODIFIER" and step["until"]>=turn:
                        address=(step["unit_id"],step["effect"])
                        self.studio_modifier_cache[address]=max(self.studio_modifier_cache.get(address,0),step["value"])
        return self.studio_modifier_cache.get((unit,effect),0)

    def damage(self, source, target, amount, depth=0):
        attacker=self.units.get(source)
        if attacker and attacker["side"]!=self.units[target]["side"]:
            if attacker["side"]=="ENEMY" and self.active_modifier(source,"knockup"):
                self.note("STUDIO_KNOCKUP_BLOCKED",unit_id=source,target=target,turn=self.s["turn_number"])
                return
            reduction = self.active_modifier(target,"break")
            if reduction:
                amount=amount*(100+reduction)//100
        return super().damage(source,target,amount,depth)

    def play_inputs(self):
        token = self.c["payload"]["card_instance_id"].split(".")
        if token[0] != "studio":
            return super().play_inputs()
        actor = self.units.get(self.c["payload"]["actor_id"])
        if not actor or not actor["hp"] or len(token) != 5 or not all(item.isdecimal() for item in token[1:]):
            raise CandidateRejected("INVALID_TIMELINE_STEP")
        skill_index, event_index, reviews, final = map(int, token[1:])
        entry = self.enemy.studio_motion.get(actor["unit_id"])
        if not entry or skill_index >= len(entry["skills"]) or reviews > 4 or final not in (0, 1):
            raise CandidateRejected("INVALID_TIMELINE_STEP")
        skill = entry["skills"][skill_index]
        if event_index >= len(skill["events"]) or skill["events"][event_index]["kind"] not in EFFECTS:
            raise CandidateRejected("INVALID_TIMELINE_STEP")
        self.motion_step = (skill, skill_index, event_index, reviews, bool(final))
        self.volley_kind = "ub" if skill["kind"] == "ub" else "normal"
        return actor, None, Action("studio-step", actor["side"], 1, ())

    def root_effects(self, source, action, targets):
        if not hasattr(self, "motion_step"):
            return super().root_effects(source, action, targets)
        skill, skill_index, event_index, reviews, final = self.motion_step
        row = skill["events"][event_index]
        kind = row["kind"]
        actor = self.units[source]
        amount = studio_base(self.enemy, source, skill)
        if actor["side"] == "PLAYER":
            from volley_tactics import damage_amount
            amount = damage_amount(amount, reviews)
        amount = amount * row["value"] // 100
        ids = recipients(self.units, source, row["target"])
        for target in ids:
            unit = self.units[target]
            if kind in ROLE_EFFECTS:
                if kind in ("break","knockup") and row["value"]:
                    self.note("STUDIO_MODIFIER",unit_id=target,effect=kind,value=row["value"],
                              until=self.s["turn_number"]+row["turns"]-1)
                self.note("STUDIO_ROLE_EFFECT",unit_id=target,effect=kind,value=row["value"],frame=row["frame"])
            elif kind == "strip":
                absorbed = min(unit["shield"], amount)
                unit["shield"] -= absorbed
                if absorbed:
                    self.emit("SHIELD_CHANGED", target_unit_id=target, delta=-absorbed, shield_after=unit["shield"])
            elif kind == "status":
                ident = status_id(source, skill_index, event_index)
                if all(s["status_id"] != ident for s in unit["statuses"]):
                    self.effect(source, target, Effect(event_index, "STATUS", status_id=ident))
            else:
                if kind == "shield" and self.rules.shield_cap is not None:
                    amount_for_target = min(amount, max(0, self.rules.shield_cap - unit["shield"]))
                else:
                    amount_for_target = amount
                self.effect(source, target, Effect(event_index, kind.upper(), amount_for_target))
        self.note("STUDIO_STEP", actor_id=source, round=self.s["turn_number"], skill=skill["id"],
                  frame=row["frame"], event_index=event_index, targets=ids)
        self.drain()
        if final and hasattr(self, "sentry_after_volley"):
            self.sentry_after_volley(source)
