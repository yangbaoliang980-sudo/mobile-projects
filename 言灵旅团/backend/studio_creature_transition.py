"""Editable joint-area poses between locked, original battle drawings."""

from base64 import b64encode
from copy import deepcopy
from math import cos, radians, sin

from PIL import Image

from content_runtime import integer
from rig2d_rules import SIZE
from studio_creature_bridges import put_poses, timeline
from studio_footwork import picture, take
from studio_reliable import revision
from studio_rig2d import encode, put
from ub_sequence import validate


# (horizontal and vertical position on the opaque silhouette, horizontal and
# vertical influence, UI label). Source art and these handles face right.
HANDLES = {
    "biped": {
        "head": (.40, .23, .28, .28, "头与视线"),
        "shoulder": (.45, .48, .38, .29, "胸肩转向"),
        "hip": (.40, .69, .38, .25, "胯部换重"),
        "weapon": (.73, .51, .67, .27, "双手与枪杆"),
    },
    "quadruped": {
        "head": (.82, .59, .32, .34, "颈根与头部"),
        "shoulder": (.65, .60, .35, .35, "胸肩承重"),
        "hip": (.35, .70, .32, .30, "后胯推送"),
        "jaw": (.91, .70, .24, .24, "下颌张合"),
    },
}

GATHER = "workflow-ub/caster/gather"
RECOVERY = "workflow-ub/caster/regain"
STRIKE = "workflow-ub/caster/strike-"

