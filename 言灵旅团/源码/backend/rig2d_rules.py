"""Editable two-dimensional puppet recipes shared by the studio and the battle pack."""
from copy import deepcopy
from math import sin, pi, cos, radians

from content_runtime import integer
from rig2d_precision import exact, unpack as unpack_canvas

SIZE = 320
FOOT = (160, 276)
ACTIONS = {"idle": 72, "run": 36, "attack": 52, "hurt": 26}
FIELD_PROPORTION_LIMITS = {
    'body':((100,128),'肩胸比例'), 'head':((100,115),'头部比例'), 'rise':((0,45),'腰胯抬升'),
}
TEMPLATES = {
    # Parent, rest anchor on the reference canvas, and recommended joint on a cropped image.
    "biped": (
        ("body", "", 160, 172, 50, 57), ("head", "body", 163, 133, 50, 75),
        ("far-arm", "body", 143, 154, 50, 12), ("far-hand", "far-arm", 143, 191, 50, 9),
        ("far-thigh", "body", 144, 203, 50, 14), ("far-shin", "far-thigh", 143, 235, 45, 9),
        ("near-thigh", "body", 170, 205, 50, 12), ("near-shin", "near-thigh", 170, 237, 45, 9),
        ("near-arm", "body", 176, 156, 50, 12), ("near-hand", "near-arm", 179, 193, 50, 12),
        ("weapon", "near-hand", 177, 215, 24, 73),
    ),
    "quadruped": (
        ("body", "", 151, 186, 50, 52), ("tail", "body", 102, 182, 90, 53),
        ("far-thigh", "body", 116, 198, 45, 13), ("far-shin", "far-thigh", 111, 237, 50, 8),
        ("far-arm", "body", 179, 197, 48, 12), ("far-hand", "far-arm", 182, 236, 45, 9),
        ("near-thigh", "body", 132, 205, 45, 12), ("near-shin", "near-thigh", 123, 242, 48, 9),
        ("near-arm", "body", 193, 204, 48, 13), ("near-hand", "near-arm", 191, 242, 48, 9),
        ("head", "body", 206, 173, 27, 76),
    ),
    "flight": (
        ("body", "", 155, 190, 51, 53), ("tail", "body", 123, 206, 86, 17),
        ("far-wing", "body", 146, 173, 86, 53), ("far-tip", "far-wing", 99, 148, 90, 73),
        ("head", "body", 180, 167, 23, 63),
        ("talon", "body", 158, 221, 45, 14), ("near-wing", "body", 162, 185, 88, 54),
        ("near-tip", "near-wing", 103, 160, 92, 72),
    ),
}
LABELS = {"biped":"双足人形","quadruped":"四足 Boss","flight":"飞行 Boss"}
PARTS = {
    "body":"躯干","head":"头部","far-arm":"远侧上臂／前腿","far-hand":"远侧前臂／前足",
    "near-arm":"近侧上臂／前腿","near-hand":"近侧前臂／前足","far-thigh":"远侧大腿／后腿",
    "far-shin":"远侧小腿／后足","near-thigh":"近侧大腿／后腿","near-shin":"近侧小腿／后足",
    "weapon":"武器","tail":"尾巴","far-wing":"远侧主翼","far-tip":"远侧翼尖",
    "near-wing":"近侧主翼","near-tip":"近侧翼尖","talon":"爪部",
}
# Draw order is independent of the parent hierarchy.
BACK = {"tail":0,"far-tip":1,"far-wing":2,"far-thigh":3,"far-shin":4,"far-arm":5,"far-hand":6,
        "body":10,"near-thigh":11,"near-shin":12,"head":13,"talon":14,
        "near-arm":15,"near-hand":16,"near-wing":15,"near-tip":16,"weapon":17}


