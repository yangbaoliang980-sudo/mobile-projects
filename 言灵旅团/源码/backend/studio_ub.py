"""Prepare editable takes from the actual game presentation references."""
from copy import deepcopy

from PIL import Image

from studio_motions import rig_index
from ub_sequence import KEYS, can_follow_contact, events_at_frames, validate


def original_take(actor):
    burst = actor["burst"]
    boss = actor["id"].startswith("bosses/")
    if not burst and not boss:
        return None
    duration = 189 if burst else 72
    contact = 132 if burst else 24
    title = burst["name"] if burst else actor["name"] + " · 原战斗演出"

    def track(kind, label, clips, **extra):
        return dict(id=kind, kind=kind, label=label, clips=clips, **extra)

    def clip(identifier, start, end, **values):
        return dict(id=identifier, start=start, end=end, **values)

    def transform(at, x, y, scale=100, **values):
        return dict(at=at, x=x, y=y, scale=scale, **values)

    tracks = [track("background", "背景", [clip("background-native", 0, duration,
                program="native-dark" if burst else "", source="" if burst else "Priconne/grassland")])]
    if burst:
        tracks.extend([
            track("portrait", "立绘切入", [clip("portrait-native", 0, 30,
                source=actor["primary"]["portrait"]["resource"],
                keys=[transform(0, 265, 207, 100, opacity=8, ease="smooth"),
                      transform(15, 425, 207), transform(29, 425, 207)])]),
            track("caption", "技能名条", [
                clip("caption-cut-in", 0, 30, source="UbArt/skill-name-bar", text=title,
                     keys=[transform(0, 935, 216)]),
                clip("caption-battle", 30, duration, text=title, keys=[transform(0, 600, 35)]),
            ]),
        ])
    index = actor.get("cast_index", 0)
    left = {0: (380, 565, 286), 3: (350, 570, 260), 5: (410, 550, 280)}
    start_x, end_x, height = left.get(index, (600, 600, (286, 270, 292, 260, 260, 280, 278)[index]))
    state = "ub" if burst else "attack"
    take = rig_index().get(actor["rig"], {}).get(state)
    peak = take.get("peak", 0) if take else 0
    last = len(take["frames"]) - 1 if take else 0
    start = 30 if burst else 0
    if burst and take:
        height = min(height, round(340 * take["body_height"] / take["height"]))
        foot_y = 63 + round(take["pivotY"] * height / take["body_height"])
    else:
        foot_y = 373
    keys = [
        transform(0, start_x if burst else 410, foot_y, round(height / 2.5), poseFrame=0),
        transform(contact - start, end_x if burst else 535, foot_y, round(height / 2.5), poseFrame=peak),
        transform(duration - start - 1, end_x if burst else 410, foot_y, round(height / 2.5), poseFrame=last),
    ]
    if burst:
        keys.insert(1, transform(18, start_x, foot_y, round(height / 2.5), ease="smooth", poseFrame=round(peak * 18 / 102)))
    tracks.append(track("actor", "施放者", [clip("caster-native", start, duration, pose=state, keys=keys)],
                        binding={"role": "caster"}))
    target_start = 30 if burst else 0
    tracks.append(dict(id="target", kind="actor", label="主目标", binding={"role": "target"}, clips=[
        clip("target-idle", target_start, contact, pose="idle", keys=[transform(0, 895, 378)]),
        clip("target-contact", contact, min(duration, contact + 17), pose="hurt", follow="caster-native",
             keys=[transform(0, 895, 378), transform(8, 907, 378), transform(16, 895, 378)]),
        clip("target-recover", contact + 17, duration, pose="idle", keys=[transform(0, 895, 378)]),
    ]))
    tracks.extend([
        track("effect", "命中特效", [clip("flash-native", contact, min(duration, contact + (37 if burst else 23)),
              program="flash", follow="caster-native", keys=[transform(0, 895, 240, 100, strength=100)])]),
        track("camera", "镜头", [
            clip("camera-native", 0, duration, keys=[transform(0, 600, 208),
                transform(contact, 600, 208, strength=80), transform(min(contact + 12, duration - 1), 600, 208, strength=0)])
        ]),
    ])
    events = [
        dict(id="native-impact", kind="native", clip="caster-native", frame=contact - start),
        dict(id="native-sound", kind="sound", clip="caster-native", frame=contact - start,
             source="BattleAudio/phase" if burst else "BattleAudio/attack", ticks=1),
    ]
    return dict(version=1, duration=duration, title=title, tracks=tracks, events=events)


