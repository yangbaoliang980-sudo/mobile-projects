"""Data shared by the UB editor, Unity preview, and journalled battle runtime."""
from copy import deepcopy
import re

from content_runtime import integer, key, name

TRACKS = ("background", "actor", "camera", "portrait", "caption", "effect", "transition", "video")
SUBJECTS = ("caster", "target", "enemy", "ally", "specific")
ROLE_EFFECTS = ("break", "knockup", "energy", "form")
TIMED_EFFECTS = ("status", "break", "knockup", "form")
SETTLEMENT = ("damage", "heal", "shield", "strip", *TIMED_EFFECTS, "energy")
TARGETS = ("front", "rear", "enemies", "self", "weakest", "allies")
PROGRAMS = ("flash", "trail", "native-dark", "radial")
POSES = ("idle", "run", "attack", "hurt", "death", "ub")
KEYS = {"x": (-2400, 3600), "y": (-1600, 2400), "scale": (1, 800),
        "opacity": (0, 100), "angle": (-1080, 1080), "poseFrame": (0, 899),
        "strength": (0, 400)}
RESOURCE = re.compile(r"[a-zA-Z0-9_./-]{1,140}")


def rows(value, maximum, label):
    if not isinstance(value, list) or len(value) > maximum or any(not isinstance(row, dict) for row in value):
        raise ValueError(f"{label}须是列表，最多 {maximum} 项")
    return value


def source(value):
    if not isinstance(value, str) or not RESOURCE.fullmatch(value) or any(
        p in ("", ".", "..") for p in value.split("/")
    ):
        raise ValueError("原素材引用无效")


def reference(row, assets, audio=False):
    if row.get("asset"):
        asset = assets.get(row["asset"])
        if not asset or asset["file"].endswith(".mp4") or asset["file"].lower().endswith(".wav") != audio:
            raise ValueError("时间轴素材缺失或类型不符")
    elif row.get("source"):
        source(row["source"])


def binding(value):
    if not isinstance(value, dict) or value.get("role") not in SUBJECTS:
        raise ValueError("选择人物轨道的绑定身份")
    if value["role"] in ("enemy", "ally"):
        integer(value.get("index"), 1, 16, "编队位置")
    elif value["role"] == "specific":
        name(value.get("unit"), "指定角色或 Boss")


def keys(values, length):
    last = -1
    for transform in rows(values, 240, "关键帧"):
        at = integer(transform.get("at"), 0, length - 1, "关键帧")
        if at <= last:
            raise ValueError("关键帧须按时间排序且互不重复")
        last = at
        for field, (low, high) in KEYS.items():
            if field in transform:
                integer(transform[field], low, high, field)
        if transform.get("ease", "linear") not in ("linear", "smooth", "hold"):
            raise ValueError("关键帧过渡方式无效")


