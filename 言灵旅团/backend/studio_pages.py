"""Trace UI drawn by isolated Unity trials and keep edits in the draft content pack."""

from pathlib import Path
from io import BytesIO
import hashlib
import re
import secrets
import shutil
import time
from PIL import Image

from content_runtime import ROOT, atomic_json, read
from studio_catalog import source_inventory, authored_references


SESSION = re.compile(r"[a-f0-9]{20}")
STAMP = re.compile(r"[a-f0-9]{16}")
PAGE = re.compile(r"[a-z0-9/@_-]{2,96}")
LAYER = re.compile(r"[A-Za-z0-9_./-]{3,440}")
VISIBILITY = ("always", "never", "normal", "busy", "study-open", "study-closed",
              "shop-available", "shop-partial", "shop-sold-out")
CLICKS = ("original", "confirm", "disabled")
ROUTES = {
    "startup": "启动",
    "home": "主页",
    "characters": "角色",
    "growth": "装备和成长",
    "adventure": "冒险",
    "battle": "战斗",
    "dawn": "黎明界",
    "study": "学习",
    "records": "记录",
}


def validate_edits(doc, assets):
    edits = doc.get("ui_edits", {})
    if not isinstance(edits, dict) or len(edits) > 5000:
        raise ValueError("页面布局修改列表无效")
    for target, row in edits.items():
        if not isinstance(target, str) or not re.fullmatch(r"[A-Za-z0-9_./@-]{3,540}", target):
            raise ValueError("页面元素标识无效")
        if not isinstance(row, dict) or set(row) - {
                "asset", "visible", "click", "text", "confirmation", "x", "y", "width", "height"}:
            raise ValueError("页面元素属性无效")
        if "asset" in row and (row["asset"] not in assets or assets[row["asset"]]["file"].endswith(".wav")):
            raise ValueError("请选择图片素材")
        if row.get("visible", "always") not in VISIBILITY or row.get("click", "original") not in CLICKS:
            raise ValueError("显示条件或点击流程无效")
        for field in ("text", "confirmation"):
            if field in row and (not isinstance(row[field], str) or len(row[field]) > 400):
                raise ValueError("元素文字最多 400 字")
        for field in ("x", "y", "width", "height"):
            lower = -3200 if field in ("x", "y") else 1
            if field in row and (type(row[field]) not in (int, float) or not lower <= row[field] <= 3200):
                raise ValueError("元素位置或尺寸超出编辑范围")


def session_root(studio, identifier):
    if not isinstance(identifier, str) or not SESSION.fullmatch(identifier):
        raise ValueError("试玩编号无效")
    path = studio.preview / identifier
    if not (path / "session.json").is_file() or not read(path / "session.json").get("page_editor"):
        raise ValueError("请选择从页面编辑器启动的试玩")
    return path


def registry(studio):
    path = studio.directory / "page-library.json"
    return read(path) if path.is_file() else {"states": {}, "observed": {}}


def library(studio):
    data = registry(studio)
    return {"groups": ROUTES, "states": list(data["states"].values()),
            "observed": sorted({row["route"] for row in data["observed"].values()})}


def found_trace(session, stamp):
    if not isinstance(stamp, str) or not STAMP.fullmatch(stamp):
        raise ValueError("画面编号无效")
    trace = session / ("page-" + stamp + ".json")
    if not trace.is_file():
        trace = session / "page-response.json"
    try:
        value = read(trace)
    except (FileNotFoundError, PermissionError):
        return None
    return value if value["stamp"] == stamp else None


def current_trace(session, stamp):
    if read(session / "page-command.json")["stamp"] != stamp:
        raise ValueError("画面已变化，请刷新后重新选择")
    trace = found_trace(session, stamp)
    if trace is None:
        raise ValueError("实机还在准备当前画面")
    return trace


def write_command(session, payload):
    for attempt in range(4):
        try:
            atomic_json(session / "page-command.json", payload)
            return
        except PermissionError:
            if attempt == 3:
                raise
            time.sleep(.03)


def prepare(session, descriptor):
    if descriptor["mode"] == "copy":
        shutil.copytree(session / "save", session / "initial-save")