def empty_take(title, duration=180):
    return dict(version=1, duration=duration, title=title, tracks=[], events=[])


STYLES = {"support": "原地施放", "strike": "近身出手", "heavy": "重型蓄势"}


def choreograph(sequence, actor, assets, style, *, native=False):
    """Rehearse with the project's own art and leave the combat events untouched."""
    if style not in STYLES:
        raise ValueError("请选择施放、近击或重型蓄势模板")
    result = deepcopy(sequence)
    events = events_at_frames(result)
    settle = next((item for item in events if item["kind"] in ("native", "damage", "strip")), None)
    if settle is None:
        settle = next((item for item in events if item["kind"] != "sound"), None)
    if settle is None:
        raise ValueError("请先添加一段实际结算")
    contact = settle["frame"]
    cast = next((clip for row in result["tracks"] if row.get("binding", {}).get("role") == "caster"
                 for clip in row["clips"] if clip["start"] <= contact < clip["end"] and not clip.get("muted")), None)
    if not cast:
        raise ValueError("生效帧缺少施放动作，请先安排覆盖该帧的人物片段")
    if settle.get("contact") or cast.get("parts"):
        raise ValueError("该演出已有独立接触组或骨骼分件，请在原轨道上直接调整关键帧")
    base = next(iter(cast.get("keys", [])), {})
    start = cast["start"]
    hit = contact - start
    end = cast["end"] - start - 1
    if hit < 2 or end - hit < 2:
        raise ValueError("施放动作在生效点前后各需要至少两帧用于衔接")
    reach, pullback, hold = {"support": (0, 6, 7), "strike": (330, 14, 4), "heavy": (96, 20, 9)}[style]
    approach = max(1, hit - min(hit - 1, {"support": 13, "strike": 9, "heavy": 17}[style]))
    release = hit + min(end - hit - 1, hold)
    recover = release + max(1, (end - release) * 3 // 4)
    x, y, scale = base.get("x", 495), base.get("y", 366), base.get("scale", 100)
    target_static = next((clip for row in result["tracks"] if row.get("binding", {}).get("role") == "target"
                          for clip in row["clips"] if clip["start"] <= contact < clip["end"]), None)
    target_x = next((key["x"] for key in (target_static or {}).get("keys", []) if "x" in key), x + 290)
    side = 1 if x < target_x else -1
    original = rig_index().get(actor["rig"], {}).get(cast.get("pose", "idle")) if not cast.get("images") else None
    peak, last = (original["peak"], len(original["frames"]) - 1) if original else (0, 0)
    visible_reach = 140
    if style == "strike" and original:
        contact_image = original["frames"][peak]
        with Image.open(contact_image["path"]) as image:
            bounds = image.convert("RGBA").getchannel("A").point(lambda value: 255 if value > 96 else 0).getbbox()
        if bounds:
            pivot = original["pivotX"] - contact_image["offset"].get("x", 0)
            extent = bounds[2] - pivot if side > 0 else pivot - bounds[0]
            visible_reach = round(max(0, extent) * 2.5 * min(800, scale + 7) / original["body_height"])
    reach = min(reach, max(0, abs(target_x - x) - (visible_reach + 95 if style == "strike" else 90)))
    anchors = {
        0: (x, scale, 0),
        approach: (x - side * pullback, max(1, scale - 3), max(0, peak - 8)),
        hit: (x + side * reach, min(800, scale + (1 if style == "support" else 7)), peak),
        release: (x + side * (reach - reach // 8), scale, min(last, peak + 3)),
        recover: (x, scale, max(peak, last - 2)),
        end: (x, scale, last),
    }
    keys = {point["at"]: {k: v for k, v in point.items() if k not in ("x", "y", "scale", "poseFrame", "ease")}
            for point in cast.get("keys", [])}
    for at, (position, zoom, pose) in anchors.items():
        transform = {"x": min(3600, max(-2400, position)), "y": y, "scale": zoom, "ease": "smooth"}
        if original:
            transform["poseFrame"] = pose
        keys.setdefault(at, {}).update(transform)
    cast["keys"] = [dict(point, at=at) for at, point in sorted(keys.items()) if point]
    camera = next((clip for row in result["tracks"] if row["kind"] == "camera" for clip in row["clips"]
                   if clip["start"] <= contact < clip["end"]), None)
    if camera:
        first = next(iter(camera.get("keys", [])), {})
        neutral = {key: first.get(key, value) for key, value in {"x": 600, "y": 208, "scale": 100}.items()}
        at = contact - camera["start"]
        last_camera = camera["end"] - camera["start"] - 1
        points = {0: dict(neutral, strength=0, ease="smooth"),
                  max(0, at-8): dict(neutral, scale=min(800, neutral["scale"]+4), strength=0, ease="smooth"),
                  at: dict(neutral, scale=min(800, neutral["scale"]+9), strength={"support": 0, "strike": 50, "heavy": 75}[style], ease="smooth"),
                  min(last_camera, at+hold+4): dict(neutral, scale=min(800, neutral["scale"]+4), strength=0, ease="smooth"),
                  last_camera: dict(neutral, strength=0, ease="smooth")}
        camera["keys"] = [dict(point, at=frame) for frame, point in sorted(points.items())]
    final_settlement = max(item["frame"] for item in events if item["kind"] != "sound")
    result["fadeIn"] = min(8, contact-1)
    result["fadeOut"] = min(12, max(0, result["duration"]-1-final_settlement), result["duration"]-1-result["fadeIn"])
    validate(result, assets, native=native)
    return dict(sequence=result, anchor=contact,
                stages=dict(start=start, anticipation=start+approach, contact=contact,
                            release=start+release, recover=start+recover, end=start+end))


def timed_keys(points, start, end):
    """Keep both boundary poses when dividing an existing animated shot."""
    kept = {point["at"]: dict(point) for point in points if start <= point["at"] < end}
    for boundary in {start, end - 1}:
        for field in KEYS:
            curve = [point for point in points if field in point]
            before = next((point for point in reversed(curve) if point["at"] <= boundary), None)
            if before is None or boundary in kept and field in kept[boundary]:
                continue
            after = next((point for point in curve if point["at"] > boundary), None)
            ease = before.get("ease", "linear")
            value = before[field]
            if after and ease != "hold":
                progress = (boundary - before["at"]) / (after["at"] - before["at"])
                if ease == "smooth":
                    progress = progress * progress * (3 - 2 * progress)
                value = round(value + (after[field] - value) * progress)
            kept.setdefault(boundary, {"ease": ease})[field] = value
    return [dict(point, at=at - start) for at, point in sorted(kept.items())]


def extract_shot(clip, start, end, identifier, label, phase=None):
    offset, limit = start - clip["start"], end - clip["start"]
    shot = dict(deepcopy(clip), id=identifier, label=label, start=start, end=end)
    if phase:
        shot["phase"] = phase
    for part in (shot, *shot.get("parts", [])):
        part["keys"] = timed_keys(part.get("keys", []), offset, limit)
    if images := shot.get("images"):
        active = next((row for row in reversed(images) if row["at"] <= offset), None)
        shot["images"] = ([dict(active, at=0)] if active else []) + [
            dict(row, at=row["at"] - offset) for row in images if offset < row["at"] < limit]
    return shot


def staged(sequence, actor, assets, style, *, native=False):
    """Turn one editable performance into per-shot action, camera and return tracks."""
    if style not in STYLES:
        raise ValueError("请选择演出节奏")
    if any(track["kind"] == "transition" for track in sequence["tracks"]):
        raise ValueError("这段演出已拆轨，可直接调整各段片段和生效帧")
    result = deepcopy(sequence)
    frame_groups = {}
    for event in events_at_frames(result):
        if event["kind"] != "sound" and event["frame"] < result["duration"]:
            frame_groups.setdefault(event["frame"], []).append(event)
    if not frame_groups:
        raise ValueError("请先添加演出时长内的战斗结算")
    beats = list(frame_groups)
    duration = result["duration"]
    if not any(clip.get("parts") for track in result["tracks"] if track.get("binding", {}).get("role") == "caster"
               for clip in track["clips"]) and not any(event.get("contact") for event in result["events"]
               if event["kind"] != "sound"):
        result = choreograph(result, actor, assets, style, native=native)["sequence"]
    before_events = {event["id"]: event["frame"] for event in events_at_frames(result)}
    used = {item["id"] for track in result["tracks"] for item in (track, *track["clips"])}

    def identifier(stem):
        tag = stem
        suffix = 1
        while tag in used:
            suffix += 1
            tag = f"{stem}-{suffix}"
        used.add(tag)
        return tag

    replaced = {}
    if not any(track["kind"] == "camera" for track in result["tracks"]):
        result["tracks"].append(dict(id=identifier("phase-camera"), label="镜头", kind="camera",
                                     clips=[dict(id=identifier("phase-shot"), start=0, end=duration)]))
    for track in result["tracks"]:
        camera = track["kind"] == "camera"
        if not camera and track.get("binding", {}).get("role") != "caster":
            continue
        shots = []
        for clip in track["clips"]:
            start, end = clip["start"], clip["end"]
            local = [frame for frame in beats if start <= frame < end]
            if not local:
                shots.append(clip)
                continue
            markers = {}
            if local[0] > start:
                markers[start] = ("起手镜头" if camera else "起手与蓄势", "windup")
            for index, hit in enumerate(local):
                next_hit = (local + [end])[index + 1]
                number = beats.index(hit) + 1
                hold = min({"support": 9, "strike": 6, "heavy": 10}[style], max(1, (next_hit - hit) // 2))
                markers[hit] = (f"第 {number} 段生效" + ("镜头" if camera else ""), "impact")
                if hit + hold < next_hit:
                    markers[hit + hold] = ("收招镜头" if camera else "收招与回位", "recovery")
            if camera:
                reveal = min((item["end"] for layer in result["tracks"] if layer["kind"] == "portrait"
                              for item in layer["clips"]), default=0)
                if start < reveal < local[0]:
                    markers[reveal] = ("转入动作镜头", "windup")
            cuts = sorted(markers)
            divided = []
            for number, (at, tail) in enumerate(zip(cuts, cuts[1:] + [end])):
                label, phase = markers[at]
                tag = clip["id"] if number == 0 else identifier(f"phase-{'shot' if camera else 'pose'}-{at}")
                shot = extract_shot(clip, at, tail, tag, label, phase)
                if camera and phase == "impact":
                    if not shot["keys"] or shot["keys"][0]["at"] != 0:
                        shot["keys"].insert(0, {"at": 0})
                    shot["keys"][0].update(scale={"support": 106, "strike": 111, "heavy": 109}[style],
                                           strength={"support": 0, "strike": 39, "heavy": 72}[style])
                divided.append(shot)
            replaced[clip["id"]] = divided
            shots.extend(divided)
        track["clips"] = shots

    def locate(key, frame):
        options = replaced.get(key)
        return next((item for item in options if item["start"] <= frame < item["end"]), None) if options else None

    events = {event["id"]: event for event in result["events"]}
    for event in events.values():
        if segment := locate(event.get("clip"), before_events.get(event["id"], -1)):
            event.update(clip=segment["id"], frame=before_events[event["id"]] - segment["start"])
    for track in result["tracks"]:
        for clip in track["clips"]:
            if segment := locate(clip.get("follow"), clip["start"]):
                clip["follow"] = segment["id"]
    effect = dict(id=identifier("phase-effect"), label="分段生效特效", kind="effect", clips=[])
    for index, (frame, matching) in enumerate(frame_groups.items()):
        lead = next((event for event in matching if not event.get("contact")), None)
        if not lead:
            continue
        primary = events[lead["id"]]
        caption = "第 %d 段%s" % (index + 1, {"damage": "命中", "strip": "破盾", "shield": "护盾", "heal": "治疗"}.get(lead["kind"], "生效"))
        primary.setdefault("label", caption)
        followers = {item.get("contact") for item in events.values()} | {
            clip.get("contact") for track in result["tracks"] for clip in track["clips"]}
        for event in events.values():
            if event is not primary and before_events.get(event["id"]) == frame and not event.get("contact") and event["id"] not in followers:
                event["contact"] = primary["id"]
        found_fx = False
        for track in result["tracks"]:
            for clip in track["clips"]:
                if clip["start"] == frame and can_follow_contact(track, clip) and not clip.get("contact"):
                    clip["contact"] = primary["id"]
                if track["kind"] == "effect" and clip["start"] == frame and not clip.get("muted"):
                    found_fx = True
        if not found_fx:
            local = lead.get("target") in ("self", "weakest", "allies") or style == "support"
            tail = min(duration, (beats + [duration])[index + 1], frame + 14)
            effect["clips"].append(dict(id=identifier(f"phase-visible-{frame}"), label=caption, start=frame, end=tail,
                                        program="radial" if local else "flash", contact=primary["id"],
                                        keys=[dict(at=0, x=495 if local else 895, y=244, scale=100, strength=76)]))
    if effect["clips"]:
        result["tracks"].append(effect)
    prelude = next((clip for track in result["tracks"] if track.get("binding", {}).get("role") == "caster"
                    for clip in track["clips"] if clip.get("phase") == "windup" and clip["end"] == beats[0]), None)
    if prelude and beats[0] - prelude["start"] >= 8:
        hit = beats[0]
        start = max(prelude["start"], hit - {"support": 22, "strike": 12, "heavy": 19}[style])
        duration_before_hit = hit - start
        pose = next(iter(timed_keys(prelude["keys"], start - prelude["start"], prelude["end"] - prelude["start"])), {})
        x, y = pose.get("x", 495), pose.get("y", 366) - 105
        lead = next((event["id"] for event in frame_groups[hit] if not event.get("contact")), None)
        result["tracks"].append(dict(id=identifier("phase-prelude"), kind="effect", label="起手特效", clips=[
            dict(id=identifier("phase-prelude-light"), label={"support": "凝聚", "strike": "突进拖尾", "heavy": "蓄势脉冲"}[style],
                 start=start, end=hit, program="trail" if style == "strike" else "radial", **({"contact": lead} if lead else {}),
                 keys=[dict(at=0, x=x, y=y, scale=50, opacity=10, strength=45, ease="smooth"),
                       dict(at=duration_before_hit-1, x=x+30 if style=="strike" else x, y=y, scale=120, opacity=76, strength=88)])
        ]))
    enter = result.pop("fadeIn", 0) or min(7, beats[0])
    leave = result.pop("fadeOut", 0) or min(12, duration - beats[-1] - 1)
    transition = []
    if enter:
        transition.append(dict(id=identifier("phase-enter"), label="战场进入演出", start=0, end=enter+1,
                               keys=[dict(at=0, opacity=0, ease="smooth"), dict(at=enter, opacity=100)]))
    if leave:
        start = duration - leave - 1
        transition.append(dict(id=identifier("phase-return"), label="收势切回战场", start=start, end=duration,
                               keys=[dict(at=0, opacity=100, ease="smooth"), dict(at=leave, opacity=0)]))
    result["tracks"].append(dict(id=identifier("phase-transition"), kind="transition", label="入场与回场", clips=transition))
    validate(result, assets, native=native)
    return {"sequence": result, "anchor": beats[0], "beats": [
        {"frame": frame, "kinds": [event["kind"] for event in matching]} for frame, matching in frame_groups.items()
    ]}