def validate(sequence, assets, *, native=False):
    if not isinstance(sequence, dict) or sequence.get("version") != 1:
        raise ValueError("时间轴版本无效")
    duration = integer(sequence.get("duration"), 1, 1800, "UB 时长")
    cinema = sequence.get("cinema")
    if cinema is not None:
        if not isinstance(cinema, dict) or cinema.get("summary") not in ("total", "targets", "both"):
            raise ValueError("回场伤害显示方式无效")
        if cinema.get("clock") not in (None,"authored60"):
            raise ValueError("作品时间基准须为每秒 60 帧")
        return_at = integer(cinema.get("returnAt"), 1, duration-1, "回场结算帧")
        if any(type(cinema.get(field)) is not bool for field in ("showHits", "hideStudy")):
            raise ValueError("分段跳字或学习卡设置无效")
        front = integer(cinema.get("openingEnd"), 1, return_at, "前段结束帧")
        closing = integer(cinema.get("closingStart"), front, return_at, "后段起始帧")
        if cinema.get("facing") not in (None, "caster-side"):
            raise ValueError("请选择导演原取景或跟随施放方")
        field_at = integer(cinema.get("fieldAt", return_at), closing, return_at, "显示真实战场的帧")
        if "fieldGuardFrames" in cinema:
            integer(cinema["fieldGuardFrames"],1,min(8,field_at-closing),"回场使用实战待机的帧数")
    fade_in = integer(sequence.get("fadeIn", 0), 0, duration - 1, "入场过渡帧数")
    integer(sequence.get("fadeOut", 0), 0, duration - 1 - fade_in, "回场过渡帧数")
    name(sequence.get("title"), "演出名称")
    tracks = set()
    transition_seen = False
    video_sections = set()
    clips, links = {}, {}
    attachment_refs=[]
    total = 0
    for track in rows(sequence.get("tracks"), 38, "轨道"):
        identifier = key(track.get("id"), "轨道 ID")
        if identifier in tracks:
            raise ValueError("轨道 ID 重复")
        tracks.add(identifier)
        name(track.get("label"), "轨道名称")
        kind = track.get("kind")
        if kind not in TRACKS:
            raise ValueError("轨道类型无效")
        if kind == "transition":
            if transition_seen or fade_in or sequence.get("fadeOut", 0):
                raise ValueError("同一段演出使用一条战场过渡轨道")
            transition_seen = True
        if kind == "actor":
            binding(track.get("binding"))
            if track.get("fallback") is not None:
                binding(track["fallback"])
        intervals = rows(track.get("clips"), 90, "片段")
        total += len(intervals)
        if total > 480:
            raise ValueError("一段演出最多 480 个片段")
        previous_end = 0
        for clip in intervals:
            clip_id = key(clip.get("id"), "片段 ID")
            if "flipX" in clip and (kind!="actor" or type(clip["flipX"]) is not bool):
                raise ValueError("人物片段的水平翻转须为开或关")
            if "anchor" in clip:
                mount=clip["anchor"]
                if kind!="effect" or not isinstance(mount,dict):raise ValueError("只有特效片段可设置人物挂点")
                key(mount.get("track"),"挂点人物轨道")
                if mount.get("part"):key(mount["part"],"挂点骨骼")
                for axis in ("x","y"):integer(mount.get(axis,0),-2400,2400,"挂点局部位置")
                attachment_refs.append((clip,mount))
            if clip_id in clips:
                raise ValueError("片段 ID 重复")
            start = integer(clip.get("start"), previous_end, duration - 1, "片段起帧")
            end = integer(clip.get("end"), start + 1, duration, "片段结束边界")
            previous_end = end
            clips[clip_id] = (start, end)
            if clip.get("label") is not None:
                name(clip["label"], "片段名称")
            if clip.get("phase") not in (None, "windup", "impact", "recovery"):
                raise ValueError("动作分段类型无效")
            if clip.get("follow"):
                links[clip_id] = key(clip["follow"], "跟随片段")
            if "muted" in clip and type(clip["muted"]) is not bool:
                raise ValueError("片段可见状态无效")
            keys(clip.get("keys", []), end - start)
            if "sourceCanvas" in clip:
                if kind!="actor" or not clip.get("parts") or clip.get("images"):
                    raise ValueError("原画画布只能用于分件人物片段")
                integer(clip["sourceCanvas"],128,1024,"分件原画画布大小")
            if "restParts" in clip:
                if "sourceCanvas" not in clip or not clip.get("asset"):
                    raise ValueError("分件初始姿势需要同画布整图")
                for part in rows(clip["restParts"],7,"分件初始姿势"):
                    key(part.get("id"),"分件 ID")
                    reference(part,assets)
                    integer(part.get("pivotX"),0,100,"初始轴心横向比例")
                    integer(part.get("pivotY"),0,100,"初始轴心纵向比例")
                    integer(part.get("z"),-640,640,"初始图层顺序")
            if kind == "video":
                section = clip.get("section")
                if not cinema or section not in ("opening", "closing") or section in video_sections:
                    raise ValueError("前段、后段各可替换一支视频")
                video_sections.add(section)
                window = (0, cinema["openingEnd"]) if section == "opening" else (cinema["closingStart"], return_at)
                if not window[0] <= start < end <= window[1]:
                    raise ValueError("视频超出所选前段或后段的时长")
                media = assets.get(clip.get("asset"), {})
                if not media.get("file", "").endswith(".mp4"):
                    raise ValueError("需先导入 MP4")
                integer(clip.get("inFrame", 0), 0, media["videoTicks"]-(end-start), "视频裁剪起点")
                if type(clip.get("videoAudio", False)) is not bool:
                    raise ValueError("视频原声开关无效")
            else:
                reference(clip, assets)
            if clip.get("program") not in (None, "", *PROGRAMS):
                raise ValueError("程序特效无效")
            if clip.get("pose", "idle") not in POSES:
                raise ValueError("角色姿势无效")
            if clip.get("text") is not None:
                name(clip["text"], "技能名条")
            for shot in rows(clip.get("images", []), 180, "逐帧图像"):
                reference(shot, assets)
                integer(shot.get("at"), 0, end - start - 1, "图像起始帧")
            if any(a["at"] >= b["at"] for a, b in zip(clip.get("images", []), clip.get("images", [])[1:])):
                raise ValueError("逐帧图像须按时间排序且互不重复")
            parents = set()
            for part in rows(clip.get("parts", []), 32, "分件"):
                part_id = key(part.get("id"), "分件 ID")
                if part_id in parents or part.get("parent") and part["parent"] not in parents:
                    raise ValueError("分件父关节须排在子关节之前")
                parents.add(part_id)
                reference(part, assets)
                keys(part.get("keys", []), end - start)
                integer(part.get("pivotX", 50), 0, 100, "轴心横向比例")
                integer(part.get("pivotY", 50), 0, 100, "轴心纵向比例")
                if "z" in part:
                    integer(part["z"],-640,640,"分件图层顺序")
    actors={t["id"]:t for t in sequence["tracks"] if t["kind"]=="actor"}
    if cinema and cinema.get("fieldGuardFrames"):
        field=actors.get("workbench-field-handoff",{})
        valid=field.get("binding",{}).get("role")=="caster" and any(
            c["end"]==field_at and c["start"]<=field_at-cinema["fieldGuardFrames"]
            and not c.get("muted") and (c.get("images") or c.get("parts") or c.get("asset"))
            for c in field.get("clips",()))
        if not valid:
            raise ValueError("回场需要启用的施放者接续轨道及完整原画")
    for clip,mount in attachment_refs:
        if mount["track"] not in actors:raise ValueError(f"特效 {clip['id']} 引用的人物轨道不存在")
        coverage=[c for c in actors[mount["track"]]["clips"] if c["start"]<clip["end"] and clip["start"]<c["end"]]
        if not coverage:raise ValueError(f"特效 {clip['id']} 所在帧没有启用该人物轨道")
        if mount.get("part") and any(mount["part"] not in {p["id"] for p in c.get("parts",[])} for c in coverage):
            raise ValueError(f"特效 {clip['id']} 引用的骨骼在对应人物片段缺失")
    for identifier in links:
        visited = {identifier}
        parent = links[identifier]
        while parent:
            if parent in visited or parent not in clips:
                raise ValueError("跟随片段形成循环或引用缺失")
            visited.add(parent)
            parent = links.get(parent)
    events = set()
    contacts = set()
    original_count = 0
    for event in rows(sequence.get("events"), 40, "结算与音效"):
        event_id = key(event.get("id"), "事件 ID")
        if event_id in events:
            raise ValueError("事件 ID 重复")
        events.add(event_id)
        if event.get("clip"):
            if event["clip"] not in clips:
                raise ValueError("事件绑定了不存在的片段")
            start, end = clips[event["clip"]]
            integer(event.get("frame"), 0, end - start - 1, "片段内事件帧")
        else:
            integer(event.get("frame"), 0, duration, "事件帧")
        kind = event.get("kind")
        if event.get("timing") not in (None, "return"):
            raise ValueError("生效时机无效")
        if event.get("timing") == "return" and (not cinema or kind == "sound" or event.get("contact")):
            raise ValueError("只能为独立结算指定回场生效")
        if event.get("label") is not None:
            name(event["label"], "事件名称")
        if kind == "sound":
            reference(event, assets, audio=True)
            if not (event.get("source") or event.get("asset")):
                raise ValueError("音效事件缺少素材")
        elif kind == "native" and native:
            original_count += 1
        elif kind in SETTLEMENT:
            if event.get("target") not in TARGETS:
                raise ValueError("选择此段效果的实战目标")
            validate_effect(event)
        else:
            raise ValueError("未知时间轴事件")
        if "muted" in event and (kind != "sound" or type(event["muted"]) is not bool):
            raise ValueError("只有音效事件可以静音")
        if kind != "sound" and not event.get("contact"):
            contacts.add(event_id)
    if native and original_count != 1:
        raise ValueError("原版 UB 须保留一段原有战斗结算")
    for item in [*sequence["events"], *(clip for track in sequence["tracks"] for clip in track["clips"])]:
        if item.get("contact"):
            if key(item["contact"], "接触点 ID") not in contacts:
                raise ValueError("关联的接触或生效事件不存在")


