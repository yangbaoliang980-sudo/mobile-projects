"""Author a recoil step on its own editable track between the locked poses."""
from base64 import b64decode, b64encode
from copy import deepcopy
from hashlib import sha256
from math import radians

from content_runtime import integer
from rig2d_precision import pack, unpack
from rig2d_rules import interpolate, validate
from studio_group_grip import anchor, rows, wrap
from studio_hurt_template import REST, rotate
from studio_ready_turn import frames_by_tick
from studio_reliable import revision
from studio_rig2d import encode, image_from, put, render_pose
from studio_stride_connection import art, fit_leg, profile, style_sole, xyz
from studio_ub_turn_body import local


DEFAULTS = {"release": 8, "lean": 8, "lift": 15, "hold": 4}
BOUNDS = {"release": (6, 12), "lean": (2, 15), "lift": (4, 24), "hold": (0, 12)}


def blend(a, b, amount):
    return (a[0]+(b[0]-a[0])*amount, a[1]+(b[1]-a[1])*amount,
            a[2]+wrap(b[2]-a[2])*amount, 1.)


def template(studio, doc, rig, length, settings):
    first = rows(rig, "attack", rig["actions"]["attack"]["duration"]-1)
    last = rows(rig, "idle", 0)
    run = rig["actions"]["run"]["duration"]
    parts = {part["id"]:part for part in (*rig["parts"], *rig.get("accessoryLayers", ()))}
    soles = {name:style_sole(studio,doc,first[name]) for name in ("near-shin","far-shin")}
    styles = {name:(part["asset"],list(part["pivot"]) if "pivot" in part else [part["px"],part["py"]])
              for name,part in parts.items()}
    action = dict(duration=length,keys={},skins={},groupPoseOffsets={},canvasLayers={})
    for at in range(1,length-1):
        t = at*35/(length-1)
        seed = rows(rig, "run", round((1-t/35)*(run-1)))
        leave = profile(t, ((0,0),(settings["release"],1),(35,1)))
        arrive = profile(t, ((0,0),(23,0),(35,1)))
        lift = profile(t, ((0,0),(5,0),(13,1),(23,0),(35,0)))
        carry = profile(t, ((0,0),(4,.28),(11,1),(21,.55),(35,0)))
        hip = xyz(first["body"])
        tilt = radians(-settings["lean"]*carry)
        motion = (-8*carry, 5*carry-3*lift)
        pose = {name:blend(rotate(hip,blend(xyz(first[name]),xyz(seed[name]),leave),tilt,motion),
                           xyz(last[name]),arrive) for name in parts}
        pose["head"] = (*pose["head"][:2], pose["head"][2]-.52*tilt, 1.)
        for side, delay in (("far",0),("near",7)):
            thigh, boot = side+"-thigh", side+"-shin"
            start = anchor(first[boot],soles[boot])
            end = anchor(last[boot],soles[boot])
            land = profile(t, ((0,0),(5+delay,0),(20+delay,1),(35,1)))
            up = profile(t, ((0,0),(3+delay,0),(11+delay,1),(20+delay,0),(35,0)))
            brace = profile(t, ((0,0),(2,1),(7,.65),(12,0),(35,0)))
            target = (start[0]+(end[0]-start[0])*land+settings["hold"]*brace,
                      start[1]+(end[1]-start[1])*land-settings["lift"]*up)
            pose[thigh],pose[boot],_ = fit_leg(pose[thigh],xyz(first[thigh]),xyz(first[boot]),start,target)
        for name,part in parts.items():
            value = local(pose[name],pose.get(part["parent"],REST))
            angle,dx,dy = interpolate(part.get("motion",{}).get("run",()),at)
            action["groupPoseOffsets"].setdefault(name,{})[str(at)] = [
                round(value["angle"]-angle,7),round(value["x"]-part["x"]-dx,7),round(value["y"]-part["y"]-dy,7)]
            appearance = first[name] if t<=settings["release"] else last[name] if t>=23 else seed[name]
            if (appearance["asset"],appearance["pivot"])!=styles[name]:
                action["canvasLayers"].setdefault(name,{})[str(at)] = {
                    "asset":appearance["asset"],"pivot":appearance["pivot"]}
    return action


