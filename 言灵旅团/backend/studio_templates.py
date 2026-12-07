"""Authored Unity templates, stable element references and selective content releases."""

from contextlib import closing
from copy import deepcopy
from functools import lru_cache
import hashlib
import json
from pathlib import Path
import re
import secrets
import shutil
import sqlite3
import time

from content_runtime import ROOT, atomic_json, read


ID = re.compile(r"[a-z][a-z0-9_.-]{0,63}")
SESSION = re.compile(r"[a-f0-9]{20}")
STAMP = re.compile(r"[a-f0-9]{16}")
TARGET = re.compile(r"[A-Za-z0-9_./:-]{1,300}")
KINDS = {"group", "list", "fill", "panel", "image", "text", "meter", "native", "button", "input", "gesture"}
OUTCOMES = ("success", "failure", "cancel")
COMPONENTS = {
    "training-skill-icon": {"source": "BrigadeSkillPage.cs", "render": "DrawGrowthSkillIcon", "resources": ["Culture/role-attack","Culture/role-guard","Culture/role-support"]},
    "growth-confirm-stat-preview": {"source": "BrigadeEquipment.cs", "render": "DrawPreviewRows"},
    "battle-slice": {"source": "BrigadeBattleArt.cs", "render": "Slice"},
    "battle-stage-plate": {"source": "BrigadeBattleChrome.cs", "render": "HudPlate"},
    "battle-companion": {"source": "BrigadeCompanion.cs", "render": "DrawCompanionTrigger"},
    "battle-intent": {"source": "BrigadeBattleChrome.cs", "render": "DrawEnemyIntent"},
    "battle-boss-panel": {"source": "BrigadeTemplateBattleChrome.cs", "render": "DrawBattleChromeTemplateNative"},
    "battle-speed-icon": {"source": "BrigadeTemplateBattleChrome.cs", "render": "DrawBattleChromeTemplateNative"},
    "battle-life-gauge": {"source": "BrigadeBattleChrome.cs", "render": "PortraitGauge"},
    "battle-energy-gauge": {"source": "BrigadeBattleChrome.cs", "render": "PortraitGauge"},
    "training-slot": {"source": "BrigadeEquipmentPage.cs", "render": "EquipmentPageIcon"},
    "training-unique": {"source": "BrigadeGrowthPage.cs", "render": "DrawUniqueMarker"},
    "training-unique-sp": {"source": "BrigadeGrowthPage.cs", "render": "DrawUniqueMarker"},
    "training-unique-properties": {"source": "BrigadeGrowthPage.cs", "render": "UniquePropertyGrid"},
    "dawn-route-background": {"source": "BrigadeDawnRoute.cs", "render": "DawnRouteBackground", "resources": ["Dawn/route-depth-v3"]},
    "dawn-route-custom-background": {"source": "BrigadeTemplateDawnMap.cs", "render": "DrawDawnRouteTemplateNative"},
    "dawn-route-edge": {"source": "BrigadeDawnRoute.cs", "render": "DawnRouteStroke"},
    "dawn-route-node": {"source": "BrigadeDawnRoute.cs", "render": "DawnNodeArt", "resources": ["Dawn/node-props-v3"]},
    "dawn-route-rewards": {"source": "BrigadeDawnRoute.cs", "render": "DawnMapRewards"},
    "adventure-valley": {"source": "BrigadeQuestHub.cs", "render": "DrawQuestValley", "resources": ["QuestIcons/quest-valley-original"]},
    "adventure-chapter-art": {"source": "BrigadeStageFields.cs", "render": "DrawStageView"},
    "dawn-actor": {"source": "BrigadeDawnLanding.cs", "render": "DawnActor"},
    "study-layout-party": {"source": "BrigadeTemplateDawnAndStudy.cs", "render": "DrawStudyLayoutTemplateParty"},
    "study-layout-sample": {"source": "BrigadeTemplateDawnAndStudy.cs", "render": "DrawStudyLayoutTemplateSample"},
    "study-layout-slider": {"source": "BrigadeTemplateDawnAndStudy.cs", "render": "DrawStudyLayoutTemplateSlider"},
    "home-standing": {"source": "BrigadeHomeShell.cs", "render": "DrawHomeStanding"},
    "home-shade": {"source": "BrigadeTemplateHome.cs", "render": "DrawHomeTemplateNative"},
    "home-coin": {"source": "BrigadeHomeShell.cs", "render": "DrawCoin"},
    "home-member": {"source": "BrigadeCultureStage.cs", "render": "DrawCultureCard"},
    "home-banner": {"source": "BrigadeTemplateHome.cs", "render": "DrawHomeTemplateNative"},
    "home-page-dot": {"source": "BrigadeHomeShell.cs", "render": "DrawCircle"},
    "home-arrow": {"source": "BrigadeTemplateHome.cs", "render": "DrawHomeTemplateNative"},
    "home-round-art": {"source": "BrigadeArtVisual.cs", "render": "VisualRoundButtons"},
    "home-counter": {"source": "BrigadeHomeShell.cs", "render": "RedDot"},
    "home-greeting": {"source": "BrigadeHomeBoard.cs", "render": "DrawHomeGreeting"},
    "home-motion-clip": {"source": "BrigadeHomeBoard.cs", "render": "DrawHomeMotion"},
    "growth-surface": {"source": "BrigadeEquipmentPage.cs", "render": "EquipmentSurface"},
    "growth-ribbon": {"source": "BrigadeEquipmentPage.cs", "render": "EquipmentRibbon"},
    "growth-profile-art": {"source": "BrigadeCultureStage.cs", "render": "DrawCultureCard"},
    "growth-profile-fade": {"source": "BrigadeCultureStage.cs", "render": "DrawCultureCard"},
    "growth-future-ranks": {"source": "BrigadeFutureRanks.cs", "render": "DrawFutureRanks"},
    "adventure-background": {"source": "BrigadeMigratedTemplates.cs", "render": "DrawMigratedTemplateNative"},
    "adventure-token": {"source": "BrigadeEquipmentArt.cs", "render": "DrawTrainingToken"},
    "battle-background": {"source": "BrigadeStageFields.cs", "render": "DrawStageView", "resources": ["StageFields/plaza-battle-source", "StageFields/tower-battle-source"]},
    "battle-actors": {"source": "BrigadeCombatFlow.cs", "render": "DrawBattleSceneActors"},
    "battle-markers": {"source": "BrigadeMigratedTemplates.cs", "render": "DrawTemplateBattleMarkers"},
    "battle-effects": {"source": "BrigadePresentation.cs", "render": "DrawBattleOverlay"},
    "battle-portraits": {"source": "BrigadeUbLayer.cs", "render": "DrawUbButtons"},
    "settings-slider": {"source": "BrigadeSettings.cs", "render": "DrawSettingsTemplateSlider"},
    "dawn-window": {"source": "BrigadeDawnPages.cs", "render": "DawnWindow", "resources": ["Lobby/gilt", "UI/panel-glass"]},
    "dawn-relic": {"source": "BrigadeDawnRoute.cs", "render": "DawnRelicTile", "resources": ["Dawn/relic-atlas", "Lobby/gilt"]},
    "dawn-member": {"source": "BrigadeFormation.cs", "render": "FaceBox"},
    "dawn-navigation": {"source": "BrigadeHomeShell.cs", "render": "Dock"},
    "dawn-node": {"source": "BrigadeDawnRoute.cs", "render": "DawnNodeArt", "resources": ["Dawn/node-props-v3"]},
    "home-motion": {"source": "BrigadeHomeShell.cs", "render": "DrawHomeMotion"},
    "home-stamp": {"source": "BrigadeHomeShell.cs", "render": "Stamp"},
    "study-shell": {"source": "BrigadeTemplateViews.cs", "render": "DrawTemplateNative", "resources": ["Priconne/panel"]},
    "study-actor": {"source": "BrigadeTemplateViews.cs", "render": "DrawTemplateNative"},
    "study-face": {"source": "BrigadeTemplateViews.cs", "render": "DrawTemplateNative"},
    "study-plate": {"source": "BrigadeTemplateViews.cs", "render": "DrawTemplateNative"},
    "study-page": {"source": "BrigadeTemplateViews.cs", "render": "DrawTemplateNative"},
}
ASSETS = ROOT / "UnityProject/Assets"
DIRECTORY = ASSETS / "Resources/StudioTemplates"