def validate_effect(event):
    kind = event["kind"]
    maximum = {"break":100, "knockup":1, "energy":10, "form":1}.get(kind,10000)
    integer(event.get("value"), 0, maximum, "效果数值")
    if kind in TIMED_EFFECTS:
        integer(event.get("turns"), 1, 30, "持续回合或普通攻击次数")
    if kind in ("energy","form") and event["target"]!="self":
        raise ValueError("回能和武器形态作用于施放者自身")
    if kind in ("break","knockup") and event["target"] not in ("front","rear","enemies"):
        raise ValueError("破甲和击飞请选择敌方目标")


def events_at_frames(sequence):
    starts = {clip["id"]: clip["start"] for track in sequence["tracks"] for clip in track["clips"]}
    return_at = sequence.get("cinema", {}).get("returnAt")
    delayed = {event["id"] for event in sequence["events"] if event.get("timing") == "return"}
    return sorted((dict(event, frame=return_at if (event["id"] in delayed or event.get("contact") in delayed)
                        else event["frame"] + starts.get(event.get("clip"), 0))
                   for event in sequence["events"] if not event.get("muted")), key=lambda event: event["frame"])


def has_transition(sequence):
    return any(track["kind"] == "transition" for track in sequence["tracks"])


def uses_phase_runtime(document):
    return any(has_transition(sequence) for entry in document.get("motion", {}).values()
               for sequence in entry.get("ub_sequences", {}).values())


