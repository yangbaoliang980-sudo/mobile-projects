"""Motion documents and the game-side admission snapshot."""
import copy
from content_runtime import integer, key, name, runtime
from ub_sequence import SETTLEMENT, attach_files, events_at_frames, validate_effect, validate as validate_sequence

KINDS = ("normal", "skill", "ub")
TARGETS = ("front", "rear", "enemies", "self", "weakest", "allies")
EFFECTS = SETTLEMENT
TRIGGERS = ("always", "order", "turn", "hp", "phase")
VISUALS = ("sound", "effect")
POSES = ("idle", "run", "attack", "hurt", "death", "ub")


def recipients(units, source, target):
    actor = units[source]
    if target == "self":
        return [source]
    side = actor["side"]
    ally = target in ("weakest", "allies")
    living = sorted((u for u in units.values() if u["hp"] and (u["side"] == side) == ally),
                    key=lambda u: (u["slot"], u["unit_id"]))
    if target == "weakest":
        living.sort(key=lambda u: u["hp"] / u["max_hp"])
    if target == "rear":
        living.reverse()
    return [u["unit_id"] for u in (living if target in ("enemies", "allies") else living[:1])]


def validate_motion(motions, assets):
    if not isinstance(motions, dict) or len(motions) > 300:
        raise ValueError("动作目录无效")

    def asset(identifier, audio=False):
        if (identifier not in assets or assets[identifier]["file"].endswith(".mp4")
                or assets[identifier]["file"].endswith(".wav") != audio):
            raise ValueError("动作引用的素材缺失或类型不符")

    for identifier, entry in motions.items():
        table, sep, owner = identifier.partition("/")
        if not sep or table not in ("characters", "bosses") or not owner or len(owner) > 100:
            raise ValueError("动作关联对象无效")
        clips, skills = entry.get("clips", {}), entry.get("skills", [])
        if not isinstance(clips, dict) or len(clips) > 100 or not isinstance(skills, list) or len(skills) > 100:
            raise ValueError("动作或技能目录无效")
        slots=entry.get("slots",{})
        if not isinstance(slots,dict) or any(k not in POSES or v not in clips for k,v in slots.items()):
            raise ValueError("原动作引用了不存在的草稿动作")
        for clip_id, clip in clips.items():
            key(clip_id, "动作 ID")
            frames = clip.get("frames", [])
            if not isinstance(frames, list) or not 1 <= len(frames) <= 900:
                raise ValueError("动作须包含 1 到 900 帧")
            for frame in frames:
                asset(frame.get("asset"))
                integer(frame.get("ticks"), 1, 600, "帧时长")
        seen = set()
        for skill in skills:
            identifier = key(skill.get("id"), "技能 ID")
            if identifier in seen:
                raise ValueError("技能 ID 重复")
            seen.add(identifier)
            name(skill.get("name"), "技能名称")
            if skill.get("kind") not in KINDS:
                raise ValueError("未知技能类型")
            if skill.get("clip") not in (*clips, "original:attack", "original:ub"):
                raise ValueError("技能须绑定游戏原动作或草稿动作")
            duration = integer(skill.get("duration"), 1, 1800, "动作时长")
            trigger = skill.get("trigger", {})
            mode = trigger.get("type")
            maximum = 100 if mode == "hp" else 3 if mode == "phase" else 300
            if mode not in TRIGGERS or type(trigger.get("once")) is not bool:
                raise ValueError("技能触发条件无效")
            integer(trigger.get("at"), 1, maximum, "触发条件")
            integer(trigger.get("priority"), 0, 1000, "技能优先级")
            events = skill.get("events", [])
            if not isinstance(events, list) or len(events) > 40:
                raise ValueError("每个技能最多 40 个时间轴事件")
            last = -1
            for event in events:
                at = integer(event.get("frame"), 0, duration, "事件帧")
                if at < last:
                    raise ValueError("事件须按帧排序")
                last = at
                kind = event.get("kind")
                if kind in VISUALS:
                    asset(event.get("asset"), audio=kind == "sound")
                    integer(event.get("ticks", 20), 1, 600, "特效显示时间")
                elif kind in EFFECTS:
                    if event.get("target") not in TARGETS:
                        raise ValueError("选择此段效果的目标")
                    validate_effect(event)
                else:
                    raise ValueError("未知时间轴事件")
        sequences = entry.get("ub_sequences", {})
        if not isinstance(sequences, dict) or any(s not in seen and s != "native" for s in sequences):
            raise ValueError("UB 时间轴引用不存在的技能")
        for slot, sequence in sequences.items():
            if slot != "native" and not any(s["id"] == slot and s["kind"] == "ub" for s in skills):
                raise ValueError("所选技能不是 UB")
            validate_sequence(sequence, assets, native=slot == "native")
        if "rig2d" in entry:
            from rig2d_rules import validate
            validate(entry["rig2d"], assets)
            if any("rig2d-"+kind not in clips for kind in ("idle","run","attack","hurt")):
                raise ValueError("分件骨架缺少实战动作")
            for pin_field in ("strikePin","hurtPin"):
                pin=entry["rig2d"].get(pin_field)
                if pin is not None and (not isinstance(pin,dict) or set(pin)!={"x","y"} or any(
                        type(n) not in (int,float) or not 0<=n<=1 for n in pin.values())):
                    raise ValueError("攻击接触点和承击点必须由朝右原图内的两个归一化坐标定义")
            if entry["rig2d"].get("clock") not in (None,"authored60"):
                raise ValueError("角色动作的作品时间基准须为每秒 60 帧")
            if "returnToGuard" in entry["rig2d"] and type(entry["rig2d"]["returnToGuard"]) is not bool:
                raise ValueError("保持防御朝向必须为布尔值")
            if "footwork" in entry["rig2d"]:
                validate_footwork(entry["rig2d"]["footwork"], clips, slots)
            contact_clock=entry["rig2d"].get("contactClock")
            if contact_clock is not None and (contact_clock!="receipt-v3" or entry["rig2d"].get("clock")!="authored60"):
                raise ValueError("收取回执后显示接触姿势需要每秒 60 帧的动作时钟")
        if "cinemaContact" in entry:
            bound=slots.get("attack","rig2d-attack")
            if "rig2d" not in entry or bound not in clips:raise ValueError("请先绑定角色的实战普攻")
            integer(entry["cinemaContact"],8,sum(f["ticks"] for f in clips[bound]["frames"])-10,"普通攻击实际命中帧")
        form = entry.get("form")
        if form is not None:
            form_slots = form.get("slots",{}) if isinstance(form,dict) else {}
            if "rig2d" not in entry or set(form_slots)-{"idle","run","attack"} or "attack" not in form_slots or any(
                    clip not in clips for clip in form_slots.values()):
                raise ValueError("武器形态须绑定分件骨架和可用的变体攻击")
            name(form.get("name"),"武器形态名称")
            duration=sum(frame["ticks"] for frame in clips[form_slots["attack"]]["frames"])
            integer(form.get("contact"),8,duration-10,"变体普通攻击命中帧")
        if form is None and any(event["kind"]=="form" for skill in skills for event in skill["events"]):
            raise ValueError("先给武器形态绑定变体攻击")