@lru_cache(maxsize=1)
def bundled():
    return {file.stem: read(file) for file in sorted(DIRECTORY.glob("*.json"))}


def all_templates(document):
    return dict(bundled(), **document.get("templates", {}))


def nodes(rows):
    for node in rows:
        yield node
        yield from nodes(node.get("children", ()))


def patches(template):
    for state in template.get("states", []):
        yield state.get("patch", {})
    for name in ("widths", "combinations"):
        yield from template.get(name, {}).values()
    for node in nodes(template["nodes"]):
        for state in node.get("itemStates", []):
            yield state.get("patch", {})
        yield from node.get("itemOverrides", {}).values()


def validate_templates(doc, assets, *, additional_actions=(), disabled_templates=()):
    rows = doc.get("templates", {})
    if not isinstance(rows, dict) or len(rows) > 200:
        raise ValueError("页面模板清单无效")
    known_actions = {action for template in bundled().values() for action in template["actions"]}
    known_actions.update("open:" + identifier for identifier in all_templates(doc))
    known_actions.update(additional_actions)
    known_actions.difference_update("open:" + identifier for identifier in disabled_templates)
    known_actions.add("template.close")
    shared = doc.get("template_flows", {})
    validate_flows(shared, known_actions)
    for identifier, definition in rows.items():
        if not isinstance(definition, dict) or not ID.fullmatch(identifier) or definition.get("id") != identifier:
            raise ValueError("页面模板 ID 无效")
        if not isinstance(definition.get("title"), str) or not definition["title"].strip():
            raise ValueError("请输入模板标题")
        if not isinstance(definition.get("nodes"), list):
            raise ValueError("模板缺少元素列表")
        if definition.get("presentation", "page") not in ("page", "popup"):
            raise ValueError("模板展现方式无效")
        local = definition.get("flows", {})
        validate_flows(local, known_actions)
        if type(definition.get("breakpoint", 1000)) is not int or not 320 <= definition.get("breakpoint", 1000) <= 4200:
            raise ValueError("宽窄布局阈值须为 320 至 4200 像素")
        index = {}
        for node in nodes(definition["nodes"]):
            if not isinstance(node, dict) or not ID.fullmatch(node.get("id", "")) or node["id"] in index:
                raise ValueError("元素缺少唯一标识")
            if node.get("kind") not in KINDS:
                raise ValueError("未知模板元素类型")
            index[node["id"]] = node
            if node.get("component") and node["component"] not in COMPONENTS:
                raise ValueError("未知 Unity 组件")
        if len(index) > 500:
            raise ValueError("单模板元素上限为 500")
        states = set()
        for state in definition.get("states", []):
            if not ID.fullmatch(state.get("id", "")) or state["id"] in states or "when" not in state:
                raise ValueError("布局状态缺少唯一标识或条件")
            states.add(state["id"])
        for patch in patches(definition):
            if not isinstance(patch, dict) or set(patch)-index.keys():
                raise ValueError("有状态覆盖引用了不存在的元素")
        objects = list(index.values()) + [props for patch in patches(definition) for props in patch.values()]
        for props in objects:
            if props.get("action") and props["action"] not in known_actions:
                raise ValueError("按钮操作不在游戏操作目录中")
            flow = props.get("flow")
            if flow and flow not in local and flow not in shared:
                raise ValueError("按钮引用的操作流程不存在")
            for action in props.get("gestures", {}).values():
                if action not in known_actions:
                    raise ValueError("手势操作不在游戏操作目录中")
            asset = props.get("asset")
            if asset and (not isinstance(asset, str) or asset not in assets or assets[asset]["file"].endswith(".wav")):
                raise ValueError("请选择项目中的图片素材")
            resource = props.get("resource")
            if resource and (not isinstance(resource, str) or ".." in resource or not re.fullmatch(r"[\w./-]+", resource)):
                raise ValueError("无效的 Unity 素材路径")
            rect = props.get("rect")
            if rect is not None:
                if isinstance(rect, list):
                    if len(rect) != 4 or any(type(v) not in (int, float) or not -6000 <= v <= 6000 for v in rect):
                        raise ValueError("元素坐标格式无效")
                elif not isinstance(rect, dict) or not isinstance(rect.get("field"), str):
                    raise ValueError("元素坐标需要是四个数值或游戏数据绑定")
        if any(target not in index or index[target]["kind"] != "button"
               for target in definition.get("keys", {}).values()):
            raise ValueError("快捷键没有对应的按钮")


