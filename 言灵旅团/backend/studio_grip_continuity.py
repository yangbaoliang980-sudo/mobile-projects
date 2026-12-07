"""Rebuild a spear's driving and guiding hands around the existing weapon path."""
from base64 import b64decode, b64encode
from copy import deepcopy
from functools import lru_cache
from hashlib import sha256
from io import BytesIO
from math import atan2, degrees, dist, radians

from PIL import Image, ImageOps

from content_runtime import integer
from rig2d_precision import pack, unpack
from studio_cinema_gizmo import update_derived
from studio_field_link import DEFAULTS, TRACK, idle_bones, project_clip, pullback_profile
from studio_field_proportions import remap
from studio_group_grip import anchor, apply_limb, limb_curve, limb_options, minus, origin, plus, set_world, vector, wrap
from studio_head_atlas import ACTIONS, action_sources, footprint
from studio_ready_turn import frames_by_tick
from studio_reliable import revision
from studio_rig2d import encode, pose_layers, put, render_pose
from ub_sequence import events_at_frames

NEAR, FAR = "near-hand", "far-hand"
ARMS = ("near-arm", "far-arm")
VARIANTS = ("drive", "closed", "guide", "half")
LABELS = dict(drive="右手推枪", closed="左手握稳", guide="左手导枪", half="左手合拢")


