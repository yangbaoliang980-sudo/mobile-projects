"""Grounded advance, weight transfer and recovery for authored side-combat sprites."""

from copy import deepcopy
from io import BytesIO

from PIL import Image

from content_runtime import integer
from rig2d_rules import FOOT, SIZE
from studio_creature_bridges import as_action
from studio_rig2d import encode, put

BEATS = {
    "advance": ((0, 0), (12, 0), (43, 53), (64, 53), (91, 100), (100, 100)),
    "retreat": ((0, 100), (13, 100), (46, 47), (66, 47), (93, 0), (100, 0)),
}
STRIDE = {
    "advance": ((0, 0), (4, 0), (9, 3), (15, 6), (19, 7), (24, 5), (29, 8), (33, 0)),
    "retreat": ((0, 0), (4, 2), (9, 8), (16, 5), (20, 6), (25, 4), (30, 3), (33, 0)),
}
PLANTS = {
    # Stock templates indicate which sole contacts the ground at the midpoint hold.
    # Coordinates measured in the authoring canvas, independently refined per pose.
    "biped": {"advance": (184, {6: 188, 7: 174}), "retreat": (70, {5: 58, 6: 50})},
    "quadruped": {"advance": (226, {6: 227, 7: 240}), "retreat": (75, {5: 68, 6: 54})},
}
TRACKS = {
    "idle": "待机 · 踩实与预备",
    "run": "普攻上步 · 换承重脚",
    "retreat": "撤步 · 回防站稳",
    "attack": "普攻 · 收势",
    "ub": "UB · 收招回位",
}


def rig_key(motion, track):
    if track == "retreat":
        return motion["rig2d"]["footwork"]["retreatClip"]
    return motion["slots"][track]


def recovery(motion):
    seq = motion.get("ub_sequences", {}).get("workflow-ub", {})
    for track in seq.get("tracks", []):
        if track["id"] == "caster":
            return next((clip for clip in track["clips"] if clip["id"] == "regain" and clip.get("images")), None)
    return None


def exposures(motion, track):
    if track == "ub":
        clip = recovery(motion)
        return clip["images"], clip["end"]-clip["start"], clip["start"]
    rows, at = [], 0
    for row in motion["clips"][rig_key(motion,track)]["frames"]:
        rows.append(dict(at=at, **{k:v for k,v in row.items() if k!="ticks"}))
        at += row["ticks"]
    return rows, at, 0


def take(rows, at):
    return next(row for row in reversed(rows) if row["at"]<=at)


def picture(local, doc, asset):
    data = (local.draft.parent/"blobs"/doc["assets"][asset]["file"]).read_bytes()
    with Image.open(BytesIO(data), formats=("PNG",)) as source:
        image = source.convert("RGBA")
    if image.size != (SIZE,SIZE):
        raise ValueError("步法原画需要 320 × 320 透明画布")
    return image


def warp(source, foot_x=FOOT[0], foot_y=FOOT[1], plant_x=FOOT[0], plant_y=FOOT[1],
         shoulder_x=0, shoulder_y=0, hip_x=0, hip_y=0):
    """Shift shoulder and hip bands independently, tapering to zero at the sole."""
    bounds = source.getbbox()
    top = min(foot_y-20,bounds[1])
    shoulder = round(top+.43*(foot_y-top))
    hip = round(top+.69*(foot_y-top))
    nodes = [(0,0,0),(shoulder,shoulder_x,shoulder_y),(hip,hip_x,hip_y),(foot_y,0,0),(SIZE,0,0)]
    mesh = []
    for (y1,x1,dy1),(y2,x2,dy2) in zip(nodes,nodes[1:]):
        if y2+dy2 <= y1+dy1:
            raise ValueError("肩胯位移超出这一帧的可变形范围")
        mesh.append(((0,y1+dy1,SIZE,y2+dy2),(-x1,y1,-x2,y2,SIZE-x2,y2,SIZE-x1,y1)))
    pose = source.transform(source.size,Image.Transform.MESH,mesh,Image.Resampling.BICUBIC)
    frame = Image.new("RGBA",source.size)
    frame.alpha_composite(pose,(plant_x-foot_x,plant_y-foot_y))
    return frame


def put_pose(local, doc, asset, name, **offsets):
    result = warp(picture(local,doc,asset),**offsets)
    return put(local,doc,name+".png",encode(result),result.size)


def action_with(poses, length):
    return dict(frames=as_action(poses,length))


