"""Validated content shared by the authoring tool and the game runtime."""
import copy
from functools import lru_cache
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile

ROOT = Path(__file__).resolve().parent
VERSION = 1
IDENTIFIER = re.compile(r"[a-z][a-z0-9_.-]{0,43}\Z")
IMAGE = re.compile(r"([0-9a-f]{64})\.(png|jpg|wav|mp4)\Z")
KINDS = ("normal", "extreme", "hell", "boss", "event", "sign", "shop", "relic")
ACTIONS = ("home", "settings", "characters", "party", "adventure", "dawn", "study",
           "records", "gacha", "calendar", "materials", "board", "greet", "previous", "next",
           "inspect", "journal", "review")
# id, kind, caption, x, y, width, height, action, original resource
HOME = (
    ("background", "background", "主页背景", 0, 0, 1280, 660, "", "ArtV1/bg-home-v1"),
    ("portrait", "portrait", "看板立绘", 260, 110, 740, 550, "greet", ""),
    ("stats", "stats", "等级与资源", 14, 16, 419, 87, "", ""),
    ("party", "button", "编队", 966, 25, 62, 66, "party", "HomeDock/shield"),
    ("journal", "button", "手记", 1041, 25, 62, 66, "journal", "HomeDock/mail"),
    ("board", "button", "看板", 1118, 25, 62, 66, "board", "HomeDock/person"),
    ("inspect", "button", "欣赏角色", 1195, 25, 62, 66, "inspect", "HomeDock/expand"),
    ("train", "button", "角色培养", 18, 112, 70, 73, "characters", "HomeDock/character"),
    ("study", "button", "词卡", 107, 112, 70, 73, "study", "HomeDock/cards"),
    ("report", "button", "学习报告", 16, 202, 239, 68, "records", "HomeDock/book"),
    ("review", "review", "短战复习", 54, 286, 201, 70, "review", ""),
    ("fields", "button", "词卡工坊", 16, 367, 239, 68, "study", "HomeDock/fields-dock"),
    ("member", "member", "更换看板角色", 16, 463, 239, 127, "board", ""),
    ("banner", "banner", "推荐玩法", 958, 98, 280, 213, "adventure", ""),
    ("previous", "button", "‹", 286, 280, 58, 64, "previous", ""),
    ("next", "button", "›", 876, 280, 58, 64, "next", ""),
    ("growth", "button", "培养", 784, 539, 79, 76, "characters", "HomeDock/training"),
    ("gacha", "button", "扭蛋", 884, 539, 79, 76, "gacha", "HomeDock/strength"),
    ("calendar", "button", "研习日历", 984, 539, 79, 76, "calendar", "HomeDock/book"),
    ("missions", "button", "冒险任务", 1084, 539, 79, 76, "adventure", "HomeDock/journal"),
    ("materials", "button", "材料", 1184, 539, 79, 76, "materials", "HomeDock/shield"),
    ("dock", "dock", "底部导航", 24, 609, 1232, 111, "", ""),
)
BASE_KINDS = {item[0]: item[1] for item in HOME}
TABLES = ("characters", "bosses", "adventure", "dawn")
EFFECTS = ("attack_bonus", "armour", "shield", "heal", "summon", "break")
RESOURCES = (".png", ".jpg", ".jpeg")


def initial():
    return {
        "schema": VERSION,
        "home": [dict(id=i, kind=k, label=l, rect=[x, y, w, h], action=a, resource=r,
                      asset="", visible=True, z=z) for z, (i, k, l, x, y, w, h, a, r) in enumerate(HOME)],
        "assets": {}, "resource_overrides": {}, "builtin": {}, "characters": [], "bosses": [], "adventure": [], "dawn": [],
    }


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def atomic_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, stage = tempfile.mkstemp(prefix=path.name, suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as out:
            json.dump(value, out, ensure_ascii=False, indent=2, allow_nan=False)
            out.flush()
            os.fsync(out.fileno())
        os.replace(stage, path)
    finally:
        Path(stage).unlink(missing_ok=True)


def integer(value, low, high, name):
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f"{name}须为 {low} 至 {high} 之间的整数")
    return value


def name(value, field):
    if not isinstance(value, str) or not value.strip() or len(value) > 120:
        raise ValueError(f"{field}须填写（最多 120 字）")
    return value


def key(value, field):
    if not isinstance(value, str) or not IDENTIFIER.fullmatch(value):
        raise ValueError(f"{field}须用小写字母开头，仅包含字母、数字、点、连字符或下划线")
    return value


