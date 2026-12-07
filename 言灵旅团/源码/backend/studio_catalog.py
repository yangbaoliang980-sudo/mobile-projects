"""Index the authored project sources and project game records for Content Studio."""
from collections import defaultdict
from copy import deepcopy
from functools import lru_cache
from pathlib import Path
import re

from builtin_content import FIRST, FIRST_VIEW, EVENT_DEFAULTS, schema
from content_runtime import HOME, ROOT

UNITY = ROOT / "UnityProject/Assets"
MEDIA = {
    **dict.fromkeys((".png", ".jpg", ".jpeg", ".webp", ".svg", ".bmp", ".tga", ".psd"), "图片"),
    **dict.fromkeys((".wav", ".ogg", ".mp3", ".flac"), "音频"),
    **dict.fromkeys((".mp4", ".webm", ".mov"), "视频"),
    **dict.fromkeys((".ttf", ".otf", ".woff2"), "字体"),
    **dict.fromkeys((".json", ".txt", ".shader", ".anim", ".controller", ".mat"), "配置"),
}
UNITY_TEXTURES = {".png", ".jpg", ".jpeg"}
LITERAL = re.compile(r'"([^"\r\n]+)"')


def reference(file, number, label):
    return {"path": str(file), "line": number, "label": label}


def find_line(path, pattern, label):
    number = next((i for i, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1)
                   if pattern in line), None)
    return reference(path, number, label)


@lru_cache(maxsize=1)
def source_inventory():
    items, refs = {}, defaultdict(list)
    by_stem = defaultdict(list)
    for folder, prefix in ((UNITY / "Resources", "unity"), (UNITY / "StreamingAssets", "stream"),
                           (ROOT / "assets", "legacy")):
        boundary = folder.resolve()
        for path in sorted(folder.rglob("*")):
            ext = path.suffix.lower()
            if ext not in MEDIA or not path.is_file() or not path.resolve().is_relative_to(boundary):
                continue
            relative = path.relative_to(folder).as_posix()
            identifier = prefix + ":" + relative
            stem = Path(relative).with_suffix("").as_posix()
            kind = MEDIA[ext]
            slot = None
            if prefix == "unity" and (ext in UNITY_TEXTURES or kind == "音频"):
                slot = stem
            elif prefix == "legacy" and kind in ("音频", "图片") and not relative.startswith("source/"):
                slot = "legacy/" + relative
            items[identifier] = dict(id=identifier, name=path.name, kind=kind, directory=str(path.parent),
                                     path=str(path), slot=slot)
            if prefix == "unity":
                by_stem[stem].append(identifier)

    def unity_ref(stem, file, line, label, kinds=None):
        for identifier in by_stem.get(stem, ()):
            if not kinds or items[identifier]["kind"] in kinds:
                refs[identifier].append(reference(file, line, label))

    sources = [(f, f.read_text(encoding="utf-8-sig").splitlines()) for f in UNITY.glob("Brigade*.cs")]
    for file, lines in sources:
        literal_filename = " ".join(lines)
        for line, code in enumerate(lines, 1):
            code = code.split("//", 1)[0]
            if not code.strip():
                continue
            for stem in LITERAL.findall(code):
                unity_ref(stem, file, line, file.stem.removeprefix("Brigade") or "游戏入口")
            # These Unity loads actually request a set or interpolate names from
            # an existing list. Keep the source line and the load type visible.
            for group in re.findall(r'(?:ContentTexture|Resources\.Load(?:All)?<\w+>)\("([\w/-]+)"\+', code):
                for stem in by_stem:
                    if not stem.startswith(group):
                        continue
                    end = stem[len(group):]
                    known = f'"{end}"' in literal_filename
                    if group == "HomeDock/":
                        known = any(f'"{end}"' in row for _, src in sources for row in src if "HomeIcon" in row or "Dock" in row)
                    if group == "MapNodes/":
                        known = any(f'"{end}"' in row for row in lines if "MapArt" in row)
                    if known or group.startswith(("Equipment/equip-", "LiveBattle/")):
                        unity_ref(stem, file, line, "动态资源键")
            if 'Resources.LoadAll<Texture2D>("BattleAnimated/"' in code or 'LoadAll<Texture2D>(folder)' in code:
                for stem in by_stem:
                    if stem.startswith("BattleAnimated/") and stem.count("/") >= 3:
                        unity_ref(stem, file, line, "战斗逐帧动画", {"图片"})
            if 'Resources.LoadAll<Texture2D>("LiveBattle")' in code:
                for stem in by_stem:
                    if stem.startswith("LiveBattle/"):
                        unity_ref(stem, file, line, "战斗界面图集", {"图片"})
            if 'ContentTexture(folder+' in code and file.name == "BrigadeHomeShell.cs":
                for stem in by_stem:
                    if stem.startswith("HomeKyaru/") and any(stem.split("/")[-1].startswith(s) for s in LITERAL.findall(code) if s):
                        unity_ref(stem, file, line, "首页看板")

    studio_source = ROOT / "content_runtime.py"
    for row in HOME:
        if row[-1]:
            ref = find_line(studio_source, f'("{row[0]}"', "主页 · " + row[2])
            unity_ref(row[-1], studio_source, ref["line"], ref["label"], {"图片"})
    web = list((ROOT / "assets").glob("*.mjs")) + list((ROOT / "assets").glob("*.css"))
    web += list(ROOT.glob("*.html")) + [ROOT / "launch.py", ROOT / "battle_worker.py"]
    legacy = {identifier.removeprefix("legacy:"): identifier for identifier in items if identifier.startswith("legacy:")}
    for path in (p for p in web if p.is_file()):
        for n, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
            for relative, identifier in legacy.items():
                if relative in line:
                    refs[identifier].append(reference(path, n, "网页资源引用"))
    return items, refs, by_stem