def validate_flows(group, actions):
    if not isinstance(group, dict) or len(group) > 250:
        raise ValueError("操作流程清单无效")
    for identifier, flow in group.items():
        if not ID.fullmatch(identifier) or not isinstance(flow, dict):
            raise ValueError("操作流程 ID 无效")
        steps = flow.get("steps")
        if not isinstance(steps, dict) or not steps or len(steps)>80 or flow.get("entry") not in steps:
            raise ValueError("操作流程缺少有效起点")
        for name, step in steps.items():
            if not ID.fullmatch(name) or not isinstance(step, dict) or step.get("action") not in actions:
                raise ValueError("操作流程中有无效步骤")
            if any(step.get(outcome) and step[outcome] not in steps for outcome in OUTCOMES):
                raise ValueError("操作分支指向了不存在的步骤")
        visiting, checked = set(), set()

        def walk(name):
            if name in visiting:
                raise ValueError("操作流程存在循环")
            if name in checked:
                return
            visiting.add(name)
            for outcome in OUTCOMES:
                if step := steps[name].get(outcome):
                    walk(step)
            visiting.remove(name)
            checked.add(name)

        for name in steps:
            walk(name)


def studio_snapshot(studio):
    from studio_history import document
    active = document(read(studio.manifest))
    draft = studio.draft_doc()
    components={key:dict(item,path=str(ASSETS/item["source"])) for key,item in COMPONENTS.items()}
    assets={key:dict(item,path=str(studio.draft.parent/"blobs"/item["file"])) for key,item in draft["assets"].items()}
    return {"draft": all_templates(draft), "published": all_templates(active),
            "assets": assets, "components": components,
            "resourcePaths": {key:str(path) for key,path in studio.resources().items()},
            "resourceOverrides": draft["resource_overrides"],
            "flows": draft.get("template_flows", {}),
            "unmatched": draft.get("ui_edits", {}),
            "origins": {identifier: str(DIRECTORY / (identifier + ".json")) for identifier in bundled()}}


