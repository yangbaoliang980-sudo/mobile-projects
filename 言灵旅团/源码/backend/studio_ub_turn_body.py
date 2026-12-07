"""Author a UB torso turn while keeping the distal joints on their existing paths."""
from copy import deepcopy
from base64 import b64encode
from math import atan2, cos, degrees, hypot, radians, sin

from PIL import Image

from content_runtime import integer
from studio_cinema_closeup import active, channel
from studio_cinema_parts import effect_signature
from studio_reliable import revision
from studio_rig2d import encode


LIMBS = (("near-arm", "near-hand"), ("far-arm", "far-hand"),
         ("near-thigh", "near-shin"), ("far-thigh", "far-shin"))
DEFAULTS = dict(x=0, y=0, angle=0, scale=100, opacity=100)
IDENTITY = (0., 0., 0., 1.)


def applied(pose, parent=IDENTITY):
    x, y, angle, scale = parent
    cs, sn = cos(angle)*scale, sin(angle)*scale
    return (x+pose["x"]*cs-pose["y"]*sn, y+pose["x"]*sn+pose["y"]*cs,
            angle+radians(pose["angle"]), scale*pose["scale"]/100)


def local(pose, parent):
    x, y, angle, scale = parent
    dx, dy = (pose[0]-x)/scale, (pose[1]-y)/scale
    cs, sn = cos(angle), sin(angle)
    error = pose[2]-angle
    return dict(x=dx*cs+dy*sn, y=dy*cs-dx*sn,
                angle=degrees(atan2(sin(error),cos(error))), scale=pose[3]/scale*100)


def local_sample(parts, tick):
    return {p["id"]:{axis:channel(p,axis,tick,default) for axis,default in DEFAULTS.items()} for p in parts}


def world_sample(parts, poses, root=IDENTITY):
    tree={}
    for part in parts:
        tree[part["id"]]=applied(poses[part["id"]],tree.get(part.get("parent"),root))
    return tree


def ramp(start, peak, end, frame):
    u=(frame-start)/(peak-start) if frame<=peak else (end-frame)/(end-peak)
    u=max(0,min(1,u))
    return u*u*(3-2*u)


def fit_limbs(parts, poses, changed, hip):
    original=world_sample(parts,poses)
    hips={"near-thigh":-1,"far-thigh":1}
    scales=[]
    shifts=[]
    body=applied(changed["body"])
    for upper,lower in LIMBS:
        u,v=original[upper],original[lower]
        delta=hip*hips.get(upper,0)
        changed[upper]["x"]+=delta
        now=applied(changed[upper],body)
        old_x,old_y=v[0]-u[0],v[1]-u[1]
        new_x,new_y=v[0]-now[0],v[1]-now[1]
        old_length=hypot(old_x,old_y)
        new_length=hypot(new_x,new_y)
        if min(old_length,new_length)<.1:
            raise ValueError("当前分件的两个关节重合，请先修正基础骨架")
        ratio=max(.89,min(1.11,new_length/old_length))
        correction=new_length-old_length*ratio
        if abs(correction)>3.2:
            raise ValueError(f"{upper} 需要移动 {abs(correction):.1f}px 才能保持接点，请减小转体幅度")
        angle=u[2]+atan2(new_y,new_x)-atan2(old_y,old_x)
        locked_upper=(now[0]+new_x/new_length*correction,now[1]+new_y/new_length*correction,angle,u[3]*ratio)
        changed[upper].update(local(locked_upper,body))
        changed[lower].update(local(v,locked_upper))
        scales.append(ratio)
        shifts.append(abs(correction))
    return scales,shifts


def author_clip(clip, config, anchors):
    parts=clip.get("parts",[])
    by_id={part["id"]:part for part in parts}
    if len(parts)>32 or clip["end"]-clip["start"]>240:
        raise ValueError("分件数量或片段长度超出工作台范围")
    if "body" not in by_id or by_id["body"].get("parent") or any(
        a not in by_id or b not in by_id or by_id[a].get("parent")!="body" or by_id[b].get("parent")!=a
        for a,b in LIMBS):
        raise ValueError("请选使用躯干、双臂和双腿的分件片段。逐帧原画可先从同一骨架拆出")
    touched={"body",*(part for pair in LIMBS for part in pair)}
    keys={slot:[] for slot in touched}
    deviations={slot:0. for slot in anchors if slot in by_id}
    stretch=[]
    shifts=[]
    for tick in range(clip["end"]-clip["start"]):
        frame=clip["start"]+tick
        poses=local_sample(parts,tick)
        next_pose=deepcopy(poses)
        amplitude=ramp(config["start"],config["peak"],config["end"],frame)
        hips=ramp(config["start"],config["hipPeak"],config["end"],frame)*config["hips"]
        body=next_pose["body"]
        for field in ("x","y","angle"):
            body[field]+=config[field]*amplitude
        if amplitude or hips:
            ratios,corrections=fit_limbs(parts,poses,next_pose,hips)
            stretch+=ratios
            shifts+=corrections
        for name in touched:
            next_pose[name]={axis:round(value) for axis,value in next_pose[name].items()}
            keys[name].append(dict(at=tick,**next_pose[name]))
        source=world_sample(parts,poses)
        target=world_sample(parts,next_pose)
        for name in deviations:
            x,y,_,_=source[name]
            deviations[name]=max(deviations[name],hypot(x-target[name][0],y-target[name][1]))
    for part,curve in keys.items():
        by_id[part]["keys"]=curve
    return deviations,stretch,shifts


