"""Manager-side editing, preview scoping and release inspection."""
from copy import deepcopy
from collections import defaultdict
import hashlib
import json
from pathlib import Path
import re

from content_runtime import freeze, initial, read
from studio_history import changed_items, document

from studio_merge import EditConflict, MISSING, merge_edit, revision


def clean_doc(doc):
    return {key: value for key, value in doc.items() if key not in ("revision", "_folder", "compatibility", "home_override")}


def asset_ids(value, assets):
    if isinstance(value, str) and value in assets:
        yield value
    elif isinstance(value, dict):
        for child in value.values():
            yield from asset_ids(child, assets)
    elif isinstance(value, list):
        for child in value:
            yield from asset_ids(child, assets)


def scoped_document(full, owners=(), route=None, sequence=None):
    """Collect the explicitly selected actors, animations and route dependencies."""
    out = initial()
    owners = set(owners)
    if route:
        table, row = route
        out[table] = [deepcopy(row)]
        owners.update("bosses/" + node["boss"] for node in row["nodes"] if node.get("boss") and node.get("kind") == "boss")
    for table in ("characters", "bosses"):
        for row in full[table]:
            owner = table + "/" + row["id"]
            if owner not in owners:
                continue
            out[table].append(deepcopy(row))
            if table == "characters":
                out[table][-1]["unlock"] = "onboarding"
        out["builtin"][table] = {identifier: value for identifier, value in full.get("builtin", {}).get(table, {}).items()
                                  if table + "/" + identifier in owners}
    for table in ("adventure", "dawn"):
        out["builtin"][table] = {identifier: value for identifier, value in full.get("builtin", {}).get(table, {}).items()
                                  if table + "/" + identifier in owners}
    out["builtin"] = {table: values for table, values in out["builtin"].items() if values}
    out["motion"] = {owner: row for owner, row in full.get("motion", {}).items() if owner in owners}
    out["resource_overrides"] = full.get("resource_overrides", {})
    ids = set(asset_ids(out, full["assets"])) | set(asset_ids(sequence, full["assets"]))
    out["assets"] = {identifier: full["assets"][identifier] for identifier in sorted(ids)}
    return out


def release_check(studio, manager, guide):
    from ub_sequence import uses_cinema_runtime, uses_phase_runtime
    build = read(studio.manifest)
    live = document(build)
    draft = studio.draft_doc()
    manager_doc = manager.draft()
    supported = manager.supported()
    from studio_manager_templates import contains_authoring_only, unsupported_changes

    kept = []
    legacy_excluded = set(unsupported_changes(draft, supported))
    excluded = set(legacy_excluded)
    publishable_templates = {}
    for identifier, value in manager_doc["templates"].items():
        if identifier in supported and not contains_authoring_only(value):
            publishable_templates[identifier] = value
        else:
            excluded.add(identifier)
    for identifier in sorted(excluded):
        kept.append({"label": identifier, "kind": "页面模板", "reason": "正式运行器未声明支持该模板或其编辑能力"})
    if publishable_templates:
        kept.extend({"label": identifier, "kind": "页面模板", "reason": "在页面编辑器检查依赖后单独发布"}
                    for identifier in sorted(publishable_templates))
    for owner, model in guide.bound().items():
        kept.append({"label": owner, "kind": "Live2D", "reason": "管理器预览与工程归档，正式运行器未声明支持此绑定"})
    if manager_doc["itemMedia"]:
        kept.append({"label": "装备与道具素材位置", "kind": "模板引用", "reason": "保存在管理器编辑范围"})
    if getattr(studio,"role_workflow",False):
        from studio_role_workflow import draft_only_roles
        kept.extend({"label":title,"kind":"角色制作","reason":reason}
                    for _,title,reason in draft_only_roles(draft))
    for group, label in (("flows", "共享流程"), ("styles", "共享样式"), ("hidden", "模板隐藏变更")):
        if manager_doc[group]:
            kept.append({"label": label, "kind": "页面模板", "reason": "由页面编辑器单独检查与演练"})
    doc = studio.formal_draft(draft, legacy_excluded)
    next_revision, error = None, None
    changes = changed_items(live, doc)
    from studio_cinema_release import scope as cinema_scope
    cinema = cinema_scope(studio.directory, doc)
    player = cinema["formal"] if cinema else None
    if cinema and cinema["error"]:
        error = cinema["error"]
        kept.extend({"label": owner, "kind": "分镜与动作", "reason": "、".join(features)+" · "+error}
                    for owner, features in cinema["owners"].items())
    elif not (cinema or studio.ready(False)):
        error = "没有可用的正式发布运行器"
    elif uses_cinema_runtime(doc) and not read(Path(player or studio.ub_player(False)).parent / "Backend/backend-manifest.json").get("ub_cinema"):
        error = "正式运行器尚未支持前后段视频与回场结算，演出已保留在草稿"
    elif uses_phase_runtime(doc) and not read(Path(player or studio.ub_player(False)).parent / "Backend/backend-manifest.json").get("ub_phases"):
        error = "正式运行器等待 UB 分段能力验收，当前演出仍保存在草稿"
    else:
        try:
            next_revision = freeze(doc, studio.draft.parent)["revision"]
        except (ValueError, OSError, KeyError, TypeError) as invalid:
            error = str(invalid)
    return {"revision": next_revision, "error": error, "scope": "Windows 正式内容", "cinema":cinema,
            "cinemaReceipt":revision([next_revision, cinema["formal"], build.get("player"), build.get("content_pack")]) if cinema and next_revision else None,
            "changes": changes, "draftOnly": kept, "formalTemplates": len(supported),
            "templatePublication": manager.publication_runtime(),
            "dependencies": [{"asset": identifier, "file": value["file"]}
                             for identifier, value in doc["assets"].items()],
            "activation": "由用户确认发布后，在下一次启动正式游戏时读取。已打开的游戏继续使用其启动版本。"}