def save_template(studio, body):
    template = body["template"]
    doc = studio.draft_doc()
    doc.setdefault("templates", {})[template["id"]] = template
    return studio.save(doc)


def save_flow(studio, body):
    flow = body["flow"]
    doc = studio.draft_doc()
    group = doc.setdefault("template_flows", {})
    group[flow["id"]] = flow
    return studio.save(doc)


def design_options(doc, body, mode):
    if mode != "custom" or not isinstance(body, dict):
        raise ValueError("样例预览需要使用自定义隔离会话")
    identifier = body.get("template")
    definition = all_templates(doc).get(identifier)
    if not definition:
        raise ValueError("没有这个模板")
    width = body.get("width", 1200)
    if type(width) is not int or not 480 <= width <= 2560:
        raise ValueError("预览宽度须为 480 至 2560 像素")
    state = body.get("state") or ""
    if state and state not in {s["id"] for s in definition.get("states", [])}:
        raise ValueError("没有这个布局状态")
    branch = body.get("branch", "success")
    if branch not in OUTCOMES:
        raise ValueError("未知操作预览分支")
    values = body.get("values", {})
    if not isinstance(values, dict) or len(json.dumps(values,ensure_ascii=False))>12000:
        raise ValueError("预览数据无效")
    return {"template":identifier,"width":width,"state":state,"branch":branch,"values":values}


def lookup_variant(template, category, key):
    if category == "state":
        return next((state for state in template.get("states", []) if state["id"] == key), None)
    return template.get({"width": "widths", "combination": "combinations"}[category], {}).get(key)


def required_nodes(target, source, wanted):
    index = {node["id"] for node in nodes(target["nodes"])}
    dependencies = []

    def merge(source_rows, output):
        for node in source_rows:
            node_id = node["id"]
            children = node.get("children", [])
            needed = node_id in wanted or any(child["id"] in wanted for child in nodes(children))
            if not needed:
                continue
            existing = next((value for value in output if value["id"] == node_id), None)
            if existing is None:
                if node_id in index:
                    raise ValueError(f"元素 {node_id} 的上级结构已变化，请先发布该元素所在布局")
                existing = deepcopy(node)
                if children:
                    existing["children"] = []
                output.append(existing)
                index.add(node_id)
                dependencies.append({"kind": "element", "id": node_id, "label": node["label"]})
            if children:
                merge(children, existing.setdefault("children", []))

    merge(source["nodes"], target["nodes"])
    if wanted-index:
        raise ValueError("状态依赖的元素在当前模板中不存在")
    return dependencies


