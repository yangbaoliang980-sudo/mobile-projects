"""Content publication and rollback use the same atomic desktop manifest."""
from copy import deepcopy
from datetime import datetime
from pathlib import Path
import re
import secrets
import shutil

from content_runtime import TABLES, freeze, initial, read, validate

ROW_TABLES = ("home", *TABLES)


def document(build):
    doc = read(build["content_pack"]) if build.get("content_pack") else initial()
    doc.setdefault("builtin", {})
    doc.setdefault("resource_overrides", {})
    return doc


def timeline(build):
    rows = build.get("content_history")
    if rows is not None:
        return rows
    return [dict(id="baseline", action="baseline", time=build.get("built"),
                 revision=build.get("content_revision"), pack=build.get("content_pack"), previous=None,
                 player=build.get("player"))]


def active_event(build):
    return build.get("content_event", "baseline")


def public_history(build):
    return {"active": active_event(build), "previous": timeline(build)[-1]["previous"],
            "entries": [dict(row) for row in reversed(timeline(build))]}


def event(build, identifier):
    for row in timeline(build):
        if row["id"] == identifier:
            return row
    raise ValueError("找不到所选发布记录")


def import_blobs(doc, source, target):
    validate(doc, source, hashes=True)
    destination = target / "blobs"
    destination.mkdir(parents=True, exist_ok=True)
    for item in doc["assets"].values():
        file = item["file"]
        if not (destination / file).is_file():
            shutil.copy2(source / "blobs" / file, destination / file)


def version_document(build, identifier, target):
    row = event(build, identifier)
    if not row["pack"]:
        return initial()
    path = Path(row["pack"])
    doc = document({"content_pack": path})
    import_blobs(doc, path.parent, target)
    return doc


def item_index(doc):
    entries = {}
    for table in ROW_TABLES:
        for row in doc[table]:
            name = row.get("name", row.get("label", row["id"]))
            entries[f"{table}/{row['id']}"] = (name, row)
    for slot, asset in doc["resource_overrides"].items():
        entries[f"resource/{slot}"] = (slot, doc["assets"][asset])
    for identifier, asset in doc["assets"].items():
        entries[f"asset/{identifier}"] = (asset["name"], asset)
    for table, rows in doc.get("builtin", {}).items():
        for identifier, edits in rows.items():
            entries[f"builtin/{table}/{identifier}"] = (edits.get("name", identifier), edits)
    for identifier, motion in doc.get("motion", {}).items():
        entries[f"motion/{identifier}"] = (identifier, motion)
    for identifier, layout in doc.get("ui_edits", {}).items():
        entries[f"ui_edits/{identifier}"] = ("页面编辑 · " + identifier, layout)
    for table in ("templates", "template_flows"):
        for identifier, row in doc.get(table, {}).items():
            entries[f"{table}/{identifier}"] = (row.get("title", identifier), row)
    return entries


def changed_items(current, target):
    before, after = map(item_index, (current, target))
    return [{"key": key, "label": (after.get(key) or before[key])[0]}
            for key in sorted(before.keys() | after.keys()) if before.get(key) != after.get(key)]


def restore_item(current, version, address):
    if address not in {row["key"] for row in changed_items(current, version)}:
        raise ValueError("这个条目在两版中的值一致")
    doc = deepcopy(current)
    table, _, key = address.partition("/")
    if table in ROW_TABLES:
        source = next((row for row in version[table] if row["id"] == key), None)
        position = next((i for i, row in enumerate(doc[table]) if row["id"] == key), len(doc[table]))
        if position < len(doc[table]):
            doc[table].pop(position)
        if source:
            doc[table].insert(position, deepcopy(source))
            pin_dependencies(doc, version, doc[table][position])
    elif table == "builtin":
        group, _, identifier = key.partition("/")
        rows = doc.setdefault("builtin", {}).setdefault(group, {})
        source = version.get("builtin", {}).get(group, {}).get(identifier)
        if source is not None:
            rows[identifier] = deepcopy(source)
            pin_dependencies(doc, version, rows[identifier])
        else:
            rows.pop(identifier, None)
    elif table in ("motion", "ui_edits", "templates", "template_flows"):
        value = version.get(table, {}).get(key)
        rows = doc.setdefault(table, {})
        if value is None:
            rows.pop(key, None)
        else:
            rows[key] = deepcopy(value)
            pin_dependencies(doc, version, rows[key])
    elif table == "resource":
        source = version["resource_overrides"].get(key)
        if source is None:
            doc["resource_overrides"].pop(key, None)
        else:
            doc["resource_overrides"][key] = pin_asset(doc, version, source)
    elif key in version["assets"]:
        doc["assets"][key] = deepcopy(version["assets"][key])
    else:
        doc["assets"].pop(key, None)
    return doc


