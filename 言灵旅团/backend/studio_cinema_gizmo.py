"""Edit individual puppet poses in the workbench's shared 320px canvas."""
from base64 import b64decode, b64encode
from bisect import bisect_right
from copy import deepcopy
from hashlib import sha256
import re

from PIL import Image

from content_runtime import atomic_json, integer, read
from rig2d_rules import ACTIONS, PARTS, SIZE, interpolate, support_parts, validate
from rig2d_precision import exact, pack_document, unpack as unpack_canvas
from studio_reliable import clean_doc, revision
from studio_rig2d import encode, image_from, pose_layers, put, render_pose
from ub_sequence import events_at_frames, validate as validate_ub


CHANNELS = ("r", "dx", "dy")
COMPARE_LIMIT = 120


def frame_locks(motion, action):
    rig = motion["rig2d"]
    track = rig["actions"][action]
    last = track["duration"] - 1
    locked = {0, last}
    if action == "attack":
        locked.update({rig["contact"], motion.get("cinemaContact", rig["contact"])})
    if action == "run":
        locked.update(frame for frame in rig.get("strideConnection",{}).get("locked",()) if 0<=frame<=last)
        beats = rig.get("footwork", {}).get("advance", ())
        for left, right in zip(beats, beats[1:]):
            if left["travel"] == right["travel"]:
                locked.update(range(round(last*left["at"]/100), round(last*right["at"]/100)+1))
    for mark in [*track.get("lockedFrames", ()), *rig.get("lockedPoses", {}).get(action, ())]:
        frame = mark.get("frame", mark.get("at")) if isinstance(mark, dict) else mark
        if type(frame) is int and 0 <= frame <= last:
            locked.add(frame)
    return locked


def base_keys(rig, action, slot):
    authored = rig["actions"][action]["keys"].get(slot)
    if authored is not None:
        return authored
    layer = next((row for row in rig.get("accessoryLayers", ()) if row["id"] == slot), {})
    return layer.get("motion", {}).get(action, ())


def source_keys(rig, action, slot):
    return rig.get("jointMotion", {}).get(action, {}).get(slot) or base_keys(rig, action, slot)


def layer_at(rig, action, frame, slot):
    return next(row for row in pose_layers(rig, action, frame) if row["id"] == slot)


def vacated_pose(rig, action, slot, source):
    originals = source_keys(rig, action, slot)
    replacement = interpolate([row for row in originals if row["at"] != source], source)
    if rig.get("jointMotion", {}).get(action, {}).get(slot):
        # Batch joint corrections are already blended into the underlying dense rig curve.
        curve = base_keys(rig, action, slot)
        old = interpolate(originals, source)
        central = interpolate(curve, source)
        replacement = [base+new-before for base,new,before in zip(central,replacement,old)]
    return replacement


def span_points(span):
    points = span["points"]
    return set(range(points[0]["at"]+1, points[-1]["at"]))


def as_point(frame, values):
    return dict(at=frame, **dict(zip(CHANNELS, (round(value,6) for value in values))))