def unique_rows(rows, field):
    if not isinstance(rows, list) or len(rows) > 350:
        raise ValueError(f"{field}须是列表（至多 350 项）")
    result = {}
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError(f"{field}中有无效记录")
        identifier = key(row.get("id"), field + " ID")
        if identifier in result:
            raise ValueError(f"{field} ID 重复：{identifier}")
        result[identifier] = row
    return result


def script_rules(source):
    """Compile a bounded text format into the very same rules as the visual editor."""
    if not isinstance(source, str) or len(source) > 10000:
        raise ValueError("Boss 脚本超过长度限制")
    rules = []
    for n, row in enumerate(source.splitlines(), 1):
        line = row.split("#", 1)[0].strip()
        if not line:
            continue
        match = re.fullmatch(r"(hp_below|turn|adds_defeated)\s+(\d{1,7})\s+=>\s+([a-z_]+)\s+(\d{1,7})(?:\s+(\d{1,3}))?", line)
        if not match:
            raise ValueError(f"脚本第 {n} 行格式有误：触发器 数值 => 效果 数值 [持续回合]")
        trigger, threshold, effect, amount, turns = match.groups()
        rules.append(dict(trigger=trigger, threshold=int(threshold), effect=effect,
                          amount=int(amount), turns=int(turns or 1)))
    return rules


def validate_rule(rule, asset_ref=None):
    trigger = rule.get("trigger")
    effect = rule.get("effect")
    if trigger not in ("hp_below", "turn", "adds_defeated") or effect not in EFFECTS:
        raise ValueError("Boss 机制中的触发器或效果无效")
    integer(rule.get("threshold"), 1, 100 if trigger == "hp_below" else 300, "触发数值")
    integer(rule.get("amount"), 1, 3 if effect == "summon" else 1000000, "机制数值")
    integer(rule.get("turns", 1), 1, 30, "持续回合")
    if "units" in rule:
        if effect != "summon":
            raise ValueError("只有召唤机制可配置增援单位")
        from boss_summons import validate_units
        validate_units(rule["units"],rule["amount"],integer,name,asset_ref)


