"""Inspect a ZIP and import selected actors into independent workbench drafts."""
from base64 import b64encode
from contextlib import contextmanager
from datetime import datetime, timezone
from hashlib import file_digest
from io import BytesIO
import json
from pathlib import Path
import re
from secrets import token_hex
import shutil
from tempfile import TemporaryDirectory
from zipfile import BadZipFile, ZipFile

from PIL import Image

from content_runtime import VERSION, atomic_json, key, name, validate
from motion_rules import validate_motion
from rig2d_rules import PARTS
from studio_creature_workshop import swap_owner
from studio_reliable import clean_doc, revision, scoped_document
from ub_sequence import events_at_frames


MAX_FILE = 32 * 1024 * 1024
MAX_ARCHIVE = 256 * 1024 * 1024
MAX_PREVIEW_BYTES = 2 * 1024 * 1024
PORTRAIT_PRESETS = {"characters": (768, 1024, "竖构图"), "bosses": (1024, 640, "横构图")}
PORTRAIT_MARGIN = .04
FILENAME = re.compile(r"([a-f0-9]{64})\.(png|wav|mp4)")
CLIPS = {"idle": "待机", "run": "移动", "attack": "普攻", "hurt": "受击"}
ART = {"portrait": "全身立绘", "icon": "头像", "skill_icon": "技能图标", "art": "战斗外观"}


def catalog(bundle):
    names = bundle.namelist()
    if len(names) > 8000 or len(names) != len(set(names)):
        raise ValueError("源包包含重复文件或超过 8000 项")
    options = {}
    for edition, prefix in (("base", "pack/"), ("variant", "variant-pack/"), ("draft", "")):
        filename = prefix + "document.json"
        if filename not in names:
            continue
        if bundle.getinfo(filename).file_size > 12 * 1024 * 1024:
            raise ValueError("制作稿清单过大")
        document = json.loads(bundle.read(filename))
        if not isinstance(document, dict) or document.get("schema") != VERSION or not isinstance(document.get("assets"), dict):
            raise ValueError("内容包格式版本不符，或素材目录无效")
        raw = clean_doc(document)
        for table in ("characters", "bosses"):
            rows = raw.get(table, [])
            if not isinstance(rows, list):
                raise ValueError("角色或 Boss 清单须为列表")
            for row in rows:
                if not isinstance(row, dict):
                    raise ValueError("角色或 Boss 条目必须为对象")
                identity = key(row.get("id"), "来源条目")
                label = name(row.get("name"), "来源名称")
                code = edition + ":" + table + "/" + identity
                if code in options:
                    raise ValueError("同一个源包版本有重复条目：" + identity)
                options[code] = (prefix, raw, table, dict(row, name=label))
    return options


@contextmanager
def package_for(workshop, bundle):
    options = catalog(bundle)
    names = bundle.namelist()
    if any(path in names for path in ("document.json", "pack/document.json", "variant-pack/document.json")):
        yield bundle, options, []
    elif any(re.match(r"(?:characters|bosses)/[^/]+/", path) for path in names):
        from studio_batch_materials import compile_bundle
        with TemporaryDirectory(dir=workshop.studio.directory, prefix="batch-materials-") as temp:
            normalized = Path(temp) / "normalized.zip"
            rejected = compile_bundle(bundle, normalized)
            with ZipFile(normalized) as compiled:
                yield compiled, catalog(compiled), rejected
    else:
        yield bundle, {}, []


def actor_document(record, *, single=False):
    _, raw, table, row = record
    # A batch selects actor data. Its archive may include unrelated whole-game replacements.
    document = raw if single else dict(raw, resource_overrides={})
    return scoped_document(document, [table + "/" + row["id"]])