def edit_interval(action, rig, at, slot, edit, locked, source, *, resolved=False):
    if not isinstance(edit, dict) or set(edit)-set((*CHANNELS, "scope", "range")):
        raise ValueError("缓动区间只调整转角与位置。换图和轴心可在单帧模式单独编辑")
    move = rig["actions"][action]
    duration = move["duration"]
    tracks = move.setdefault("canvasSpans", {}).setdefault(slot, [])
    saved = next((row for row in tracks if row["peak"] == source), None)
    if source is not None:
        integer(source, 0, duration-1, "搬移关键帧的原位置")
        if source == at:
            raise ValueError("请选择新的关键帧位置")
    range_source = edit.get("range")
    if not isinstance(range_source, list) or len(range_source) != 2:
        raise ValueError("请选择缓动区间的两个零位边界")
    lo = integer(range_source[0], 0, duration-1, "缓动开始帧")
    hi = integer(range_source[1], lo+2, duration-1, "缓动结束帧")
    if at in locked or source in locked or not lo < at < hi:
        raise ValueError("缓动的峰值须在区间内部，且避开首尾、落脚或命中锚点")
    manual = move.get("canvasKeys", {}).get(slot, {})
    other_fixed = locked | (set(map(int,manual)) - {source})
    if at in other_fixed:
        raise ValueError("峰值帧已有单帧修改，请选邻近过渡帧")
    start = max(lo, max(frame for frame in other_fixed if frame < at))
    end = min(hi, min(frame for frame in other_fixed if frame > at))
    if end-start < 2:
        raise ValueError("保护锚点之间没有可调整的过渡帧")
    authored = {row["at"] for row in source_keys(rig,action,slot)}
    excluded = {row["from"] for row in tracks if "from" in row}
    excluded.update(map(int,move.get("canvasVacated", {}).get(slot,{})))
    occupied = {row["peak"] for row in tracks}
    needs_pose = bool(set(CHANNELS) & edit.keys())
    if source is not None and (at in occupied or at in authored-excluded):
        raise ValueError("目标帧已有关键姿势，请先选空帧")
    if source is None and not needs_pose:
        raise ValueError("请先拖动分件或填写需要缓动的姿势")
    affected = set(range(start+1,end))
    desired_from = layer_at(rig,action,source if source is not None else at,slot)
    origin, origin_adjustment = None, None
    if saved:
        affected.update(span_points(saved))
        tracks.remove(saved)
        origin = saved.get("from")
        if origin is not None:
            origin_point = next(point for point in saved["points"] if point["at"]==origin)
            origin_adjustment = [origin_point[key] for key in CHANNELS]
    elif source is not None:
        if str(source) in manual:
            manual.pop(str(source))
            affected.add(source)
        elif source in authored-excluded:
            origin = source
            origin_adjustment = [value-desired_from[key] for key,value in zip(CHANNELS,vacated_pose(rig,action,slot,source))]
        else:
            raise ValueError("原位置找不到可移动的关键帧")
    else:
        # Replacing an existing smooth key keeps its previous source location and its residual pose.
        former = next((row for row in tracks if row["peak"] == at), None)
        if former:
            affected.update(span_points(former))
            tracks.remove(former)
            origin = former.get("from")
            if origin is not None:
                origin_point = next(point for point in former["points"] if point["at"]==origin)
                origin_adjustment = [origin_point[key] for key in CHANNELS]
    if ((source is not None and not start < source < end) or
            (origin is not None and not start < origin < end)):
        raise ValueError("原关键帧与新帧须位于同一个无锁定阻隔的区间内部")
    baseline = layer_at(rig, action, at, slot)
    target = []
    for key,limit in zip(CHANNELS,(360,320,320)):
        value = desired_from[key]
        if key in edit:
            value = edit[key] if resolved else integer(edit[key],-limit,limit,key)
        target.append(value)
    points = [as_point(start,(0,0,0)), as_point(at,[value-baseline[key] for key,value in zip(CHANNELS,target)]),
              as_point(end,(0,0,0))]
    span = dict(peak=at, points=points)
    if origin is not None:
        span["from"] = origin
        points.append(as_point(origin,origin_adjustment))
        points.sort(key=lambda row:row["at"])
    tracks.append(span)
    tracks.sort(key=lambda row:row["peak"])
    def weight(tick):
        mix = (tick-start)/(at-start) if tick<=at else (end-tick)/(end-at)
        return round(mix*mix*(3-2*mix),6)
    info = dict(scope=[start,end], requestedScope=[lo,hi], weights=[dict(frame=t,weight=weight(t)) for t in range(start,end+1)],
                retimed=source is not None)
    return affected-locked, info