def command(studio, body):
    session = session_root(studio, body.get("session"))
    pending = session / "page-command.json"
    if pending.is_file() and found_trace(session, read(pending)["stamp"]) is None:
        raise ValueError("Unity 仍在处理上一张画面")
    stamp = secrets.token_hex(8)
    payload = {"stamp": stamp}
    if body.get("layer"):
        last = current_trace(session, body.get("capture"))
        layer = checked_layer(last, body)
        if layer["kind"] != "button" or not layer["enabled"]:
            raise ValueError("当前只有可点击控件能从编辑器触发")
        payload["action"] = layer["route"] + "/" + layer["id"]
    keep = "page-" + read(pending)["stamp"] if pending.is_file() else None
    for file in session.glob("page-*.*"):
        if file.stem != keep and STAMP.fullmatch(file.stem.removeprefix("page-")):
            try:
                file.unlink(missing_ok=True)
            except PermissionError:
                pass
    write_command(session, payload)
    return {"stamp": stamp}


def close_trial(studio, body):
    session = session_root(studio, body.get("session"))
    write_command(session, {"stamp": secrets.token_hex(8), "close": True})
    return {"requested": True}


def provenance(layer, descriptor, studio):
    sources, refs, by_stem = source_inventory()
    tag = layer.get("asset")
    if tag and tag.startswith("content:"):
        identifier = tag.removeprefix("content:")
        active = descriptor.get("view") == "release"
        pack = Path(descriptor["live"] or descriptor["pack"])
        item = read(pack)["assets"].get(identifier)
        if item:
            file = pack.parent / "blobs" / item["file"]
            # Release comparisons run from the copied pack, but the original
            # history file is the path that the normal game actually reads.
            release = descriptor.get("source_pack")
            if active and release:
                file = Path(release).parent / "blobs" / item["file"]
            media = f"upload:{identifier}:{item['file']}"
            return dict(id=media, name=item["name"], path=str(file), importPath=item.get("source_path"),
                        refs=authored_references(read(pack)).get(identifier, []))
    if tag in by_stem:
        identifier = next((key for key in by_stem[tag] if sources[key]["kind"] == "图片"), None)
        if identifier:
            return dict(id=identifier, name=sources[identifier]["name"], path=sources[identifier]["path"],
                        slot=tag, refs=refs[identifier])
    return None


def capture(studio, identifier, stamp):
    session = session_root(studio, identifier)
    trace = found_trace(session, stamp)
    if trace is None:
        return {"pending": True}
    if trace.get("error"):
        return {"error": trace["error"]}
    descriptor = read(session / "session.json")
    data = registry(studio)
    last = data["observed"]
    observed_routes = {row["route"] for row in last.values()}
    # Reuse resource and content records across the entire capture.
    source_cache = {}
    for layer in trace["layers"]:
        slot = layer.get("asset")
        if slot not in source_cache:
            source_cache[slot] = provenance(layer, descriptor, studio)
        layer["source"] = source_cache[slot]
        layer["reference"] = str(ROOT / "UnityProject" / "Assets" / layer["path"])
        route = layer["route"]
        if not PAGE.fullmatch(route) or not LAYER.fullmatch(layer["id"]):
            continue
        identifier = route + "/" + layer["id"]
        if route in observed_routes and not layer["source"] and layer["kind"] not in ("button", "group"):
            continue
        if descriptor.get("view") != "release" or identifier not in last:
            last[identifier] = {key: layer[key] for key in ("id", "route", "label", "reference", "line", "kind")}
            last[identifier]["slot"] = layer.get("slot") or (layer["source"] or {}).get("slot")
            observed_routes.add(route)
    if len(last) > 30000:
        raise ValueError("已登记的页面元素超过管理器容量")
    if trace["layers"]:
        atomic_json(studio.directory / "page-library.json", data)
    trace["view"] = descriptor.get("view", "draft")
    trace["mode"] = descriptor["mode"]
    return trace


def checked_layer(trace, body):
    if trace["stamp"] != body.get("capture"):
        raise ValueError("画面已变化，请刷新后重新选择")
    layer = next((r for r in trace["layers"] if r["id"] == body.get("layer")), None)
    if layer is None:
        raise ValueError("该元素不在当前实机画面")
    return layer