def restore_pose_notes(raw, document, source_owner, owner):
    notes = raw.get("workshop_notes")
    phases = notes.get("posePatternPhases") if isinstance(notes, dict) else None
    if not isinstance(phases, dict):
        return
    rig = document["motion"].get(owner, {}).get("rig2d", {})
    selected = {}
    for action in rig.get("actions", {}):
        entries = phases.get(source_owner + "/" + action)
        if isinstance(entries, list) and len(entries) <= 128 and all(
            isinstance(phase, dict)
            and isinstance(phase.get("key"), str)
            and isinstance(phase.get("label"), str)
            and isinstance(phase.get("range"), list)
            and isinstance(phase.get("members"), list)
            and isinstance(phase.get("grip", {}), dict)
            for phase in entries
        ):
            selected[owner + "/" + action] = entries
    if selected:
        document["workshop_notes"] = {"posePatternPhases": selected}


def blob_header(bundle, prefix, filename):
    if not isinstance(filename, str) or not FILENAME.fullmatch(filename):
        raise ValueError("素材文件名不符合内容哈希格式")
    try:
        header = bundle.getinfo(prefix + "blobs/" + filename)
    except KeyError as exc:
        raise ValueError("此源包缺少 " + filename) from exc
    if not 1 <= header.file_size <= MAX_FILE:
        raise ValueError("素材为空或解压后超过 32 MiB")
    return header


def media_details(bundle, header, expected_hash):
    with bundle.open(header) as stream:
        if file_digest(stream, "sha256").hexdigest() != expected_hash:
            raise ValueError("素材内容与文件名中的 SHA-256 不一致")
    if not header.filename.endswith(".png"):
        return {}
    with bundle.open(header) as stream:
        with Image.open(stream, formats=("PNG",)) as image:
            size = image.size
            if max(size) > 4096:
                raise ValueError("PNG 超过 4096×4096 像素")
            image.verify()
    return {"size": size}


def art_details(bundle, prefix, filename, details, *, portrait, preview):
    if (not portrait or "foreground" in details) and (not preview or "preview" in details):
        return
    try:
        with bundle.open(blob_header(bundle, prefix, filename)) as stream:
            with Image.open(stream, formats=("PNG",)) as original:
                image = original.convert("RGBA")
        if portrait:
            alpha = image.getchannel("A")
            # Ignore low-opacity fringe pixels when estimating the painted bounds.
            details["foreground"] = alpha.point([0] * 24 + [255] * 232).getbbox()
            details["transparent"] = alpha.getextrema()[0] == 0
        if preview:
            thumb = BytesIO()
            image.thumbnail((192, 160), Image.Resampling.LANCZOS)
            image.save(thumb, format="WEBP", quality=76, method=4)
            details["preview"] = "data:image/webp;base64," + b64encode(thumb.getvalue()).decode("ascii")
    except (OSError, ValueError, RuntimeError, BadZipFile, SyntaxError, Image.DecompressionBombError):
        if portrait:
            details.setdefault("foreground", None)
        if preview:
            details["preview"] = None


def check_portrait(details, table, check, warn):
    width, height = details["size"]
    minimum_width, minimum_height, orientation = PORTRAIT_PRESETS[table]
    label = ART["portrait"]
    expected_orientation = height > width if table == "characters" else width > height
    if not expected_orientation or width < minimum_width or height < minimum_height:
        warn(label, f"建议{orientation}至少 {minimum_width}×{minimum_height}，可先用当前素材制作")
    bounds = details.get("foreground")
    if bounds is None:
        warn(label, "未读到可见前景，请检查透明度")
        return
    left, top, right, bottom = bounds
    margins = (left / width, top / height, (width - right) / width, (height - bottom) / height)
    amounts = " / ".join(f"{margin:.1%}" for margin in margins)
    check(label, f"可见前景 {right-left}×{bottom-top} · 左、上、右、下留边 {amounts}")
    if not details["transparent"]:
        warn(label, "画布没有完全透明的区域，请确认背景和 UI 叠放效果")
    elif min(margins) < PORTRAIT_MARGIN:
        warn(label, "可见轮廓靠近画布边缘，建议四边各留 4%，复核头饰、武器、翅膀和脚尖")