def edit_frames(local, doc, action, rig, at, slot, edit, locked, source, *, save):
    if not isinstance(edit, dict) or set(edit)-set((*CHANNELS, "pivot", "asset", "image", "range")):
        raise ValueError("画布编辑字段无效")
    track = rig["actions"][action]
    duration = track["duration"]
    if at in locked or source in locked:
        raise ValueError("该帧是首尾、落脚或命中锚点，请选择可编辑的过渡帧")

    affected = set()
    values = {field: edit[field] for field in CHANNELS if field in edit}
    if values or source is not None:
        key_scope = track.setdefault("canvasKeys", {}).setdefault(slot, {})
        target = layer_at(rig, action, at, slot)
        if source is not None:
            integer(source, 0, duration-1, "搬移关键帧的原位置")
            if source == at:
                raise ValueError("请选择新的关键帧位置")
            target_vacated = str(at) in track.get("canvasVacated", {}).get(slot, {})
            if str(at) in key_scope or not target_vacated and any(key["at"] == at for key in source_keys(rig, action, slot)):
                raise ValueError("目标帧已有工作台关键帧，请先选空帧")
            target = layer_at(rig, action, source, slot)
            key = key_scope.pop(str(source), None)
            originals = source_keys(rig, action, slot)
            vacated = track.setdefault("canvasVacated", {}).setdefault(slot, {})
            if key is None and (str(source) in vacated or not any(row["at"] == source for row in originals)):
                raise ValueError("原位置找不到可移动的关键帧")
            if str(source) not in vacated and any(row["at"] == source for row in originals):
                # Fill the vacated frame without altering either neighboring exposure or its key.
                vacated[str(source)] = dict(zip(CHANNELS, map(round, vacated_pose(rig,action,slot,source))))
            affected.add(source)
        key_scope[str(at)] = {field: integer(values.get(field, round(target[field])), -limit, limit, field)
                              for field, limit in zip(CHANNELS, (360, 320, 320))}
        affected.add(at)

    pending = None
    if {"asset", "image", "pivot", "range"} & edit.keys():
        if "asset" in edit and "image" in edit:
            raise ValueError("请选择已有素材或导入 PNG 中的一种")
        span = edit.get("range", [at, at+1])
        if not isinstance(span, list) or len(span) != 2:
            raise ValueError("换图须指定起始帧和恢复帧")
        start = integer(span[0], 0, at, "换图开始帧")
        end = integer(span[1], at+1, duration, "恢复原素材帧")
        if locked.intersection(range(start, end)):
            raise ValueError("换图区间包含锁定的落脚、首尾或命中帧")
        accessory = any(row["id"] == slot for row in rig.get("accessoryLayers", ()))
        limit = SIZE if accessory else 1024
        asset = edit.get("asset")
        raw = None
        if "image" in edit:
            encoded = edit["image"]
            if not isinstance(encoded, str) or not encoded or len(encoded) > 5_592_408:
                raise ValueError("单张分件 PNG 上限 4 MiB")
            pending = image_from(b64decode(encoded, validate=True))
            if max(pending.size) > limit or pending.getchannel("A").getextrema()[0] != 0:
                raise ValueError(f"请选择最长边不超过 {limit}px、带透明背景的裁切 PNG")
            raw = encode(pending)
            digest = sha256(raw).hexdigest()
            asset = "rig2d-"+digest[:31]
            image = dict(file=digest+".png", width=pending.width, height=pending.height)
        elif asset:
            image = doc["assets"].get(asset, {})
            if not image.get("file", "").endswith(".png"):
                raise ValueError("请选择项目内的 PNG 或上传透明 PNG")
            with Image.open(local.draft.parent/"blobs"/image["file"], formats=("PNG",)) as opened:
                if max(opened.size) > limit or opened.convert("RGBA").getchannel("A").getextrema()[0] != 0:
                    raise ValueError(f"请选择最长边不超过 {limit}px、带透明背景的裁切 PNG")
        changes = {}
        for frame in range(start, end):
            old_layer = layer_at(rig, action, frame, slot)
            old = doc["assets"][old_layer["asset"]]
            replacement = image if asset else old
            pivot = edit.get("pivot", [round(value*replacement[axis]/old[axis]) for value, axis in
                                      zip(old_layer["pivot"], ("width", "height"))])
            if not isinstance(pivot, list) or len(pivot) != 2:
                raise ValueError("轴心位置需要填写 PNG 内的 x、y")
            pivot = [integer(value, 0, replacement[axis]-1, "图内轴心")
                     for value, axis in zip(pivot, ("width", "height"))]
            changes[str(frame)] = dict(asset=asset or old_layer["asset"], pivot=pivot)
        if pending is not None:
            if save:
                put(local, doc, slot+" 画布替换.png", raw, pending.size)
            else:
                doc["assets"].setdefault(asset, image)
        track.setdefault("canvasLayers", {}).setdefault(slot, {}).update(changes)
        affected.update(range(start, end))
    if not affected:
        raise ValueError("请先拖动部件、关键帧或轴心，或替换所选分件")
    return affected, pending


def exposure_starts(rows):
    at = 0
    starts = []
    for row in rows:
        starts.append(at)
        at += row["ticks"]
    return starts, at