# Local frames, their existing source drawing, and original joint-area poses.
# Rigid support pixels and all existing authored keys remain untouched.
PRESETS = {
    "biped": {
        "attack": [(6, 5, {"shoulder": (2, 5, -5), "hip": (-3, 3, 0)}),
                   (10, 8, {"head": (1, 0, -7), "shoulder": (5, 2, -8), "weapon": (1, 2, -5)}),
                   (15, 12, {"shoulder": (6, -1, -7), "hip": (2, 1, 0), "weapon": (6, 0, -7)}),
                   (19, 17, {"shoulder": (7, -1, -3), "weapon": (6, 1, 4)}),
                   (23, 21, {"shoulder": (4, 0, -3), "weapon": (7, 0, 2)}),
                   (33, 30, {"shoulder": (-4, 3, 6), "weapon": (-5, -3, -5)}),
                   (38, 35, {"hip": (-4, 2, 0), "weapon": (-6, -3, -5)})],
        GATHER: [(10, 0, {"hip": (-5, 3, 0), "shoulder": (-7, 3, 8), "weapon": (-5, 5, -4)}),
                 (18, 26, {"hip": (-4, 4, -3), "shoulder": (-4, 3, 5)}),
                 (33, 26, {"hip": (-8, 3, -4), "shoulder": (0, 5, -10), "head": (1, 1, -9)}),
                 (43, 52, {"hip": (-5, 3, 0), "shoulder": (2, 3, -11), "weapon": (0, 5, -6)}),
                 (61, 52, {"head": (3, 0, -9), "shoulder": (7, 3, -13), "weapon": (5, 3, -10)}),
                 (70, 77, {"shoulder": (6, 1, -8), "hip": (0, 2, 3)}),
                 (83, 77, {"shoulder": (9, 1, -9), "hip": (4, 2, 2), "weapon": (5, 0, -7)}),
                 (94, 103, {"shoulder": (-4, 2, 6), "weapon": (-4, 3, -4)})],
        STRIKE+"1": [(7, 0, {"shoulder": (3, 3, -8), "weapon": (5, 2, -7)}),
                      (19, 13, {"shoulder": (8, 0, -4), "weapon": (9, -1, 3)}),
                      (24, 26, {"weapon": (-6, 1, -3)}),
                      (31, 29, {"hip": (-3, 2, 0), "weapon": (-5, -2, -4)})],
        STRIKE+"2": [(3, 2, {"shoulder": (-4, 4, 8), "weapon": (-6, -4, -7)}),
                      (7, 5, {"shoulder": (4, -2, -8), "weapon": (4, -7, -11)}),
                      (12, 14, {"shoulder": (5, 0, 6), "weapon": (5, 2, 8)})],
        STRIKE+"3": [(5, 3, {"hip": (-5, 4, 0), "weapon": (-6, 5, 6)}),
                      (11, 12, {"shoulder": (-4, 1, 2), "weapon": (-8, 4, 5)}),
                      (18, 12, {"hip": (4, 3, 2), "weapon": (7, 1, 3)}),
                      (27, 22, {"shoulder": (2, 3, 5), "weapon": (-4, -2, -9)})],
        RECOVERY: [(4, 0, {"shoulder": (2, 4, 3), "hip": (2, 2, 0), "weapon": (-7, -6, -9)}),
                   (17, 14, {"shoulder": (-7, 2, 9), "hip": (-4, 2, 0), "weapon": (-9, -4, -11)}),
                   (30, 26, {"hip": (-5, 4, -2), "weapon": (-6, -3, -6)}),
                   (40, 45, {"hip": (-3, 3, 0), "weapon": (-2, -3, -5)}),
                   (51, 56, {"shoulder": (-4, 2, -3), "hip": (-2, 2, 0)})],
    },
    "quadruped": {
        "attack": [(7, 5, {"shoulder": (2, 6, 5), "hip": (-4, 3, 0)}),
                   (11, 9, {"shoulder": (4, 8, 5), "head": (-4, 3, 5)}),
                   (15, 13, {"hip": (-4, 4, 0), "head": (4, 4, -6)}),
                   (19, 17, {"head": (7, -3, -9), "jaw": (1, 3, 9)}),
                   (23, 21, {"head": (8, -5, -6), "jaw": (5, 6, 12)}),
                   (28, 30, {"head": (-5, 1, 4), "jaw": (-1, 1, -5)}),
                   (33, 35, {"shoulder": (4, 4, 3), "jaw": (1, 4, 8)}),
                   (43, 40, {"head": (-5, 2, 6), "hip": (-3, 4, 0)})],
        GATHER: [(9, 0, {"hip": (-4, 3, 0), "shoulder": (-4, 8, 4), "head": (-5, 6, 7)}),
                 (19, 26, {"shoulder": (-5, 8, 3), "head": (-6, 5, 6)}),
                 (35, 26, {"shoulder": (3, 12, 7), "hip": (-6, 3, -3), "head": (-4, 6, 10)}),
                 (45, 52, {"shoulder": (5, 9, 6), "hip": (-5, 3, 0), "head": (-3, 4, 4)}),
                 (60, 52, {"shoulder": (7, 7, 6), "head": (7, 4, -10), "hip": (-5, 1, 2)}),
                 (70, 77, {"shoulder": (-3, 6, 3), "head": (-1, 3, 7), "jaw": (2, 5, 9)}),
                 (84, 77, {"shoulder": (6, 5, 3), "head": (6, -2, -8), "jaw": (3, 6, 11)}),
                 (94, 103, {"shoulder": (-5, 4, 4), "head": (-6, 2, 6), "jaw": (-1, 3, 6)})],
        STRIKE+"1": [(3, 0, {"head": (-5, -4, -5), "shoulder": (0, 3, 3)}),
                      (8, 5, {"head": (4, -5, -11), "jaw": (2, 6, 10)}),
                      (13, 11, {"head": (7, -4, -10), "jaw": (3, 8, 13)}),
                      (20, 16, {"hip": (4, 4, 0), "shoulder": (4, 5, 5), "jaw": (2, 5, 10)}),
                      (30, 40, {"head": (1, 4, 9), "shoulder": (4, 7, 6)})],
        STRIKE+"2": [(2, 0, {"head": (-7, 6, 10), "shoulder": (-3, 8, 4)}),
                      (8, 6, {"head": (6, -4, -10), "jaw": (2, 6, 11)}),
                      (12, 13, {"head": (-3, -4, -9), "jaw": (3, 6, 12)}),
                      (15, 16, {"head": (-4, 1, -2), "jaw": (-1, 3, 6)}),
                      (20, 16, {"head": (6, -2, -7), "jaw": (4, 6, 10)}),
                      (30, 52, {"head": (3, -2, -6), "jaw": (2, 3, 7)}),
                      (41, 52, {"shoulder": (2, 6, 4), "head": (-5, 3, 7)})],
        RECOVERY: [(4, 0, {"head": (-4, 5, 8), "shoulder": (4, 8, 4)}),
                   (11, 8, {"head": (-6, 4, 7), "shoulder": (-4, 5, 4), "hip": (2, 3, 0)}),
                   (16, 14, {"hip": (-5, 4, -3), "shoulder": (-6, 3, 2)}),
                   (22, 18, {"head": (-2, 3, 6), "hip": (-3, 4, 0)}),
                   (30, 26, {"shoulder": (-3, 3, 3), "head": (-3, 1, 4)}),
                   (36, 37, {"hip": (2, 2, 0), "head": (-1, 2, 4)})],
    },
}


def part_warp(source, family, offsets):
    box = source.getchannel("A").getbbox()
    if not box:
        raise ValueError("当前姿势是空白图片")
    left, top, right, bottom = box
    width, height = right-left, bottom-top
    joints = []
    for part, (dx, dy, angle) in offsets.items():
        x, y, rx, ry, _ = HANDLES[family][part]
        joints.append((left+width*x, top+height*y, max(16, width*rx), max(16, height*ry),
                       dx, dy, cos(radians(angle)), sin(radians(angle))))

    def inverse(x, y):
        ground = min(1, max(0, (bottom-9-y)/max(12, height*.16)))
        shift_x, shift_y = 0, 0
        for px, py, rx, ry, dx, dy, c, s in joints:
            u, v = x-px, y-py
            weight = max(0, 1-(u/rx)**2-(v/ry)**2)**2*ground
            shift_x += weight*(dx+(c-1)*u-s*v)
            shift_y += weight*(dy+s*u+(c-1)*v)
        return x-shift_x, y-shift_y

    grid = list(range(0, SIZE, 8)) + [SIZE]
    points = {(x,y):inverse(x,y) for x in grid for y in grid}
    quads = []
    for y1, y2 in zip(grid, grid[1:]):
        for x1, x2 in zip(grid, grid[1:]):
            corners = ((x1,y1),(x1,y2),(x2,y2),(x2,y1))
            quads.append(((x1,y1,x2,y2), tuple(k for point in corners for k in points[point])))
    return source.transform(source.size, Image.Transform.MESH, quads, Image.Resampling.BICUBIC)


