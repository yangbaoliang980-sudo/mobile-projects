"""Desktop template authoring and isolated release rehearsal."""
from copy import deepcopy
from functools import cached_property
from pathlib import Path
import re

from content_runtime import atomic_json, read
import studio_source_templates as source
import studio_templates as templates


VERSION = "2026.11.23-template"
MATERIAL_VERSION = "2026.11.23-materials"
ARTWORK_VERSION = "2026.11.23-artwork"
WORKBENCH_VERSION = "2026.11.23-workbench"
ASSET_GUIDE_VERSION = "2026.11.23-asset-guide"
ACTOR_WORKFLOW_VERSION = "2026.11.23-actor-workflow"
PRODUCTION_KITS_VERSION = "2026.11.23-production-kits"
COMPATIBILITY_KEY = "studio_template_ids"


def contains_authoring_only(value):
    if isinstance(value, list):
        return any(map(contains_authoring_only, value))
    if isinstance(value, dict):
        return any(key.startswith("manager") or contains_authoring_only(child) for key, child in value.items())
    return isinstance(value, str) and value.startswith("source.")


def runtime_templates(player):
    if not player:
        return set()
    manifest = Path(player).parent / "Backend/backend-manifest.json"
    if not manifest.is_file() or not Path(player).is_file():
        return set()
    value = read(manifest)
    agreed = value.get(COMPATIBILITY_KEY)
    if value.get("content_runtime") != 6 or not isinstance(agreed, list):
        return set()
    return {key for key in agreed if isinstance(key, str) and templates.ID.fullmatch(key)}


def unsupported_changes(document, supported):
    return sorted(identifier for identifier, item in document.get("templates", {}).items()
                  if identifier not in supported or contains_authoring_only(item))


def open_links(value):
    if isinstance(value, list):
        for child in value:
            yield from open_links(child)
    if isinstance(value, dict):
        action = value.get("action")
        if isinstance(action, str) and action.startswith("open:"):
            yield action[5:]
        for key, child in value.items():
            if key not in ("actions", "managerSource"):
                yield from open_links(child)