def bake_scope(local, doc, rig, action, old, affected):
    starts, duration = exposure_starts(old)
    times = sorted(set(starts) | affected | {tick+1 for tick in affected if tick+1 < duration})
    frames = []
    for at, end in zip(times, times[1:]+[duration]):
        base = old[bisect_right(starts, at)-1]
        row = dict(base, ticks=end-at)
        if at in affected:
            pose, _ = render_pose(local, doc, rig, action, at)
            row["asset"] = put(local, doc, f"{action} 画布 F{at:03d}.png", encode(pose), pose.size)
        frames.append(row)
    return frames


def update_derived(motion, old, new, assets, *, preserve_event_art=True):
    source = [row["asset"] for row in old]
    old_starts, total = exposure_starts(old)
    new_starts, _ = exposure_starts(new)
    revised = []
    for slot, sequence in motion.get("ub_sequences", {}).items():
        protected = events_at_frames(sequence)
        for track in sequence["tracks"]:
            if track.get("binding", {}).get("role") != "caster":
                continue
            for clip in track["clips"]:
                images = clip.get("images", ())
                if clip["id"] != "cast-action" or [row["asset"] for row in images] != source:
                    continue
                length = clip["end"]-clip["start"]
                times = [row["at"] for row in images] + [length]
                rebased = []
                for at, image in zip(new_starts, new):
                    index = bisect_right(old_starts, at)-1
                    origin = old_starts[index]
                    tail = old_starts[index+1] if index+1 < len(old_starts) else total
                    exposed = times[index] + (at-origin)*(times[index+1]-times[index])//(tail-origin)
                    if rebased and exposed <= rebased[-1]["at"]:
                        raise ValueError("UB 跟随帧间距不足，请先拉长该区间分镜再编辑")
                    rebased.append(dict(at=exposed, asset=image["asset"]))
                for event in protected:
                    tick = event["frame"] - clip["start"]
                    if not 0 <= tick < length or event["kind"] == "sound":
                        continue
                    def actual(rows):
                        return next((row["asset"] for row in reversed(rows) if row["at"] <= tick), None)
                    if preserve_event_art and actual(images) != actual(rebased):
                        raise ValueError("此次操作会改变关联 UB 的命中帧原画，请改选其他帧")
                clip["images"] = rebased
                fallback = motion["clips"].get(slot, {}).get("frames", ())
                if [row["asset"] for row in fallback] == source and exposure_starts(fallback) == (times[:-1], length):
                    motion["clips"][slot]["frames"] = [dict(asset=row["asset"], ticks=end-row["at"])
                        for row, end in zip(rebased, [r["at"] for r in rebased[1:]]+[length])]
                revised.append(slot)
        if slot in revised:
            validate_ub(sequence, assets, native=slot=="native")
            assert events_at_frames(sequence) == protected
    return revised


def group_range(value, duration):
    if not isinstance(value,list) or len(value)!=2:
        raise ValueError("联动区间须填写开始帧和结束帧")
    lo = integer(value[0],0,duration-3,"联动开始帧")
    return [lo,integer(value[1],lo+2,duration-1,"联动结束帧")]


def check_contact_art(rig, action, config, assets):
    from studio_group_grip import point_pair
    if not isinstance(config,dict) or config.get("type") not in ("shaft","plant"):
        raise ValueError("请选择握杆或落蹄接点")
    if config["type"]=="shaft":
        fields = {"nearPalm":"near-hand", "farPalm":"far-hand","nearGrip":"weapon","farGrip":"weapon"}
    else:
        side = config.get("side")
        if side not in ("near","far"):
            raise ValueError("请选择近侧或远侧前蹄")
        fields = {"sole":side+"-hand"}
    points = {key:point_pair(config,key,1023) for key in fields}
    lo,hi = group_range(config.get("range"),rig["actions"][action]["duration"])
    for frame in range(lo+1,hi):
        scene = {item["id"]:item for item in pose_layers(rig,action,frame)}
        for key,slot in fields.items():
            row = scene.get(slot)
            if not row or row["asset"] not in assets:
                raise ValueError(f"F{frame} 找不到接点对应的 {slot} 分件贴图")
            image = assets[row["asset"]]
            x,y = points[key]
            if x>=image["width"] or y>=image["height"]:
                raise ValueError(f"F{frame} {PARTS.get(slot,slot)}({slot}) 的接点 {key} ({x},{y}) 超出当前贴图 "
                                 f"{image['width']}×{image['height']}，请核对换图区间或重新定位接点")