def clip_keys(identifier, family, action):
    length = ACTIONS[action]
    limb = identifier in ("far-arm","far-hand","near-arm","near-hand","far-thigh","far-shin","near-thigh","near-shin")
    wing = identifier.endswith(("wing","tip"))
    near = identifier.startswith("near")
    sign = 1 if near else -1
    if family == "quadruped" and "thigh" in identifier:
        sign = -sign
    if action in ("idle","run"):
        strength = 6 if action == "idle" else 30
        if wing:
            strength = 22 if action == "idle" else 47
        points=[]
        for at, phase in ((0,0),(length//4,pi/2),(length//2,pi),(length*3//4,pi*1.5),(length-1,2*pi)):
            swing = sin(phase)
            angle = (strength*sign*swing if limb else strength*swing if wing else 3*swing)
            if "shin" in identifier or "hand" in identifier:
                angle = strength*.8*max(0, swing*sign)
            y = round((-5 if family!="flight" else -12)*abs(swing)) if identifier=="body" else 0
            points.append(dict(at=at,r=round(angle),dx=0,dy=y))
        return points
    if action == "hurt":
        impact = -26 if identifier in ("body","head") else 28 if limb or wing else 16
        return [dict(at=at,r=round(impact*t),dx=round(-12*t) if identifier=="body" else 0,dy=0)
                for at,t in ((0,0),(4,1),(10,.55),(17,-.13),(length-1,0))]
    attack = {"body":(-13,20),"head":(-7,17),"near-arm":(-68,57),"near-hand":(-31,21),
              "far-arm":(20,-38),"far-hand":(18,9),"weapon":(-68,29),"tail":(23,-26),
              "near-wing":(-57,48),"far-wing":(-44,56),"near-tip":(-26,39),"far-tip":(-25,37),
              "talon":(-36,46),"near-thigh":(19,-33),"far-thigh":(-16,32),
              "near-shin":(29,9),"far-shin":(14,12)}
    wind,hit=attack.get(identifier,(0,0))
    return [dict(at=at,r=round(angle),dx=dx if identifier=="body" else 0,dy=dy if identifier=="body" else 0)
            for at,angle,dx,dy in ((0,0,0,0),(12,wind,-9,-8),(25,hit,21,-6),(31,hit*.73,16,-3),(length-1,0,0,0))]


def default(family):
    if family not in TEMPLATES:
        raise ValueError("请选择双足、四足或飞行")
    links = {row[0]: row[2:4] for row in TEMPLATES[family]}
    pieces = []
    for slot,parent,x,y,px,py in TEMPLATES[family]:
        root_x,root_y = links.get(parent,(0,0))
        pieces.append(dict(id=slot,parent=parent,x=x-root_x,y=y-root_y,px=0,py=0,z=BACK[slot],asset=""))
    actions = {kind:dict(duration=duration,keys={part["id"]:clip_keys(part["id"],family,kind) for part in pieces},skins={})
               for kind,duration in ACTIONS.items()}
    return dict(version=1,family=family,parts=pieces,actions=actions,contact=25)


def validate(rig, assets, *, complete=True):
    if not isinstance(rig,dict) or rig.get("version")!=1 or rig.get("family") not in TEMPLATES:
        raise ValueError("分件骨架类型无效")
    template = TEMPLATES[rig["family"]]
    stride = rig.get("strideConnection")
    if stride is not None:
        if rig["family"] != "biped" or not isinstance(stride, dict) or set(stride) != {"locked"}:
            raise ValueError("上步接续适用于已有双足分件动作")
        locks = stride["locked"]
        if (not isinstance(locks,list) or any(type(n) is not int or not 0<=n<240 for n in locks)
                or locks!=sorted(set(locks))):
            raise ValueError("上步接续的锁定帧无效")
    proportions=rig.get("fieldProportions")
    if proportions is not None:
        if rig["family"]!="biped" or not isinstance(proportions,dict) or proportions.keys()!=FIELD_PROPORTION_LIMITS.keys():
            raise ValueError("战斗体态比例仅适用于完整的双足配置")
        for key,(bounds,label) in FIELD_PROPORTION_LIMITS.items():
            integer(proportions[key],*bounds,label)
    slots = [node[0] for node in template]
    if [part.get("id") for part in rig.get("parts",())] != slots:
        raise ValueError("分件列表与骨架模板不一致")

    def image(identifier):
        if not identifier and not complete:
            return
        if identifier not in assets or not assets[identifier]["file"].endswith(".png"):
            raise ValueError("骨架缺少有效的分件 PNG")

    for part,(_,parent,*__) in zip(rig["parts"],template):
        if part.get("parent") != parent:
            raise ValueError("分件的父关节不符合当前体型")
        for field in ("x","y","px","py","z"):
            integer(part.get(field),-640,640,"分件坐标")
        image(part.get("asset"))
    if set(rig.get("actions",{})) != set(ACTIONS):
        raise ValueError("骨架须包含待机、移动、攻击和受击动作")
    canvas_slots = set(slots) | {row["id"] for row in rig.get("accessoryLayers", ())}
    for action in rig["actions"].values():
        if "canvasSubpixels" in action:
            action = action.copy()
            unpack_canvas(action)
        duration=integer(action.get("duration"),12,240,"动作时长")
        for slot, keyframes in action["keys"].items():
            if slot not in slots or not 1<=len(keyframes)<=90:
                raise ValueError("关节关键帧无效")
            previous=-1
            for keyframe in keyframes:
                previous=integer(keyframe.get("at"),previous+1,duration-1,"关键帧时间")
                integer(keyframe.get("r"),-360,360,"关节旋转角度")
                for field in ("dx","dy"):
                    integer(keyframe.get(field),-320,320,"关节位移")
        for slot, identifier in action["skins"].items():
            if slot not in slots:
                raise ValueError("换图目标不是当前骨架的零件")
            image(identifier)
        for slot,pivots in action.get("pivots",{}).items():
            if slot not in action["skins"] or not isinstance(pivots,list) or len(pivots)!=2:
                raise ValueError("独立换图轴心无效")
            for value in pivots:
                integer(value,-1024,1024,"轴心位置")
        for slot,ranges in action.get("ranges",{}).items():
            if slot not in slots or not isinstance(ranges,list):
                raise ValueError("区间换图关节无效")
            previous = 0
            for item in sorted(ranges,key=lambda row:row["start"]):
                start = integer(item.get("start"),previous,duration-1,"换图开始刻")
                previous = integer(item.get("end"),start+1,duration,"换图结束刻")
                image(item.get("asset"))
                pivot = item.get("pivot")
                if not isinstance(pivot,list) or len(pivot)!=2:
                    raise ValueError("区间换图轴心无效")
                for value in pivot:
                    integer(value,-1024,1024,"轴心位置")
        for field, validate_row in (("canvasKeys", validate_canvas_key), ("canvasVacated", validate_canvas_key),
                                    ("canvasContacts", validate_contact_offset), ("groupPoseOffsets", validate_contact_offset),
                                    ("canvasLayers", validate_canvas_layer)):
            for slot, frames in action.get(field, {}).items():
                if slot not in canvas_slots or not isinstance(frames, dict):
                    raise ValueError("画布编辑引用无效")
                for at, row in frames.items():
                    if not isinstance(at, str) or not at.isascii() or not at.isdecimal() or str(int(at)) != at:
                        raise ValueError("画布编辑帧号无效")
                    integer(int(at), 0, duration-1, "画布编辑帧号")
                    validate_row(row, assets)
        for slot, spans in action.get("canvasSpans", {}).items():
            if slot not in canvas_slots or not isinstance(spans, list) or len(spans) > 32:
                raise ValueError("画布过渡区间引用无效，每个分件每个动作最多 32 段")
            peaks = set()
            for span in spans:
                if not isinstance(span, dict) or set(span)-{"peak", "from", "points"}:
                    raise ValueError("画布过渡区间格式无效")
                points = span.get("points")
                if not isinstance(points, list) or not 3 <= len(points) <= 4:
                    raise ValueError("画布过渡区间缺少零位边界或幅度关键帧")
                frames = []
                for point in points:
                    if not isinstance(point, dict) or set(point) != {"at", "r", "dx", "dy"}:
                        raise ValueError("画布过渡点格式无效")
                    frames.append(integer(point["at"], frames[-1]+1 if frames else 0, duration-1, "画布过渡帧"))
                    for axis, limit in (("r",720), ("dx",640), ("dy",640)):
                        value = point[axis]
                        if type(value) not in (int,float) or not -limit <= value <= limit:
                            raise ValueError("画布过渡幅度超界")
                peak = integer(span.get("peak"), frames[0]+1, frames[-1]-1, "画布过渡峰值帧")
                origin = span.get("from")
                if (peak not in frames or peak in peaks or
                        origin is not None and (origin not in frames[1:-1] or origin == peak)):
                    raise ValueError("画布过渡峰值或原关键帧位置无效")
                if any(points[index][axis] for index in (0,-1) for axis in ("r","dx","dy")):
                    raise ValueError("画布过渡的首尾帧须保留原动作")
                peaks.add(peak)
    integer(rig.get("contact"),8,rig["actions"]["attack"]["duration"]-10,"普通攻击命中帧")


def validate_contact_offset(row, _):
    if (not isinstance(row,list) or len(row)!=3 or
            any(type(n) not in (int,float) or not -limit<=n<=limit for n,limit in zip(row,(720,640,640)))):
        raise ValueError("接点姿势的转角或位移无效")


def validate_canvas_key(row, _):
    if not isinstance(row, dict) or set(row) != {"r", "dx", "dy"}:
        raise ValueError("画布关键帧字段无效")
    integer(row["r"], -360, 360, "关节旋转角度")
    for field in ("dx", "dy"):
        integer(row[field], -320, 320, "关节位移")


def validate_canvas_layer(row, assets):
    if not isinstance(row, dict) or set(row) != {"asset", "pivot"}:
        raise ValueError("画布换图字段无效")
    info = assets.get(row["asset"], {})
    if not info.get("file", "").endswith(".png"):
        raise ValueError("画布换图须引用有效 PNG")
    pivot = row["pivot"]
    if not isinstance(pivot, list) or len(pivot) != 2:
        raise ValueError("画布换图轴心无效")
    for value, axis in zip(pivot, ("width", "height")):
        integer(value, 0, info[axis]-1, "画布分件轴心")


SUPPORT_ROOTS = {"biped": ("far-thigh", "near-thigh"),
                 "quadruped": ("far-thigh", "near-thigh", "far-arm", "near-arm")}


def active_canvas_spans(act, slot, at):
    residual = act.get("canvasSubpixels",{}).get("canvasSpans",{}).get(slot,{})
    return [exact(span,residual.get(str(i))) for i,span in enumerate(act.get("canvasSpans", {}).get(slot, ()))
            if span["points"][0]["at"] < at < span["points"][-1]["at"]]


def local_pose(act, slot, at, base):
    row = act.get("canvasKeys", {}).get(slot, {}).get(str(at))
    if row:
        return tuple(row[key] for key in ("r", "dx", "dy"))
    row = act.get("canvasVacated", {}).get(slot, {}).get(str(at))
    original = tuple(row[key] for key in ("r", "dx", "dy")) if row else interpolate(base, at)
    spans = active_canvas_spans(act, slot, at)
    for span in spans:
        original = tuple(value+delta for value, delta in zip(original, interpolate(span["points"],at)))
    for field in ("groupPoseOffsets","canvasContacts"):
        offset = act.get(field,{}).get(slot,{}).get(str(at))
        if offset:
            offset = exact(offset,act.get("canvasSubpixels",{}).get(field,{}).get(slot,{}).get(str(at)))
            original = tuple(n+d for n,d in zip(original,offset))
    return original


def has_canvas_pose(act, slot, at):
    return (str(at) in act.get("canvasKeys", {}).get(slot, {}) or
            str(at) in act.get("groupPoseOffsets", {}).get(slot, {}) or
            str(at) in act.get("canvasContacts", {}).get(slot, {}) or
            str(at) in act.get("canvasVacated", {}).get(slot, {}) or
            bool(active_canvas_spans(act, slot, at)))


def support_parts(rig):
    result = set(SUPPORT_ROOTS.get(rig["family"], ()))
    for part in rig["parts"]:
        if part["parent"] in result:
            result.add(part["id"])
    return result


def geometry(rig, action, at, *, canvas=True):
    motion=rig["actions"].get(action, {})
    feet = SUPPORT_ROOTS.get(rig["family"], ())
    restores = geometry(rig, action, at, canvas=False) if (
        canvas and feet and has_canvas_pose(motion, "body", at)) else {}
    result={}
    for part in rig["parts"]:
        slot = part["id"]
        if restores and slot in feet and not has_canvas_pose(motion, slot, at):
            result[slot] = restores[slot]
            continue
        keys = motion.get("keys", {}).get(slot, ())
        axis = local_pose(motion, slot, at, keys) if canvas else interpolate(keys, at)
        ox,oy,rotation=result.get(part["parent"],(0.,0.,0.))
        co,si=cos(rotation),sin(rotation)
        x,y=part["x"]+axis[1],part["y"]+axis[2]
        result[slot]=(ox+co*x-si*y,oy+si*x+co*y,rotation+radians(axis[0]))
    return result


def interpolate(points, at):
    if not points:
        return (0,0,0)
    prior=points[0]
    for key in points[1:]:
        if key["at"]>=at:
            t=max(0,min(1,(at-prior["at"])/(key["at"]-prior["at"])))
            # Smooth tangent at authored keys, with continuous intermediate poses.
            eased=t*t*(3-2*t)
            return tuple(prior[field]+(key[field]-prior[field])*eased for field in ("r","dx","dy"))
        prior=key
    return tuple(prior[field] for field in ("r","dx","dy"))


def retime_contact(rig, contact):
    result=deepcopy(rig)
    action=result["actions"]["attack"]
    old=result["contact"]
    end=action["duration"]-1
    integer(contact,8,end-9,"普通攻击命中帧")
    if contact==old:
        return result
    for slot,frames in action["keys"].items():
        # Later authored pose wins if an edit compresses two points onto one frame.
        mapped={}
        for point in frames:
            at=point["at"]
            target=round(at*contact/old) if at<=old else contact+round((at-old)*(end-contact)/(end-old))
            mapped[target]=dict(point,at=target)
        action["keys"][slot]=list(mapped.values())
    result["contact"]=contact
    return result
