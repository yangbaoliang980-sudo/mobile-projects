"""Editable fields of the game's original records, keyed by stable runtime IDs."""
from copy import deepcopy

from content_runtime import integer, name, runtime, script_rules, validate_rule

STATS = ("max_hp", "attack", "defense", "support")
CHARACTERS = tuple(f"MOCK_P04_CHAR_{n:03d}" for n in range(1, 8))
FIRST = "MOCK_P07_STAGE_001"
FIRST_VIEW = dict(name="中央广场", hp=24, enemy="游离字屑",
                  guide="点击词卡或按空格翻面，选择真实记忆情况。完成本组复习，角色会出手。")
STAGE_REWARDS = ("first_tokens", "repeat_tokens")
MONSTERS = ("goblin", "golem", "mage", "wolf", "brute", "gargoyle")
DAWN_KINDS = ("normal", "extreme", "hell", "boss", "event", "sign", "shop", "relic")
SCHEMAS = {
    "characters": {"name": str, **{f"{p}_{s}": (0, 99999) for p in ("base", "growth") for s in STATS},
                   "base_max_hp": (1, 99999), **dict.fromkeys(("portrait","icon","idle","attack","skill_icon"), "image")},
    "adventure": dict(name=str, enemy=str, hp=(1, 10000000), guide="description",
                      bonus=(0, 1000000), first_tokens=(0, 100000), repeat_tokens=(0, 100000),
                      art_asset="image", enemy_asset="image"),
    "bosses": dict(name=str, hp=(1, 10000000), attack=(1, 1000000), bonus=(0, 1000000),
                  phase_bonus=(0, 1000000), armour_percent=(0, 90), enrage_turn=(1, 300),
                  enrage_step=(0, 300), enrage_cap=(100, 2000), art_asset="image", script="script", rules="rules"),
    "monster": dict(name=str, hp=(1, 10000000), attack=(1, 1000000),
                    armour=(0, 90), note="description", art_asset="image"),
    "area": dict(plan="plan"),
    "relic": dict(name=str, description="description", price=(0, 100000)),
    "guild": dict(name=str, description="description", discount=(0, 95)),
    "alpha": dict(name=str, description="description", cost=(0, 1000000)),
    "shop": dict(cost=(0, 1000000), amount=(1, 1000000)),
    "objective": dict(name=str, target=(1, 10000000), coins=(0, 1000000), shards=(0, 1000000)),
    "difficulty": dict(hp=(1, 10000), attack=(1, 10000), score=(1, 10000)),
    "event": dict(tablet_odds=(0, 100), tablet_gold_low=(0, 100000), tablet_gold_high=(0, 100000),
                  tablet_relic_cost=(0, 100000), arena_normal_gold=(0, 100000), arena_extreme_gold=(0, 100000)),
}
EVENT_DEFAULTS = dict(tablet_odds=45, tablet_gold_low=260, tablet_gold_high=420,
                      tablet_relic_cost=300, arena_normal_gold=300, arena_extreme_gold=450)


def current(table):
    return (runtime() or {}).get("builtin", {}).get(table, {})


def schema(table, identifier):
    if table == "dawn":
        group, _, address = identifier.partition(":")
        if group == "monster" and address in MONSTERS:
            return SCHEMAS[group]
        if group == "area" and address in ("0", "1", "2"):
            return SCHEMAS[group]
        if group == "difficulty" and address in tuple(map(str, range(1, 11))):
            return SCHEMAS[group]
        if group == "event" and address == "rules":
            return SCHEMAS[group]
        if group == "relic":
            from labyrinth import RELICS
            if address in RELICS:
                return SCHEMAS[group]
        elif group in ("guild", "alpha", "shop", "objective"):
            from labyrinth import GUILDS, ALPHA, PERMANENT_SHOP, MILESTONES, MISSIONS
            data = {"guild": GUILDS, "alpha": ALPHA, "shop": PERMANENT_SHOP, "objective": MILESTONES + MISSIONS}
            if any(row["id"] == address for row in data[group]):
                return SCHEMAS[group]
    elif table == "characters" and identifier in CHARACTERS:
        return SCHEMAS[table]
    elif table in ("bosses", "adventure"):
        from frontier import STAGES, BOSS_IDS
        if (table == "adventure" and identifier in (*STAGES, FIRST)
                or table == "bosses" and identifier in (*BOSS_IDS, *(f"dawn:{n}" for n in range(1, 11)))):
            return SCHEMAS[table]
    raise ValueError(f"找不到游戏内置条目 {table}/{identifier}")