def scoped_document(current, source, scopes):
    from studio_history import pin_dependencies
    if not isinstance(scopes, list) or not scopes or len(scopes) > 200:
        raise ValueError("请选择要发布或恢复的模板范围")
    result = deepcopy(current)
    incoming = all_templates(source)
    chosen = result.setdefault("templates", {})
    changes = []

    def include_templates(selected, dependencies):
        def visit(value):
            if isinstance(value, list):
                for child in value:
                    visit(child)
            elif isinstance(value, dict):
                action=value.get("action")
                if isinstance(action,str) and action.startswith("open:"):
                    identifier=action[5:]
                    if identifier not in chosen and identifier not in bundled():
                        related=incoming.get(identifier)
                        if related is None:
                            raise ValueError(f"操作引用的模板 {identifier} 不存在")
                        adopted=deepcopy(related)
                        chosen[identifier]=adopted
                        dependencies.append({"kind":"template","id":identifier,"label":adopted["title"]})
                        pin_dependencies(result,source,adopted)
                        pin_flow(adopted,adopted,related,dependencies)
                        visit(adopted)
                for child in value.values():
                    visit(child)
        visit(selected)

    def pin_flow(compose, target, template, dependencies):
        references = source.get("template_flows", {})
        published = current.get("template_flows", {})
        flows = target.setdefault("flows", {})

        def inspect(value):
            if isinstance(value, list):
                for child in value:
                    inspect(child)
            elif isinstance(value, dict):
                key = value.get("flow")
                local_source=template.get("flows", {})
                resolved=local_source.get(key) if isinstance(key, str) else None
                if resolved is None and isinstance(key, str) and key in references and references[key]!=published.get(key):
                    resolved=references[key]
                if isinstance(key, str) and resolved is not None and resolved!=flows.get(key):
                    graph = deepcopy(resolved)
                    fingerprint = hashlib.sha256(json.dumps(graph,sort_keys=True).encode()).hexdigest()[:20]
                    local = "flow-" + fingerprint
                    graph["id"] = local
                    flows[local] = graph
                    value["flow"] = local
                    dependencies.append({"kind":"flow", "id":local, "label":graph.get("title",key)})
                for child in list(value.values()):
                    if child is not flows:
                        inspect(child)

        inspect(compose)
        if not flows:
            target.pop("flows", None)

    for scope in sorted(set(scopes), key=lambda part: (part.count("/"), part)):
        identifier, *parts = scope.split("/")
        if not ID.fullmatch(identifier):
            raise ValueError("模板标识无效")
        template = incoming.get(identifier)
        if not parts:
            dependencies = []
            if template is None:
                chosen.pop(identifier, None)
            else:
                chosen[identifier] = deepcopy(template)
                pin_dependencies(result, source, chosen[identifier])
                pin_flow(chosen[identifier], chosen[identifier], template, dependencies)
                include_templates(chosen[identifier],dependencies)
            changes.append({"scope": scope, "label": template["title"] if template else identifier, "dependencies": dependencies})
            continue
        if len(parts) != 2 or parts[0] not in ("state", "width", "combination") or template is None:
            raise ValueError("请选择已有的状态或窗口布局")
        category, key = parts
        target = chosen.setdefault(identifier, deepcopy(bundled().get(identifier)))
        if target is None:
            raise ValueError("新建模板须先发布其基础布局")
        variant = deepcopy(lookup_variant(template, category, key))
        dependencies = []
        if variant is not None:
            patch = variant.get("patch", {}) if category == "state" else variant
            dependencies = required_nodes(target, template, set(patch))
            pin_dependencies(result, source, variant)
            pin_flow(variant, target, template, dependencies)
            include_templates(variant,dependencies)
            include_templates(target.get("flows",{}),dependencies)
            # Included elements can themselves reference a draft asset.
            for node in nodes(target["nodes"]):
                if any(dep["id"] == node["id"] for dep in dependencies):
                    pin_dependencies(result, source, node)
        if category == "state":
            values = target.setdefault("states", [])
            values[:] = [item for item in values if item["id"] != key]
            if variant is not None:
                values.append(variant)
        else:
            values = target.setdefault({"width": "widths", "combination": "combinations"}[category], {})
            if variant is None:
                values.pop(key, None)
            else:
                values[key] = variant
        changes.append({"scope": scope, "label": template["title"], "dependencies": dependencies})
    return result, changes


def receipt(doc, head, changes):
    data = json.dumps([doc, head, changes], sort_keys=True, ensure_ascii=False, allow_nan=False).encode()
    return hashlib.sha256(data).hexdigest()