def authored_references(doc):
    refs = defaultdict(list)

    def lookup(value, trace):
        if isinstance(value, str) and value in doc["assets"]:
            refs[value].append(trace)
        elif isinstance(value, list):
            for row in value:
                lookup(row, trace)
        elif isinstance(value, dict):
            for child in value.values():
                lookup(child, trace)

    for table in ("home", "characters", "bosses", "adventure", "dawn", "builtin"):
        group = doc.get(table, [])
        values = group if isinstance(group, list) else [
            dict(rows, id=key) for section in group.values() for key, rows in section.items()]
        for row in values:
            lookup({k: v for k, v in row.items() if k not in ("id", "label", "name") and
                    (table != "home" or row.get("visible"))}, f"{table} / {row.get('label', row.get('name', row['id']))}")
    for owner, motion in doc.get("motion", {}).items():
        lookup(motion, "动作与技能 / " + owner)
    for layout, edits in doc.get("ui_edits", {}).items():
        lookup(edits, "页面编辑 / " + layout)
    for slot, identifier in doc.get("resource_overrides", {}).items():
        refs[identifier].append(slot)
    return refs


def assets_view(draft, active, historical):
    originals, original_refs, _ = source_inventory()
    result = []
    active_refs = authored_references(active)
    draft_refs = authored_references(draft)
    old_packs = [(path, doc, authored_references(doc)) for path, doc in historical]
    unchanged = active["resource_overrides"]
    pending = draft["resource_overrides"]
    for identifier, item in originals.items():
        slot = item["slot"]
        uses = original_refs[identifier]
        switched = unchanged.get(slot)
        status = "使用中" if uses and not switched else "曾被使用" if uses else "未使用"
        result.append(dict(item, status=status, references=uses, activeAsset=switched, draftAsset=pending.get(slot)))
    uploaded = {}
    for path, doc, refs in [*old_packs, (None, draft, draft_refs)]:
        for identifier, item in doc["assets"].items():
            variant = f"upload:{identifier}:{item['file']}"
            actual = (path.parent if path else draft["_folder"]) / "blobs" / item["file"]
            currently = active["assets"].get(identifier, {}).get("file") == item["file"]
            entry = uploaded.setdefault(variant, dict(id=variant, name=item["name"], kind="音频" if actual.suffix == ".wav" else "图片",
                directory=str(actual.parent), path=str(actual), importPath=item.get("source_path"), slot=None,
                asset=identifier, status="未使用", references=[], draft=False))
            if path is None:
                entry.update(path=str(actual), directory=str(actual.parent), draft=True)
            if currently and active_refs[identifier]:
                entry["status"] = "使用中"
            elif entry["status"] != "使用中" and path is not None and refs[identifier]:
                entry["status"] = "曾被使用"
            entry["references"].extend(reference(path or draft["_folder"] / "document.json", None, label) for label in refs[identifier])
    return result + list(uploaded.values())