def pin_motion(party, boss=None):
    motions = (runtime() or {}).get("motion", {})
    if not motions:
        return
    pinned = {}
    for member in party["members"]:
        owner = member["character_id"].removeprefix("CONTENT_CHAR_").lower() if member["character_id"].startswith("CONTENT_CHAR_") else member["character_id"]
        address = "characters/" + owner
        if address in motions:
            pinned[member["unit_id"]] = dict(copy.deepcopy(motions[address]), owner=address)
    address = "bosses/" + str(boss)
    if address in motions:
        pinned["enemy1"] = dict(copy.deepcopy(motions[address]), owner=address)
    if pinned:
        if boss:
            party["studio_boss_id"] = "bosses/" + str(boss)
        from pathlib import Path
        import os
        pack=Path(os.environ["YL_CONTENT_PACK"]).resolve()
        assets=runtime()["assets"]
        for entry in pinned.values():
            entry["bundle"]=str(pack.parent)
            # Unity plays the baked ordinary frames and the explicit UB tracks.
            # Keep the runtime rig flags, contacts and path, rather than saving the
            # complete editor rig and its subpixel tables again with every battle.
            entry.pop("footworkReturn",None)
            entry.pop("cinemaActionOverrides",None)
            if "rig2d" in entry:
                runtime_fields=("family","contact","clock","contactClock","strikePin","hurtPin",
                                "footwork","returnToGuard","strideConnection")
                entry["rig2d"]={key:entry["rig2d"][key] for key in runtime_fields if key in entry["rig2d"]}
            rig=entry.get("rig2d",{})
            for pin_field in ("strikePin","hurtPin"):
                point=rig.get(pin_field)
                if point:
                    rig[pin_field]={k:round(point[k]*1_000_000) for k in ("x","y")}
                    rig[pin_field]["scale"]=1_000_000
            sequences = entry.pop("ub_sequences", {})
            if "native" in sequences:
                entry["skills"].append(dict(id="native-ub-sequence", name=sequences["native"]["title"],
                    kind="ub", clip="original:ub", duration=sequences["native"]["duration"], events=[],
                    original_resolution=True, trigger=dict(type="always", at=1, priority=0, once=False)))
            for clip in entry.get("clips",{}).values():
                for frame in clip["frames"]:
                    frame["file"]=assets[frame["asset"]]["file"]
            for skill in entry["skills"]:
                scene = sequences.get("native" if skill.get("original_resolution") else skill["id"])
                if scene:
                    skill["scene"] = attach_files(scene, assets)
                    skill["duration"] = scene["duration"]
                    skill["events"] = events_at_frames(skill["scene"])
                for event in skill["events"]:
                    if event["kind"] in VISUALS and event.get("asset"):
                        event["file"]=assets[event["asset"]]["file"]
        party["studio_motion"] = pinned