def setup(workshop, local, meta, doc, state):
    motion = doc.get("motion",{}).get(meta["owner"],{})
    if motion.get("slots",{}).get("idle")!="side-idle":
        raise ValueError("先绑定侧身模板的待机、移动和受击")
    if motion["rig2d"].get("footwork"):
        raise ValueError("已启用步法模板。可打开时间轴逐帧调整")
    deck = state.get("cards",{}).get("locomotion",{})
    if len(deck)!=12 or any(not card.get("approved") for card in deck.values()):
        raise ValueError("侧身全身表需要确认全部 12 张姿势")
    family = motion["rig2d"]["family"]
    path = {name:[dict(at=at,travel=travel) for at,travel in frames] for name,frames in BEATS.items()}
    path["retreatClip"]="footwork-retreat"
    motion["rig2d"]["footwork"]=path
    motion["rig2d"]["returnToGuard"]=True
    guard = deck["0"]["asset"]
    for name,shots in STRIDE.items():
        poses=[]
        plant, markers = PLANTS[family][name]
        for at,slot in shots:
            asset=deck[str(slot)]["asset"]
            if slot in markers:
                asset=put_pose(local,doc,asset,f"{name} 支撑 F{at}",foot_x=markers[slot],plant_x=plant,
                               shoulder_x=3 if name=="advance" else -3,hip_x=2 if name=="advance" else -2)
            poses.append(dict(at=at,asset=asset,pivotX=FOOT[0],pivotY=FOOT[1]))
        key = motion["slots"]["run"] if name=="advance" else path["retreatClip"]
        motion["clips"][key]=action_with(poses,36)
    idle=[dict(at=0,asset=guard),dict(at=18,asset=put_pose(local,doc,guard,"待机缓沉",shoulder_y=2,hip_y=1)),
          dict(at=38,asset=put_pose(local,doc,guard,"待机回稳",shoulder_y=1)),dict(at=56,asset=guard)]
    for row in idle:
        row.update(pivotX=FOOT[0],pivotY=FOOT[1])
    motion["clips"][motion["slots"]["idle"]]=action_with(idle,72)
    attack=motion["clips"][motion["slots"]["attack"]]
    contact=motion.get("cinemaContact",motion["rig2d"]["contact"])
    rows,length,_=exposures(motion,"attack")
    for when in (min(length-4,contact+10),length-4):
        if any(row["at"]==when for row in rows):
            continue
        prior=take(rows,when)
        asset=put_pose(local,doc,prior["asset"],f"普攻收势 F{when}",shoulder_x=-3,hip_x=-1)
        rows.append(dict(prior,at=when,asset=asset));rows.sort(key=lambda row:row["at"])
    attack.update(action_with(rows,length))
    finish=recovery(motion)
    if finish:
        from studio_bridge_seams import channel
        duration=finish["end"]-finish["start"]
        for at in (8,14,26,34):
            if at>=duration-1 or any(row["at"]==at for row in finish["images"]):
                continue
            prior=take(finish["images"],at)
            asset=put_pose(local,doc,prior["asset"],f"UB 收势 F{at}",shoulder_x=-5 if at<20 else -2,hip_x=-2)
            finish["images"].append(dict(at=at,asset=asset));finish["images"].sort(key=lambda row:row["at"])
        # Preserve the cinematic bookends and camera. Give the returning actor
        # distinct braking and weight-transfer beats along the authored path.
        prior=deepcopy(finish)
        keys=finish["keys"]
        last=keys[-1]["at"]
        hold_at=min(last-7,max(12,round(last*.6)))
        if hold_at>8:
            keys[:]=[k for k in keys if not hold_at<=k["at"]<=hold_at+4]
            position={field:round(channel(prior,field,hold_at,default)) for field,default in
                      (("x",600),("y",276),("scale",100),("opacity",100))}
            keys.extend(dict(at=at,ease="smooth",**position) for at in (hold_at,hold_at+4))
            keys.sort(key=lambda item:item["at"])


def view(motion, track, at):
    tracks={key:label for key,label in TRACKS.items() if key!="ub" or recovery(motion)}
    rows,length,start=exposures(motion,track)
    at=integer(at,0,length-1,"当前帧")
    protected=(track=="attack" and at<=motion.get("cinemaContact",motion["rig2d"]["contact"]) or
               track=="ub" and at in (0,length-1))
    return dict(tracks=tracks,at=at,length=length,start=start,protected=protected,
                previous=take(rows,max(0,at-1))["asset"],asset=take(rows,at)["asset"],
                following=take(rows,min(length-1,at+1))["asset"])


def edit(workshop, local, meta, doc, params):
    motion=doc["motion"][meta["owner"]]
    track=params["track"]
    rows,length,_=exposures(motion,track)
    at=integer(params["at"],0,length-1,"编辑帧")
    current=view(motion,track,at)
    if current["protected"]:
        raise ValueError("此帧用于攻击结算或回场接缝。请选择旁边的过渡帧")
    coordinates={k:integer(params[k],v[0],v[1],k) for k,v in {
        "foot_x":(28,292),"foot_y":(230,302),"plant_x":(28,292),"plant_y":(230,302),
        "shoulder_x":(-12,12),"shoulder_y":(-7,7),"hip_x":(-10,10),"hip_y":(-6,6),
    }.items()}
    if abs(coordinates["foot_x"]-coordinates["plant_x"])>40 or abs(coordinates["foot_y"]-coordinates["plant_y"])>24:
        raise ValueError("支撑点偏移过大。先检查左右脚和地面基准")
    prior=take(rows,at)
    result=warp(picture(local,doc,prior["asset"]),**coordinates)
    if params["op"]=="footwork-preview":
        from base64 import b64encode
        return {"png":b64encode(encode(result)).decode()}
    asset=put(local,doc,f"{TRACKS[track]} {at}.png",encode(result),result.size)
    keyed={row["at"]:row for row in rows}
    if at+1<length and at+1 not in keyed:
        keyed[at+1]=dict(take(rows,at+1),at=at+1)
    keyed[at]=dict(prior,at=at,asset=asset)
    updated=[keyed[t] for t in sorted(keyed)]
    if track=="ub":
        recovery(motion)["images"]=updated
    else:
        motion["clips"][rig_key(motion,track)]=action_with(updated,length)
    return None