def pin_asset(doc, version, identifier):
    asset = version["assets"][identifier]
    if identifier in doc["assets"] and doc["assets"][identifier] != asset:
        identifier = "archive-" + asset["file"][:32]
    doc["assets"].setdefault(identifier, deepcopy(asset))
    return identifier


def pin_dependencies(doc, version, value):
    fields = {"portrait", "icon", "idle", "attack", "skill_icon", "art", "art_asset", "enemy_asset", "asset"}
    if isinstance(value, dict):
        for key, child in value.items():
            if key in fields and isinstance(child, str) and child in version["assets"]:
                value[key] = pin_asset(doc, version, child)
            elif isinstance(child, (dict, list)):
                pin_dependencies(doc, version, child)
    elif isinstance(value, list):
        for child in value:
            pin_dependencies(doc, version, child)


def preserve_saved_ids(doc, prior):
    """Keep definitions for owned members and admitted battles across rollback."""
    archive = dict(characters=[], adventure=[])
    for table in archive:
        existing = {row["id"]: row for row in doc[table]}
        retired_rows = {}
        for old in (*prior.get("compatibility", {}).get(table, []), *prior[table]):
            if old["id"] not in existing:
                retired = deepcopy(old)
                pin_dependencies(doc, prior, retired)
                previous = retired_rows.get(old["id"])
                if previous and table == "adventure":
                    nodes = {node["id"]: node for node in (*previous["nodes"], *retired["nodes"])}
                    retired["nodes"] = list(nodes.values())
                retired_rows[old["id"]] = retired
            elif table == "adventure":
                target = existing[old["id"]]
                ids = {n["id"] for n in target["nodes"]}
                removed = [deepcopy(n) for n in old["nodes"] if n["id"] not in ids]
                if removed:
                    retired = dict(old, nodes=removed)
                    pin_dependencies(doc, prior, retired)
                    previous = retired_rows.get(old["id"])
                    if previous:
                        nodes = {node["id"]: node for node in (*previous["nodes"], *retired["nodes"])}
                        retired["nodes"] = list(nodes.values())
                    retired_rows[old["id"]] = retired
        archive[table].extend(retired_rows.values())
    if any(archive.values()):
        doc["compatibility"] = archive
    else:
        doc.pop("compatibility", None)
    return doc


def release_manifest(build, path, player, action, *, origin=None, scope=None):
    time = datetime.now().astimezone().isoformat(timespec="seconds")
    current = active_event(build)
    revision = path.parent.name
    new = dict(id=secrets.token_hex(8), action=action, time=time, revision=revision,
               pack=str(path), previous=current, origin=origin, scope=scope, player=str(player))
    return dict(build, player=str(player), content_pack=str(path), content_revision=revision,
                built=time, rollback=None, retention="content-history", activation="Content Studio publication",
                content_event=new["id"], content_history=[*timeline(build), new])


def delete_record(build, identifier):
    removed = event(build, identifier)
    if active_event(build) == identifier:
        raise ValueError("不能移除当前生效的发布记录")
    history = [dict(row, previous=removed["previous"]) if row["previous"] == identifier else row
               for row in timeline(build) if row["id"] != identifier]
    return dict(build, content_history=history)