def validate_footwork(path, clips, slots):
    if not isinstance(path, dict) or path.get("retreatClip") not in clips or slots.get("run") not in clips:
        raise ValueError("侧身步法需要上步和回防片段")
    for direction, ends in (("advance",(0,100)), ("retreat",(100,0))):
        beats=path.get(direction)
        if not isinstance(beats,list) or not 2<=len(beats)<=40 or any(not isinstance(b,dict) for b in beats):
            raise ValueError("支撑脚的移动节拍无效")
        if beats[0]!={"at":0,"travel":ends[0]} or beats[-1]!={"at":100,"travel":ends[1]}:
            raise ValueError("步法需要保留站位与攻击到达位置")
        at, travel=-1,ends[0]
        for beat in beats:
            at=integer(beat.get("at"),at+1,100,"上步阶段")
            lower,upper=(travel,100) if direction=="advance" else (0,travel)
            travel=integer(beat.get("travel"),lower,upper,"脚步位移比例")


def select_skill(session, actor, kind, before):
    entry = session["admission"]["party"].get("studio_motion", {}).get(actor)
    unit = next((u for u in before["units"] if u["unit_id"] == actor and u["hp"]), None)
    if not entry or not unit:
        return None
    history = session.get("studio_casts", [])
    order = 1 + sum(row["action"]["actor"] == actor and row["action"].get("kind") != "ub"
                    for row in session.get("action_log", []))
    form=entry.get("form") if kind=="normal" and session.get("studio_forms",{}).get(actor,0)>0 else None
    for index, skill in sorted(enumerate([] if form else entry["skills"]), key=lambda row: -row[1]["trigger"]["priority"]):
        trigger = skill["trigger"]
        if (kind == "ub") != (skill["kind"] == "ub") and unit["side"] != "ENEMY":
            continue
        if trigger["once"] and [actor, skill["id"]] in history:
            continue
        mode, at = trigger["type"], trigger["at"]
        phase = int((before.get("boss_pressure") or {}).get("phase") or 1)
        if not (mode == "always" or mode == "order" and order == at or mode == "turn" and before["turn"] == at
                or mode == "hp" and unit["hp"] * 100 <= unit["max_hp"] * at or mode == "phase" and phase == at):
            continue
        clip = entry.get("clips", {}).get(skill["clip"])
        return dict(copy.deepcopy(skill), owner=entry["owner"], actor=actor, index=index,
                    bundle=entry.get("bundle"), frames=(clip or {}).get("frames", []))
    rig=entry.get("rig2d")
    if kind=="normal" and rig:
        contact=form["contact"] if form else entry.get("cinemaContact",rig["contact"])
        clip_id=form["slots"]["attack"] if form else entry.get("slots",{}).get("attack","rig2d-attack")
        clip=entry["clips"][clip_id]
        pending=session.get("pending_action") or {}
        foes=pending.get("payload",{}).get("target_ids",[])
        return dict(id="rig2d-form" if form else "rig2d-normal",
                    name=form["name"] if form else (session.get("action") or {}).get("skill_name") or "普通攻击",
                    owner=entry["owner"], actor=actor, kind="normal", bundle=entry["bundle"],
                    clip=clip_id, duration=sum(row["ticks"] for row in clip["frames"]), form=bool(form),
                    frames=clip["frames"], target=foes[0] if foes else None, ordinaryContact=contact,clock=rig.get("clock"),
                    contactClock=rig.get("contactClock"),original_resolution=True,
                    events=[dict(id="normal-impact",kind="native",frame=contact),
                            dict(id="normal-sound",kind="sound",frame=contact)])
    return None
