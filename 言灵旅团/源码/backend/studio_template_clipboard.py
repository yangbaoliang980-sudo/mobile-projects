"""Copy and paste template elements without silently reconnecting business logic."""
from copy import deepcopy
import math
import secrets

import studio_templates as templates


FORMAT = "yanling-template-element/v1"
DATA_KEYS = {"field", "bind"}
FALLBACKS = {"rect":[100,100,240,64],"text":"","enabled":True,"visible":True,
             "value":0,"max":1,"items":[],"source":""}


def element_index(rows):
    return {node["id"]:node for node in templates.nodes(rows)}


def rect(value):
    return (isinstance(value,list) and len(value)==4
            and all(type(number) in (int,float) and math.isfinite(number) and abs(number)<=6000 for number in value))


def reference_names(value):
    names = set()
    if isinstance(value,dict):
        for key, child in value.items():
            if key in DATA_KEYS and isinstance(child,str):
                names.add(child)
            elif key not in ("managerSource","managerPending","children","itemStates","itemOverrides"):
                names.update(reference_names(child))
    elif isinstance(value,list):
        for child in value:
            names.update(reference_names(child))
    return names


def dependencies_for(shared, key, kind, effective):
    if kind=="flow":
        return (effective or {}).get("flows",{}).get(key,shared.get(key))
    return (effective or {}).get("managerStyles",{}).get(key,shared.get(key))


def layer_overlays(template):
    return template.get("managerLayers",{})


def effective_patches(template, scope):
    parts = scope.split("/",1)
    if len(parts)==1:
        return []
    category, key = parts
    width, _, state = key.partition(".")
    if category=="width":
        return [template.get("widths",{}).get(key,{})]
    if category=="state":
        return [template.get("widths",{}).get("wide",{}),
                next((row["patch"] for row in template.get("states",[]) if row["id"]==key),{})]
    if category=="combination":
        return [template.get("widths",{}).get(width,{}),
                next((row["patch"] for row in template.get("states",[]) if row["id"]==state),{}),
                template.get("combinations",{}).get(key,{})]
    raise ValueError("当前布局范围无效")


def prepare(manager, body):
    draft = manager.draft()
    definitions = manager.definitions(draft)
    template = definitions.get(body.get("template"))
    if not template:
        raise ValueError("找不到要复制的模板")
    node = element_index(template["nodes"]).get(body.get("node"))
    if not node:
        raise ValueError("先选中要复制的元素")
    patches = effective_patches(template,body.get("scope","base"))
    sample = body.get("rects",{}) if isinstance(body.get("rects",{}),dict) else {}

    def effective(value):
        result = deepcopy(value)
        for table in patches:
            for key, variant in table.get(value["id"],{}).items():
                if key!="children":
                    result[key] = deepcopy(variant)
        if value.get("children"):
            result["children"] = [effective(child) for child in value["children"]]
        return result

    root = effective(node)
    root_sample = sample.get(root["id"])
    if root_sample is not None and rect(root_sample) and rect(root.get("rect")):
        root["rect"] = root_sample
    copied_layer = body.get("layer")
    if copied_layer:
        component = root.get("component")
        layer = element_index(manager.native_layers.get(component,[])).get(copied_layer)
        if not layer:
            raise ValueError("找不到要复制的组件图层")
        key = root["id"]+"/"+copied_layer
        root = {**deepcopy(layer),**deepcopy(layer_overlays(template).get(key,{}))}
        resolved = body.get("visual",{})
        if rect(sample.get(copied_layer)):
            root["rect"] = sample[copied_layer]
        sample = {}
        if resolved.get("asset") in manager.studio.draft_doc()["assets"]:
            root["asset"] = resolved["asset"]
        elif resolved.get("resource") in manager.studio.resources():
            root["resource"] = resolved["resource"]
            if rect(resolved.get("uv")):
                root.setdefault("managerSource",{})["uv"] = resolved["uv"]
        if root.get("asset") or root.get("resource"):
            root["kind"] = "image"
        for prop in ("managerBox","managerWidth","managerHeight","managerAlignBottom","managerLegacy","managerFollow"):
            root.pop(prop,None)
        if root.get("resource"):
            root.pop("managerMaterial",None)

    selected = element_index([root])
    flows = dict(manager.studio.draft_doc().get("template_flows",{}),**draft["flows"])
    styles = draft["styles"]
    carried_layers = {key:deepcopy(value) for key,value in layer_overlays(template).items()
                      if not copied_layer and key.partition("/")[0] in selected}
    referenced_flows = {}
    referenced_styles = {}
    variants = [props for item in selected.values()
                for patch in [*(state.get("patch",{}) for state in item.get("itemStates",[])),
                              *item.get("itemOverrides",{}).values()]
                for props in patch.values()]
    for value in [*selected.values(),*carried_layers.values(),*variants]:
        for prop, shared, output, kind in (("flow",flows,referenced_flows,"flow"),
                                           ("managerStyle",styles,referenced_styles,"style")):
            key = value.get(prop)
            if key and (definition := dependencies_for(shared,key,kind,template)):
                output[key] = deepcopy(definition)
    return {"format":FORMAT,"source":template["id"],"title":template["title"],
            "element":root,"rects":{key:value for key,value in sample.items() if key in selected and rect(value)},
            "absoluteRect":body.get("absoluteRect") if rect(body.get("absoluteRect")) else None,
            "layers":carried_layers,"flows":referenced_flows,"styles":referenced_styles}


