"""Read-only source index for the desktop manager's draft-only templates."""
from collections import defaultdict
from functools import lru_cache
import hashlib
import json
import re

from studio_templates import ASSETS, COMPONENTS


# Each entry identifies a distinct view or overlay in the game's source.
# A selector identifies a branch inside a shared renderer.
VIEWS = {
    "startup.main": ("启动与连接", "DrawStartup"),
    "home.viewer": ("主页 · 角色欣赏", "DrawHomeViewer"),
    "home.calendar": ("主页 · 研习日历", "DrawHomePanel", "homePanelKind==HomePanel.Calendar"),
    "home.missions": ("主页 · 今日研习任务", "DrawHomePanel", "homePanelKind==HomePanel.Missions"),
    "home.wallet": ("主页 · 训练代币明细", "DrawHomePanel", "homePanelKind==HomePanel.Wallet"),
    "home.materials": ("主页 · 成长材料", "DrawHomePanel", "homePanelKind==HomePanel.Resources"),
    "home.notice": ("驻地 · 提示与重试", "DrawResidenceNotice"),
    "home.busy": ("驻地 · 载入提示", "DrawResidenceBusy"),
    "home.gacha": ("驻地 · 记忆召唤", "DrawRecruitLobby"),
    "home.gacha-result": ("驻地 · 招募结果", "DrawRecruitPresentation"),
    "characters.roster": ("角色一览", "DrawRoster"),
    "characters.profile": ("角色 · 详情", "DrawMemberStage"),
    "characters.stats": ("角色 · 属性详情", "DrawStatSheet"),
    "characters.skills": ("角色 · 技能说明", "DrawMemberSkills"),
    "characters.skill-detail": ("角色 · 技能详情", "DrawSkillDetail"),
    "characters.guide": ("角色 · 旅团手册", "DrawMemberGuide"),
    "characters.filter": ("角色 · 筛选", "DrawQueryPanel"),
    "characters.sort": ("角色 · 排序", "DrawQueryPanel", "queryPanel==RosterPanel.Sort"),
    "characters.party-library": ("角色 · 我的队伍", "DrawPartyLibrary"),
    "characters.party-dialog": ("角色 · 预设管理弹窗", "DrawLibraryDialog"),
    "characters.party-name": ("角色 · 编辑队伍名称", "DrawLibraryDialog", "if(libraryDialog==1)"),
    "characters.party-clear": ("角色 · 清除队伍确认", "DrawLibraryDialog", "party-default"),
    "characters.party-copy": ("角色 · 复制队伍确认", "DrawLibraryDialog", "if(libraryDialog==3)"),
    "characters.party-group": ("角色 · 编辑分组名称", "DrawLibraryDialog", "if(libraryDialog==4)"),
    "characters.party-save": ("角色 · 登记当前队伍确认", "DrawLibraryDialog", "party-default"),
    "characters.party-detail": ("角色 · 队伍详情", "DrawLibraryDialog", "if(libraryDialog==6)"),
    "characters.party-tag": ("角色 · 选择队伍分类", "DrawLibraryDialog", "if(libraryDialog==7)"),
    "growth.character-info": ("培养 · 角色资料", "DrawCharacterDetailPage"),
    "growth.autogrow": ("培养 · 综合自动强化", "DrawAutoGrowth"),
    "growth.future-rank": ("培养 · 未来 Rank 装备", "DrawFutureRanks"),
    "growth.future-rank-choice": ("培养 · 选择未来 Rank", "DrawFutureRankChoices"),
    "growth.next-rank-summary": ("培养 · Rank 晋升总览", "DrawNextRankSummary"),
    "growth.sources": ("培养 · 来源选择", "DrawGrowthSources"),
    "growth.inventory": ("培养 · 兵装库", "DrawEquipmentInventory"),
    "growth.recipe": ("培养 · 装备配方", "DrawEquipmentRecipe"),
    "growth.craft-confirm": ("培养 · 装备制作确认", "DrawEquipmentCraftConfirmation"),
    "growth.equipment-slot": ("培养 · 选择装备", "DrawEquipmentPageOverlay", "equipmentPageOverlay==1"),
    "growth.equipment-strengthen": ("培养 · 兵装强化", "DrawEquipmentPageOverlay", "equipmentPageOverlay==3"),
    "growth.equipment-functions": ("培养 · 兵装功能", "DrawEquipmentPageOverlay"),
    "growth.equipment-confirm": ("培养 · 兵装操作确认", "DrawEquipmentConfirmDialog"),
    "growth.ledger": ("培养 · 材料账本", "DrawEquipmentLedger"),
    "growth.receipt": ("培养 · 强化结果", "DrawGrowthReceipt"),
    "growth.equipment-info": ("培养 · 兵装说明", "DrawEquipmentPageInfo"),
    "growth.equipment-recovery": ("培养 · 兵装操作恢复", "DrawEquipmentRecovery"),
    "growth.training-confirm": ("培养 · 训练确认", "TrainingDialog"),
    "growth.menu": ("培养与研习 · 功能总览", "DrawGrowthHub"),
    "adventure.stage-detail": ("冒险 · 关卡详情", "StageDialog"),
    "adventure.formation": ("冒险 · 队伍编成", "DrawEntryLayer"),
    "study.cards": ("研习 · 词卡", "ArchiveDesk"),
    "study.journal": ("研习 · 手记", "ArchiveDesk"),
    "study.scope": ("研习 · 学习范围", "DrawStudyScope"),
    "study.desk": ("研习 · 复习台", "DrawReviewDesk"),
    "study.decks": ("研习 · 牌组选择", "DrawDeckBrowser"),
    "study.card-browser": ("研习 · 牌组词卡详情", "DrawCardPage"),
    "settings.study-fields": ("设置 · 战斗词卡字段", "DrawBattleFields"),
    "settings.study-search": ("设置 · 学习搜索范围", "DrawSearchScope"),
    "records.main": ("学习报告与存档", "RecordsRoom"),
    "records.report": ("研习 · 学习报告详情", "DrawReportCard"),
    "records.backup-confirm": ("设置 · 存档操作确认", "DrawBackupConfirmation"),
    "settings.connection": ("设置 · 本地连接", "DrawConfig"),
    "settings.credits": ("设置 · 美术与来源", "DrawArtCredits"),
    "companion.main": ("随行伙伴", "DrawCompanion"),
    "battle.result": ("战斗 · 结算舞台", "DrawFinalParty"),
    "battle.rewards": ("战斗 · 奖励明细", "DrawRewardReceipt"),
    "battle.study-receipt": ("战斗 · 学习结算", "DrawBattleStudyReceipt"),
    "battle.replay": ("战斗 · 回看", "DrawReplayTheatre"),
    "dawn.guilds": ("黎明界 · 公会管理协会", "DrawDawnGuilds"),
    "dawn.alpha": ("黎明界 · 阿尔法强化", "DrawDawnAlpha"),
    "dawn.initial": ("黎明界 · 起始选择", "DrawDawnInitial"),
    "dawn.challenge": ("黎明界 · 挑战详情", "DawnEncounterStage"),
    "dawn.enemy": ("黎明界 · 敌人详情", "DrawDawnEnemyInfo"),
    "dawn.formation": ("黎明界 · 队伍编成", "DrawDawnFormation"),
    "dawn.presets": ("黎明界 · 队伍预设", "DrawMazePresets"),
    "dawn.relic-choice": ("黎明界 · 遗物三选一", "DrawMazeRelicChoice"),
    "dawn.relic-book": ("黎明界 · 遗物图鉴", "DrawMazeRelicBook"),
    "dawn.recruit": ("黎明界 · 招募", "DrawMazeRecruit"),
    "dawn.join": ("黎明界 · 加入演出", "DrawMazeJoin"),
    "dawn.event": ("黎明界 · 局内事件", "DrawDawnEvent"),
    "dawn.members": ("黎明界 · 同行角色", "DrawMazeMembers"),
    "dawn.inventory": ("黎明界 · 局内遗物", "DrawMazeInventory"),
    "dawn.overview": ("黎明界 · 远征总览", "DrawMazeOverview"),
    "dawn.collection": ("黎明界 · 收集记录", "DrawDawnCollection"),
    "dawn.score": ("黎明界 · 得分", "DrawDawnScore"),
    "dawn.chests": ("黎明界 · 宝箱与归还汇总", "DrawMazeChests"),
    "dawn.missions": ("黎明界 · 远征任务", "DrawDawnMissions"),
    "dawn.rewards": ("黎明界 · 远征奖励", "DrawDawnRewards"),
    "dawn.about": ("黎明界 · 远征说明", "DrawMazeAbout"),
    "dawn.series": ("黎明界 · 流派加成", "DrawMazeSeries"),
    "dawn.build": ("黎明界 · 流派详情", "DrawDawnBuild"),
    "dawn.area": ("黎明界 · 区域转换", "DrawLabyrinth", 'case "area":'),
    "dawn.resume": ("黎明界 · 继续战斗", "DrawLabyrinth", 'case "battle":'),
    "dawn.info": ("黎明界 · 说明弹窗", "DrawLabyrinth", "if(mazeInfo!=null)"),
    "dawn.shop-refresh-confirm": ("黎明界 · 刷新货架确认", "DrawMazeConfirmation"),
    "dawn.shop-exit-confirm": ("黎明界 · 离开商店确认", "DrawMazeConfirmation"),
    "dawn.retreat-confirm": ("黎明界 · 撤退确认", "DrawMazeConfirmation"),
}

