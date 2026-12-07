"""Validated overrides and stable identities for authored Boss reinforcements."""
from copy import deepcopy
import re


ASSETS = ("art", "attack_art", "hurt_art", "death_art")
ACTIONS = ("attack", "shield", "heal")


def validate_units(values, maximum, integer, name, asset_ref=None):
    if not isinstance(values, list) or len(values) > maximum:
        raise ValueError("增援配置项不能多于召唤数量")
    for unit in values:
        if not isinstance(unit, dict) or set(unit) - {*ASSETS, "name", "hp", "amount", "order", "every", "action", "defeat"}:
            raise ValueError("增援只接受已声明的外观与战斗选项")
        if "name" in unit:
            name(unit["name"], "增援名称")
        for field, label, maximum in (("hp","增援生命",10000000),("amount","增援技能数值",1000000),
                                      ("order","增援行动顺序",100),("every","增援行动间隔",30)):
            if field in unit:
                integer(unit[field], 1, maximum, label)
        if "action" in unit and unit["action"] not in ACTIONS:
            raise ValueError("增援技能须为攻击、护盾或治疗")
        if "defeat" in unit:
            defeated = unit["defeat"]
            if (not isinstance(defeated, dict) or set(defeated) != {"action","amount"}
                    or defeated["action"] not in ("heal","shield")):
                raise ValueError("增援败退效果可给仍存活的首领治疗或加盾")
            integer(defeated["amount"], 1, 1000000, "增援败退技能数值")
        for field in ASSETS:
            if field in unit:
                if not isinstance(unit[field], str) or not unit[field]:
                    raise ValueError("请给增援选择可用图片")
                if asset_ref:
                    asset_ref(unit[field], "增援的"+field, True)


def override_for(profile, uid):
    match = re.fullmatch(r"content-add-(\d+)-(\d+)", uid)
    if not match:
        return None
    index, member = map(int, match.groups())
    rules = profile.get("authored_rules", ())
    units = rules[index].get("units") if index < len(rules) else None
    if units is None:
        return None
    return units[member] if member < len(units) else {}


def build_unit(boss, profile, index, member):
    uid = f"content-add-{index}-{member}"
    overrides = override_for(profile, uid) or {}
    hp = overrides.get("hp", max(1, boss["max_hp"] // 12))
    return dict(deepcopy(boss), unit_id=uid, slot=1+index*3+member,
                max_hp=hp, hp=hp, shield=0, statuses=[])


def active_units(snapshot, profile):
    living = [unit for unit in snapshot if unit["unit_id"].startswith("content-add-") and unit["hp"]]
    return sorted(living, key=lambda unit: ((override_for(profile,unit["unit_id"]) or {}).get("order",unit["slot"]),
                                             unit["slot"]))


def profiles_for(frame_units, profile):
    """Expose published spawn appearance alongside immutable battle snapshots."""
    enemies = list(profile.get("enemies", []))
    boss = next((row for row in enemies if row["id"] == "enemy1"), {})
    for unit in frame_units:
        settings = override_for(profile,unit["unit_id"])
        if settings is None:
            continue
        details = dict(boss,id=unit["unit_id"],name=settings.get("name","镜影"),
                       max_hp=unit["max_hp"],attack=settings.get("amount",max(1,profile["base_attack"]//2)))
        if settings.get("art"):
            details["art_asset"]=settings["art"]
        details.update({field:value for field,value in settings.items() if field in ASSETS and field!="art"})
        enemies.append(details)
    return enemies