def walk_references(value, assets, path=()):
    if isinstance(value, dict):
        for key, child in value.items():
            if key not in ("id", "name", "label", "text", "description", "title", "notes"):
                yield from walk_references(child, assets, (*path, key))
    elif isinstance(value, list):
        for index, child in enumerate(value):
            token = child.get("id", index) if isinstance(child, dict) else index
            yield from walk_references(child, assets, (*path, str(token)))
    elif isinstance(value, str) and value in assets:
        yield value, path


def model_id(record, source, file):
    path = hashlib.sha256(file.encode()).hexdigest()[:24]
    return f"model:{record['id']}:{source}:{path}"


def archived_media(studio, identifier):
    match = re.fullmatch(r"model:([0-9a-f]{32}):(source|runtime):([0-9a-f]{24})", identifier)
    if match is None:
        return None, None
    from studio_catalog import MEDIA
    from studio_motion_import import safe_member
    project, phase, entry = match.groups()
    metadata = studio.directory / "motion-imports" / project / "package.json"
    if not metadata.is_file():
        return None, None
    part = read(metadata).get(phase, {})
    folder = Path(part.get("directory", "")).resolve()
    if not folder.is_relative_to(metadata.parent.resolve()):
        return None, None
    for file in part.get("files", []):
        if hashlib.sha256(file.encode()).hexdigest()[:24] == entry:
            source = safe_member(folder, file)
            return source, MEDIA.get(source.suffix.lower(), "工程文件")
    return None, None


