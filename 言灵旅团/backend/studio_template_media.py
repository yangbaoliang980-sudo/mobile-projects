"""Asset provenance for template authoring, obtained from definitions and source files."""
from collections import defaultdict
from copy import deepcopy
from functools import cached_property, lru_cache
import re

from content_runtime import read
import studio_source_templates as source
from studio_templates import COMPONENTS, nodes


QUOTED = re.compile(r'"([A-Za-z0-9_. /-]+)"')
LOAD = re.compile(r'\b(?:ContentTexture|Resources\.Load<Texture2D>)\(')
DRAW = re.compile(r'\b(UiTexture(?:UV)?|GUI\.DrawTexture(?:WithTexCoords)?|Slice|Stamp|HomeIcon|Flare|Sheet)\(')
PATH = re.compile(r'[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_. -]+)+')
COMPONENT_METHODS = {
    "home-standing": "DrawHomeMotion", "home-motion-clip": "DrawHomeMotion",
    "home-banner": "DrawHomeTemplateNative", "home-arrow": "DrawHomeTemplateNative",
    "battle-background": "DrawStageView", "battle-actors": "DrawAnimatedActor",
    "battle-effects": "DrawAnimatedContact", "battle-portraits": "DrawUbButtons",
    "battle-life-gauge": "PortraitGauge", "battle-energy-gauge": "PortraitGauge",
    "dawn-relic": "DawnItem", "dawn-route-background": "PaintDawnRouteBackground",
    "dawn-window": "DawnWindow", "growth-profile-art": "DrawCultureCard",
    "growth-surface": "EquipmentSurface", "dawn-actor": "DawnActor",
}
COMPOSITE_CALLS = {
    "Sheet": ("Lobby/gilt", "UI/panel-glass"),
    "EquipmentSurface": (), "EquipmentRibbon": (),
    "DawnWindow": ("Lobby/gilt", "UI/panel-glass"),
}
PROCEDURAL = {
    "home-shade", "home-counter", "home-page-dot", "home-coin", "battle-markers",
    "dawn-route-edge", "growth-profile-fade", "study-layout-slider", "settings-slider",
    "study-face", "study-page", "study-layout-sample", "growth-surface", "growth-ribbon",
    "growth-confirm-stat-preview", "training-unique-properties", "adventure-token",
    "battle-stage-plate", "battle-intent", "battle-boss-panel", "study-plate",
}
VISUAL_CALLS = {
    "DawnScene": ("Dawn/dawn-scenes-v2",), "DawnItem": ("Dawn/relic-atlas",),
    "DawnRelicTile": ("Dawn/relic-atlas",), "GrowthItemArt": ("Equipment/growth-items-v1",),
    "EquipmentPageIcon": tuple(f"Equipment/equip-{i:02d}" for i in (1,2,4,5,6)),
    "FaceBox": tuple("Culture/unit-"+i for i in ("105831","105931","106031","100131","100231","100331","101031")),
    "DrawCultureCard": tuple("Culture/"+i for i in ("105831","105931","106031","100131","100231","100331","101031")),
}
DYNAMIC_COMPONENTS = {
    "home-standing","home-member","home-motion","home-motion-clip","home-banner","home-arrow",
    "growth-profile-art","dawn-actor","dawn-member","study-actor","battle-background","adventure-chapter-art",
    "dawn-route-custom-background","home-stamp","training-slot","training-unique","training-unique-sp",
}
LAYERED_COMPONENTS = {"dawn-window","dawn-relic","battle-actors","battle-effects","battle-portraits",
                      "dawn-navigation","study-layout-party","growth-future-ranks"}
SOURCE_VARIABLES = {
    ("DrawDawnEvent","artwork"):"managed", ("DrawCompanion","art"):"Companions/yandeng",
    ("DrawHomeMotion","authored"):"managed", ("DrawHomeMotion","t"):"home-motion",
    ("DrawUbSequence","drawn"):"managed",
    ("StageDialog","authored"):"managed", ("DawnActor","art"):"managed",
    ("DrawFinalParty","tex"):"rig", ("DrawLiveExample","art"):"stage",
    ("DrawRosterToolbar","end"):"Culture/cap-white Culture/cap-blue",
    ("DrawRosterToolbar","background"):"Culture/list-rest Culture/list-active",
    ("DrawStatSheet","profileFade"):"procedural", ("DawnFade","dawnFade"):"procedural",
    ("StageDialog","mapDiamond"):"MapNodes/diamond",
}