def validate(doc, directory, *, complete=True, hashes=False):
    if not isinstance(doc, dict) or doc.get("schema") != VERSION:
        raise ValueError("内容包格式版本不符")
    directory = Path(directory)
    assets = doc.get("assets")
    if not isinstance(assets, dict) or len(assets) > 20000:
        raise ValueError("素材库无效")
    for asset_id, asset in assets.items():
        key(asset_id, "素材 ID")
        name(asset.get("name"), "素材名称")
        filename = asset.get("file")
        match = IMAGE.fullmatch(filename or "")
        path = directory / "blobs" / str(filename)
        if not match or not path.is_file() or path.resolve().parent != (directory / "blobs").resolve():
            raise ValueError(f"素材文件缺失：{asset_id}")
        if filename.endswith(".mp4"):
            integer(asset.get("videoTicks"), 1, 18000, "视频时长")
        if hashes:
            with path.open("rb") as stream:
                if hashlib.file_digest(stream,"sha256").hexdigest() != match[1]:
                    raise ValueError(f"素材校验失败：{asset_id}")

    def asset_ref(value, field, required=False, audio=False):
        if (value or required) and (value not in assets or assets[value]["file"].endswith(".mp4")
                                    or assets[value]["file"].endswith(".wav") != audio):
            raise ValueError(f"{field}需要选择素材库中的图片")

    overrides=doc.get("resource_overrides",{})
    if "ui_edits" in doc:
        from studio_pages import validate_edits
        validate_edits(doc, assets)
    if "templates" in doc or "template_flows" in doc:
        from studio_templates import validate_templates
        validate_templates(doc, assets)
    if not isinstance(overrides,dict) or len(overrides)>20000:
        raise ValueError("资源替换清单无效")
    for resource, identifier in overrides.items():
        if not valid_resource(resource):
            raise ValueError(f"无效的 Unity 资源路径：{resource}")
        asset_ref(identifier,resource,True,audio_resource(resource))

    from builtin_content import validate_builtins
    validate_builtins(doc.get("builtin", {}), assets)
    from motion_rules import validate_motion
    validate_motion(doc.get("motion", {}), assets)

    home = unique_rows(doc.get("home"), "主页元素")
    for identifier, element in home.items():
        kind = element.get("kind")
        if kind != BASE_KINDS.get(identifier, "button") and not (identifier not in BASE_KINDS and kind in ("image", "text")):
            raise ValueError(f"无效的元素类型：{identifier}")
        name(element.get("label"), "元素名称")
        rect = element.get("rect")
        if not isinstance(rect, list) or len(rect) != 4:
            raise ValueError("元素位置需包含横坐标、纵坐标、宽、高")
        for value, low, high in zip(rect, (0, 0, 1, 1), (1279, 719, 1280, 720)):
            integer(value, low, high, "元素位置")
        if rect[0] + rect[2] > 1280 or rect[1] + rect[3] > 720:
            raise ValueError("元素超出主页可视区域")
        integer(element.get("z"), -1000, 1000, "层级")
        if type(element.get("visible")) is not bool or element.get("action") not in ("", *ACTIONS):
            raise ValueError("元素可见性或操作无效")
        asset_ref(element.get("asset"), element["label"], kind == "image" and complete)
        if element.get("resource", "") != next((x[8] for x in HOME if x[0] == identifier), ""):
            raise ValueError("原始 Unity 素材路径不可修改")
    if complete and not any(e["visible"] and (e["kind"] == "dock" or e["action"] == "settings") for e in home.values()):
        raise ValueError("主页需要可用的设置入口")

    entities = {table: unique_rows(doc.get(table), table) for table in TABLES}
    if not complete:
        return doc
    for item in entities["characters"].values():
        name(item.get("name"), "角色名")
        for field in ("portrait", "icon", "idle", "attack", "skill_icon"):
            asset_ref(item.get(field), f"角色 {item['name']} 的 {field}", True)
        if item.get("affinity") not in ("physical", "magic") or item.get("position") not in ("front", "middle", "back"):
            raise ValueError("角色需要确定攻击属性和站位")
        for stat in ("hp", "attack_power", "defense", "speed", "growth"):
            integer(item.get(stat), 1, 99999, f"角色 {stat}")
        name(item.get("skill"), "技能名")
        integer(item.get("skill_power"), 1, 1000, "技能倍率")
        if item.get("unlock") != "onboarding" and item.get("unlock") not in entities["adventure"]:
            raise ValueError("角色需要指定初始加入或一个已定义的获取关卡")
    for item in entities["bosses"].values():
        name(item.get("name"), "Boss 名")
        asset_ref(item.get("art"), f"Boss {item['name']} 的战斗素材", True)
        levels = item.get("levels")
        if not isinstance(levels, list) or not 1 <= len(levels) <= 10:
            raise ValueError("Boss 需要 1 至 10 档难度")
        for index, level in enumerate(levels, 1):
            for field, low, high in (("hp", 1, 10000000), ("attack", 1, 1000000),
                                     ("armour", 0, 90), ("phase_bonus", 0, 1000000),
                                     ("enrage_turn", 1, 300)):
                integer(level.get(field), low, high, f"难度 {index}：{field}")
        rules = item.get("rules", []) + script_rules(item.get("script", ""))
        if len(rules) > 32:
            raise ValueError("每个 Boss 最多 32 条机制")
        for rule in rules:
            validate_rule(rule,asset_ref)
    for table in ("adventure", "dawn"):
        for item in entities[table].values():
            name(item.get("name"), "路线名称")
            asset_ref(item.get("art"), "路线背景")
            validate_route(item, table, entities["bosses"], assets)
    return doc


