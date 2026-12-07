"""Fit the visible head into a close-up while retaining all action and hit timings."""
from copy import deepcopy
from functools import lru_cache
from math import ceil, cos, sin

import numpy as np
from PIL import Image

from content_runtime import integer
from studio_cinema_closeup import camera
from studio_field_link import shot_layers
from studio_reliable import revision
from ub_sequence import events_at_frames

TRACKS = ("workbench-art-continuity", "workbench-closeup")


def plan(local, assets, scene, request):
    margin = integer(request.get("margin",32),16,64,"头顶留白")
    revised = deepcopy(scene)
    lanes = revised["tracks"]
    camera_track = next((t for t in reversed(lanes) if t["id"] in TRACKS),None)
    actor = next((t for t in lanes if t.get("binding",{}).get("role")=="caster"),None)
    if not camera_track or not actor:
        raise ValueError("先为分件角色建立近景取景段")
    identifier = request.get("clip")
    clip = next((c for c in camera_track["clips"] if c["id"]==identifier),None)
    if not clip:
        raise ValueError("请选择现有的近景取景段")
    start,end = clip["start"],clip["end"]
    if not 8<=end-start<=240:
        raise ValueError("这一步支持 8–240 帧的近景")
    next_hits = [row["frame"] for row in events_at_frames(scene) if row["kind"]=="damage"]
    if any(start<=at<end for at in next_hits):
        raise ValueError("请选择命中前的近景。接触镜头会沿用已确认的取景")

    @lru_cache(maxsize=24)
    def outline(asset):
        with Image.open(local.draft.parent/"blobs"/assets[asset]["file"]) as source:
            alpha=np.asarray(source.convert("RGBA").getchannel("A"))
        y,x=np.where(alpha>=128)
        return x,y,alpha.shape[1],alpha.shape[0]

    projected={}
    lifts={}
    for at in range(start,end):
        part_clip,bones,alphas = shot_layers(actor,lanes,at)
        elevations=[]
        for part in part_clip["parts"]:
            key = part["id"]
            if not part.get("asset") or alphas[key] < .15 or not key.startswith(("head","look-")):
                continue
            x,y,w,h = outline(part["asset"])
            if len(x):
                dx=x-w*part.get("pivotX",50)/100
                dy=y-h*part.get("pivotY",50)/100
                _,cy,angle,scale = bones[key]
                elevations.append(cy+float(np.min(dx*sin(angle)+dy*cos(angle)))*scale)
        if not elevations:
            raise ValueError(f"F{at} 缺少可见头部原画，请先绑定相应角度")
        projected[at]=min(elevations)
        zoom=camera(lanes,at)["scale"]/100
        lifts[at]=max(0.,(margin-projected[at])/zoom)

    # Reach the required margin before the head would clip. Limit the change in
    # camera speed across the portrait-to-battle move and meet the original ends.
    max_step=4
    offset={at:ceil(max(0.,max(value-max_step*abs(t-at) for t,value in lifts.items())))
            for at in lifts}
    if offset[start] or offset[end-1]:
        raise ValueError("镜头首尾也需要补留白，请先扩大近景接续区间")
    keys=[]
    test=[]
    for at in range(start,end):
        original = camera(lanes,at)
        # Preserve sparse interpolation if only y changes. A y-only key has no
        # effect on any existing zoom, horizontal movement or camera strength.
        test.append(dict(frame=at, before=round(projected[at]), after=round(projected[at]+offset[at]*original["scale"]/100)))
        keys.append(round(original["y"])-offset[at])
    specific={key["at"]:{k:v for k,v in key.items() if k!="y"} for key in clip["keys"]}
    for at,value in enumerate(keys):
        specific.setdefault(at,dict(at=at))["y"]=value
    clip["keys"]=[specific[k] for k in sorted(specific) if len(specific[k])>1]
    if len(clip["keys"])>240:
        raise ValueError("近景的镜头关键帧超出当前可保存长度")
    if events_at_frames(scene)!=events_at_frames(revised):
        raise ValueError("取景包含了已绑定的事件变动")
    subjects=sorted({start,(start+end)//2,end-1,
                     min(projected,key=projected.get)})
    preview=[row for row in test if row["frame"] in subjects]
    return dict(token=revision(revised),frames=preview,margin=margin,window=[start,end-1],
                oldMinimum=min(row["before"] for row in test),newMinimum=min(row["after"] for row in test)),revised
