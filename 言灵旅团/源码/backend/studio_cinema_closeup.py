"""Author a camera-only window around an existing UB performance."""
from copy import deepcopy
from math import cos, radians, sin

from content_runtime import integer, key
from studio_reliable import revision
from ub_sequence import events_at_frames


TRACK = "workbench-closeup"
LABEL = "工作台近景接续"
CAMERA = {"x": 600, "y": 208, "scale": 100, "strength": 0}


def active(track, frame):
    return next((clip for clip in track["clips"]
                 if not clip.get("muted") and clip["start"] <= frame < clip["end"]), None)


def channel(clip, field, frame, fallback=0):
    """Use the same per-channel curve and fallback as Unity's UbChannel."""
    local = frame - clip.get("start", 0)
    prior = None
    for point in (item for item in clip.get("keys", []) if field in item):
        if point["at"] > local:
            if prior is None or prior.get("ease") == "hold":
                return prior[field] if prior is not None else fallback
            mix = (local - prior["at"]) / (point["at"] - prior["at"])
            if prior.get("ease") == "smooth":
                mix = mix * mix * (3 - 2 * mix)
            return prior[field] + (point[field] - prior[field]) * mix
        prior = point
    return prior[field] if prior is not None else fallback


def camera(tracks, frame):
    clip = next((clip for track in reversed(tracks) if track["kind"] == "camera"
                 if (clip := active(track, frame)) is not None), {})
    return {axis: channel(clip, axis, frame, value) for axis, value in CAMERA.items()}


def pose(track, frame, bone, offset):
    actor = active(track, frame)
    if actor is None:
        return None
    x = channel(actor, "x", frame, 600)
    y = channel(actor, "y", frame, 208)
    angle = channel(actor, "angle", frame)
    size = channel(actor, "scale", frame, 100) / 100
    sx = -size if actor.get("flipX") else size

    def transform(parent, child):
        ax, ay, rx, ry, ux, uy = parent
        dx, dy = (channel(child, axis, frame - actor["start"]) for axis in ("x", "y"))
        turn = radians(channel(child, "angle", frame - actor["start"]))
        scale = channel(child, "scale", frame - actor["start"], 100) / 100
        cs, sn = cos(turn) * scale, sin(turn) * scale
        return (ax + rx*dx + ux*dy, ay + ry*dx + uy*dy, rx*cs + ux*sn, ry*cs + uy*sn,
                -rx*sn + ux*cs, -ry*sn + uy*cs)

    a = radians(angle)
    root = (x, y, cos(a)*sx, sin(a)*sx, -sin(a)*size, cos(a)*size)
    parts = {}
    for child in actor.get("parts", []):
        parts[child["id"]] = transform(parts.get(child.get("parent"), root), child)
    matched = parts.get(bone) if bone else root
    image = next((item.get("asset") for item in reversed(actor.get("images", []))
                  if item["at"] <= frame - actor["start"]), actor.get("asset"))
    if not image and bone:
        image = next((part.get("asset") for part in actor.get("parts", []) if part["id"] == bone), None)
    return {"floor": [round(x, 2), round(y, 2)], "focus": [round(matched[0]+offset[0], 2), round(matched[1]+offset[1], 2)]
            if matched else None, "clip": actor["id"], "image": image}


def visible_end(scene):
    cinema = scene.get("cinema", {})
    return min(scene["duration"], cinema.get("fieldAt", scene["duration"]),
               cinema.get("returnAt", scene["duration"])) - 1


def stage_key(at, values):
    return {"at": at, "ease": "smooth", **{axis: round(values[axis]) for axis in CAMERA}}


def following_keys(base, target, start, peak, end, bone, offset, zoom):
    """Keep the subject moving during the return while easing back to the wide shot."""
    frames = sorted({start, peak, end, *range(start, end, 2)})
    result = []
    for frame in frames:
        wide = camera(base, frame)
        if frame in (start, end):
            focus, weight = (wide["x"], wide["y"]), 0
        else:
            actor = pose(target, frame, bone, offset)
            if not actor or not actor["focus"]:
                raise ValueError(f"F{frame} 没有连续的演员或取景骨点，请先补齐原画片段")
            focus = actor["focus"]
            t = (frame-start)/(peak-start) if frame<=peak else (end-frame)/(end-peak)
            weight = t*t*(3-2*t)
        limit = wide["scale"]+(zoom-wide["scale"])*weight
        point = {**wide, "scale":limit}
        for axis, value in zip(("x","y"),focus):
            point[axis] += (value-wide[axis])*weight
        result.append(dict(stage_key(frame-start,point),ease="linear"))
    return result