def validate_route(route, table, bosses, assets):
    nodes = unique_rows(route.get("nodes"), route["name"])
    if not nodes:
        raise ValueError(f"{route['name']}需要至少一个节点")
    roots, referenced = [], set()
    for identifier, node in nodes.items():
        name(node.get("name"), "节点名称")
        kind = node.get("kind")
        if kind not in KINDS:
            raise ValueError(f"未知节点类型：{kind}")
        if node.get("art") and node["art"] not in assets:
            raise ValueError(f"节点 {identifier} 引用了不存在的素材")
        if table == "adventure" and kind not in ("normal","extreme","hell","boss"):
            raise ValueError(f"冒险章节目前只接受战斗节点；{node['name']} 可放在黎明界路线")
        integer(node.get("difficulty", 1),1,10,"战斗难度")
        column = integer(node.get("column"), 0, 24, "节点列")
        integer(node.get("row"), 0, 7, "节点行")
        integer(node.get("area", 0), 0, 2, "区域")
        if table == "dawn" and any(x["id"] != identifier and (x.get("area"),x.get("column"),x.get("row")) == (node.get("area"),column,node["row"]) for x in nodes.values()):
            raise ValueError("同一区域内节点位置重复")
        if table == "dawn" and kind == "boss" and node.get("next"):
            raise ValueError("黎明界首领必须是终点")
        if kind == "boss" and node.get("boss") not in bosses:
            raise ValueError(f"请为 {node['name']} 选择 Boss")
        links = node.get("next", [])
        if not isinstance(links, list) or any(x not in nodes or nodes[x]["column"] <= column or nodes[x].get("area", 0) != node.get("area", 0) for x in links):
            raise ValueError(f"节点 {identifier} 的连线必须指向同一区域的后续列")
        if kind in ("normal", "extreme", "hell"):
            integer(node.get("hp"), 1, 10000000, "敌人血量")
            integer(node.get("attack"), 1, 1000000, "敌人攻击")
            integer(node.get("count", 1), 1, 3, "同场敌人数")
            waves=node.get("waves",[])
            if not isinstance(waves,list) or len(waves)>4:
                raise ValueError("关卡总波数最多五波")
            for wave in waves:
                name(wave.get("name"),"波次敌人名")
                integer(wave.get("hp"),1,10000000,"波次敌人生命")
                integer(wave.get("attack"),1,1000000,"波次敌人攻击")
                integer(wave.get("count"),1,3,"波次敌人数")
                if wave.get("art") and wave["art"] not in assets:
                    raise ValueError("波次素材不存在")
        integer(node.get("reward", 0), 0, 10000, "节点奖励")
        options=node.get("options",[])
        if kind=="event" and options:
            if not isinstance(options,list) or len(options)>3:
                raise ValueError("事件最多配置三个选项")
            for option in options:
                name(option.get("label"),"事件选项")
                integer(option.get("cost"),0,10000,"选项消耗")
                integer(option.get("reward"),0,10000,"选项奖励")
            if all(option["cost"]>0 for option in options):
                raise ValueError("事件需要保留至少一个免费选项")
        stock=node.get("stock",[])
        if kind=="shop" and stock:
            from labyrinth import RELICS
            if not isinstance(stock,list) or len(stock)!=3 or len({s.get("relic") for s in stock})!=3:
                raise ValueError("自定义商店需要三种不同的商品")
            for row in stock:
                if row.get("relic") not in RELICS or RELICS[row["relic"]]["price"]<=0:
                    raise ValueError("商店商品须为可出售的遗物")
                integer(row.get("price"),0,10000,"商品价格")
        referenced.update(links)
    for identifier, node in nodes.items():
        if identifier not in referenced:
            roots.append(node)
    areas = {n.get("area", 0) for n in nodes.values()}
    if areas != set(range(len(areas))):
        raise ValueError("路线区域须从 0 开始连续排列")
    for area in areas:
        starts = [n for n in roots if n.get("area", 0) == area]
        if not starts or any(n["column"] != 0 for n in starts):
            raise ValueError("每个区域只能从第一列出发，后续节点必须有入线")
    if table == "dawn" and not any(n["kind"] == "boss" and n.get("area", 0) == max(areas) for n in nodes.values()):
        raise ValueError("黎明界路线最后一个区域需要首领")


def valid_resource(value):
    return (isinstance(value,str) and 0<len(value)<=240 and
            all(part and part not in (".","..") for part in value.split("/")) and
            not any(char in value for char in ("\\",":","\x00")))


def audio_resource(resource):
    return resource.startswith(("BGM/", "BattleAudio/")) or (
        resource.startswith("legacy/") and Path(resource).suffix.lower() in (".wav", ".flac", ".mp3", ".ogg"))


@lru_cache(maxsize=1)
def runtime():
    path = os.getenv("YL_CONTENT_PACK")
    return read(path) if path else None


def records(table):
    content = runtime()
    return content[table] if content else ()


def boss_spec(row, difficulty):
    level = row["levels"][min(max(difficulty, 1), len(row["levels"])) - 1]
    return dict(level, name=row["name"], art="content:" + row["art"],
                rules=copy.deepcopy(row.get("rules", [])) + script_rules(row.get("script", "")))


def freeze(doc, directory):
    from rig2d_precision import pack_document
    doc = copy.deepcopy(validate(doc, directory, hashes=True))
    # The installed battle loader pins a complete rig into integer-only save data.
    pack_document(doc)
    doc.pop("revision", None)
    doc["home_override"]=doc["home"]!=initial()["home"]
    payload = json.dumps(doc, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    doc["revision"] = hashlib.sha256(payload).hexdigest()[:16]
    return doc