def quoted(text):
    return QUOTED.findall(text or "")


def marker(method, token=None):
    entries = source.sources()[0].get(method, ())
    if not entries:
        return {}
    file, content, start, end = entries[0]
    position = content.find(token, start, end) if token else start
    return {"path": str(file), "line": content.count("\n", 0, max(start, position))+1, "method": method}


def array_values(file, name):
    content = (source.ASSETS / file).read_text(encoding="utf-8-sig")
    match = re.search(r'\b'+re.escape(name)+r'\s*=\s*\{([^{}]+)\}', content)
    return quoted(match[1]) if match else []


def normalize(key):
    return key.replace("portrait_battle_gauge_", "battle_gauge_")


def call_resources(call, expression, bindings, args=None):
    """Resolve literal draw arguments and direct file-loading aliases."""
    start = expression.find("(")
    if args is None:
        args = source.arguments(expression[start+1:-1]) if start >= 0 else []
    if call in ("Slice", "Flare"):
        value = args[-1] if args else ""
        return {"LiveBattle/"+normalize(key) for key in quoted(value) if key and key!="portrait_"}
    if call in ("Stamp", "HomeIcon"):
        return {"HomeDock/"+key for key in quoted(args[-1] if args else "") if key}
    if call in ("Tile",):
        primary = args[2] if len(args)>2 else "false"
        keys = ["main"] if primary=="true" else ["sub"] if primary=="false" else ["main","sub"]
        return {"LiveBattle/common_btn_middle_"+key for key in keys}
    if call in COMPOSITE_CALLS:
        return set(COMPOSITE_CALLS[call])
    if call in VISUAL_CALLS:
        return set(VISUAL_CALLS[call])
    if call not in ("UiTexture", "UiTextureUV", "GUI.DrawTexture", "GUI.DrawTextureWithTexCoords") or len(args)<2:
        return set()
    value = args[1]
    result = {key for key in quoted(value) if PATH.fullmatch(key)}
    for alias in re.findall(r'\b\w+\b', source.mask(value)):
        result.update(bindings.get(alias, ()))
    return result


@lru_cache(maxsize=1)
def alias_index():
    _, aliases = source.sources()
    bindings = defaultdict(set, {key:{item for item in items if PATH.fullmatch(item)} for key,items in aliases.items()})
    # Keep literal textures restricted to the value of the load expression.
    for file in source.ASSETS.glob("Brigade*.cs"):
        content = file.read_text(encoding="utf-8-sig")
        masked = source.mask(content)
        for found in LOAD.finditer(masked):
            end = source.closing(masked, found.end()-1)
            if end is None:
                continue
            before = masked[max(0, found.start()-80):found.start()]
            assignment = re.search(r'\b(\w+)\s*=\s*$', before)
            value = source.arguments(content[found.end():end])[0]
            if assignment and (key := source.literal(value)) and PATH.fullmatch(key):
                bindings[assignment[1]].add(key)
    bindings["cultureCards"].update("Culture/"+item for item in array_values("BrigadeCultureStage.cs","cultureCardIds"))
    bindings["cultureFaces"].update("Culture/unit-"+item for item in array_values("BrigadeCultureStage.cs","cultureCardIds"))
    for name, key in (("plazaView","StageFields/plaza-battle-source"),("towerView","StageFields/tower-battle-source"),
                      ("dawnItems","Dawn/relic-atlas"),("homeBackdrop","ArtV1/bg-home-v1"),
                      ("homeArrow","HomeKyaru/home-arrow"),("homeAdventure","HomeKyaru/home-adventure")):
        bindings[name].add(key)
    return bindings