def trial_descriptor(studio, identifier):
    if not isinstance(identifier, str) or not SESSION.fullmatch(identifier):
        raise ValueError("试玩编号无效")
    folder = studio.preview / identifier
    descriptor = read(folder / "session.json")
    if not descriptor.get("template_editor"):
        raise ValueError("请选择从模板编辑器启动的试玩")
    return folder, descriptor


def trial_command(studio, body):
    folder, _ = trial_descriptor(studio, body["session"])
    steps = body.get("steps", [])
    if not isinstance(steps, list) or len(steps) > 512:
        raise ValueError("试玩操作列表无效")
    for step in steps:
        if step.get("type") not in ("click", "key", "text", "gesture", "scroll") or not TARGET.fullmatch(step.get("target", "")):
            raise ValueError("试玩操作缺少有效的模板元素标识")
        value = step.get("value", "")
        if not isinstance(value, str) or len(value) > 240:
            raise ValueError("试玩输入超出限制")
    destination=folder/"template-command.json"
    if destination.is_file() and body.get("close") is not True:
        pending=read(destination)
        if pending.get("close") or not (folder/("template-"+pending["stamp"]+".json")).is_file():
            raise ValueError("Unity 仍在处理这轮操作")
    stamp = secrets.token_hex(8)
    payload = {
        "stamp": stamp, "steps": steps, "expect": body.get("expect"), "close": body.get("close") is True,
        "reload": body.get("reload") is True,
    }
    for attempt in range(4):
        try:
            atomic_json(destination,payload)
            break
        except PermissionError:
            if attempt==3:
                raise
            time.sleep(.03)
    return {"stamp": stamp}


def trial_status(studio, body):
    folder, _ = trial_descriptor(studio, body["session"])
    stamp = body["stamp"]
    if not STAMP.fullmatch(stamp):
        raise ValueError("试玩消​​息编号无效")
    path = folder / ("template-" + stamp + ".json")
    return read(path) if path.is_file() else {"pending": True}


def recorded_cases(studio):
    location = studio.directory / "template-cases.json"
    return read(location) if location.is_file() else {}


def stable_trial_save(source, destination):
    source=source.resolve()

    def manifest():
        rows={}
        for file in source.rglob("*"):
            if file.is_symlink() or not file.is_file() or not file.resolve().is_relative_to(source):
                continue
            relative=file.relative_to(source)
            if any(part=="backups" for part in relative.parts) or file.name.endswith((".lock",".log","-shm")):
                continue
            with file.open("rb") as stream:
                rows[relative]=hashlib.file_digest(stream,"sha256").hexdigest()
        return rows

    before=manifest()
    for relative,expected in before.items():
        target=destination/relative
        target.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(source/relative,target)
        with target.open("rb") as stream:
            if hashlib.file_digest(stream,"sha256").hexdigest()!=expected:
                raise ValueError("试玩正在保存，请在操作结算后重新开始录制")
    if before!=manifest():
        raise ValueError("试玩在复制期间发生变化，请重试")


def record_start(studio, body):
    folder, session=trial_descriptor(studio,body["session"])
    frame=trial_status(studio,body)
    start=frame.get("actual",{})
    if frame.get("error") or start.get("busy") is not False or session.get("template_design"):
        raise ValueError("请在隔离试玩画面稳定后开始录制")
    if start.get("template") not in ("dawn.shop","dawn.buy","dawn.receipt","battle.study","settings.study-layout","dawn.route"):
        raise ValueError("请选择路线地图、远征商店、购买确认、回执、学习卡或学习框设置作为录制起点")
    identifier=secrets.token_hex(10)
    root=studio.directory/"template-cases"/identifier
    root.mkdir(parents=True)
    stable_trial_save(Path(session["save"]),root/"save")
    for name in ("template-page-state.json","template-reading.json"):
        if (folder/name).is_file():
            shutil.copyfile(folder/name,root/name)
    original=Path(session["pack"])
    if session["live"]:
        pack=studio.bundle(studio.draft_doc(),root/"pack")
    else:
        shutil.copytree(original.parent,root/"pack")
        pack=root/"pack/document.json"
    value={"id":identifier,"session":folder.name,"start":start,"inputIndex":len(frame["inputs"]),
           "pack":str(pack),"mode":session["mode"],"player":session["player"],"sourceSave":session["save"]}
    atomic_json(root/"start.json",value)
    return {"id":identifier}