def plan(scene, body, *, track_id=TRACK, track_label=LABEL):
    """Return a projected comparison and edited copy, leaving tracks and events untouched."""
    adjusted = deepcopy(scene)
    tracks = adjusted["tracks"]
    tool = next((track for track in tracks if track["id"] == track_id), None)
    if tool and (tool["kind"] != "camera" or tool.get("label") != track_label):
        raise ValueError("工作台近景轨的 ID 已被其他轨道占用")
    if body.get("remove"):
        identifier = key(body["remove"], "要撤回的近景")
        if not tool or not any(clip["id"] == identifier for clip in tool["clips"]):
            raise ValueError("这段工作台近景已不存在")
        tool["clips"] = [clip for clip in tool["clips"] if clip["id"] != identifier]
        if not tool["clips"]:
            tracks.remove(tool)
        return {"removed": identifier, "token": revision(adjusted), "protected": events_at_frames(scene)}, adjusted

    last = visible_end(scene)
    start = integer(body.get("start"), 0, last - 4, "镜头推近起点")
    peak = integer(body.get("peak"), start + 2, last - 2, "最近景帧")
    end = integer(body.get("end"), peak + 2, last, "镜头回到原取景的帧")
    if any(clip["start"] <= end and clip["end"] > start and not clip.get("muted")
           for track in tracks if track["kind"] == "video" for clip in track["clips"]):
        raise ValueError("所选区间有覆盖镜头的视频，请选独立的实时分镜")
    zoom = integer(body.get("zoom"), 75, 260, "近景缩放百分比")
    follow = body.get("followMotion", False)
    if type(follow) is not bool:
        raise ValueError("请选择是否跟随演员")
    if follow and end-start>220:
        raise ValueError("跟随镜头最多可编辑 220 帧，请分段安排")
    actor_id = key(body.get("actor"), "取景对象轨道")
    target = next((track for track in tracks if track["kind"] == "actor" and track["id"] == actor_id), None)
    if target is None:
        raise ValueError("选择一个有效的人物轨道")
    bone = key(body["bone"], "取景骨点") if body.get("bone") else None
    offset = (integer(body.get("x", 0), -600, 600, "横向取景偏移"),
              integer(body.get("y", -120), -415, 415, "纵向取景偏移"))
    target_pose = pose(target, peak, bone, offset)
    if not target_pose or not target_pose["focus"]:
        raise ValueError("最近景帧没有这条人物轨或骨点，请换帧或选择整个人物的落脚基准")
    identifier = f"{track_id}-{start}-{end}" if track_id != TRACK else f"workbench-close-{start}-{end}"
    if tool is None:
        tool = dict(id=track_id, kind="camera", label=track_label, clips=[])
        tracks.append(tool)
    if any(clip["start"] <= end and clip["end"] > start and not clip.get("muted")
           for track in tracks[tracks.index(tool)+1:] if track["kind"] == "camera" for clip in track["clips"]):
        raise ValueError("当前位置还有更靠后的镜头轨。请先在时间轴调整轨道优先级或改用另一段区间")
    remaining = [clip for clip in tool["clips"] if clip["id"] != identifier]
    if any(clip["start"] <= end and clip["end"] > start for clip in remaining):
        raise ValueError("与另一段工作台近景重叠，请先移除旧段或调整区间")
    base = [track for track in tracks if track["id"] != track_id]
    x, y = target_pose["focus"]
    keyframes = [stage_key(0, camera(base, start)),
                 stage_key(peak-start, dict(x=x, y=y, scale=zoom, strength=0)),
                 stage_key(end-start, camera(base, end))]
    if follow:
        keyframes = following_keys(base,target,start,peak,end,bone,offset,zoom)
    tool["clips"] = sorted([*remaining, dict(id=identifier, label=f"近景 F{start}–F{end}", start=start, end=end+1,
                                             keys=keyframes)], key=lambda clip: clip["start"])
    original = events_at_frames(scene)
    if events_at_frames(adjusted) != original:
        raise ValueError("镜头拟改动事件帧，此次制作稿未保存")
    preview = [{"frame": frame, "previous": camera(scene["tracks"], frame), "proposed": camera(tracks, frame),
                "actor": pose(target, frame, bone, offset)} for frame in (start, peak, end)]
    return {"token": revision(adjusted), "frames": preview, "protected": original, "window": [start, peak, end],
            "followMotion": follow,
            "casterSide": scene.get("cinema", {}).get("facing") == "caster-side"}, adjusted