def files_at_frames(frames, assets, requested):
    by_frame = {}
    at = 0
    for row in frames:
        end = at + row["ticks"]
        for tick in requested:
            if at <= tick < end:
                by_frame[tick] = assets[row["asset"]]["file"]
        at = end
    return by_frame


def check_follow_through(rig, frames, assets, check, warn, visual):
    if "followThrough" not in rig:
        return
    config = rig["followThrough"]
    group = {"biped": ["head"], "quadruped": ["head", "tail"]}.get(rig.get("family"))
    if group is None or not isinstance(config, dict) or config.get("parts") != group or config.get("preset") != "soft":
        warn("动作余势", "已填写余势配置，请重新预检素材包核对适用体型与分件")
        return
    attack = rig["actions"]["attack"]["duration"]
    hurt = rig["actions"]["hurt"]["duration"]
    amount = config.get("amount")
    contact, sample = rig["contact"], config.get("previewFrame")
    if (type(amount) is not int or not 25 <= amount <= 150 or type(sample) is not int
            or not contact < sample < attack or config.get("starts") != {"attack": contact, "hurt": 4}):
        warn("动作余势", "强度或采样帧与当前动作不符，请重新生成余势")
        return
    names = "、".join(PARTS[part] for part in group)
    check("动作余势", f"轻柔回弹 {amount}% · {names} · 普攻 F{contact+1}–F{attack-1} · 受击 F5–F{hurt-1}")

    by_frame = files_at_frames(frames, assets, (contact, sample))
    if len(by_frame) != 2:
        warn("动作余势", "找不到完整的命中与收势采样，请检查普攻原画绑定")
        return
    visual("follow-contact", f"命中 · F{contact}", by_frame[contact])
    visual("follow-recovery", f"收势采样 · F{sample}", by_frame[sample])


def check_part_ranges(rig, clips, slots, assets, check, warn, visual):
    first = None
    for action, label in CLIPS.items():
        authored = rig.get("actions", {}).get(action, {})
        for part, windows in authored.get("ranges", {}).items():
            for window in windows:
                start, end = window["start"], window["end"]
                name = PARTS[part]
                detail = f"{label} · {name} · F{start}–F{end-1}"
                boundary = "持续到动作末帧" if end == authored["duration"] else f"F{end} 解除当前换图"
                check("分件区间换图", f"{detail} · {boundary}")
                if first is None:
                    first = (action, label, name, start, end, authored["duration"])
    if first is None:
        return
    action, label, part, start, end, duration = first
    frames = clips.get(slots.get(action, "rig2d-" + action), {}).get("frames", [])
    final = min(end, duration-1)
    expected = {start, final}
    by_frame = files_at_frames(frames, assets, expected)
    if by_frame.keys() != expected:
        warn("分件区间换图", "找不到首组换图区间的实际原画，请检查动作绑定")
        return
    visual("part-range-start", f"{label} · {part} · 启用 F{start}", by_frame[start])
    heading = "区间末帧" if end == duration else "结束边界"
    visual("part-range-end", f"{heading} F{final}", by_frame[final])