def editable(section, at):
    return 0 < at < section["duration"]-1 and all(
        mark["frame"] != section["start"]+at for mark in section["marks"])


def apply_presets(local, doc, motion, family, state):
    frames = state.setdefault("transitionFrames", {})
    count = 0
    for key, settings in PRESETS[family].items():
        section = timeline(motion, key)
        points = {row["at"]:row for row in section["poses"]}
        track = frames.setdefault(key, {})
        for at, origin, offsets in settings:
            if at in points or origin not in points or not editable(section, at):
                continue
            base = points[origin]["asset"]
            result = part_warp(picture(local, doc, base), family, offsets)
            asset = put(local, doc, f"转身换重 {key.split('/')[-1]} F{section['start']+at}.png",
                        encode(result), result.size)
            track[str(at)] = dict(base=base, controls=offsets, asset=asset)
            points[at] = dict(points[origin], at=at, asset=asset)
            count += 1
        put_poses(motion,key,[points[at] for at in sorted(points)],section["duration"])
    validate(motion["ub_sequences"]["workflow-ub"],doc["assets"])
    return count


def frame_view(motion, family, state, key, at):
    section=timeline(motion,key)
    at=integer(at,0,section["duration"]-1,"动作帧")
    shown=take(section["poses"],at)
    saved=state.get("transitionFrames",{}).get(key,{})
    record=saved.get(str(at),{})
    if record.get("asset")!=shown["asset"]:
        record={}
    return dict(at=at,start=section["start"],length=section["duration"],protected=not editable(section,at),
                asset=shown["asset"], base=record.get("base",shown["asset"]), controls=record.get("controls", {}),
                frames=sorted(int(k) for k,row in saved.items()
                              if int(k)<section["duration"] and take(section["poses"],int(k))["asset"]==row["asset"]),
                parts={k:value[-1] for k,value in HANDLES[family].items()},
                neighbors=[take(section["poses"],k)["asset"] for k in (max(0,at-1),min(section["duration"]-1,at+1))],
                stamp=revision(section["poses"]))


def edit(local,doc,motion,family,state,body):
    key=body["key"]
    info=frame_view(motion,family,state,key,body["at"])
    if info["protected"]:
        raise ValueError("起止帧和命中帧保持锁定，请选其中一帧过渡")
    if info["stamp"]!=body["stamp"]:
        raise ValueError("当前轨道有新修改，请重新打开这一帧")
    offsets={}
    for name,record in body.get("controls",{}).items():
        if name not in HANDLES[family] or not isinstance(record,list) or len(record)!=3:
            raise ValueError("请选择本角色支持的部位")
        offsets[name]=[integer(v,-limit,limit,HANDLES[family][name][-1])
                       for v,limit in zip(record,(18,16,22))]
    local_frame=info["at"]
    replacement=body.get("asset")
    if replacement:
        result=picture(local,doc,replacement)
        low,high=result.getchannel("A").getextrema()
        if low or not high:
            raise ValueError("请选带透明背景且有可见小人的 PNG")
    else:
        result=part_warp(picture(local,doc,info["base"]),family,offsets)
    data=encode(result)
    token=revision([info["stamp"],key,local_frame,info["base"],offsets,replacement])
    if body["op"]=="transition-preview":
        return dict(png=b64encode(data).decode(),token=token)
    if body.get("token")!=token:
        raise ValueError("请先核对这一帧的前后预览")
    asset=replacement or put(local,doc,f"过渡 F{info['at']+info['start']}.png",data,result.size)
    section=timeline(motion,key)
    points={row["at"]:row for row in section["poses"]}
    if local_frame+1 not in points:
        points[local_frame+1]=dict(take(section["poses"],local_frame+1),at=local_frame+1)
    points[local_frame]=dict(take(section["poses"],local_frame),at=local_frame,asset=asset)
    put_poses(motion,key,[points[at] for at in sorted(points)],section["duration"])
    if key!= "attack":
        validate(motion["ub_sequences"][key.split("/")[0]],doc["assets"])
    state.setdefault("transitionFrames",{}).setdefault(key,{})[str(local_frame)]=dict(
        base=replacement or info["base"],controls={} if replacement else offsets,asset=asset)