POPUPS = set("""
home.calendar home.missions home.wallet home.materials home.notice characters.stats characters.skill-detail
characters.guide characters.filter characters.sort characters.party-dialog characters.party-name characters.party-clear
characters.party-copy characters.party-group characters.party-save characters.party-detail characters.party-tag
growth.autogrow growth.future-rank
growth.future-rank-choice growth.next-rank-summary growth.sources growth.recipe growth.craft-confirm
growth.equipment-slot growth.equipment-strengthen growth.equipment-functions growth.equipment-confirm
growth.training-confirm growth.receipt adventure.stage-detail adventure.formation study.scope study.decks records.backup-confirm
dawn.enemy dawn.series dawn.info dawn.shop-refresh-confirm dawn.shop-exit-confirm dawn.retreat-confirm
""".split())

LEX = re.compile(r'//[^\n]*|/\*[\s\S]*?\*/|@"(?:""|[^"])*"|"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'')
METHOD = re.compile(r"(?m)^\s*(?:(?:public|private|static|internal|virtual|sealed)\s+)*(?:void|bool|Rect|Texture2D|Vector2)\s+(\w+)\(([^\n{}]*)\)\s*\{")
CALL = re.compile(r"\b((?:GUI\.)?\w+)\s*\(")
RECT = re.compile(r"(?:new\s+)?Rect\s*\((.*)\)\s*$", re.S)
NUMBER = re.compile(r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)[fFdD]?")

CONTROLS = {
    **dict.fromkeys(("Type", "Label", "GUI.Label", "TextLine", "GUILayout.Label"), "text"),
    **dict.fromkeys(("Tile", "Button", "Btn", "UiButton", "HomeHit", "RosterControl", "QueryChoice", "ConfigChoice", "GUI.Button", "GUILayout.Button", "GUILayout.Toggle", "DawnCard"), "button"),
    **dict.fromkeys(("Fill", "Shade", "DrawCircle"), "fill"),
    **dict.fromkeys(("Sheet", "EquipmentSurface", "EquipmentRibbon", "DawnWindow", "DawnSoftPanel",
                     "DawnOptionPanel", "HudPlate"), "panel"),
    **dict.fromkeys(("UiTexture", "UiTextureUV", "GUI.DrawTexture", "GUI.DrawTextureWithTexCoords",
                     "DrawCultureCard", "FaceBox", "DawnScene", "DawnItem", "DawnRelicTile",
                     "EquipmentPageIcon", "DrawTrainingToken", "GrowthItemArt", "DrawAnimatedActor", "Stamp"), "image"),
    **dict.fromkeys(("GUI.TextField", "GUI.TextArea", "UiTextField", "GUILayout.TextField", "GUILayout.TextArea"), "input"),
    **dict.fromkeys(("Meter", "PortraitGauge", "DrawMeter"), "meter"),
    **dict.fromkeys(("GUI.BeginScrollView", "GUI.BeginGroup", "UiGroup"), "group"),
}


def mask(text):
    return LEX.sub(lambda match: re.sub(r"[^\n]", " ", match[0]), text)


def closing(text, start):
    brackets = {"(": ")", "{": "}", "[": "]"}
    stack = []
    for index in range(start, len(text)):
        char = text[index]
        if char in brackets:
            stack.append(brackets[char])
        elif char in brackets.values() and stack:
            if char != stack.pop():
                break
            if not stack:
                return index
    return None


def arguments(text):
    parts, start, depth = [], 0, 0
    for pos, char in enumerate(mask(text)):
        if char in "([{":
            depth += 1
        elif char in ")]}":
            depth -= 1
        elif char == "," and depth == 0:
            parts.append(text[start:pos].strip())
            start = pos + 1
    return [*parts, text[start:].strip()]


def literal(value):
    if value.startswith('"'):
        try:
            data = json.loads(value)
            if isinstance(data, str):
                return data
        except ValueError:
            pass
    return ""


def rect(value):
    result = RECT.fullmatch(value or "")
    if result:
        items = arguments(result[1])
        if len(items) == 4 and all(NUMBER.fullmatch(item) for item in items):
            return [float(item.rstrip("fFdD")) for item in items]
    return None


@lru_cache(maxsize=1)
def sources():
    index, images = {}, defaultdict(set)
    for path in sorted(ASSETS.glob("Brigade*.cs")):
        original = path.read_text(encoding="utf-8-sig")
        masked = mask(original)
        for match in METHOD.finditer(masked):
            if (end := closing(masked, match.end() - 1)) is not None:
                index.setdefault(match[1], []).append((path, original, match.end(), end))
        for item in re.finditer(r'\b(\w+)\s*=\s*(?:ContentTexture|Resources\.Load(?:<Texture2D>)?)\(\s*"([^"]+)"', original):
            images[item[1]].add(item[2])
    return index, images


def references(values, images, resources):
    out = set()
    for value in values:
        if (key := literal(value)) in resources:
            out.add(key)
        if "HomeDock/"+key in resources:
            out.add("HomeDock/"+key)
        if value in images:
            out.update(images[value] & resources.keys())
        for match in re.finditer(r'\b(?:ContentTexture|Resources\.Load(?:<Texture2D>)?)\(\s*"([^"]+)"', value):
            if match[1] in resources:
                out.add(match[1])
    return sorted(out)


def controls(method, resources, path_hint=None, selector=None, parents=(), prefix="", max_depth=2):
    methods, images = sources()
    variants = methods.get(method, ())
    found = next((item for item in variants if item[0].name == path_hint), None)
    if found is None:
        found = variants[0] if variants else None
    if found is None:
        return [], None
    path, original, begin, end = found
    shared_spans = []
    if selector:
        shared_party = method == "DrawLibraryDialog" and selector != "if(libraryDialog==7)"
        if shared_party:
            tag_branch = original.index("if(libraryDialog==7)",begin,end)
            tag_end = closing(mask(original),original.index("{",tag_branch))
            main_branch = original.index("if(libraryDialog==1)",tag_end,end)
            footer = original.index('if(Tile(new Rect(325,526,245,58)',main_branch,end)
            shared_spans = [(tag_end,main_branch),(footer,end)]
        lookup = "else Type(new Rect(325,290,550,160)" if selector=="party-default" else selector
        start = original.find(lookup, begin, end)
        if start < 0:
            raise ValueError(f"{method} 缺少源码分支 {selector}")
        if selector.startswith("case "):
            finish = original.find("break;", start, end)
            begin, end = start, finish if finish >= 0 else end
        elif selector=="party-default":
            branch_begin,branch_end=start,original.index(";",start,end)
        else:
            branch_begin = original.index("{", start)
            branch_end = closing(mask(original), branch_begin)
            if branch_end is None:
                raise ValueError(f"{method} 的源码分支无法读取")
    body = original[begin:end]
    body_mask = mask(body)
    assignments = {
        match[1]: match[2] for match in re.finditer(r"\b(?:var|Rect)\s+(\w+)\s*=\s*((?:new\s+)?Rect\s*\([^;]+\))\s*;", body)
    }
    origin = {"path": str(path), "line": original.count("\n", 0, begin) + 1, "method": method}
    result = []
    occurrences = defaultdict(int)
    for match in CALL.finditer(body_mask):
        call = match[1]
        if selector and not selector.startswith("case "):
            absolute = begin + match.start()
            if not branch_begin < absolute < branch_end:
                # Retain the common frame and footer while editing a branch.
                if shared_spans:
                    if not any(first<=absolute<last for first,last in shared_spans):
                        continue
                elif method not in ("DrawHomePanel","DrawEquipmentPageOverlay","DrawQueryPanel"):
                    continue
                elif call not in ("Fill","Sheet","EquipmentSurface","EquipmentRibbon","Type","Tile"):
                    continue
                elif absolute > branch_end and call not in ("Tile",):
                    continue
        if call not in CONTROLS and not (max_depth and call in methods and call.startswith(("Draw", "Dawn", "MazePanel")) and call not in parents + (method,)):
            continue
        if len(result) >= 90:
            break
        finish = closing(body_mask, match.end() - 1)
        if finish is None:
            continue
        params = arguments(body[match.end():finish])
        signature = call + "(" + " ".join(" ".join(params).split()) + ")"
        occurrences[signature] += 1
        identity = f"{prefix}/{method}/{signature}/{occurrences[signature]}"
        key = "source-" + hashlib.sha256(identity.encode()).hexdigest()[:18]
        site = dict(origin, line=original.count("\n", 0, begin + match.start()) + 1)
        kind = CONTROLS.get(call, "group")
        if call in ("Btn","TextLine","ConfigChoice","GUILayout.Label","GUILayout.Button","GUILayout.Toggle"):
            label = literal(params[0])
        else:
            label = literal(params[1]) if len(params) > 1 else ""
        value = params[0]
        coordinates = rect(assignments.get(value, value))
        source = dict(site, call=call, expression=signature[:900], coordinates=value,
                      materialArgs=[item[:300] for item in params])
        node = {"id": key, "kind": kind, "label": label or call, "managerSource": source}
        if coordinates:
            node["rect"] = coordinates
        if kind in ("text", "button", "input") and label:
            node["text"] = label
        if kind == "image":
            candidates = references(params, images, resources)
            if len(candidates) == 1:
                node["resource"] = candidates[0]
            if candidates:
                source["resources"] = candidates
            if call in ("UiTextureUV","GUI.DrawTextureWithTexCoords") and len(params)>2:
                if uv := rect(params[2]):
                    source["uv"] = uv
        if call not in CONTROLS:
            children, _ = controls(call, resources, parents=parents + (method,), prefix=key, max_depth=max_depth-1)
            if not children:
                continue
            node["children"] = children
            node["managerSource"]["transparent"] = not coordinates
        result.append(node)
    return result, origin


def draft_catalog(resources):
    result, origins = {}, {}
    for identifier, (title, method, *branch) in VIEWS.items():
        rows, origin = controls(method, resources, selector=branch[0] if branch else None)
        if not origin or not rows:
            raise ValueError(f"找不到页面定义或元素：{identifier} / {method}")
        origins[identifier] = origin
        popup = identifier in POPUPS
        keys, actions = {}, set()
        pending = [*rows]
        while pending:
            node = pending.pop()
            pending.extend(node.get("children", []))
            if node["kind"] != "button":
                continue
            if popup and node["label"] in ("取消","关闭","返回","取消 / 返回"):
                node["action"] = "template.close"
                keys["Escape"] = node["id"]
            else:
                node["action"] = "source." + node["id"].removeprefix("source-")
            actions.add(node["action"])
        result[identifier] = {"id": identifier, "title": title, "presentation": "popup" if popup else "page",
                              "nodes": rows, "actions": sorted(actions), "fields": [], "states": [], "widths": {},
                              "combinations": {}, "keys": keys}
    return result, origins


def native_layers(resources):
    result = {}
    for identifier, entry in COMPONENTS.items():
        rows, _ = controls(entry["render"], resources, entry["source"], max_depth=1)
        if rows:
            result[identifier] = rows
    result.update(battle_sample_layers(resources))
    return result


def battle_sample_layers(resources):
    """Expose the repeated combat layers using the source's preview slot order."""
    methods, _ = sources()

    def origin(method):
        path, original, start, _ = methods[method][0]
        return {"path": str(path), "line": original.count("\n", 0, start)+1, "method": method,
                "call": method, "expression": "BattleActorHeight / Foot · 按隔离阵容计算"}

    layers = defaultdict(list)
    for side, actors in (("player", ("kyaru","kokkoro","pecorine","hiyori","rei")),
                         ("enemy", ("mob200100","mob200300","enemy"))):
        for index, actor in enumerate(actors):
            slot = f"{side}-{index+1}"
            label = ("我方" if side=="player" else "敌方")+str(index+1)
            path = f"BattleAnimated/{actor}/idle/00"
            item = {"id": slot, "kind": "image", "label": label+" · 2D 人物",
                    "managerSource": origin("Foot"), "rect": {"field": "battle."+slot+".actor"},
                    "visible": {"field": "battle."+slot+".present"}}
            if path in resources:
                item["resource"] = path
            layers["battle-actors"].append(item)
            layers["battle-actors"].append({
                "id": slot+"-life", "kind": "meter", "label": label+" · 生命条",
                "managerSource": origin("DrawBattleActors"), "managerFollow": slot,
                "rect": {"field":"battle."+slot+".life"}, "visible":{"field":"battle."+slot+".present"},
                "value":{"field":"battle."+slot+".fraction"},
            })
            layers["battle-effects"].append({
                "id": slot+"-damage", "kind": "text", "label": label+" · 伤害数字",
                "managerSource": origin("DrawBattleOverlay"), "managerFollow": slot,
                "rect":{"field":"battle."+slot+".damage"}, "visible":{"field":"markTargets"},
                "text":{"field":"battle."+slot+".displayDamage"}, "size":27, "color":"white",
            })
    return layers