def plan(studio, doc, motion, request):
    rig = motion.get("rig2d",{})
    footwork = rig.get("footwork",{})
    clips, slots = motion.get("clips",{}),motion.get("slots",{})
    key = footwork.get("retreatClip")
    if rig.get("family")!="biped" or key not in clips or any(slots.get(a) not in clips for a in ("attack","idle","run")):
        raise ValueError("请先绑定双足的实战待机、普攻、跑动和独立后撤片段")
    source = [dict(row,ticks=1) for row in frames_by_tick(clips[key])]
    if not 16<=len(source)<=120:
        raise ValueError("后撤片段须含 16–120 帧")
    locked = {0,len(source)-1}
    locked.update(t for t in motion.get("footworkReturn",{}).get("locked",()) if 0<=t<len(source))
    old_clips = (clips[slots["attack"]]["frames"][-1],clips[slots["idle"]]["frames"][0])
    if any(any(source[at].get(field)!=pose.get(field) or source[at].get(field) is None
               for field in ("asset","pivotX","pivotY")) for at,pose in zip((0,-1),old_clips)):
        raise ValueError("撤步首尾和游戏实际普攻末帧、待机首帧不同。请先在工作台校准收枪和原位待机")

    previous = motion.get("footworkReturn")
    edit = request.get("edit")
    replacement = None
    replacement_pivot = None
    working = deepcopy(rig)
    if edit is None:
        controls = request.get("template",{})
        settings = {name:integer(controls.get(name,DEFAULTS[name]),*limit,name) for name,limit in BOUNDS.items()}
        action = template(studio,doc,rig,len(source),settings)
        changed = [at for at in range(len(source)) if at not in locked]
    else:
        if not previous or previous["action"]["duration"]!=len(source):
            raise ValueError("先应用后撤接续，再调整单帧分件")
        settings = previous["settings"]
        action = deepcopy(previous["action"])
        unpack(action)
        at = integer(edit.get("frame"),1,len(source)-2,"后撤帧")
        name = edit.get("part")
        if at in locked or name not in action["groupPoseOffsets"]:
            raise ValueError("请选择可编辑的后撤帧与实际分件")
        offsets = action["groupPoseOffsets"][name][str(at)]
        for index,key_name in enumerate(("angle","x","y")):
            offsets[index] += integer(edit.get(key_name,0),-24,24,key_name)
        if edit.get("image"):
            raw=b64decode(edit["image"],validate=True)
            if len(raw)>20*1024*1024:
                raise ValueError("单帧分件 PNG 最大 20 MiB")
            replacement=image_from(raw)
            working["actions"]["run"]=action
            old=rows(working,"run",at)[name]
            asset=doc["assets"][old["asset"]]
            if replacement.size!=(asset["width"],asset["height"]):
                raise ValueError(f"此帧分件使用 {asset['width']}×{asset['height']} 像素，请用同尺寸透明 PNG 保留原轴心")
            replacement_pivot=old["pivot"]
        changed = [at]
    pack(action)
    working["actions"]["run"] = action
    validate(working,doc["assets"])
    token = revision(dict(source=source,rig=rig,action=action,affected=changed,
                          replacement=sha256(raw).hexdigest() if replacement is not None else None))
    attack_length = sum(row["ticks"] for row in clips[slots["attack"]]["frames"])
    contact = motion.get("cinemaContact",rig["contact"])
    recovery = min(attack_length-8,contact+8)
    result = dict(locked=sorted(locked), changed=changed, token=token, settings=settings, contact=contact,
                  parts=list(action["groupPoseOffsets"]), count=len(source), battleTicks=attack_length-recovery)
    if not request.get("confirm"):
        frames = []
        for at in range(len(source)):
            before = art(studio,doc,source[at]["asset"])
            overrides={name:replacement} if replacement is not None and at in changed else None
            after = render_pose(studio,doc,working,"run",at,image_overrides=overrides)[0] if at in changed else before
            if after.size!=before.size:
                raise ValueError("本次后撤输出与实战画布不同，请先对齐画布尺寸")
            frames.append(dict(at=at,before=b64encode(encode(before)).decode(),
                               after=b64encode(encode(after)).decode()))
        return dict(result,frames=frames)
    if request.get("token") != token:
        raise ValueError("撤步计划或素材有更新，请重新查看对照")
    if replacement is not None:
        asset=put(studio,doc,"后撤分件 "+name+".png",encode(replacement),replacement.size)
        action["canvasLayers"].setdefault(name,{})[str(changed[0])]=dict(asset=asset,pivot=replacement_pivot)
        validate(working,doc["assets"])
    for at in changed:
        after = render_pose(studio,doc,working,"run",at)[0]
        if after.size!=art(studio,doc,source[at]["asset"]).size or not after.getchannel("A").getbbox():
            raise ValueError(f"后撤 F{at} 无法维持原实战画布")
        source[at]["asset"] = put(studio,doc,f"收枪撤步 F{at:03}.png",encode(after),after.size)
    motion["footworkReturn"] = dict(action=action,settings=settings,locked=sorted(locked))
    clips[key] = dict(clips[key],frames=source)
    return result