def known_fields(target, row=None, in_list=False):
    row = row or {}
    return {*target.get("fields",[]),*(target.get("itemFields",[]) if in_list else []),
            *row.get("managerLocalFields",[])}


def accept_action(action, target, definitions):
    return isinstance(action,str) and (action in target.get("actions",[]) or action=="template.close" or
                                       action.startswith("open:") and action[5:] in definitions)


def fields_in(values, available):
    return sorted(name for name in reference_names(values) if name not in available and name.split(".")[0] not in available)


def rekey_overrides(node, keys):
    for state in node.get("itemStates",[]):
        if "patch" in state:
            state["patch"] = {keys[key]:value for key,value in state["patch"].items() if key in keys}
    if "itemOverrides" in node:
        node["itemOverrides"] = {item:{keys[key]:value for key,value in patch.items() if key in keys}
                                 for item,patch in node["itemOverrides"].items()}


def plan(manager, draft, body):
    definitions = manager.definitions(draft)
    target = deepcopy(definitions.get(body.get("template")))
    package = body.get("package")
    if not target or not isinstance(package,dict) or package.get("format")!=FORMAT or not isinstance(package.get("element"),dict):
        raise ValueError("剪贴板中没有有效的模板元素")
    root = deepcopy(package["element"])
    original = list(templates.nodes([root]))
    if not 1<=len(original)<=200 or len({row["id"] for row in original})!=len(original):
        raise ValueError("剪贴板的元素清单无效")
    parent = body.get("parent")
    host = element_index(target["nodes"]).get(parent) if parent else None
    if parent and (not host or host["kind"] not in ("group","list")):
        raise ValueError("请选择目标容器")
    shared = dict(manager.studio.draft_doc().get("template_flows",{}), **draft["flows"])
    styles = draft["styles"]
    sample = package.get("rects",{})
    keys = {row["id"]:"element-"+secrets.token_hex(8) for row in original}
    original_nodes = {row["id"]:row for row in original}
    report = []
    bindings = {}

    def pending(row, kind, prop, value, missing, location=None):
        problem = {"kind":kind,"property":prop,"value":deepcopy(value),"missing":missing}
        if location:
            problem["location"] = location
        row.setdefault("managerPending",[]).append(problem)
        report.append({"element":row["label"],"kind":kind,"missing":missing})

    def inspect(row, available, keep, destination=None, location=None):
        def issue(kind, prop, value, missing):
            pending(destination if destination is not None else row,kind,prop,value,missing,location)
        for prop,value in list(row.items()):
            if prop in ("children","itemStates","itemOverrides","managerPending","managerSource","asset","resource"):
                continue
            missing = fields_in(value,available)
            if missing:
                issue("data",prop,value,missing)
                fallback = sample.get(keep) if prop=="rect" else None
                row[prop] = fallback if rect(fallback) else deepcopy(FALLBACKS.get(prop))
        action = row.get("action")
        if action and not accept_action(action,target,definitions):
            issue("action","action",action,[action])
            row.pop("action",None)
        gestures = row.get("gestures",{})
        if gestures and (missing := sorted({action for action in gestures.values() if not accept_action(action,target,definitions)})):
            issue("gestures","gestures",gestures,missing)
            row.pop("gestures",None)
        flow = row.get("flow")
        if flow:
            carried = package.get("flows",{}).get(flow)
            existing = dependencies_for(shared,flow,"flow",target)
            if (not existing or carried is not None and carried!=existing or
                    any(not accept_action(step.get("action"),target,definitions) for step in existing.get("steps",{}).values())):
                issue("flow","flow",flow,[flow])
                row.pop("flow",None)
        style = row.get("managerStyle")
        if style and (copied := package.get("styles",{}).get(style)):
            existing = dependencies_for(styles,style,"style",target)
            if copied!=existing:
                identifier = bindings.setdefault(style,"copied-"+secrets.token_hex(8))
                target.setdefault("managerStyles",{})[identifier] = deepcopy(copied)
                row["managerStyle"] = identifier

    def walk(row, in_list=False):
        keep = row["id"]
        row["id"] = keys[keep]
        for previous in row.get("managerPending",[]):
            location = previous.get("location",{})
            if "owner" in location:
                if location["owner"] in keys:
                    location["owner"] = keys[location["owner"]]
                else:
                    previous.pop("location",None)
            report.append({"element":row["label"],"kind":previous["kind"],"missing":previous["missing"]})
        available = known_fields(target,row,in_list)
        inspect(row,available,keep)
        for child in row.get("children",[]):
            walk(child,in_list or row["kind"]=="list")
        for option in row.get("itemStates",[]):
            missing=fields_in(option.get("when"),known_fields(target,{},True))
            if missing:
                pending(row,"data","when",option["when"],missing,
                        {"collection":"itemStates","variant":option["id"],"owner":row["id"],"condition":True})
                option["when"] = False
        variants = [("itemStates",state["id"],state.get("patch",{})) for state in row.get("itemStates",[])]
        variants.extend(("itemOverrides",item,patch) for item,patch in row.get("itemOverrides",{}).items())
        for collection, variant, patch in variants:
            for key, value in patch.items():
                destination = original_nodes.get(key)
                if destination is not None:
                    inspect(value,known_fields(target,{},True),key,destination,
                            {"collection":collection,"variant":variant,"owner":row["id"]})
        rekey_overrides(row,keys)

    walk(root,bool(host and host["kind"]=="list"))
    if not host and rect(root.get("rect")) and rect(package.get("absoluteRect")):
        root["rect"] = package["absoluteRect"]
    for key, data in package.get("layers",{}).items():
        owner, _, name = key.partition("/")
        if owner not in keys:
            continue
        value = deepcopy(data)
        if fields_in(value,known_fields(target)):
            # Layer overrides use the same fields as their owning element.
            row=next(item for item in original if item["id"]==keys[owner])
            pending(row,"layer","managerLayers",{"layer":name,"data":value},fields_in(value,known_fields(target)))
        else:
            target.setdefault("managerLayers",{})[keys[owner]+"/"+name] = value
    if host:
        host.setdefault("children",[]).append(root)
    else:
        target["nodes"].append(root)
    head = {"template":target["id"],"parent":parent,"revision":draft["revision"]}
    confirmation = templates.receipt(package,head,report)
    return target, root["id"], report, confirmation