def record_end(studio, body):
    identifier=body.get("id")
    if not isinstance(identifier,str) or not SESSION.fullmatch(identifier):
        raise ValueError("录制编号无效")
    root=studio.directory/"template-cases"/identifier
    data=read(root/"start.json")
    if data["session"]!=body.get("session"):
        raise ValueError("录制须在同一个隔离会话完成")
    frame=trial_status(studio,body)
    if frame.get("pending") or frame.get("error") or frame["actual"]["busy"]:
        raise ValueError("请等待最后一步操作结束")
    label=body.get("label","").strip()
    steps=frame["inputs"][data["inputIndex"]:]
    if not label or len(label)>96 or not steps:
        raise ValueError("填写用例名称并录制至少一步操作")
    final_keys=("template","state","route","modal","shopSelection","dawnMoney","dawnStock","notice","inputs")
    if data["start"]["template"]=="battle.study":
        final_keys += ("cardOpen","cardPage","cardOffset","cardToken","cardAnswer","turn")
    if data["start"]["template"]=="settings.study-layout":
        final_keys += ("studyLayoutDraft",)
    if data["start"]["template"]=="dawn.route":
        final_keys += ("mapPan",)
    expected={name:frame["actual"][name] for name in final_keys}
    for key,value in body.get("checkpoints",{}).items():
        if key not in final_keys:
            raise ValueError("未知验收字段")
        expected[key]=value
    cases=recorded_cases(studio)
    cases[identifier]=dict(data,label=label,steps=steps,expect=expected)
    atomic_json(studio.directory/"template-cases.json",cases)
    return {"id":identifier,"steps":len(steps)}


def rebind_studio_collection(save, original):
    demo=save/"study-adventure/demo"
    marker=read(demo/".studio-collection.json")
    if not re.fullmatch(r"[a-f0-9]{32}", marker["id"]) or not (demo/"collection.anki2").is_file():
        raise ValueError("录制起点缺少隔离示例牌组")
    previous=(Path(original)/"study-adventure/demo/collection.anki2").resolve()
    with closing(sqlite3.connect(save/"study-adventure/session.sqlite")) as db, db:
        def rebind(source):
            if not (source.get("demo") is True and Path(source["file"]).resolve()==previous):
                raise ValueError("录制起点使用了隔离目录以外的牌组")
            source["file"]=str(demo/"collection.anki2")

        for key, row in db.execute("SELECT k,v FROM items WHERE k IN ('source','active')").fetchall():
            value=json.loads(row)
            rebind(value if key=="source" else value["source"])
            db.execute("UPDATE items SET v=? WHERE k=?", (json.dumps(value,ensure_ascii=False), key))

def replay_case(studio, body):
    from content_studio import player_for
    saved=recorded_cases(studio).get(body.get("id"))
    if saved is None:
        raise ValueError("没有找到录制用例")
    mode=saved["mode"]
    active=studio.launches.get(mode)
    if active and active.poll() is None:
        raise ValueError("请先正常结束同类试玩窗口")
    folder=studio.preview/secrets.token_hex(10)
    folder.mkdir(parents=True)
    save=folder/"save"
    root=studio.directory/"template-cases"/saved["id"]
    shutil.copytree(root/"save",save)
    entry={"battle.study":"study","settings.study-layout":"settings-layout"}.get(saved["start"]["template"],"dawn")
    for name in ("template-page-state.json","template-reading.json"):
        if (root/name).is_file():
            shutil.copyfile(root/name,folder/name)
    if entry=="study":
        rebind_studio_collection(save,saved["sourceSave"])
    current=body.get("current") is True
    if current:
        pack=studio.bundle(studio.draft_doc(),folder/"pack")
    else:
        shutil.copytree(root/"pack",folder/"pack")
        pack=folder/"pack/document.json"
    player=player_for(studio.ready(True) if current else saved["player"],True)
    desc={"mode":mode,"player":str(player),"pack":str(pack),"save":str(save),"frame":str(folder/"unused.png"),
          "live":"","seed":{},"template_editor":True,"template_entry":entry,"template_restore":saved["start"]}
    path=folder/"session.json"
    atomic_json(path,desc)
    stamp=trial_command(studio,{"session":folder.name,"steps":saved["steps"],"expect":saved["expect"]})["stamp"]
    return dict(studio.run_session(path,mode),stamp=stamp)