def edit_group(rig, action, edit, locked, assets):
    """Resolve all member targets against the same version before applying any of them."""
    if set(edit)-{"scope","range","members","grip"}:
        raise ValueError("多分件联动参数无效")
    members = edit.get("members")
    grip_baseline = deepcopy(rig) if edit.get("grip") is not None else None
    track = rig["actions"][action]
    duration = track["duration"]
    bounds = group_range(edit.get("range"),duration)
    valid = {row["id"] for row in [*rig["parts"],*rig.get("accessoryLayers",())]}
    if not isinstance(members,list) or not 1<=len(members)<=32*len(valid):
        raise ValueError("请先选择需要一起调整的分件")
    windows, resolved, scopes, affected = {}, [], [], set()
    for member in members:
        if not isinstance(member,dict) or set(member)-{"part","frame","sourceFrame","range","delta",*CHANNELS}:
            raise ValueError("联动成员须指定分件、峰值帧和转角或位移")
        slot = member.get("part")
        if not isinstance(slot,str) or slot not in valid:
            raise ValueError("此动作没有联动中选择的分件")
        lo, hi = group_range(member.get("range",bounds),duration)
        peak = integer(member.get("frame"),lo+1,hi-1,"分件峰值帧")
        fixed = locked | set(map(int,track.get("canvasKeys",{}).get(slot,{})))
        start = max(lo,max(f for f in fixed if f<peak))
        end = min(hi,min(f for f in fixed if f>peak))
        previous = windows.setdefault(slot,[])
        if any(max(start,left)<min(end,right) for left,right in previous):
            raise ValueError(f"{slot} 的两段联动重叠，请分别设置各自区间")
        previous.append((start,end))
        source = member.get("sourceFrame")
        old_span = None
        if source is not None:
            integer(source,1,duration-2,"原联动峰值帧")
            old_span = next((s for s in track.get("canvasSpans",{}).get(slot,[]) if s["peak"]==source),None)
            if old_span is None:
                raise ValueError(f"{slot} 在 F{source} 没有可重新定时的已保存缓动姿势")
            if source in fixed or not start<source<end:
                raise ValueError(f"{slot} 的原峰值和新峰值须在同一未锁定区间内")
            if any(f in fixed for f in span_points(old_span)):
                raise ValueError(f"{slot} 的原区间中有已锁定的姿势，不能搬移整段")
        current = layer_at(rig,action,source if source is not None else peak,slot)
        absolute = set(CHANNELS).intersection(member)
        delta = member.get("delta")
        if "delta" in member:
            if absolute or not isinstance(delta,dict) or not delta or set(delta)-set(CHANNELS):
                raise ValueError(f"{slot} 请使用相对调整量或绝对姿势中的一种")
        elif not absolute:
            raise ValueError(f"{slot} 缺少要调整的角度或位移")
        targets = {axis:current[axis] for axis in CHANNELS}
        for axis,limit in zip(CHANNELS,(360,320,320)):
            if delta is not None and axis in delta:
                targets[axis] += integer(delta[axis],-2*limit,2*limit,axis)
            if axis in absolute:
                targets[axis] = integer(member[axis],-limit,limit,axis)
            if not -limit<=targets[axis]<=limit:
                raise ValueError(f"{slot} 的 {axis} 调整超出范围")
        retimed = old_span is not None and (source!=peak or
            [old_span["points"][0]["at"],old_span["points"][-1]["at"]]!=[start,end])
        changed = retimed or any(abs(targets[k]-current[k])>1e-6 for k in CHANNELS)
        if changed and peak in fixed:
            raise ValueError(f"{slot} 的 F{peak} 是落脚、命中或已固定的关键帧，请选择相邻帧")
        resolved.append((dict(part=slot,frame=peak,range=[lo,hi],**targets,
                              **({"delta":dict(delta)} if delta is not None else {})), changed,source))
        scopes.append(dict(part=slot,frame=peak,scope=[start,end],requestedScope=[lo,hi],changed=changed,
                           retimed=retimed))
    for (member, changed, source), span in zip(resolved,scopes):
        if changed:
            part,peak = member["part"],member["frame"]
            prior = next((s for s in track.get("canvasSpans",{}).get(part,[]) if s["peak"]==peak),None)
            start,end = span["scope"]
            if source is None and prior and ([prior["points"][0]["at"],prior["points"][-1]["at"]]!=[start,end] or "from" in prior):
                # Preserve an existing wider or retimed source curve, including its unselected tail.
                current = layer_at(rig,action,peak,part)
                deltas = [member[k]-current[k] for k in CHANNELS]
                offsets = track.setdefault("groupPoseOffsets",{}).setdefault(part,{})
                for frame in range(start+1,end):
                    t = (frame-start)/(peak-start) if frame<=peak else (end-frame)/(end-peak)
                    weight = t*t*(3-2*t)
                    old = offsets.get(str(frame),(0,0,0))
                    value = [round(base+weight*d,6) for base,d in zip(old,deltas)]
                    if any(value):
                        offsets[str(frame)]=value
                    else:
                        offsets.pop(str(frame),None)
                affected.update(range(start+1,end))
            else:
                channels = {k:member[k] for k in CHANNELS}
                frames, _ = edit_interval(action,rig,peak,part,dict(scope="interval",range=member["range"],**channels),
                                          locked,source if source!=peak else None,resolved=True)
                affected.update(frames)
    # Storing the working set in the draft makes it travel with exports and historical versions.
    group = dict(scope="group",range=bounds,members=[member for member,_,_ in resolved])
    if edit.get("grip") is not None:
        from studio_group_grip import store_grip
        check_contact_art(rig,action,edit["grip"],assets)
        affected.update(store_grip(rig,action,edit["grip"],locked,affected,grip_baseline))
        group["grip"] = deepcopy(edit["grip"])
    elif "grip" in track.get("canvasGroup",{}):
        group["grip"] = deepcopy(track["canvasGroup"]["grip"])
    track["canvasGroup"] = group
    return affected, dict(scope=[min(item["scope"][0] for item in scopes),max(item["scope"][1] for item in scopes)],
                          memberScopes=scopes,group=group)