def connect(manager, draft, body):
    definitions = manager.definitions(draft)
    target = deepcopy(definitions.get(body.get("template")))
    if not target:
        raise ValueError("模板不存在")
    row = element_index(target["nodes"]).get(body.get("node"))
    slot = body.get("issue")
    problems = row.get("managerPending",[]) if row else []
    if type(slot) is not int or not 0<=slot<len(problems):
        raise ValueError("待连接项已经变化")
    issue = problems[slot]
    destination = row
    if location := issue.get("location"):
        owner=element_index(target["nodes"]).get(location["owner"])
        if not owner:
            raise ValueError("复制的状态容器已经移除")
        collection, variant = location["collection"],location["variant"]
        if collection=="itemStates":
            state=next((item for item in owner.get("itemStates",[]) if item["id"]==variant),None)
            if state is None:
                raise ValueError("复制的状态已经移除")
            destination=state if location.get("condition") else state.setdefault("patch",{}).setdefault(row["id"],{})
        else:
            patch=owner.get("itemOverrides",{}).get(variant)
            if patch is None:
                raise ValueError("复制的条目覆盖已经移除")
            destination=patch.setdefault(row["id"],{})
    chosen = body.get("choices",{})
    if set(chosen)!=set(issue["missing"]) or not all(isinstance(value,str) and value for value in chosen.values()):
        raise ValueError("请完成该项的所有对应关系")
    kind, prop = issue["kind"],issue["property"]
    value = deepcopy(issue["value"])

    def remap(value):
        if isinstance(value,list):
            return [remap(child) for child in value]
        if isinstance(value,dict):
            return {key:chosen.get(child,child) if key in DATA_KEYS and isinstance(child,str) else remap(child)
                    for key,child in value.items()}
        return value

    if kind in ("data","layer"):
        available = known_fields(target,row,True)
        if any(name not in available for name in chosen.values()):
            raise ValueError("目标模板没有这些字段")
        value = remap(value)
        if kind=="layer":
            target.setdefault("managerLayers",{})[row["id"]+"/"+value["layer"]] = value["data"]
        else:
            destination[prop] = value
    elif kind in ("action","gestures"):
        if any(not accept_action(action,target,definitions) for action in chosen.values()):
            raise ValueError("目标模板没有这些操作")
        destination[prop] = chosen[value] if kind=="action" else {key:chosen.get(action,action) for key,action in value.items()}
    elif kind=="flow":
        shared = dict(manager.studio.draft_doc().get("template_flows",{}),**draft["flows"])
        name = chosen[value]
        flow = dependencies_for(shared,name,"flow",target)
        if not flow or any(not accept_action(step.get("action"),target,definitions) for step in flow["steps"].values()):
            raise ValueError("流程无法在目标模板内执行")
        destination["flow"] = name
    else:
        raise ValueError("未知待连接项")
    problems.pop(slot)
    if not problems:
        row.pop("managerPending",None)
    return target