def method_text(method, component=None):
    entries = source.sources()[0].get(method, ())
    if not entries:
        return "", {}
    path, original, start, end = entries[0]
    text = original[start:end]
    if component:
        # Most components share a dispatch method. Inspect the matching arm only.
        entry = re.search(r'case\s+"'+re.escape(component)+r'"\s*:', text)
        if entry:
            offset = entry.end()
            next_case = re.search(r'\b(?:case\s+"[^"]+"|default)\s*:', text[offset:])
            start += offset
            end = start+next_case.start() if next_case else end
            text = original[start:end]
    return text, {"path": str(path), "line": original.count("\n", 0, start)+1, "method": method}


def location(value):
    return {key:value[key] for key in ("path","line","method","call") if key in value}


@lru_cache(maxsize=128)
def method_resources(method, component=None):
    text, site = method_text(method, component)
    masked = source.mask(text)
    evidence = {}
    for match in DRAW.finditer(masked):
        end = source.closing(masked,match.end()-1)
        if end is not None:
            expression = text[match.start():end+1]
            for key in call_resources(match[1],expression,alias_index()):
                evidence[key] = dict(site,line=site["line"]+text.count("\n",0,match.start()),call=match[1])
    return evidence


def metadata(file, key, site, *, uv=None, label=None):
    result = {"key":key,"path":str(file) if file else None,"site":site,"status":"linked" if file else "missing"}
    if uv is not None:
        result["uv"] = uv
    if label is not None:
        result["label"] = label
    return result