def layer_preview(studio, session, stamp, identifier):
    folder = session_root(studio, session)
    trace = found_trace(folder, stamp)
    if not trace:
        raise ValueError("画面已更新")
    layer = checked_layer(trace, {"capture": stamp, "layer": identifier})
    with Image.open(folder / ("page-" + stamp + ".jpg")) as frame:
        x, y, width, height = layer["rect"]
        left, top = max(0, int(x)), max(0, int(y))
        right, bottom = min(frame.width, int(x + width)), min(frame.height, int(y + height))
        if left >= right or top >= bottom:
            raise ValueError("该图层在当前窗口外")
        file = BytesIO()
        frame.crop((left, top, right, bottom)).save(file, "JPEG", quality=90)
        return file.getvalue()


def targets(layer, scope, observed, slot):
    route, identifier = layer["route"], layer["id"]
    if scope == "element":
        return [dict(layer)]
    if not slot:
        raise ValueError("该图层没有 Unity 资源键，请只替换当前元素")
    page = route.split("@", 1)[0]
    if scope == "page":
        result = [r for r in observed.values() if r["route"].split("@", 1)[0] == page and r.get("slot") == slot]
        return sorted(result, key=lambda r: (r["route"], r["id"]))
    if scope == "game":
        _, refs, by_stem = source_inventory()
        known = [r for k in by_stem.get(slot, ()) for r in refs[k]]
        return [dict(r, route="源代码引用") for r in known] + [
            r for r in observed.values() if r.get("slot") == slot]
    raise ValueError("替换范围无效")


def edit(studio, body):
    session = session_root(studio, body.get("session"))
    descriptor = read(session / "session.json")
    if descriptor.get("view") == "release":
        raise ValueError("请切换到草稿实机进行编辑")
    view = current_trace(session, body.get("capture"))
    layer = checked_layer(view, body)
    changes = body.get("changes")
    if not isinstance(changes, dict):
        raise ValueError("没有元素属性")
    scope = body.get("scope", "element")
    source = provenance(layer, descriptor, studio) or {}
    slot = layer.get("slot") or source.get("slot")
    affected = targets(layer, scope, registry(studio)["observed"], slot)
    receipt = hashlib.sha256(repr((view["stamp"], layer["id"], scope, affected)).encode()).hexdigest()[:16]
    if scope != "element":
        if not changes or set(changes) != {"asset"}:
            raise ValueError("同页和全游戏的范围仅适用于替换图片")
        if body.get("confirm") != receipt:
            return {"affected": affected, "receipt": receipt, "slot": slot}
    doc = studio.draft_doc()
    if scope == "game":
        doc["resource_overrides"][slot] = changes["asset"]
    elif scope == "page":
        page = layer["route"].split("@", 1)[0]
        doc.setdefault("ui_edits", {})["page/" + page + "/@resource/" + slot] = changes
    else:
        edits = doc.setdefault("ui_edits", {})
        for row in affected:
            key = row["route"] + "/" + row["id"]
            if body.get("reset"):
                edits.pop(key, None)
            else:
                edits.setdefault(key, {}).update(changes)
        if not edits:
            doc.pop("ui_edits", None)
    return {"draft": studio.save(doc)}


def register(studio, body):
    session = session_root(studio, body.get("session"))
    trace = found_trace(session, body.get("capture"))
    label = body.get("label")
    if not isinstance(label, str) or not label.strip() or len(label.strip()) > 80:
        raise ValueError("状态名称须为 1 到 80 字")
    if not trace or trace.get("error") or not PAGE.fullmatch(trace["route"] or ""):
        raise ValueError("先获取稳定的实机画面")
    desc = read(session / "session.json")
    identifier = secrets.token_hex(8)
    checkpoint = Path(desc["pack"])
    if desc["live"]:
        checkpoint = studio.bundle(studio.draft_doc(), session / "registered-packs" / trace["stamp"])
    row = dict(id=identifier, label=label.strip(), route=trace["route"], session=session.name,
               seed=desc["seed"], mode=desc["mode"], view=desc.get("view", "draft"),
               clicks=trace["clicks"], conditions=trace["conditions"], scroll=trace.get("scroll", {}),
               pack=str(checkpoint))
    data = registry(studio)
    data["states"][identifier] = row
    atomic_json(studio.directory / "page-library.json", data)
    return row