def check_authored_layers(rig, clips, slots, assets, check, warn, visual):
    joints = rig.get("jointMotion", {})
    attachments = rig.get("accessoryLayers", [])
    if not joints and not attachments:
        return
    if not isinstance(joints, dict) or not isinstance(attachments, list):
        warn("动作层", "关节曲线或挂件配置无法读取，请重新导入")
        return
    actions = rig["actions"]
    parts = {part["id"] for part in rig["parts"]}
    samples = {}

    def review_curve(action, item, points, category):
        duration = actions.get(action, {}).get("duration", 0)
        if (not isinstance(points, list) or not points or any(
                not isinstance(row, dict) or any(type(row.get(key)) is not int for key in ("at", "r", "dx", "dy"))
                or not 0 <= row["at"] < duration for row in points)):
            warn(category, f"{item} 的曲线配置与动作不匹配")
            return
        check(category, f"{CLIPS[action]} · {item} · F{points[0]['at']}–F{points[-1]['at']} · {len(points)} 个关键帧")
        weights = samples.setdefault(action, {})
        for row in points:
            tick = row["at"]
            weights[tick] = weights.get(tick, 0) + sum(abs(row[key]) for key in ("r", "dx", "dy"))

    for action, tracks in joints.items():
        if not isinstance(tracks, dict) or not set(tracks).issubset(parts):
            warn("关节曲线", "找不到配置引用的基础分件，请重新检查体型和分件名")
            continue
        for part, points in tracks.items():
            review_curve(action, PARTS.get(part, part), points, "关节曲线")

    attached = False
    for layer in attachments:
        if not isinstance(layer, dict) or not isinstance(layer.get("id"), str):
            warn("分体挂件", "挂件缺少可用名称，请重新检查源文件")
            continue
        identifier = layer["id"]
        parent, pivot, asset = layer.get("parent"), layer.get("pivot"), layer.get("asset")
        coordinates = (layer.get("x"), layer.get("y"), layer.get("z"))
        if (not isinstance(parent, str) or parent not in parts or not isinstance(asset, str) or asset not in assets
                or not isinstance(pivot, list) or len(pivot) != 2
                or any(type(value) is not int for value in (*pivot, *coordinates))):
            warn("分体挂件", f"{identifier} 的素材、父分件或轴心需要重新检查")
            continue
        x, y, z = coordinates
        check("分体挂件", f"{identifier} · 跟随{PARTS.get(parent, parent)} · 偏移 {x},{y} · 轴心 {pivot[0]},{pivot[1]} · 层序 {z}")
        attached = True
        motion = layer.get("motion", {})
        if not isinstance(motion, dict):
            warn("挂件曲线", f"{identifier} 的动作配置无法读取")
            continue
        for action, points in motion.items():
            review_curve(action, identifier, points, "挂件曲线")

    if not samples and not attached:
        return
    action = "attack" if "attack" in samples else next(iter(samples), "idle")
    weights = samples.get(action, {})
    last = actions[action]["duration"]-1
    if action == "attack":
        contact = rig["contact"]
        early = max((tick for tick, value in weights.items() if tick < contact and value),
                    key=weights.get, default=max(0, contact//2))
        late = max((tick for tick, value in weights.items() if tick > contact and value),
                   key=weights.get, default=(contact+last)//2)
        pictures = [("layer-motion-before", "起手", early), ("layer-motion-contact", "命中", contact),
                    ("layer-motion-after", "收势", late)]
    else:
        peak = max((tick for tick, value in weights.items() if value), key=weights.get, default=last//2)
        pictures = [("layer-motion-before", "起始", 0), ("layer-motion-after", "动作采样", peak)]
    frames = clips.get(slots.get(action, "rig2d-" + action), {}).get("frames", [])
    requested = {tick for _, _, tick in pictures}
    exposed = files_at_frames(frames, assets, requested)
    if exposed.keys() != requested:
        warn("动作层", "找不到全部实际采样图，请检查动作绑定")
        return
    for kind, label, tick in pictures:
        visual(kind, f"{CLIPS[action]} · {label} F{tick}", exposed[tick])


def assess(bundle, code, option, cache, remaining, preview_budget):
    prefix, _, table, row = option
    owner = code.split(":", 1)[1]
    issues, checks, previews = [], [], []

    def warn(slot, message):
        issues.append(dict(level="warn", slot=slot, message=message))

    def error(slot, message):
        issues.append(dict(level="error", slot=slot, message=message))

    def check(slot, detail):
        checks.append(dict(slot=slot, detail=detail))

    def result():
        status = "blocked" if any(i["level"] == "error" for i in issues) else "needs-review" if issues else "ready"
        return dict(id=code, name=row["name"], owner=owner, edition=code.split(":", 1)[0], previews=previews,
                    audit=dict(status=status, issues=issues, checks=checks))

    def visual(kind, label, filename, *, portrait=False):
        details = cache.get((prefix, filename), {}) if isinstance(filename, str) else {}
        if not details.get("size"):
            return
        art_details(bundle, prefix, filename, details, portrait=portrait, preview=preview_budget[0] > 0)
        if portrait:
            check_portrait(details, table, check, warn)
        thumb = details.get("preview")
        if thumb and len(thumb) <= preview_budget[0]:
            preview_budget[0] -= len(thumb)
            previews.append(dict(kind=kind, label=label, size=details["size"], image=thumb))

    try:
        document = actor_document(option)
        assets = document["assets"]
        motion = document["motion"].get(owner, {})
    except (TypeError, ValueError, KeyError, AttributeError):
        error("条目", "素材引用或动作清单损坏")
        return result()
    required_art = ("portrait", "icon", "skill_icon") if table == "characters" else ("portrait", "icon", "art")
    media_size = 0
    seen_files = set()
    for identifier, asset in assets.items():
        filename = asset.get("file") if isinstance(asset, dict) else None
        try:
            header = blob_header(bundle, prefix, filename)
        except ValueError as exc:
            error(identifier, str(exc))
            continue
        if filename not in seen_files:
            seen_files.add(filename)
            media_size += header.file_size
        slot = (prefix, filename)
        if slot not in cache:
            if header.file_size > remaining[0]:
                cache[slot] = {"error": "源包素材解压后超过 256 MiB，请拆分为几个源包"}
            else:
                remaining[0] -= header.file_size
                try:
                    cache[slot] = media_details(bundle, header, filename.split(".")[0])
                except (OSError, ValueError, RuntimeError, BadZipFile, SyntaxError, Image.DecompressionBombError) as exc:
                    cache[slot] = {"error": str(exc) or "无法读取素材"}
        if cache[slot].get("error"):
            error(identifier, cache[slot]["error"])
    if media_size > MAX_ARCHIVE:
        error("素材包", "本条目解压后超过 256 MiB")
    reuse = set()
    for field in required_art:
        identifier = row.get(field)
        entry = assets.get(identifier, {}) if isinstance(identifier, str) else {}
        label = ART[field]
        filename = entry.get("file") if isinstance(entry, dict) else None
        sizes = cache.get((prefix, filename), {}).get("size") if isinstance(filename, str) else None
        if not identifier:
            warn(label, "未绑定独立 PNG，请在外观素材位补图")
        elif not sizes:
            error(label, "已绑定的图片缺失或无法读取")
        else:
            width, height = sizes
            check(label, f"PNG · {width}×{height}")
            if field in ("portrait", "icon"):
                visual(field, label, filename, portrait=field=="portrait")
            if field in ("icon", "skill_icon") and width != height:
                warn(label, "当前图片为非方形，请在实际显示尺寸检查裁切和辨识度")
            if filename in reuse:
                warn(label, "与其他外观位复用同一张图，请检查缩小时是否可辨认")
            reuse.add(filename)
    try:
        validate_motion(document["motion"], assets)
    except (ValueError, TypeError, KeyError, AttributeError) as exc:
        error("动作与 UB", str(exc) if isinstance(exc, ValueError) else "动作结构缺字段或素材引用无效")
        return result()
    if not motion:
        warn("动作", "尚无实战动作绑定，可导入后继续制作")
        return result()

    rig = motion.get("rig2d", {})
    clips = motion.get("clips", {})
    slots = motion.get("slots", {})
    skills = motion.get("skills", [])
    for action, label in CLIPS.items():
        # A rig-backed basic attack can use the runtime fallback or an authored normal skill.
        slot = slots.get(action)
        if action == "attack":
            authored = [skill for skill in skills if skill["kind"] == "normal" and skill["clip"] in clips]
            slot = slot or (authored[0]["clip"] if authored else "rig2d-attack" if rig else None)
        frames = clips.get(slot, {}).get("frames", [])
        if not frames:
            warn(label, "没有找到实战绑定的动作帧")
            continue
        count = len({assets[frame["asset"]]["file"] for frame in frames})
        ticks = sum(frame["ticks"] for frame in frames)
        longest = max(frame["ticks"] for frame in frames)
        check(label, f"{slot} · {count} 张不同素材 · {ticks} 帧 · 单张最长 {longest} 帧")
        if action == "idle":
            visual("idle", "首张待机", assets[frames[0]["asset"]]["file"])
        if count < 3:
            warn(label, "动作素材少于三种，请实看承重、接触和收势是否连续")
        if action == "attack":
            check_follow_through(rig, frames, assets, check, warn, visual)
    check_part_ranges(rig, clips, slots, assets, check, warn, visual)
    check_authored_layers(rig, clips, slots, assets, check, warn, visual)
    contact = motion.get("cinemaContact", rig.get("contact"))
    if contact is None:
        warn("普通攻击接触", "未声明骨架接触帧，需在实战核对伤害和受击")
    else:
        guide = " · 已配置攻击与承击挂点" if all(rig.get(pin) for pin in ("strikePin", "hurtPin")) else ""
        check("普通攻击接触", f"第 {contact} 帧{guide}")
    path = rig.get("footwork", {})
    if path:
        check("移动回位", "已绑定上步节奏、回防节奏和回防片段")
    elif rig.get("family") != "flight":
        warn("移动回位", "未声明独立回防脚步，请用 1 倍速核对是否滑步")
    sequences = motion.get("ub_sequences", {})
    if not sequences:
        warn("UB", "缺少可逐轨检查的 UB 时间轴")
    for sequence in sequences.values():
        events = events_at_frames(sequence)
        impacts = [event for event in events if event["kind"] in ("damage", "native", "heal", "shield")]
        sound_frames = {event["frame"] for event in events if event["kind"] == "sound" and not event.get("muted")}
        if not impacts:
            warn("UB 结算", "时间轴未声明伤害、治疗、护盾或原生结算")
        else:
            label = "、".join(str(frame) for frame in sorted({event["frame"] for event in impacts}))
            check("UB 结算", f"{sequence['title']} · {sequence['duration']} 帧 · 生效点 {label}")
        for event in impacts:
            frame = event["frame"]
            if frame not in sound_frames and event.get("timing") != "return":
                warn("UB 命中音效", f"第 {frame} 帧没有同帧音效，请确认是否有意保留")
            if event["kind"] != "damage" or event.get("timing") == "return":
                continue
            if not any(track["kind"] == "actor" and track.get("binding", {}).get("role") in ("target", "enemy") and
                       any(clip["start"] == frame and clip.get("pose") == "hurt" and not clip.get("muted")
                           for clip in track["clips"]) for track in sequence["tracks"]):
                warn("UB 受击", f"第 {frame} 帧未找到同帧的受击片段，请在实战核对")
    return result()


def inspect(bundle, options, rejected, *, preview=False):
    cache, remaining = {}, [MAX_ARCHIVE]
    budget = [MAX_PREVIEW_BYTES if preview else 0]
    rows = [assess(bundle, code, option, cache, remaining, budget) for code, option in options.items()]
    rows.extend(dict(id=row["id"], name=row["name"], owner=row["owner"], edition="draft",
                     audit=dict(status="blocked", checks=[], issues=[dict(level="error", slot="素材文件夹", message=row["message"])]))
                for row in rejected)
    return rows


def fingerprint(source):
    with source.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def create(workshop, bundle, record, selection, baseline, *, single=False):
    prefix, raw, table, row = record
    actor = key(selection.get("actor") or row["id"], "新条目 ID")
    owner = table + "/" + actor
    label = name(selection.get("name") or row["name"], "新制作稿名称")
    document = swap_owner(actor_document(record, single=single), row["id"], actor, table)
    restore_pose_notes(raw, document, table + "/" + row["id"], owner)
    document[table][0]["name"] = label
    project = token_hex(8)
    workshop.root.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=workshop.root, prefix="batch-actor-") as temp:
        folder = Path(temp) / "working"
        blobs = folder / "draft/blobs"
        blobs.mkdir(parents=True)
        size = 0
        for filename in sorted({asset["file"] for asset in document["assets"].values()}):
            header = blob_header(bundle, prefix, filename)
            size += header.file_size
            if size > MAX_ARCHIVE:
                raise ValueError("本条目解压后超过 256 MiB")
            with bundle.open(header) as stream, (blobs / filename).open("wb") as out:
                shutil.copyfileobj(stream, out)
        validate(document, blobs.parent, complete=False, hashes=True)
        atomic_json(blobs.parent / "document.json", document)
        example = "lingzhi" if table == "characters" else "kilnbeast"
        meta = dict(id=project, actor=actor, owner=owner, example=example, table=table, name=label, brief="",
                    baseline=revision(workshop.binding(baseline, table, actor)),
                    modified=datetime.now(timezone.utc).isoformat())
        atomic_json(folder / "work.json", meta)
        folder.rename(workshop.root / project)
    return dict(id=project, name=label, owner=owner, selection=selection["id"])


def handle(workshop, body, source):
    if source.stat().st_size > MAX_ARCHIVE:
        raise ValueError("源包上限 256 MiB")
    signature = fingerprint(source)
    single = body.get("selection")
    selections = body.get("selections")
    batch = "selections" in body
    confirm = batch or bool(single)
    if confirm and signature != body.get("signature"):
        raise ValueError("源包在预检后已更改，请重新预检")
    try:
        with ZipFile(source) as original, package_for(workshop, original) as (bundle, options, rejected):
            if not confirm:
                items = inspect(bundle, options, rejected, preview=True)
                if not items:
                    raise ValueError("源包没有角色或 Boss。请选择带 document.json 与素材的制作稿，或按模板整理的素材文件夹 ZIP")
                return dict(signature=signature, items=items)
            if not batch:
                if not isinstance(single, str) or single not in options:
                    raise ValueError("所选版本或条目已失效")
                created = create(workshop, bundle, options[single], dict(body, id=single), workshop.studio.draft_doc(), single=True)
            else:
                made, failed = import_selection(workshop, bundle, selected=selections, options=options, rejected=rejected)
    except (BadZipFile, RuntimeError) as exc:
        raise ValueError("无法读取 ZIP 源包，请检查文件是否完整、未加密") from exc
    if not batch:
        if body.get("id"):
            source.unlink(missing_ok=True)
        return workshop.open({"project": created["id"]})
    if body.get("id") and not failed:
        source.unlink(missing_ok=True)
    return dict(created=made, failed=failed, uploadRetained=bool(body.get("id") and failed))


def import_selection(workshop, bundle, *, selected, options, rejected):
    if (not isinstance(selected, list) or not 1 <= len(selected) <= 40 or
            any(not isinstance(row, dict) or not isinstance(row.get("id"), str) for row in selected)):
        raise ValueError("请确认 1 至 40 个条目，且每项需指定源包条目 ID")
    ids = [row["id"] for row in selected]
    if len(ids) != len(set(ids)):
        raise ValueError("同一个源包条目在本批次只能导入一次")
    selected_options = {code: options[code] for code in ids if code in options}
    available = {row["id"]: row for row in inspect(bundle, selected_options, rejected)}
    baseline = workshop.studio.draft_doc()
    made, failed, target_owners = [], [], set()
    for selection in selected:
        code = selection["id"]
        try:
            row = available.get(code)
            if row is None:
                raise ValueError("所选版本或条目已失效")
            if row["audit"]["status"] == "blocked":
                problem = next(issue for issue in row["audit"]["issues"] if issue["level"] == "error")
                raise ValueError(problem["slot"] + " · " + problem["message"])
            _, _, table, original = selected_options[code]
            owner = table + "/" + key(selection.get("actor") or original["id"], "新条目 ID")
            if owner in target_owners:
                raise ValueError("同一批次不能将多个来源绑定到同一个条目 ID")
            made.append(create(workshop, bundle, selected_options[code], selection, baseline))
            target_owners.add(owner)
        except (ValueError, OSError, KeyError, TypeError, RuntimeError, BadZipFile) as exc:
            failed.append(dict(selection=code, message=str(exc)))
    return made, failed