def uses_cinema_runtime(document):
    return any(sequence.get("cinema") for entry in document.get("motion", {}).values()
               for sequence in entry.get("ub_sequences", {}).values())


def stretch_phase(clip, start, end):
    if end <= start:
        raise ValueError("移动后起手或收招少于一帧")
    previous = max(1, clip["end"] - clip["start"] - 1)
    new_length = end - start - 1

    def remap(items):
        points = {round(item["at"] * new_length / previous): item for item in items}
        return [dict(item, at=at) for at, item in sorted(points.items())]

    for group in (clip, *clip.get("parts", [])):
        if "keys" in group:
            group["keys"] = remap(group["keys"])
    if "images" in clip:
        clip["images"] = remap(clip["images"])
    clip.update(start=start, end=end)


def can_follow_contact(track, clip):
    return (track["kind"] == "effect" or track["kind"] == "actor" and
            (clip.get("pose") == "hurt" or clip.get("phase") == "impact"))


def plan_contact(sequence, assets, *, native, lead, frame, linked_events, linked_clips):
    """Plan one timing edit. Clip-relative events stay relative and fixed events stay fixed."""
    result = deepcopy(sequence)
    duration = result["duration"]
    frame = integer(frame, 0, duration - 1, "接触或生效帧")
    events = {item["id"]: item for item in result["events"]}
    tracks = result["tracks"]
    clips = {clip["id"]: (track, clip) for track in tracks for clip in track["clips"]}
    primary = events.get(key(lead, "接触点 ID"))
    if not primary or primary["kind"] == "sound" or primary.get("contact"):
        raise ValueError("请选择一段独立的战斗结算作为接触点")
    if (not isinstance(linked_events, list) or len(linked_events) > 40
            or not isinstance(linked_clips, list) or len(linked_clips) > 480):
        raise ValueError("请选择有效的关联事件和片段")
    event_ids = {key(identifier, "关联事件 ID") for identifier in linked_events}
    clip_ids = {key(identifier, "关联片段 ID") for identifier in linked_clips}
    if lead in event_ids or not event_ids <= events.keys() or not clip_ids <= clips.keys():
        raise ValueError("选择的关联事件或片段已不存在")
    if any(item.get("contact") and item["contact"] != lead for item in (
        *(events[identifier] for identifier in event_ids), *(clips[identifier][1] for identifier in clip_ids)
    )) or any(item.get("contact") in event_ids for item in (
        *events.values(), *(clip for _, clip in clips.values())
    )):
        raise ValueError("选中的项目已属于另一组接触点，请在原组解除关联后再加入")

    def absolute(event):
        parent = clips.get(event.get("clip"))
        return event["frame"] + (parent[1]["start"] if parent else 0)

    before_events = {identifier: absolute(item) for identifier, item in events.items()}
    before_clips = {identifier: (clip["start"], clip["end"]) for identifier, (_, clip) in clips.items()}
    delta = frame - before_events[lead]
    used_clips = {item["clip"] for item in events.values() if item.get("clip")}
    changes = []

    def can_stretch(clip):
        return (clip.get("pose") == "idle" and not clip.get("asset") and not clip.get("follow")
                and not clip.get("images") and not clip.get("parts") and len(clip.get("keys", [])) <= 1
                and clip["id"] not in used_clips and clip["id"] not in clip_ids)

    for identifier, (track, clip) in clips.items():
        if identifier not in clip_ids:
            continue
        if not can_follow_contact(track, clip):
            raise ValueError("请选择命中动作、特效或受击片段")
        start, end = before_clips[identifier]
        if start + delta < 0 or end + delta > duration:
            raise ValueError(f"{track['label']}移出时间轴，请先调整演出长度或解除关联")
        if delta:
            for adjacent in track["clips"]:
                if adjacent["id"] in clip_ids or adjacent["id"] == identifier:
                    continue
                adjacent_start, adjacent_end = before_clips[adjacent["id"]]
                new_start = end + delta if adjacent_start == end else adjacent["start"]
                new_end = start + delta if adjacent_end == start else adjacent["end"]
                if (new_start, new_end) == (adjacent["start"], adjacent["end"]):
                    continue
                if can_stretch(adjacent) or (clip.get("phase") == "impact"
                        and adjacent.get("phase") in ("windup", "recovery") and not adjacent.get("contact")):
                    stretch_phase(adjacent, new_start, new_end)
            clip.update(start=start + delta, end=end + delta)
        clip["contact"] = lead
    for identifier, (track, clip) in clips.items():
        if clip.get("contact") == lead and identifier not in clip_ids:
            clip.pop("contact")
        if (clip["start"], clip["end"]) != before_clips[identifier]:
            changes.append(dict(label=clip.get("label", track["label"]), kind=track["kind"], before=before_clips[identifier][0],
                                after=clip["start"], beforeEnd=before_clips[identifier][1], afterEnd=clip["end"]))
    for track in tracks:
        track["clips"].sort(key=lambda clip: clip["start"])
    for identifier, event in events.items():
        if identifier not in event_ids and event.get("contact") == lead:
            event.pop("contact")
        if identifier in event_ids:
            event["contact"] = lead
        # Companions keep their offset from contact. A fixed event must keep its
        # absolute time even when its previously selected visual clip is moved.
        active = identifier == lead or identifier in event_ids
        after = before_events[identifier] + (delta if active else 0)
        parent = clips.get(event.get("clip"))
        if parent and not parent[1]["start"] <= after < parent[1]["end"]:
            event.pop("clip")
            parent = None
        event["frame"] = after - (parent[1]["start"] if parent else 0)
        if after != before_events[identifier]:
            changes.append(dict(label=event.get("label"), kind=event["kind"], before=before_events[identifier], after=after, id=identifier))
    validate(result, assets, native=native)
    return {"sequence": result, "changes": changes}


def attach_files(sequence, assets):
    """Pin immutable asset names with the rest of battle admission."""
    result = deepcopy(sequence)

    def visit(mapping):
        if mapping.get("asset"):
            mapping["file"] = assets[mapping["asset"]]["file"]

    for track in result["tracks"]:
        for clip in track["clips"]:
            visit(clip)
            for part in clip.get("parts", []):
                visit(part)
            for frame in clip.get("images", []):
                visit(frame)
    for event in result["events"]:
        visit(event)
    return result