def grip_art(raw, current, forearm):
    with Image.open(BytesIO(raw), formats=("PNG",)) as png:
        if not all(200 <= edge <= 4096 for edge in png.size):
            raise ValueError("手部四格图须为 200–4096 像素的透明 PNG")
        image = png.convert("RGBA")
    width, height = (d // 2 for d in image.size)
    result = {}
    for index, key in enumerate(VARIANTS):
        col, row = index % 2, index // 2
        # Ignore the atlas's grid area. The useful sprite occupies the center of each cell.
        inset_x, inset_y = round(width * .21), round(height * (.06 if forearm else .22))
        cell = image.crop((width * col + inset_x, height * row + inset_y,
                           width * (col + 1) - inset_x, height * (row + 1) - inset_y))
        area = footprint(cell)
        if min(area[0], area[1], cell.width-area[2], cell.height-area[3]) < 2:
            raise ValueError(f"{LABELS[key]}超出格子中央，请让手周围留出透明边")
        piece = cell.crop(area)
        base = current[NEAR if key == "drive" else FAR]
        left, top, right, bottom = footprint(base)
        art = Image.new("RGBA", base.size)
        if key == "drive" and not forearm:
            piece = ImageOps.mirror(piece)
        art.paste(piece.resize((right-left, bottom-top), Image.Resampling.LANCZOS), (left, top))
        result[key] = art
    return result


def smooth(value):
    t = max(0., min(1., value))
    return t*t*(3-2*t)


def grip_phase(at, contact):
    if at < contact-15 or at > contact+12:
        return "closed"
    if at < contact-12 or at > contact+8:
        return "half"
    return "guide"


def world_layers(rig, at):
    return {part["id"]: part for part in pose_layers(rig, "attack", at)}


def palm(image, forearm):
    left, top, right, bottom = footprint(image)
    return (left+right-1)/2, top+(bottom-top-1)*(.86 if forearm else .5)


def wrap_difference(a, b):
    return abs(wrap(a-b))


def enclosed_guide(rig, contact, first, last, slide, art):
    variants = {}
    samples = []
    for at in range(first+1,last):
        scene=world_layers(rig,at)
        variant=grip_phase(at,contact)
        variants[at]=variant
        guide=smooth((at-contact+11)/11)*smooth((last-at)/max(1,last-contact))
        mark=palm(art[variant],True)
        grip=anchor(scene[FAR],mark)
        amount=slide*guide
        wanted=plus(grip,vector((-amount,0.),scene["weapon"]["angleRadians"]))
        choices=limb_options(scene,at,"far",mark,wanted,False) if amount else [(0.,0.)]*2
        samples.append(dict(scene=scene,weight=1.,far=choices,amount=amount,grip=grip,mark=mark))
    values={}
    for at,sample,turn in zip(variants,samples,limb_curve(samples,"far")):
        if sample["amount"]:
            apply_limb(rig,"attack",at,sample["scene"],"far",turn)
        new=world_layers(rig,at)
        moved=minus(anchor(new[FAR],sample["mark"]),sample["grip"])
        shift=vector(moved,-new["weapon"]["angleRadians"])
        values[at]=dict(guideAlongShaft=round(-shift[0],2),left=variants[at])
        for key in sample["scene"].keys()-{FAR,"far-arm"}:
            if dist(origin(sample["scene"][key]),origin(new[key]))>.001:
                raise ValueError(f"F{at} {key} 偏离原轨迹")
    return variants,values


def surgery(rig, contact, first, last, slide, wrist, art, forearm):
    if forearm:
        return enclosed_guide(rig,contact,first,last,slide,art)
    measurements = {}
    imported = {}
    guard = world_layers(rig,0)
    rest_twist = {hand:wrap(guard[hand]["angleRadians"]-guard["weapon"]["angleRadians"]) for hand in (NEAR,FAR)}
    for at in range(first+1, last):
        old = world_layers(rig, at)
        weapon = old["weapon"]
        weight = smooth((at-first)/max(1, contact-8-first))*smooth((last-at)/max(1, last-contact-3))
        guide = smooth((at-contact+11)/11)*smooth((last-at)/max(1, last-contact))
        imported[at] = grip_phase(at, contact)
        for side, hand, arm in zip(("near", "far"), (NEAR, FAR), ARMS):
            part = old[hand]
            variant = "drive" if side == "near" else imported[at]
            mark = palm(art[variant],False)
            arm_part = old[arm]
            twist = wrap(part["angleRadians"]-weapon["angleRadians"]-rest_twist[hand])
            limit = radians(wrist if side == "near" else 48)
            theta = part["angleRadians"] + (max(-limit,min(limit,twist))-twist)*weight
            grip = anchor(part, mark)
            forward = weapon["angleRadians"]
            # Shift the guide toward the butt during the delivery while the right hand
            # stays on its own section of the shaft. Ease the left hand back on return.
            delta = vector((-slide*guide if side=="far" else 0., 0.), forward)
            wanted = minus(plus(grip, delta), vector(minus(mark, part["pivot"]), theta))
            shoulder = origin(arm_part)
            old_vector = minus(origin(part), shoulder)
            new_vector = minus(wanted, shoulder)
            arm_turn = wrap(atan2(new_vector[1],new_vector[0])-atan2(old_vector[1],old_vector[0]))
            set_world(rig, "attack", at, arm, shoulder, arm_part["angleRadians"]+arm_turn)
            set_world(rig, "attack", at, hand, wanted, theta)
            if hand == NEAR:
                set_world(rig, "attack", at, "weapon", origin(weapon), forward)
        new = world_layers(rig, at)
        for key in old.keys()-{NEAR, FAR, *ARMS}:
            if dist(origin(old[key]),origin(new[key])) > .001 or wrap_difference(old[key]["angleRadians"],new[key]["angleRadians"]) > .001:
                raise ValueError(f"F{at} {key} 偏离原轨迹")
        measurements[at] = dict(nearTwist=[round(abs(degrees(t)),1) for t in
            (wrap(old[NEAR]["angleRadians"]-weapon["angleRadians"]),wrap(new[NEAR]["angleRadians"]-weapon["angleRadians"]))],
            guideAlongShaft=round(slide*guide,2), left=imported[at])
    return imported, measurements


def scene_hand_layers(caster, images):
    for clip in caster["clips"]:
        parts = clip.get("parts", [])
        for part in parts:
            if part["id"] == NEAR and part.get("asset"):
                part["asset"] = images["drive"]
            if part["id"] == FAR and part.get("asset"):
                part["asset"] = images["guide" if clip.get("phase") == "impact" or
                    clip["id"].startswith("strike-") else "half" if clip["id"] == "gather-drive" else "closed"]


def commit(local, doc, motion, rig, base, actor, images, guide_by_frame, load):
    clips, slots = motion["clips"], motion["slots"]
    near, far = (next(part for part in rig["parts"] if part["id"] == key) for key in (NEAR,FAR))
    near["asset"], far["asset"] = images["drive"], images["closed"]
    track = rig["actions"]["attack"]
    layers = track.setdefault("canvasLayers", {}).setdefault(FAR, {})
    for at, variant in guide_by_frame.items():
        if variant != "closed":
            layers[str(at)] = dict(asset=images[variant], pivot=[far["px"],far["py"]])
    pack(track)

    def render(key, state, action, at, row):
        image, _ = render_pose(local, doc, state, action, at)
        return dict(row, asset=put(local, doc, f"双手送枪 · {key} F{at:03d}.png", encode(image), image.size))

    attack_before = clips[slots["attack"]]["frames"]
    for action in ACTIONS:
        clip = clips[slots[action]]
        clip["frames"] = [render(action,rig,action,at,row)
            for row, _, at in action_sources(base,action,clip,load)]
    update_derived(motion,attack_before,clips[slots["attack"]]["frames"],doc["assets"],preserve_event_art=False)
    retreat_id = rig.get("footwork", {}).get("retreatClip")
    if retreat_id:
        copy = deepcopy(rig)
        copy["actions"]["run"] = motion["footworkReturn"]["action"]
        retreat = clips[retreat_id]
        frames = frames_by_tick(retreat)
        frames = [dict(row,ticks=1) for row in frames]
        frames[0]["asset"] = clips[slots["attack"]]["frames"][-1]["asset"]
        frames[-1]["asset"] = clips[slots["idle"]]["frames"][0]["asset"]
        for at in range(1,len(frames)-1):
            frames[at] = render("retreat",copy,"run",at,frames[at])
        retreat["frames"] = frames
    for scene in motion.get("ub_sequences",{}).values():
        events = events_at_frames(scene)
        caster = next((t for t in scene["tracks"] if t.get("binding",{}).get("role") == "caster" and t["id"] != TRACK),None)
        if caster is None:
            continue
        scene_hand_layers(caster,images)
        for lane in (t for t in scene["tracks"] if t["id"] == TRACK):
            for clip in lane["clips"]:
                if clip.get("parts"):
                    scene_hand_layers(lane,images)
                    break
                layers, target = idle_bones(rig,DEFAULTS,0)
                if rig.get("fieldProportions"):
                    target = remap(target,{part["id"]:part["parent"] for part in layers},
                                   **{key:value/100 for key,value in rig["fieldProportions"].items()})
                start,end = clip["start"],clip["end"]
                edge = load(clip["images"][0]["asset"]).width
                method = pullback_profile(scene,caster,start,end,target,rig,load)
                for adjust in (method,None):
                    keys,frames,_,report,_ = project_clip(scene,caster,start,end,(layers,target),load,adjust_pose=adjust,edge=edge)
                    if keys == clip["keys"] and report["finalPoseGap"] == 0:
                        break
                else:
                    raise ValueError("回场当前使用不同的脚点与镜头模板，需先在工作台对齐")
                clip["images"] = [dict(at=at,asset=put(local,doc,f"双手送枪 · UB F{start+at:03d}.png",raw,(edge,edge)))
                                  for at,raw in enumerate(frames)]
        if events_at_frames(scene)!=events:
            raise ValueError("命中、受击或音效时间变化")
    actor["idle"] = clips[slots["idle"]]["frames"][0]["asset"]
    actor["attack"] = frames_by_tick(clips[slots["attack"]])[rig["contact"]]["asset"]


def plan(local, doc, motion, request, *, owner):
    rig = motion.get("rig2d", {})
    if rig.get("family") != "biped" or not all(key in motion.get("slots", {}) for key in ACTIONS):
        raise ValueError("先绑定双足长柄角色的待机、上步、普攻和受击分件")
    action = rig["actions"]["attack"]
    hit = rig["contact"]
    first,last = max(0,hit-20), min(action["duration"]-1,hit+22)
    if hit-first<13 or last-hit<11:
        raise ValueError("送枪需要足够的起手和收枪帧")
    slide = integer(request.get("slide",8),0,22,"左手沿杆移动（画布像素）")
    wrist = integer(request.get("wrist",30),10,65,"右腕相对枪杆最大转角")
    forearm = request.get("forearm",False)
    if type(forearm) is not bool:
        raise ValueError("请选择裸手或连前臂画稿")
    retreat = rig.get("footwork",{}).get("retreatClip")
    if retreat and not motion.get("footworkReturn"):
        raise ValueError("请先在「撤步接续」绑定现有撤步分件")
    raw = b64decode(request["image"],validate=True)
    if len(raw)>20*1024*1024:
        raise ValueError("手部四格 PNG 最大 20 MiB")
    token = revision(dict(motion=motion,image=sha256(raw).hexdigest(),slide=slide,wrist=wrist,forearm=forearm))
    if request.get("confirm") and token!=request.get("token"):
        raise ValueError("动作、素材或选项已更新，请重新预览")
    @lru_cache(maxsize=128)
    def load(asset):
        with Image.open(local.draft.parent/"blobs"/doc["assets"][asset]["file"]) as original:
            return original.convert("RGBA")
    art = grip_art(raw,{p["id"]:load(p["asset"]) for p in rig["parts"] if p["id"] in (NEAR,FAR)},forearm)
    original = deepcopy(rig)
    unpack(action)
    variants, measured = surgery(rig,hit,first,last,slide,wrist,art,forearm)
    result = dict(token=token,contact=hit,range=[first,last],measurements=measured,
                  actions=list(ACTIONS)+(["retreat"] if retreat else []),slots=list(motion.get("ub_sequences",{})))
    if not request.get("confirm"):
        poses = frames_by_tick(motion["clips"][motion["slots"]["attack"]])
        samples=[]
        for at in (0,hit-13,hit-7,hit,hit+8,last):
            before = load(poses[at]["asset"])
            after = render_pose(local,doc,rig,"attack",at,image_overrides={
                NEAR:art["drive"], FAR:art[variants.get(at,"closed")]})[0]
            samples.append(dict(at=at,before=b64encode(encode(before)).decode("ascii"),
                                after=b64encode(encode(after)).decode("ascii")))
        return dict(result,samples=samples)
    images = {k:put(local,doc,"铃枪 · "+LABELS[k]+".png",encode(im),im.size) for k,im in art.items()}
    actor = next(person for person in doc["characters"] if person["id"]==owner.split("/")[-1])
    commit(local,doc,motion,rig,original,actor,images,variants,load)
    return result