class ManagerTemplates:
    def __init__(self, studio, rehearsal_ids=(), *, material_editor=False, artwork_editor=False, workbench_editor=False,
                 asset_guide=False, actor_workflow=False, production_kits=False):
        self.studio = studio
        self.root = studio.directory / "template-authoring"
        self.rehearsal_ids = frozenset(rehearsal_ids)
        self.actor_workflow=actor_workflow or production_kits
        self.asset_guide = asset_guide or self.actor_workflow
        self.workbench_editor = workbench_editor or self.asset_guide
        self.artwork_editor = artwork_editor or self.workbench_editor
        self.material_editor = material_editor or self.artwork_editor
        self.production_kits=production_kits
        self.edition = (PRODUCTION_KITS_VERSION if production_kits else ACTOR_WORKFLOW_VERSION if actor_workflow else
                        ASSET_GUIDE_VERSION if asset_guide else WORKBENCH_VERSION if workbench_editor else ARTWORK_VERSION if artwork_editor else
                        MATERIAL_VERSION if material_editor else VERSION)

    @cached_property
    def material_index(self):
        from studio_template_media import TemplateMedia
        return TemplateMedia(self)

    @cached_property
    def catalog(self):
        return source.draft_catalog(self.studio.resources())

    @cached_property
    def native_layers(self):
        original = source.native_layers(self.studio.resources())
        if self.material_editor:
            return self.material_index.expanded_layers(original)
        return original

    @cached_property
    def art_defaults(self):
        methods, _ = source.sources()
        path, original, _, _ = methods["DrawHomeMotion"][0]
        sequence = re.search(r'\bhomeUnits\s*=\s*\{([^{}]+)\}', original)
        resources = self.studio.resources()
        base = source.ASSETS / "Resources"
        home = []
        if sequence:
            for name in re.findall(r'"([0-9]+)"', sequence[1]):
                key = "HomeMotion/" + name
                clip = base / (key + ".json")
                if key in resources and clip.is_file():
                    motion = read(clip)
                    home.append({"resource": key, "clip": str(clip), "source": str(path),
                                 "idle": motion.get("idle", [0]), "talk": motion.get("talk", [0])})
        return {"home-standing": home, "home-motion": home}

    @property
    def path(self):
        return self.root / "draft.json"

    def supported(self):
        pair = self.studio.verified_template_runtime()
        if pair:
            return set(pair["templates"])
        current = read(self.studio.manifest).get("player")
        return runtime_templates(current) & runtime_templates(self.studio.ready(False))

    def publication_runtime(self):
        approved = self.studio.verified_template_runtime()
        if not approved:
            return None
        current = Path(read(self.studio.manifest)["player"]).resolve()
        formal = Path(approved["formal"]["player"])
        return {"activePlayer":current.parent.name, "targetPlayer":formal.parent.name,
                "activeTemplates":sorted(approved["templates"] if current == formal else runtime_templates(current)),
                "targetTemplates":sorted(approved["templates"])}

    def draft(self):
        payload = read(self.path) if self.path.is_file() else {}
        return {
            "revision": payload.get("revision", 0),
            "templates": payload.get("templates", {}),
            "flows": payload.get("flows", {}),
            "styles": payload.get("styles", {}),
            "hidden": payload.get("hidden", []),
            "itemMedia": payload.get("itemMedia", {}),
        }

    def definitions(self, draft):
        bundled = templates.bundled()
        old = self.studio.draft_doc()
        return {key: value for key, value in {
            **bundled, **self.catalog[0], **old.get("templates", {}), **draft["templates"],
        }.items() if key not in draft["hidden"]}

    def snapshot(self):
        legacy = templates.studio_snapshot(self.studio)
        draft = self.draft()
        supported = self.supported()
        definitions = self.definitions(draft)
        edited = {**self.studio.draft_doc().get("templates", {}), **draft["templates"]}
        result = {
            **legacy,
            "draft": definitions,
            "edition": self.edition,
            "revision": draft["revision"],
            "supported": sorted(key for key in supported & definitions.keys() if not contains_authoring_only(definitions[key])),
            "validationEnabled": bool(self.rehearsal_ids),
            "custom": [key for key in edited if key not in templates.bundled() and key not in self.catalog[0]],
            "flows": dict(legacy["flows"], **draft["flows"]),
            "styles": draft["styles"],
            "origins": {**legacy["origins"], **{key: item["path"] for key, item in self.catalog[1].items()}},
            "sourceOrigins": self.catalog[1],
            "layers": self.native_layers,
            "artDefaults": self.art_defaults,
        }
        if publication := self.publication_runtime():
            result["templatePublication"] = publication
        if self.material_editor:
            result["materials"] = self.material_index.model(definitions, self.native_layers)
        if self.artwork_editor:
            result["comparison"] = self.formal_media()
            result["comparison"]["elements"] = self.material_index.model(
                result["comparison"]["templates"],self.native_layers)["elements"]
            result["atlasOverrides"] = draft["itemMedia"].get("shared", {})
            result["itemOverrides"] = draft["itemMedia"].get("uses", {})
            result["builtinArt"] = self.studio.draft_doc().get("builtin",{})
            for item in result["assets"].values():
                item["present"] = Path(item["path"]).is_file()
            result["gearArt"] = {item["nativeId"]:{key:item[key] for key in ("label","glyph","rank","slot")}
                                 for item in self.item_contracts.values() if item["category"]=="装备"}
            result["relicNames"] = {item["nativeId"]:item["label"] for item in self.item_contracts.values()
                                    if item["category"]=="黎明界遗物" or item["nativeId"]=="sign"}
            from labyrinth import PERMANENT_SHOP
            result["permanentStock"] = [{**item,"icon":("training","strength","shield","journal")[index]}
                                        for index,item in enumerate(PERMANENT_SHOP)]
            result["itemLinks"] = self.template_item_links
        return result

    def published_assets(self, build=None):
        from studio_history import document
        build = read(self.studio.manifest) if build is None else build
        pack = build.get("content_pack")
        if not pack:
            return {}
        folder = Path(pack).parent / "blobs"
        result = {}
        for key, item in document(build)["assets"].items():
            if not re.fullmatch(r"[a-f0-9]{64}\.(?:png|jpg|wav)",item.get("file","")):
                continue
            file = folder / item["file"]
            result[key] = {**item,"path":str(file),"present":file.is_file() and file.resolve().is_relative_to(folder.resolve())}
        return result

    def formal_media(self):
        from studio_history import document
        build = read(self.studio.manifest)
        published = document(build)
        player = build.get("player")
        return {"templates":{**templates.bundled(), **self.catalog[0], **published.get("templates",{})},
                "assets":self.published_assets(build),
                "resourceOverrides":published.get("resource_overrides",{}),
                "builtin":published.get("builtin",{}),
                "motion":published.get("motion",{}),
                "home":published["home"],
                "entries":{table:published[table] for table in ("characters","bosses","adventure","dawn")},
                "build":Path(player).parent.name if player else None}

    @cached_property
    def item_contracts(self):
        from studio_item_media import contracts
        return contracts()

    @cached_property
    def template_item_links(self):
        result = {}
        for item in self.item_contracts.values():
            for use in item["uses"]:
                bucket = result.setdefault(use["template"],{})
                bucket[item["id"]] = item["label"]
        return result

    def item_menu(self):
        return [{key:item[key] for key in ("id","label","category","nativeId")} | {"uses":len(item["uses"])}
                for item in self.item_contracts.values()]

    def item_artwork(self, identifier):
        from studio_item_media import art_parts, identity
        item = self.item_contracts.get(identifier)
        if item is None:
            raise ValueError("未找到该装备或道具")
        draft = self.draft()
        edits = draft["itemMedia"]
        official = self.formal_media()
        legacy = templates.studio_snapshot(self.studio)
        refs = edits.get("uses",{})
        shared = edits.get("shared",{})
        result = []

        def attach(parts, use, assets, overrides, branch):
            resolved = []
            for part in parts:
                file = part.get("asset")
                key = file["key"] if file else None
                if branch=="draft":
                    local = refs.get(identity(identifier,use["id"],part["id"])) if part.get("itemBound",True) else None
                    asset = local or shared.get(key) or overrides.get(key)
                else:
                    local = None
                    asset = overrides.get(key)
                record = assets.get(asset) if asset else None
                if not asset:
                    resolved.append(part)
                    continue
                path = record.get("source_path") or record["path"] if record else None
                present = record and (record["present"] if "present" in record else Path(record["path"]).is_file())
                replacement = {"key":asset,"asset":asset,"path":path if present else None,
                               "declaredPath":path,"label":record["name"] if record else asset,
                               "realm":branch,"site":part["site"],"uv":None if local else file and file.get("uv")}
                if present:
                    part = {**part,"kind":"image","asset":replacement,"base":file}
                    if local:
                        part["override"]="usage"
                else:
                    part = {**part,"missing":replacement}
                resolved.append(part)
            return resolved

        for use in item["uses"]:
            variants = []
            for state in use["states"]:
                parts = art_parts(item,use,state,self.material_index)
                variants.append({"id":state["id"],"label":state["label"],
                    "formal":attach(parts,use,official["assets"],official["resourceOverrides"],"formal"),
                    "draft":attach(parts,use,legacy["assets"],legacy["resourceOverrides"],"draft")})
            result.append({**use,"states":variants})
        return {**item,"uses":result,"revision":draft["revision"],"build":official["build"],"atlasOverrides":shared}

    def edit_item_artwork(self, body):
        from studio_item_media import art_parts,identity
        draft = self.draft()
        self.ensure_current(draft,body)
        item = self.item_contracts.get(body.get("item"))
        if not item:
            raise ValueError("装备或道具条目不存在")
        use = next((use for use in item["uses"] if use["id"]==body.get("use")),None)
        variant = next((row for row in (use or {}).get("states",[]) if row["id"]==body.get("variant")),None)
        target = next((part for part in art_parts(item,use,variant,self.material_index) if part["id"]==body.get("layer")),None) if variant else None
        if not target or not target.get("itemBound",True) and body.get("scope")!="atlas":
            raise ValueError("当前状态没有可替换的这一图层")
        scope, asset = body.get("scope"),body.get("asset")
        if scope not in ("usage","entry","atlas"):
            raise ValueError("请选择替换范围")
        assets = self.studio.draft_doc()["assets"]
        if asset is not None and (asset not in assets or assets[asset]["file"].endswith(".wav")):
            raise ValueError("请选择已导入的图像")
        updates, impact = {}, []
        key = (target.get("asset") or {}).get("key")
        if scope=="atlas" and not key:
            raise ValueError("这个图层由程序绘制")
        if scope=="atlas":
            updates[key] = asset
        records = self.item_contracts.values() if scope=="atlas" else [item]
        for record in records:
            for here in record["uses"]:
                if scope=="usage" and here["id"]!=use["id"]:
                    continue
                for state in here["states"]:
                    parts = art_parts(record,here,state,self.material_index)
                    if scope=="atlas":
                        local = draft["itemMedia"].get("uses",{})
                        selected = [part for part in parts if part.get("asset",{}).get("key")==key
                                    and not (part.get("itemBound",True) and identity(record["id"],here["id"],part["id"]) in local)]
                    else:
                        selected = [part for part in parts if part.get("itemBound",True) and part["id"]==target["id"] and
                                    (scope=="usage" or part.get("asset") or part["kind"]==target["kind"])]
                    for part in selected:
                        if scope!="atlas":
                            updates[identity(record["id"],here["id"],part["id"])] = asset
                        impact.append({"item":record["label"],"use":here["label"],"state":state["label"],"layer":part["label"]})
        if scope=="atlas":
            base = self.snapshot()["materials"]["elements"]
            for identifier, elements in base.items():
                for node_id, evidence in elements.items():
                    if any(file["key"]==key for file in evidence["files"]):
                        impact.append({"item":key,"use":identifier,"state":"源码引用","layer":node_id})
        token = templates.receipt(updates,draft["revision"],impact)
        if not body.get("confirm"):
            return {"receipt":token,"impact":impact}
        if body["confirm"]!=token:
            raise ValueError("草稿或影响范围已变动，请重新核对")
        layer = draft["itemMedia"].setdefault("shared" if scope=="atlas" else "uses",{})
        for key, replacement in updates.items():
            if replacement:
                layer[key]=replacement
            else:
                layer.pop(key,None)
        self.validate(draft)
        draft["revision"]+=1
        atomic_json(self.path,draft)
        return self.item_artwork(item["id"])

    def ensure_current(self, latest, body):
        if body.get("revision") != latest["revision"]:
            raise ValueError("此草稿已在另一窗口改动，请刷新后再保存。")

    def validate(self, latest):
        known = self.definitions(latest)
        old = self.studio.draft_doc()
        actions = {action for row in known.values() for action in row.get("actions", [])}
        actions.update("open:" + key for key in known)
        templates.validate_templates(
            {"templates": latest["templates"], "template_flows": dict(old.get("template_flows", {}), **latest["flows"])},
            old["assets"], additional_actions=actions, disabled_templates=latest["hidden"],
        )
        for style_id, style in latest["styles"].items():
            if not templates.ID.fullmatch(style_id) or not isinstance(style, dict):
                raise ValueError("共享样式格式无效")
        for entry in latest["templates"].values():
            index = {node["id"]: node for node in templates.nodes(entry["nodes"])}
            if any(target not in index or index[target]["kind"] != "button"
                   for target in entry.get("managerGlobalKeys", {}).values()):
                raise ValueError("全局快捷键没有对应按钮")
            for patch in templates.patches(entry):
                for node in patch.values():
                    self.validate_media(node)
            for node in index.values():
                self.validate_media(node)
            for key, data in entry.get("managerLayers", {}).items():
                item, sep, layer = key.partition("/")
                component = index.get(item, {}).get("component")
                if not sep or not component or not isinstance(data, dict):
                    raise ValueError("图层引用不存在")
                if layer not in {node["id"] for node in templates.nodes(self.native_layers.get(component, []))}:
                    raise ValueError("原生图层已变化，请检查引用")
                allowed = {"label", "rect", "resource", "asset", "visible", "text", "style", "color"}
                if set(data) - allowed:
                    raise ValueError("图层属性无效")
                if data.get("resource") and data["resource"] not in self.studio.resources():
                    raise ValueError("图层的素材文件不存在")
                if data.get("asset") and data["asset"] not in old["assets"]:
                    raise ValueError("图层的项目素材不存在")
                self.validate_media(data)
            scoped = entry.get("managerScopedMedia", {})
            if not isinstance(scoped, dict) or len(scoped) > 2000:
                raise ValueError("单项素材覆盖清单无效")
            scopes = {"base", "width/narrow", "width/wide"}
            for row in entry.get("states", []):
                scopes.update({"state/"+row["id"], "combination/wide."+row["id"], "combination/narrow."+row["id"]})
            for address, asset in scoped.items():
                address_parts = address.split("|")
                if len(address_parts) != 3 or address_parts[0] not in scopes:
                    raise ValueError("素材的布局状态不存在")
                owner, _, layer = address_parts[1].partition("/")
                component = index.get(owner, {}).get("component")
                if owner not in index or layer and layer not in {
                        node["id"] for node in templates.nodes(self.native_layers.get(component, []))}:
                    raise ValueError("素材所在图层不存在")
                if asset not in old["assets"] or old["assets"][asset]["file"].endswith(".wav"):
                    raise ValueError("单项素材需要选择有效图片")

    def validate_media(self, data):
        if data.get("resource") and data["resource"] not in self.studio.resources():
            raise ValueError("资源键对应的素材文件不存在："+data["resource"])

    def commit(self, draft):
        self.validate(draft)
        draft["revision"] += 1
        atomic_json(self.path, draft)
        return self.snapshot()

    def save(self, body):
        draft = self.draft()
        self.ensure_current(draft, body)
        entry = body["template"]
        draft["templates"][entry["id"]] = entry
        return self.commit(draft)

    def copy_element(self, body):
        from studio_template_clipboard import prepare
        return prepare(self,body)

    def paste_element(self, body):
        from studio_template_clipboard import plan
        draft = self.draft()
        self.ensure_current(draft,body)
        target, element, missing, receipt = plan(self,draft,body)
        draft["templates"][target["id"]] = target
        if not body.get("confirmation"):
            self.validate(draft)
            return {"id":target["id"],"title":target["title"],"missing":missing,"receipt":receipt}
        if body["confirmation"]!=receipt:
            raise ValueError("粘贴目标或草稿已经变化，请重新核对")
        return {"library":self.commit(draft),"element":element}

    def connect_element(self, body):
        from studio_template_clipboard import connect
        draft = self.draft()
        self.ensure_current(draft,body)
        target = connect(self,draft,body)
        draft["templates"][target["id"]] = target
        return self.commit(draft)

    def flow(self, body):
        draft = self.draft()
        self.ensure_current(draft, body)
        flow = body["flow"]
        draft["flows"][flow["id"]] = flow
        return self.commit(draft)

    def style(self, body):
        draft = self.draft()
        self.ensure_current(draft, body)
        key, style = body["id"], body["style"]
        if not templates.ID.fullmatch(key) or not isinstance(style, dict):
            raise ValueError("请选择有效的共享样式名称")
        used = []
        for definition in self.definitions(draft).values():
            index = {node["id"]: node for node in templates.nodes(definition["nodes"])}
            for node in index.values():
                if node.get("managerStyle") == key:
                    used.append(definition["title"]+" · "+node["label"])
            for patch in templates.patches(definition):
                for identifier, node in patch.items():
                    if node.get("managerStyle") == key and identifier in index:
                        used.append(definition["title"]+" · "+index[identifier]["label"]+" · 状态覆盖")
        if not body.get("confirm"):
            return {"references": sorted(set(used))}
        draft["styles"][key] = style
        return self.commit(draft)

    def replace_media(self, body):
        draft = self.draft()
        self.ensure_current(draft, body)
        field, original, replacement = body["field"], body["original"], body["replacement"]
        if field not in ("asset", "resource") or not isinstance(original, str) or not original:
            raise ValueError("请选择已有素材引用")
        assets = self.studio.draft_doc()["assets"]
        if replacement not in assets or assets[replacement]["file"].endswith(".wav"):
            raise ValueError("请选择已导入的图片")
        library = self.snapshot()
        definitions = deepcopy(library["draft"])
        selection = body["scope"]
        owner = body["template"]
        if selection not in ("page", "all") or owner not in definitions:
            raise ValueError("请选择素材替换范围")
        hits = []

        def check(key, label, node, base=None):
            explicit = node.get("asset", (base or {}).get("asset"))
            resource = node.get("resource", (base or {}).get("resource"))
            actual = explicit or library["resourceOverrides"].get(resource)
            if (actual if field == "asset" else resource if not actual else None) != original:
                return
            node["asset"] = replacement
            hits.append({"template": key, "label": label})

        for key, definition in definitions.items():
            if selection == "page" and key != owner:
                continue
            index = {node["id"]: node for node in templates.nodes(definition["nodes"])}
            initial = deepcopy(index)
            for node in index.values():
                check(key, node["label"], node)
            for patch in templates.patches(definition):
                for node_id, values in patch.items():
                    if node_id in initial and ("asset" in values or "resource" in values):
                        check(key, initial[node_id]["label"]+" · 状态覆盖", values, initial[node_id])
            for layer, values in definition.get("managerLayers", {}).items():
                parent, _, child = layer.partition("/")
                component = initial.get(parent, {}).get("component")
                base = next((node for node in templates.nodes(self.native_layers.get(component, [])) if node["id"] == child), None)
                if base:
                    check(key, base["label"]+" · 组件图层", values, base)

        if not body.get("confirm"):
            return {"references": hits}
        for key in {row["template"] for row in hits}:
            draft["templates"][key] = definitions[key]
        return self.commit(draft)

    def references(self, identifier, definitions, flows):
        action = "open:" + identifier
        targets = []

        def visit(value, owner):
            if isinstance(value, list):
                for child in value:
                    visit(child, owner)
            if isinstance(value, dict):
                region = value.get("label", owner)
                for key, child in value.items():
                    if key == "action" and child == action:
                        targets.append(f"{owner} · {region}")
                    elif key != "actions":
                        visit(child, owner)

        for item in definitions.values():
            if item["id"] != identifier:
                visit(item, item["title"])
        for key, flow in flows.items():
            visit(flow, flow.get("title", key))
        return sorted(set(targets))

    def delete(self, body):
        draft = self.draft()
        self.ensure_current(draft, body)
        target = body["id"]
        library = self.snapshot()
        if target not in library["custom"]:
            raise ValueError("游戏基准模板可编辑")
        refs = self.references(target, library["draft"], library["flows"])
        if refs or not body.get("confirm"):
            return {"references": refs}
        draft["templates"].pop(target, None)
        draft["hidden"].append(target)
        return self.commit(draft)

    @property
    def rehearsal_path(self):
        return self.root / "rehearsal-history.json"

    def rehearsal(self):
        if not self.rehearsal_ids:
            return {"history": [], "active": None, "templates": {}}
        if self.rehearsal_path.is_file():
            return read(self.rehearsal_path)
        baseline = {key: templates.bundled()[key] for key in self.rehearsal_ids}
        return {"history": [{"id": "baseline", "label": "隔离基线", "templates": baseline}],
                "active": "baseline", "templates": baseline}

    def release(self, body):
        from studio_history import document
        draft = self.draft()
        mode = body.get("mode")
        origin = body.get("origin")
        if mode == "production":
            publication = self.publication_runtime()
            if not publication:
                raise ValueError("待发布模板运行器尚未通过隔离验收")
            scopes = body.get("scopes")
            if not isinstance(scopes, list) or not scopes or not all(isinstance(scope, str) for scope in scopes):
                raise ValueError("请选择模板范围")
            legacy = self.studio.draft_doc()
            definitions = self.definitions(draft)
            if not origin:
                blocked = set()
                for scope in scopes:
                    identifier, _, state = scope.partition("/")
                    template = definitions.get(identifier, {})
                    if template and state:
                        category, sep, variant = state.partition("/")
                        states = {item["id"] for item in template.get("states", [])}
                        valid = (variant in states if category == "state" else
                                 variant in ("narrow", "wide") if category == "width" else
                                 variant in {f"{width}.{key}" for width in ("narrow","wide") for key in states}
                                 if category == "combination" else False)
                        if not sep or not valid:
                            raise ValueError("模板没有所选布局状态 · " + scope)
                    if state and any(key.split("|",1)[0] == state for key in template.get("managerScopedMedia", {})):
                        blocked.add(identifier)
                if blocked:
                    return {"blocked":sorted(blocked), "changes":[],
                            "reason":"所选状态含管理器专用的单位置素材覆盖。可继续留在草稿。"}
            candidate = {**legacy, "templates":definitions,
                         "template_flows":dict(legacy.get("template_flows", {}), **draft["flows"])}
            return self.studio.template_release(body, source=candidate, allowed=set(publication["targetTemplates"]))
        if mode not in ("rehearsal", "production-check"):
            raise ValueError("请选择模板兼容性检查或隔离发布验收")
        if mode == "rehearsal" and not self.rehearsal_ids:
            raise ValueError("当前没有启用隔离发布验收环境")
        rehearsal = self.rehearsal() if mode == "rehearsal" else None
        active = ({"templates": rehearsal["templates"], "assets": rehearsal.get("assets", {}),
                   "resource_overrides": rehearsal.get("resource_overrides", {})}
                  if rehearsal else document(read(self.studio.manifest)))
        candidate = {"templates": self.definitions(draft),
                     "template_flows": dict(self.studio.draft_doc().get("template_flows", {}), **draft["flows"]),
                     "assets": self.studio.draft_doc()["assets"], "resource_overrides": self.studio.draft_doc()["resource_overrides"]}
        if origin:
            if not rehearsal:
                raise ValueError("请在发布历史检查正式内容")
            prior = next((entry for entry in rehearsal["history"] if entry["id"] == origin), None)
            if prior is None:
                raise ValueError("隔离历史版本不存在")
            candidate = {"assets": {}, "resource_overrides": {}, **prior}
        scopes = body.get("scopes")
        if not isinstance(scopes, list) or not scopes or not all(isinstance(item, str) for item in scopes):
            raise ValueError("请选择模板范围")
        picked = {item.split("/", 1)[0] for item in scopes}
        if not picked <= candidate["templates"].keys():
            raise ValueError("模板或恢复版本不存在")
        allowed = self.rehearsal_ids if rehearsal else self.supported()
        blocked = picked - allowed
        blocked.update(key for key in picked if contains_authoring_only(candidate["templates"][key]))
        if blocked:
            return {"blocked": sorted(blocked), "changes": []}
        proposed, changes = templates.scoped_document(active, candidate, scopes)
        chosen = proposed["templates"]
        baseline = templates.bundled()
        for change in changes:
            template_id = change["scope"].split("/", 1)[0]
            visited = {template_id}
            pending = list(open_links(chosen.get(template_id)))
            while pending:
                dependency = pending.pop()
                if dependency in visited:
                    continue
                visited.add(dependency)
                item = chosen.get(dependency) or baseline.get(dependency)
                if dependency not in allowed or not item:
                    blocked.add(dependency)
                if item:
                    if not any(part.get("id") == dependency for part in change["dependencies"]):
                        change["dependencies"].append({"kind": "template", "id": dependency, "label": item["title"]})
                    pending.extend(open_links(item))
        blocked.update(unsupported_changes(proposed, allowed))
        if blocked:
            return {"blocked": sorted(blocked), "changes": changes}
        proposals = {**proposed, "revision": draft["revision"]}
        receipt = templates.receipt(proposals, rehearsal["active"] if rehearsal else None, changes)
        confirmation = body.get("confirmation")
        if confirmation is None:
            return {"receipt": receipt, "changes": changes, "blocked": []}
        if rehearsal is None:
            raise ValueError("此处只检查正式兼容性")
        if confirmation != receipt:
            raise ValueError("隔离草稿或当前版本已变化，请重新检查")
        revision = receipt[:20]
        record = {**proposed, "id": revision, "label": "隔离回退" if origin else "隔离发布", "changes": changes}
        rehearsal["active"] = revision
        rehearsal["templates"] = proposed["templates"]
        rehearsal["assets"] = proposed.get("assets", {})
        rehearsal["resource_overrides"] = proposed.get("resource_overrides", {})
        rehearsal["history"].append(record)
        atomic_json(self.rehearsal_path, rehearsal)
        return {"active": revision, "history": rehearsal["history"]}

    def cases(self):
        path = self.root / "cases.json"
        return read(path) if path.is_file() else {}

    def save_case(self, body):
        identifier, spec = body["id"], body["case"]
        if not re.fullmatch(r"[a-f0-9-]{36}", identifier) or not isinstance(spec, dict):
            raise ValueError("用例编号无效")
        if spec.get("mode") not in ("custom", "sample-copy") or not 0 < len(spec.get("events", [])) <= 500:
            raise ValueError("请录制 1 至 500 项操作")
        if spec.get("template") not in spec.get("definitions", {}):
            raise ValueError("用例缺少起点模板")
        entries = self.cases()
        entries[identifier] = deepcopy(spec)
        atomic_json(self.root / "cases.json", entries)
        return {"id": identifier}