def apply_edit(local, doc, action, rig, at, slot, body, locked, *, save):
    unpack_canvas(rig["actions"][action])
    edit = body.get("edit", {})
    source = body.get("sourceFrame")
    if isinstance(edit,dict) and edit.get("scope")=="group":
        if source is not None:
            raise ValueError("联动中的分件可分别设置峰值帧")
        affected, info = edit_group(rig,action,edit,locked,doc["assets"])
        if save and not affected:
            raise ValueError("联动姿势没有变化，请先调整一个分件")
        pending = None
    elif isinstance(edit, dict) and edit.get("scope") == "interval":
        affected, info = edit_interval(action,rig,at,slot,edit,locked,source)
        pending = None
    else:
        if isinstance(edit, dict) and edit.get("scope") == "single":
            edit = {key:value for key,value in edit.items() if key!="scope"}
        affected, pending = edit_frames(local,doc,action,rig,at,slot,edit,locked,source,save=save)
        info = {}
    validate(rig, doc["assets"])
    return affected, pending, info


def comparison_book(local):
    path = local.directory/"gizmo-comparisons.json"
    return read(path) if path.is_file() else {}


def comparison_for(local, action, version):
    book = comparison_book(local)
    return book.get("byRevision", {}).get(action, {}).get(version) or book.get(action, {})


def record_comparison(workshop, local, before, after, action, window, group=None):
    """Keep exact pose revisions for the pair shown after reloads and desktop restarts."""
    before, after = clean_doc(before), clean_doc(after)
    pair = dict(beforeRevision=revision(before),afterRevision=revision(after),window=list(window))
    if group:
        pair["group"] = group
    workshop.checkpoint(local,before,"画布动作编辑前")
    workshop.checkpoint(local,after,"画布动作编辑后")
    book = comparison_book(local)
    archive = book.setdefault("byRevision", {}).setdefault(action, {})
    old_pair = book.get(action)
    if old_pair and old_pair.get("afterRevision"):
        archive[old_pair["afterRevision"]] = old_pair
    archive[pair["afterRevision"]] = pair
    book[action] = pair
    atomic_json(local.directory/"gizmo-comparisons.json",book)
    return pair