@lru_cache(maxsize=1)
def game_records():
    # Economy configures its upstream paths without opening a save.
    from economy import service
    from character_party_runtime.content import load_catalog as members
    from character_party_runtime.content import PACKAGE_ROOT as P17
    from stage_runtime import load_catalog
    from frontier import STAGES, BOSS_IDS, BOSS_GRAPH_FILE, encounter
    from dawn_encounters import RULES, profile
    from labyrinth import AREA_PLAN, RELICS, DIFFICULTIES, GUILDS, ALPHA, PERMANENT_SHOP, MILESTONES, MISSIONS

    result = {key: [] for key in ("characters", "bosses", "adventure", "dawn")}

    def add(table, identifier, title, category, fields, file, marker, art=(), notes=None):
        _, _, by_stem = source_inventory()
        assets = list(dict.fromkeys(a for stem in art for a in by_stem.get(stem, ()) if MEDIA.get(Path(a).suffix.lower()) in ("图片", "音频")))
        fields_schema = schema(table, identifier)
        controls = {key: list(rule) if isinstance(rule, tuple) else "text" if rule is str else rule
                    for key, rule in fields_schema.items() if key in fields}
        result[table].append(dict(id=identifier, name=title, category=category, values=fields,
                                  fields=controls, source=find_line(file, marker, title), assets=assets, notes=notes))

    identity = UNITY / "BrigadeIdentity.cs"
    texts = re.findall(r'new Skin\("([^"]+)","[^"]+","([^"]+)","([^"]+)","([^"]+)"\)', identity.read_text(encoding="utf-8"))
    appearances = {identifier: (title, art, rig) for identifier, title, art, rig in texts}
    base_file = P17 / "sources/P04/content/characters/character_skeleton.json"
    _, _, by_stem = source_inventory()
    home_source = (UNITY / "BrigadeHomeBoard.cs").read_text(encoding="utf-8")
    home_ids = LITERAL.findall(re.search(r'homeUnits=\{(.*?)\}', home_source)[1])
    for position, row in enumerate(members().value["characters"]):
        identifier = row["character_id"]
        title, art, rig = appearances[identifier]
        motion = "HomeMotion/" + home_ids[position]
        frame = next((stem for stem in sorted(by_stem) if stem.startswith(f"BattleAnimated/{rig}/idle/")), None)
        fields = dict(name=title, **{f"{p}_{k}": v for p in ("base", "growth") for k, v in row[p].items()})
        fields.update(portrait="", icon="", idle="", attack="", skill_icon="")
        add("characters", identifier, title, "游戏内置", fields,
            base_file if identifier[-1] in "123" else P17 / "character_party_runtime/content.py",
            identifier if identifier[-1] in "123" else 'for number,template,letter', (art, motion, frame),
            dict(角色配置ID=identifier,战斗ID=row["p03_character_id"],技能ID=row["skill_id"],职业=row["role"]))

    stage = load_catalog().value["stages"]
    for number, identifier in enumerate((FIRST, *STAGES), 1):
        info = FIRST_VIEW if identifier == FIRST else encounter(identifier)
        template = stage[int(identifier in BOSS_IDS)]
        fields = {k: info[k] for k in ("name", "hp", "enemy", "guide") if k in info}
        fields.update(first_tokens=template["first"]["tokens"], repeat_tokens=template["repeat"]["tokens"], art_asset="", enemy_asset="")
        if identifier != FIRST:
            fields["bonus"] = info["bonus"]
        add("adventure", identifier, f"{(number-1)//5+1}-{(number-1)%5+1} {info['name']}", f"第 {(number-1)//5+1} 章",
            fields, ROOT/"frontier.py" if number != 1 else ROOT/"builtin_content.py",
            'FIRST_VIEW' if number == 1 else identifier if number <= 5 else info["name"],
            ("StageFields/plaza-battle-source", "Priconne/character2" if identifier in BOSS_IDS else "Priconne/character1"))
        if identifier in BOSS_IDS:
            boss = {k: info.get(k, 0) for k in ("hp", "bonus", "phase_bonus", "armour_percent", "enrage_turn", "enrage_step", "enrage_cap")}
            boss.update(name=info["enemy"], attack=18, art_asset="", rules=[], script="")
            add("bosses", identifier, info["enemy"], "冒险首领", boss, ROOT/"boss_pressure.py",
                f"{number}:(", ("Priconne/character2",),
                {"阶段图": str(BOSS_GRAPH_FILE), "关卡": identifier, "原机制": info["guide"]})

    for d in DIFFICULTIES:
        level=d["level"]
        title=f"难度 {level}"
        p=profile(dict(difficulty=level,area=2), "boss", "boss", RULES)
        fields={k: p[k] for k in ("hp", "bonus", "phase_bonus", "armour_percent", "enrage_turn", "enrage_step", "enrage_cap")}
        fields.update(name=p["enemy"], attack=18, art_asset="", rules=[], script="")
        add("bosses", f"dawn:{level}", f"{p['enemy']} · {title}", "黎明界首领", fields, ROOT/"dawn_encounters.py",
            "armour=min", ("Dawn/monster-atlas-v1",), {"原机制": p["guide"],"显示数值": "第三区最终战"})
        add("dawn", f"difficulty:{level}", title, "难度", dict(hp=RULES["hp_percent"][level-1],
            attack=RULES["attack_percent"][level-1], score=d["multiplier"]), ROOT/"dawn_encounters.py", "hp_percent",
            notes={"计分倍率单位": "沿用游戏配置整数倍率"})
    for area, plan in AREA_PLAN.items():
        add("dawn", f"area:{area}", f"区域 {area+1} 路线", "路线", dict(plan=deepcopy(plan)),
            ROOT/"labyrinth.py", f" {area}:dict(head", ("Dawn/route-depth-v3", "Dawn/node-props-v3"))
    for key, item in RULES["monsters"].items():
        fields={k: item[k] for k in ("name", "hp", "attack", "armour", "note")}
        add("dawn", f"monster:{key}", item["name"], "魔物", dict(fields, art_asset=""),
            ROOT/"dawn_encounters.py", f"{key!r}:dict", ("Dawn/monster-atlas-v1",))
    for key, item in RELICS.items():
        fields={k: item[k] for k in ("name", "description", "price")}
        add("dawn", f"relic:{key}", item["name"], "遗物", fields, ROOT/"labyrinth.py",
            f"{key!r}:", ("Dawn/relic-atlas",), {"星级": item["stars"], "流派": item.get("series")})
    add("dawn", "event:rules", "石板与挑战事件", "事件", EVENT_DEFAULTS,
        ROOT/"labyrinth.py", "event-tablet:", ("Dawn/dawn-scenes-v2",))
    for group, label, records, source, field_names in (
        ("guild", "出发公会", GUILDS, "GUILDS =", ("name", "description", "discount")),
        ("alpha", "永久强化", ALPHA, "ALPHA =", ("name", "description", "cost")),
        ("shop", "永久商店", PERMANENT_SHOP, "PERMANENT_SHOP=", ("cost", "amount")),
        ("objective", "远征任务与里程碑", MILESTONES + MISSIONS, "MILESTONES=", ("name", "target", "coins", "shards")),
    ):
        for row in records:
            add("dawn", f"{group}:{row['id']}", row["name"], label, {k: row[k] for k in field_names},
                ROOT/"labyrinth.py", source, notes={k: v for k, v in row.items() if k not in (*field_names, "id")})
    return result