def validate_builtins(tables, assets):
    if not isinstance(tables, dict):
        raise ValueError("内置条目修改须按分类保存")
    for table, rows in tables.items():
        if table not in ("characters", "adventure", "dawn", "bosses") or not isinstance(rows, dict):
            raise ValueError("无效的内置条目分类")
        for identifier, edits in rows.items():
            fields = schema(table, identifier)
            if not isinstance(edits, dict) or edits.keys() - fields.keys():
                raise ValueError(f"{identifier} 包含不可编辑的字段")
            for field, value in edits.items():
                rule = fields[field]
                if isinstance(rule, tuple):
                    integer(value, *rule, field)
                elif rule is str:
                    name(value, field)
                elif rule == "description":
                    if not isinstance(value, str) or len(value) > 800:
                        raise ValueError(f"{field} 最多 800 个字")
                elif rule == "image":
                    if value and (value not in assets or not assets[value]["file"].endswith(".png")):
                        raise ValueError(f"{field} 需要选择图片")
                elif rule == "plan":
                    validate_plan(identifier, value)
                elif rule == "script":
                    script_rules(value)
                elif rule == "rules":
                    if not isinstance(value, list) or len(value) + len(script_rules(edits.get("script", ""))) > 32:
                        raise ValueError("每个 Boss 最多 32 条机制")
                    for item in value:
                        validate_rule(item)


def validate_plan(identifier, plan):
    if not isinstance(plan, dict) or plan.keys() != {"head", "branches", "tail"}:
        raise ValueError("路线须包含 head、branches、tail")
    head, branches, tail = (plan[k] for k in ("head", "branches", "tail"))
    if not all(isinstance(rows, list) and 1 <= len(rows) <= 5 for rows in (head, branches, tail)):
        raise ValueError("起点、分支和末尾均须有 1 至 5 项")
    columns = [head, *branches, tail]
    if any(not isinstance(column, list) or not 1 <= len(column) <= 3 and column is not tail
           or any(kind not in DAWN_KINDS for kind in column) for column in columns):
        raise ValueError("分支按列编排，每列 1 至 3 个可用节点")
    kinds = [kind for column in columns for kind in column]
    last = identifier == "area:2"
    if kinds.count("relic") != 1 or "shop" not in kinds or kinds.count("boss") != int(last) or ("hell" in kinds) != last:
        raise ValueError("每区须有一个遗物和至少一个商店，只有末区可以有 HELL 和首领")
    if last and tail[-1] != "boss":
        raise ValueError("末区最后一个节点必须是首领")


def campaign_encounter(view, stage):
    edit = deepcopy(current("adventure").get(stage, {}))
    boss = current("bosses").get(stage, {})
    for field in STAGE_REWARDS:
        edit.pop(field, None)
    enemy_asset = edit.pop("enemy_asset", "")
    view.update(edit)
    apply_boss(view, boss)
    if enemy_asset and not view.get("enemies"):
        view["enemies"] = [dict(id="enemy1", name=view["enemy"], max_hp=view["hp"], art_asset=enemy_asset)]
    return view


def apply_boss(view, edits):
    if not edits:
        return view
    fields = deepcopy(edits)
    if "name" in fields:
        fields["enemy"] = fields.pop("name")
    if "attack" in fields:
        fields["base_attack"] = fields.pop("attack")
    art = fields.pop("art_asset", "")
    if "rules" in fields or "script" in fields:
        fields["authored_rules"] = fields.pop("rules", []) + script_rules(fields.pop("script", ""))
        if fields["authored_rules"]:
            fields.setdefault("base_attack", 18)
    view.update(fields)
    if art:
        view["enemies"] = [dict(id="enemy1", name=view["enemy"], max_hp=view["hp"], art_asset=art)]
    return view


def dawn_rules(snapshot, enemy_design):
    """Pin edits at departure, with existing expeditions retaining their own rules."""
    edits = current("dawn")
    snapshot["enemy_design"] = deepcopy(enemy_design)
    design = snapshot["enemy_design"]
    for position, difficulty in enumerate(range(1, 11)):
        row = edits.get(f"difficulty:{difficulty}", {})
        for field, scaling in (("hp", "hp_percent"), ("attack", "attack_percent")):
            if field in row:
                design[scaling][position] = row[field]
    for key, monster in design["monsters"].items():
        monster.update(edits.get("monster:" + key, {}))
    for key, relic in snapshot["relics"].items():
        relic.update(edits.get("relic:" + key, {}))
    snapshot["area_plan"] = {k[5:]: v["plan"] for k, v in edits.items() if k.startswith("area:") and "plan" in v}
    snapshot["events"] = dict(EVENT_DEFAULTS, **edits.get("event:rules", {}))
    snapshot["boss_overrides"] = {k[5:]: v for k, v in current("bosses").items() if k.startswith("dawn:")}


def dawn_rows(kind, rows):
    edits = current("dawn")
    return [dict(row, **edits.get(f"{kind}:{row['id']}", {})) for row in rows]


def dawn_relics(rows):
    edits = current("dawn")
    return {key: dict(row, **edits.get("relic:" + key, {})) for key, row in rows.items()}