def snapshot(local, current, version):
    if version == revision(current):
        return current
    if not isinstance(version,str) or not re.fullmatch(r"[0-9a-f]{64}", version):
        raise ValueError("画布对照的版本号无效")
    file = local.directory/"history"/(version+".json")
    if not file.is_file():
        raise ValueError("画布对照的历史版本已不在制作稿中")
    doc = read(file)["document"]
    if revision(doc) != version:
        raise ValueError("历史版本指纹不一致，请重新选择对照版本")
    return doc


def source_animation(doc, owner, action):
    motion = doc.get("motion",{}).get(owner,{})
    rows = motion.get("clips",{}).get(motion.get("slots",{}).get(action),{}).get("frames")
    if not rows:
        raise ValueError("该版本缺少这个动作的实机原画，无法对照")
    return rows, *exposure_starts(rows)


def compare(local, meta, doc, current, action, at, slot, body, locked):
    owner = meta["owner"]
    saved = comparison_for(local, action, body.get("afterRevision") or current)
    original, changed = doc, doc
    affected, pending, info = set(), None, {}
    if body.get("edit") or body.get("sourceFrame") is not None:
        changed = deepcopy(doc)
        rig = changed["motion"][owner]["rig2d"]
        affected, pending, info = apply_edit(local,changed,action,rig,at,slot,body,locked,save=False)
        before, after = current, None
    else:
        before = body.get("beforeRevision") or saved.get("beforeRevision",current)
        after = body.get("afterRevision") or current
        original = snapshot(local,doc,before)
        changed = snapshot(local,doc,after)
    left, left_at, left_end = source_animation(original,owner,action)
    right, right_at, right_end = source_animation(changed,owner,action)
    # Keep shared absolute frame numbers if another edit changes animation length.
    # The shorter side holds its last authored pose while the longer side finishes.
    upper = max(left_end,right_end)-1
    region = body.get("window") or info.get("scope") or saved.get("window") or [0,upper]
    if not isinstance(region,list) or len(region) != 2:
        raise ValueError("请为循环对照选择起始帧和结束帧")
    if not body.get("window"):
        lo, hi = max(0,min(region[0],upper)), min(region[1],upper)
        if hi-lo >= COMPARE_LIMIT:
            lo = max(lo,min(at-COMPARE_LIMIT//2,hi-COMPARE_LIMIT+1))
            hi = min(hi,lo+COMPARE_LIMIT-1)
        region = [lo,hi]
    start = integer(region[0],0,upper,"循环开始帧")
    end = integer(region[1],start,min(upper,start+COMPARE_LIMIT-1),"循环结束帧")
    media = {}

    def baked(document, rows, starts, frame):
        asset = rows[bisect_right(starts,frame)-1]["asset"]
        info = document["assets"][asset]
        token = info["file"]
        if token not in media:
            media[token] = b64encode((local.draft.parent/"blobs"/info["file"]).read_bytes()).decode()
        return token

    result = []
    for frame in range(start,end+1):
        before_image = baked(original,left,left_at,frame)
        if frame in affected:
            pose, _ = render_pose(local,changed,rig,action,frame,image_overrides={slot:pending} if pending else None)
            data = encode(pose)
            after_image = sha256(data).hexdigest()+".png"
            if after_image not in media:
                media[after_image] = b64encode(data).decode()
        else:
            after_image = baked(changed,right,right_at,frame)
        result.append(dict(frame=frame,before=before_image,after=after_image))
    return dict(fps=60,size=SIZE,window=[start,end],frames=result,media=media,beforeRevision=before,
                afterRevision=after,beforeDuration=left_end,afterDuration=right_end,affected=sorted(affected),**info)


def handle(workshop, body):
    op = body.get("op")
    if op not in {"inspect", "preview", "save", "compare"}:
        raise ValueError("未知的画布编辑操作")
    unsaved = bool(body.get("edit") or body.get("sourceFrame") is not None)
    local, meta, doc, current = workshop.context(body, check=op in {"preview","save"} or op=="compare" and unsaved)
    motion = doc["motion"].get(meta["owner"], {})
    rig = motion.get("rig2d")
    if not rig:
        raise ValueError("请选择已组装分件的制作稿")
    for part in [*rig["parts"], *rig.get("accessoryLayers", ())]:
        info = doc["assets"].get(part.get("asset"), {})
        if not info.get("file", "").endswith(".png"):
            raise ValueError("先绑定全部分件和挂件的 PNG，再进入画布调整")
    action = body.get("action", "attack")
    if action not in ACTIONS:
        raise ValueError("请选择现有的战斗动作")
    track = rig["actions"][action]
    saved_group = exact(track.get("canvasGroup"),track.get("canvasSubpixels",{}).get("canvasGroup"))
    duration = track["duration"]
    at = integer(body.get("frame", 0), 0, duration-1, "画布帧")
    slot = body.get("part") or "body"
    parts = {row["id"] for row in [*rig["parts"], *rig.get("accessoryLayers", ())]}
    if slot not in parts:
        raise ValueError("当前动作没有这个分件")
    locked = frame_locks(motion, action)
    affected, pending, derived = set(), None, []
    cid = motion.get("slots", {}).get(action)
    if op == "compare":
        if unsaved and (cid != "rig2d-"+action or action in motion.get("cinemaActionOverrides", ())):
            raise ValueError("此动作使用独立原画，请在演员原画中修改")
        return compare(local,meta,doc,current,action,at,slot,body,locked)
    span_info = {}
    if op != "inspect":
        if cid != "rig2d-"+action or action in motion.get("cinemaActionOverrides", ()):
            raise ValueError("此动作使用独立原画，请在演员原画中修改")
        original = deepcopy(doc) if op == "save" else None
        affected, pending, span_info = apply_edit(local,doc,action,rig,at,slot,body,locked,save=op=="save")
        if op == "save":
            old = motion["clips"][cid]["frames"]
            new = bake_scope(local, doc, rig, action, old, affected)
            motion["clips"][cid]["frames"] = new
            if action == "attack":
                derived = update_derived(motion, old, new, doc["assets"])
            if "group" in span_info:
                from studio_pose_patterns import remember_group
                remember_group(original,doc,meta["owner"],action,body["edit"],body.get("phaseLabel"),local)
            pack_document(doc)
            if "group" in span_info:
                span_info["group"] = exact(track["canvasGroup"],track.get("canvasSubpixels",{}).get("canvasGroup"))
            workshop.checkpoint(local,original,"画布动作编辑前")
            local.save(doc)
            actual = clean_doc(local.draft_doc())
            bounds = span_info.get("scope",[min(affected),max(affected)])
            pair = record_comparison(workshop,local,original,actual,action,
                                     [max(0,min(bounds[0],min(affected))-5),min(duration-1,max(bounds[-1],max(affected))+5)],
                                     group=span_info.get("group"))
    result, _ = render_pose(local, doc, rig, action, at, image_overrides={slot:pending} if pending else None)
    support = support_parts(rig)
    layers = pose_layers(rig, action, at)
    for row in layers:
        row.pop("angleRadians")
        row.update(label=PARTS.get(row["id"], row["id"]), supporting=row["id"] in support,
                   lockedReason="首尾、落脚或命中锚点" if at in locked else None,
                   **{axis: doc["assets"][row["asset"]][axis] for axis in ("width", "height")})
    authored_frames = track.get("canvasKeys", {}).get(slot, {})
    vacated = track.get("canvasVacated", {}).get(slot, {})
    spans = track.get("canvasSpans",{}).get(slot,())
    peaks = {span["peak"] for span in spans}
    moved = {span.get("from") for span in spans}
    reply = dict(action=action, frame=at, duration=duration, size=SIZE, lockedFrames=sorted(locked),
                 image=b64encode(encode(result)).decode(), parts=layers, keys=sorted(set(map(int,authored_frames)) | peaks),
                 spanKeys=[dict(frame=span["peak"],range=[span["points"][0]["at"],span["points"][-1]["at"]]) for span in spans],
                 sourceKeys=[row["at"] for row in source_keys(rig, action, slot)
                             if str(row["at"]) not in authored_frames and str(row["at"]) not in vacated
                             and row["at"] not in peaks and row["at"] not in moved],
                 affected=sorted(affected), derivedSlots=derived, **span_info)
    latest = pair if op == "save" else comparison_for(local, action, current)
    if op=="save":
        saved_group = exact(track.get("canvasGroup"),track.get("canvasSubpixels",{}).get("canvasGroup"))
    if saved_group:
        reply["savedGroup"] = saved_group
    if latest:
        reply["lastComparison"] = latest
    if op == "save":
        reply.update(pair)
        reply["work"] = workshop.finish(local, meta)
    return reply