class TemplateMedia:
    def __init__(self, manager):
        self.manager = manager
        self.resources = manager.studio.resources()

    def file(self, key, site=None, **extra):
        file = self.resources.get(key)
        result = metadata(file, key, site or {}, **extra)
        if not file:
            result["declaredPath"] = str(source.ASSETS/"Resources"/(key+".png"))
        return result

    def evidence(self, record, template_id=None):
        site = record.get("managerSource", {})
        component = record.get("component")
        call = site.get("call")
        candidates = {}
        if record.get("resource"):
            candidates[record["resource"]] = location(site)
        for key in site.get("resources", []):
            candidates.setdefault(key,location(site))
        if call:
            for key in call_resources(call, site.get("expression",""), alias_index(),site.get("materialArgs")):
                candidates.setdefault(key,location(site))
            if call in ("RosterControl","QueryChoice"):
                candidates.update(method_resources(call))
            if call=="QueryChoice":
                candidates.update({key:marker("LoadQueryArt") for key in ("RosterQuery/radio-on","RosterQuery/radio-off","RosterQuery/check-off")})
            if call=="ConfigChoice":
                candidates["MapNodes/action"] = marker("ConfigChoice")
        args = site.get("materialArgs",[])
        variable = args[1] if len(args)>1 else ""
        source_type = SOURCE_VARIABLES.get((site.get("method"),variable))
        if source_type and "/" in source_type:
            candidates.update({key:location(site) for key in source_type.split()})
        if call in ("UiTexture","UiTextureUV") and variable.startswith("heroes["):
            candidates.update({key:marker("LoadCultureArt") for key in VISUAL_CALLS["DrawCultureCard"]})
        if call in ("UiTexture","UiTextureUV") and variable.startswith("roleIcons["):
            candidates.update({key:marker("LoadCultureArt") for key in ("Culture/role-attack","Culture/role-guard","Culture/role-support")})
        if call in ("UiTexture","UiTextureUV") and variable.startswith("art2Badges["):
            candidates.update({"ElementBadges/"+item:marker("EnsureArt2","art2Badges[i]")
                               for item in array_values("BrigadeArtBatch2.cs","art2ElementKeys")})
        if call=="DrawAnimatedActor":
            source_type = "rig"
            candidates.update({clips["idle"][0]["key"]:marker("DrawRigFrame")
                               for rig in self.variants["rigs"].values() if (clips:=rig["clips"]).get("idle")})
        if not call and record["kind"]=="button" and not record.get("resource"):
            style = record.get("style","tile")
            if style in ("tile","confirm-tile"):
                default = ["main","sub"] if isinstance(record.get("primary"),dict) else ["main" if record.get("primary") else "sub"]
                candidates.update({"LiveBattle/common_btn_middle_"+key:marker("Tile","Slice(") for key in default})
            elif style=="hud":
                candidates["LiveBattle/battle_btn_menu"] = marker("HudButton","Slice(")
            elif style in ("medallion","home-capsule"):
                candidates["HomeKyaru/home-capsule"] = marker("DrawHomeTemplateNative")
        if component:
            meta = COMPONENTS.get(component,{})
            method = COMPONENT_METHODS.get(component,meta.get("render"))
            if method:
                candidates.update(method_resources(method,component))
            for key in meta.get("resources", []):
                if component not in ("dawn-relic", "dawn-window"):
                    candidates.setdefault(key,marker(method) if method else {})
            if component=="battle-slice" and isinstance(record.get("text"),str):
                candidates.setdefault("LiveBattle/"+normalize(record["text"]),marker("Slice"))
            if component=="home-stamp" and isinstance(record.get("text"),str):
                if record["text"]:
                    candidates.setdefault("HomeDock/"+record["text"],marker("Stamp"))
            if component in ("dawn-member", "study-actor"):
                candidates.update({key:marker("FaceBox","var art") for key in VISUAL_CALLS["FaceBox"]})
            if component=="battle-speed-icon":
                candidates.update({key:marker("DrawBattleChromeTemplateNative")
                                   for key in ("LiveBattle/battle_btn_main_speedup","LiveBattle/battle_btn_sub_speedup")})
            if component=="battle-companion":
                candidates["Companions/yandeng"] = marker("CompanionPortrait")
            if component=="adventure-background":
                candidates["Priconne/background"] = marker("LobbyArt")
            if component in ("training-unique","training-unique-sp"):
                candidates["Equipment/growth-items-v1"] = marker("GrowthItemArt")
        if not site and template_id:
            origin = self.manager.catalog[1].get(template_id)
            site = origin or {"path":str(source.ASSETS/"Resources/StudioTemplates"/(template_id+".json"))}
        procedural = (record["kind"] in ("text","fill","panel","meter","input","group","list","gesture")
                      or component in PROCEDURAL or "whiteTexture" in site.get("expression","")
                      or call in ("DrawTrainingToken","DawnSoftPanel"))
        if source_type=="procedural" or record.get("style") in ("equipment-tab","rating-forget","rating-good") and not candidates:
            status = "procedural"
        elif component in LAYERED_COMPONENTS and not record.get("resource"):
            status = "composite"
        elif (source_type in ("managed","home-motion","rig","stage") or component in DYNAMIC_COMPONENTS) and not record.get("resource"):
            status = "conditional"
        elif call in ("Btn","GUILayout.Button","GUILayout.Toggle") and not candidates:
            status = "builtin-style"
        elif record["kind"]=="button" and record.get("style") in ("transparent","home-hit","hub-hit"):
            status = "hit-area"
        elif call in ("UiButton","HomeHit") and ("GUIStyle.none" in site.get("expression","") or call=="HomeHit"):
            status = "hit-area"
        else:
            status = None
        if status:
            pass
        elif procedural and not candidates and not component and record["kind"] in ("group","list"):
            status = "container"
        elif candidates:
            status = "linked" if any(key in self.resources for key in candidates) else "missing"
        elif procedural:
            status = "procedural"
        else:
            status = "unresolved"
        return {"status":status,"site":location(site),
                "files":[self.file(key,source_site or location(site),
                                   uv=site.get("uv") if key==record.get("resource") else None)
                         for key,source_site in sorted(candidates.items())]}

    def expanded_layers(self, original):
        layers = deepcopy(original)

        def part(key, label, kind, method, rule=None, resource=None, inset=(0,0,0,0), **props):
            value = {"id":key,"label":label,"kind":kind,"managerSource":marker(method),
                     "managerBox":list(inset),**props}
            if rule:
                value["managerMaterial"] = rule
            if resource:
                value["resource"] = resource
            return value

        for component in ("home-standing","home-motion","home-motion-clip"):
            layers[component] = [part("character-art","看板角色图集与帧","image","DrawHomeMotion","home-motion")]
        layers["home-member"] = [part("character-card","角色立绘","image","DrawCultureCard","home-portrait")]
        layers["home-banner"] = [part("banner-image","当前横幅图","image","DrawHomeTemplateNative","home-banner")]
        layers["home-arrow"] = [part("arrow-image","切换箭头","image","DrawHomeTemplateNative","home-arrow")]
        round_buttons = source.sources()[0].get("VisualRoundButtons", ())
        if round_buttons:
            match = re.search(r'for\(int i=0;i<(\d+);i\+\+\)UiTexture\(new Rect\((\d+)\+i\*(\d+),(\d+),(\d+),(\d+)\),vRound\)',
                              round_buttons[0][1])
            if match:
                count, x, gap, y, width, height = map(int,match.groups())
                layers["home-round-art"] = [
                    part(f"home-round-{index+1}",f"右下功能按钮底 {index+1}","image","VisualRoundButtons",
                         resource="UI/round-button",rect=[x+index*gap,y,width,height])
                    for index in range(count)
                ]
        layers["battle-background"] = [
            part("stage-image","关卡原图","image","DrawStageView","stage-background"),
            part("difficulty-tint","黎明界难度色罩","fill","DrawDawnCombatField","dawn-tint",
                 visible={"field":"dawnTint"},color="#49255347"),
        ]
        layers["dawn-window"] = [
            part("sheet","底色与阴影","panel","Sheet","procedural"),
            part("glass","玻璃装饰层","image","VisualGlassPanel",resource="UI/panel-glass",
                 visible={"field":"glassPanel"}),
            part("gilt","九宫格金边","image","Sheet",resource="Lobby/gilt"),
            part("title-fill","标题底色","fill","DawnWindow","procedural",inset=(8,8,8,0),managerHeight=48,color="sky"),
            part("heading","标题文字","text","DawnWindow","procedural",inset=(18,8,18,0),
                 managerHeight=48,text={"field":"layerText"},size=28,color="white"),
        ]
        layers["dawn-relic"] = [
            part("tile-border","遗物外框","panel","DawnRelicTile","procedural"),
            part("tile-fill","遗物底色","fill","DawnRelicTile","procedural",inset=(5,5,5,5),color="#2b3b78"),
            part("icon-sheet","遗物图集切片","image","DawnItem","dawn-relic",inset=(7,7,7,7)),
            part("rating","遗物星级","text","DawnRelicTile","procedural",inset=(7,4,7,0),
                 managerHeight=22,text={"field":"relicStars"},size=16),
            part("series","系列点数","text","DawnRelicTile","procedural",inset=(4,0,0,4),
                 managerAlignBottom=True,managerWidth=32,managerHeight=22,text={"field":"relicPoints"},size=15),
        ]
        if self.manager.artwork_editor:
            layers["training-slot"] = [
                part("equipment-frame","装备品级框","panel","EquipmentItemSurface","gear-frame"),
                part("equipment-art","装备图标","image","EquipmentPageIcon","gear-icon",inset=(10,9,10,25)),
                part("equipment-grade","装备品级与空槽","text","EquipmentPageIcon","gear-badge",inset=(4,0,4,5),
                     managerAlignBottom=True,managerHeight=18,text={"field":"gearBadge"},size=14),
            ]
        for row in layers["battle-actors"]:
            if row["kind"]=="image":
                row["managerMaterial"] = "battle-actor"
            if row["kind"]=="meter":
                row["managerMaterial"] = "battle-life"
        layers["battle-portraits"] = []
        for index in range(1,6):
            slot = f"player-{index}"
            for suffix,label,method,rule,resource in (
                    ("frame","头像框","PortraitButton",None,"LiveBattle/common_iframe_bg"),
                    ("face","角色头像","PortraitButton","battle-face",None),
                    ("hp","头像生命条","PortraitGauge","battle-life",None),
                    ("energy","头像 UB 条","PortraitGauge",None,"LiveBattle/battle_gauge_bar_energy")):
                layers["battle-portraits"].append(part(
                    f"{slot}-{suffix}",f"我方 {index} · {label}","image",method,rule,resource,
                    rect={"field":f"battle.{slot}.portrait.{suffix}"},visible={"field":f"battle.{slot}.present"}))
        layers["battle-markers"].append(part("camera","镜头变化与震动","fill","BattleSceneMatrix","procedural",
                                            visible=False))
        layers["battle-effects"].extend([
            part("ordinary-contact","普攻命中图集","image","DrawAnimatedContact","battle-hit",
                 rect={"field":"hitRect"},visible={"field":"hitEffect"}),
            part("ub-contact","UB 命中图集","image","DrawAnimatedContact","battle-ub",
                 rect={"field":"ubRect"},visible={"field":"ubEffect"}),
        ])
        for key, previous in original.items():
            current = layers[key]
            expected = {row["id"] for row in nodes(current)}
            current.extend(dict(row,managerLegacy=True) for row in previous if row["id"] not in expected)
        return layers

    @cached_property
    def variants(self):
        home, home_clips = [], self.manager.art_defaults.get("home-standing",[])
        identity = (source.ASSETS/"BrigadeIdentity.cs").read_text(encoding="utf-8-sig")
        skins = [re.findall(r'"([^"]*)"',row) for row in re.findall(r'new Skin\(([^\n]+?)\)',identity)]
        skins = [row for row in skins if len(row)==5]
        faces = array_values("BrigadeCultureStage.cs","cultureCardIds")
        for index, skin in enumerate(skins):
            key, _, name, portrait, rig = skin
            clip = home_clips[index] if index<len(home_clips) else None
            motion = self.file(clip["resource"],marker("DrawHomeMotion",'ContentTexture("HomeMotion/'),label=name,
                               uv=[clip["idle"][0]/4,0,.25,1]) if clip else None
            home.append({"id":key,"label":name,"rig":rig,"motion":motion,"clip":clip["clip"] if clip else None,
                         "portrait":self.file("Culture/"+faces[index] if index<len(faces) else portrait,marker("LoadCultureArt"),label=name),
                         "face":self.file("Culture/unit-"+faces[index],marker("LoadCultureArt"),label=name) if index<len(faces) else None})
        relics = {}
        keys = array_values("BrigadeDawnRoute.cs","dawnItemKeys")
        aliases = {"poison_blade":"red_blade","curse_staff":"staff","venom_crown":"war_crown"}
        for key in keys+list(aliases):
            index = keys.index(aliases.get(key,key))
            uv = [round((index%5)/5+.012,3),round(1-(index//5+1)/4+.009,3),.176,.232]
            relics[key] = self.file("Dawn/relic-atlas",marker("DawnItem","UiTextureUV"),uv=uv,label=key)
        stages = {"plaza":self.file("StageFields/plaza-battle-source",marker("LoadStageViews")),
                  "tower":self.file("StageFields/tower-battle-source",marker("LoadStageViews","towerView")),
                  "dawn":self.file("Dawn/dawn-scenes-v2",marker("DawnScene","UiTextureUV"),uv=[.5,0,.5,.5]),
                  "expansions":[self.file("StageFields/expansion-"+item,marker("LoadStageViews","expansionFields"))
                                for item in array_values("BrigadeStageFields.cs","expansionFieldIds")]}
        manifest = source.ASSETS/"Resources/BattleAnimated/manifest.json"
        rigs = {}
        if manifest.is_file():
            for rig in read(manifest)["rigs"]:
                clips = {}
                for clip in rig["clips"]:
                    path = "BattleAnimated/"+rig["key"]+"/"+clip["state"]+"/"
                    files = [key for key in self.resources if key.startswith(path)]
                    files.sort()
                    if len(files)<clip["count"]:
                        expected = [path+f"{num:02d}" for num in range(clip["count"])]
                        files = sorted(set(files)|set(expected))
                    clips[clip["state"]] = [self.file(key,marker("LoadRigFrames")) for key in files]
                rigs[rig["key"]] = {"clips":clips,"manifest":str(manifest),"right":rig["right"]}
        return {"home":home,"relics":relics,"stages":stages,"rigs":rigs}

    def model(self, definitions, layers):
        elements = {}
        component_layers = {component:{row["id"]:self.evidence(row) for row in nodes(values)}
                            for component,values in layers.items()}
        components = {key:self.evidence({"id":key,"kind":"native","component":key}) for key in COMPONENTS}
        for identifier, template in definitions.items():
            elements[identifier] = {row["id"]:self.evidence(row,identifier) for row in nodes(template["nodes"])}
        return {"elements":elements,"components":components,"layers":component_layers,"variants":self.variants}