def inventory_view(studio, manager, guide, draft, active, history):
    from studio_catalog import MEDIA, assets_view, source_inventory

    results = assets_view(dict(draft, _folder=studio.draft.parent), active, history)
    originals, _, _ = source_inventory()
    references = defaultdict(list)
    by_resource = {row["slot"]: key for key, row in originals.items() if row.get("slot")}

    def collect(value, assets, realm, file, prefix=(), links=None):
        for asset, path in walk_references(value, assets, prefix):
            item = assets[asset]
            identifier = f"upload:{asset}:{item['file']}"
            label = " / ".join(path)
            link = links(path) if links else None
            references[identifier].append({"path": str(file), "label": label, "realm": realm, "link": link})

    def template_link(path):
        if len(path) < 3:
            return None
        identifier, group, *parts = path
        node, layer, scope = None, None, "base"
        if group == "managerScopedMedia" and parts and parts[0].count("|") == 2:
            scope, address, item = parts[0].split("|")
            node, _, layer = address.partition("/")
            return dict(kind="template",id=identifier,node=node,layer=layer,scope=scope,item=item)
        if group == "managerLayers" and parts:
            node, _, layer = parts[0].partition("/")
        elif group == "nodes" and parts:
            node = parts[0]
        elif group in ("states", "widths", "combinations") and len(parts) > 2:
            scope = {"states":"state", "widths":"width", "combinations":"combination"}[group] + "/" + parts[0]
            node = parts[-2]
        return dict(kind="template",id=identifier,node=node,layer=layer,scope=scope)

    def document_links(path):
        if path and path[0] == "templates":
            return template_link(path[1:])
        if len(path) > 2 and path[0] in ("characters","bosses","adventure","dawn"):
            return dict(kind="entry",table=path[0],id=path[1],
                        node=path[3] if len(path)>3 and path[2]=="nodes" else None)
        if len(path) > 3 and path[0] == "builtin":
            return dict(kind="entry",table=path[1],id=path[2])
        if len(path) > 2 and path[0] == "motion":
            table, identifier = path[1].split("/",1)
            return dict(kind="entry",table=table,id=identifier,
                        slot=path[3] if len(path)>3 and path[2]=="ub_sequences" else None)
        return None

    for file, saved, realm in [*( (file, old, "历史") for file, old in history),
                               (studio.manifest, active, "正式"), (studio.draft, draft, "草稿")]:
        collect({field:data for field,data in saved.items() if field != "assets"}, saved["assets"], realm, file, links=document_links)
    authoring = manager.draft()
    collect(authoring["templates"],draft["assets"],"草稿",manager.path,links=template_link)
    for group, entries in authoring["itemMedia"].items():
        def item_link(path):
            if group == "shared":
                return {"kind":"atlas", "id":path[0]}
            item, use, _ = path[0].split("/",2)
            return {"kind":"item","id":item,"use":use}
        collect(entries,draft["assets"],"草稿",manager.path,links=item_link)
    collect(guide.workflow.all(),draft["assets"],"草稿",guide.workflow.path, prefix=("制作流程",))
    for entry in manager.rehearsal()["history"]:
        collect(entry.get("templates",{}),entry.get("assets", {}),"隔离历史",manager.rehearsal_path,
                prefix=(entry["id"],),links=lambda path:template_link(path[1:]))
    # Resource-backed variants may point at built-in art instead of an uploaded ID.
    for realm, templates, file in (("草稿", authoring["templates"], manager.path),
                                   ("正式", active.get("templates", {}), studio.manifest)):
        for asset, path in walk_references(templates, by_resource):
            if path[-1] == "resource":
                references[by_resource[asset]].append({"path":str(file),"label":" / ".join(path),
                    "realm":realm,"link":template_link(path)})
    for entry in results:
        added = references.get(entry["id"], [])
        if entry["id"].startswith("upload:"):
            entry["references"] = added
            realms = {ref["realm"] for ref in added}
            entry["status"] = ("源文件缺失" if not Path(entry["path"]).is_file() else
                "正式使用中" if "正式" in realms else "草稿使用中" if "草稿" in realms else
                "曾使用" if realms else "未找到引用")
        else:
            entry["references"] = [dict(ref, realm="源码") for ref in entry["references"]] + added
            entry["status"] = {"使用中":"正式使用中","曾被使用":"曾使用","未使用":"未找到引用"}[entry["status"]]
            if entry["status"] == "未找到引用" and any(ref["realm"]=="草稿" for ref in added):
                entry["status"] = "草稿使用中"
            if not Path(entry["path"]).is_file():
                entry["status"] = "源文件缺失"
    bindings = guide.bound()
    for path in (studio.directory/"motion-imports").glob("*/package.json"):
        row = read(path)
        table, owner = row["owner"].split("/", 1)
        bound = bindings.get(row["owner"], {}).get("id") == row["id"]
        for phase in ("source", "runtime"):
            data = row.get(phase)
            if not data:
                continue
            for member in data["files"]:
                identifier = model_id(row, phase, member)
                resolved, kind = archived_media(studio, identifier)
                actual = Path(data["directory"]) / member
                results.append({"id":identifier,"name":Path(member).name,"path":str(actual),
                                "importPath":data["original"],"directory":str(actual.parent),"kind":kind or MEDIA.get(actual.suffix, "工程文件"),
                                "status":"草稿使用中" if bound else "未找到引用",
                                "references":[{"path":str(path),"label":row["owner"]+" / "+phase+" / "+member,
                                    "realm":"草稿" if bound else "归档","link":{"kind":"entry","table":table,"id":owner,"motion":"model"}}]
                                    if resolved and resolved.is_file() else []})
    return results