def plan(scene, body):
    sequence=deepcopy(scene)
    actor=next((t for t in sequence["tracks"] if t["id"]==body.get("track") and t["kind"]=="actor"),None)
    if actor is None:
        raise ValueError("请选择已分层的施放者轨道")
    last=scene["duration"]-1
    start=integer(body.get("start"),0,last-3,"转体起点")
    end=integer(body.get("end"),start+3,min(last,start+200),"转体结束帧")
    peak=integer(body.get("peak"),start+1,end-1,"肩线峰值")
    hip_peak=integer(body.get("hipPeak"),start+1,end-1,"腰胯峰值")
    figures=dict(start=start,peak=peak,hipPeak=hip_peak,end=end,
                 **{axis:integer(body.get(axis,0),-bound,bound,axis) for axis,bound in
                    (("x",12),("y",12),("angle",20),("hips",10))})
    if not any(figures[k] for k in ("x","y","angle","hips")):
        raise ValueError("至少调整一项倾角、位移或腰胯偏移")
    clips=[c for c in actor["clips"] if c["start"]<=end and c["end"]>start and not c.get("muted")]
    if (not clips or clips[0]["start"]>start or clips[-1]["end"]<=end
        or any(left["end"]!=right["start"] for left,right in zip(clips,clips[1:]))):
        raise ValueError("请选择同一演员连续播放的片段")
    before=effect_signature(sequence)
    anchors=[limb[1] for limb in LIMBS]+["weapon"]
    deviation={}
    stretch=[]
    shifts=[]
    for clip in clips:
        delta,ratios,corrections=author_clip(clip,figures,anchors)
        for key,value in delta.items():
            deviation[key]=max(deviation.get(key,0),value)
        stretch.extend(ratios)
        shifts.extend(corrections)
    if max(deviation.values(),default=0)>3:
        raise ValueError("这次转体会让握点或支撑点超出 3 像素，请缩小倾角或胯部位移")
    if effect_signature(sequence)!=before:
        raise ValueError("时间轴的结算或音效出现变化")
    return dict(token=revision(sequence),window=figures,clips=[{"id":c["id"],"start":c["start"],"end":c["end"]} for c in clips],
                maximum={key:round(value,2) for key,value in deviation.items()},
                limbScale=[round(x,3) for x in (min(stretch,default=1),max(stretch,default=1))],
                jointCorrection=round(max(shifts,default=0),2),protected=before), sequence


def preview(local_studio, assets, track_id, before, after, samples):
    actors=[next(t for t in scene["tracks"] if t["id"]==track_id) for scene in (before,after)]
    stored={}
    frames=[]
    for frame in sorted(set(samples)):
        views=[]
        for track in actors:
            clip=active(track,frame)
            parts=clip["parts"]
            poses=local_sample(parts,frame-clip["start"])
            world=world_sample(parts,poses)
            alpha={}
            for part in parts:
                name=part["id"]
                alpha[name]=poses[name]["opacity"]/100*alpha.get(part.get("parent"),1)
            image=Image.new("RGBA",(360,300))
            for part in sorted(parts,key=lambda p:p.get("z",0)):
                if not part.get("asset"):
                    continue
                name=part["id"]
                if part["asset"] not in stored:
                    asset=assets[part["asset"]]
                    with Image.open(local_studio.draft.parent/"blobs"/asset["file"]) as source:
                        stored[part["asset"]]=source.convert("RGBA")
                texture=stored[part["asset"]]
                x,y,angle,scale=world[name]
                x+=180;y+=265
                px=texture.width*part.get("pivotX",50)/100
                py=texture.height*part.get("pivotY",50)/100
                c,s=cos(angle)/scale,sin(angle)/scale
                stamp=texture.transform(image.size,Image.Transform.AFFINE,(c,s,px-c*x-s*y,-s,c,py+s*x-c*y),
                                        Image.Resampling.BICUBIC)
                if alpha[name]!=1:
                    stamp.putalpha(stamp.getchannel("A").point(lambda p:round(p*alpha[name])))
                image.alpha_composite(stamp)
            views.append(b64encode(encode(image)).decode())
        frames.append(dict(frame=frame, before=views[0], after=views[1]))
    return frames

