"""Edit UB parts while keeping the original actor timing and absolute event frames."""
from bisect import bisect_right
from copy import deepcopy
from math import cos, radians, sin

from content_runtime import integer, key
from studio_cinema_closeup import channel
from studio_cinema_gizmo import exposure_starts
from studio_reliable import revision
from studio_rig2d import pose_layers
from studio_ub import extract_shot
from ub_sequence import KEYS, events_at_frames


def effect_signature(scene):
    return [{k:v for k,v in e.items() if k!="clip"} for e in events_at_frames(scene)]


def stable_clip_id(sequence, prefix):
    used={node['id'] for track in sequence["tracks"] for node in [track,*track["clips"]]}
    name=prefix[:32]
    for i in range(len(used)+1):
        result=f"{name}-{i+1}"
        if result not in used:
            return result
    raise ValueError("无法给动作片段分配编号")


def samples(clip, begin, end):
    """Sample a sliced clip at its authored ticks so the original easing stays intact."""
    fields={axis for point in clip.get("keys",[]) for axis in point if axis in KEYS}
    defaults={"x":0,"y":0,"scale":100,"opacity":100}
    return [dict(at=frame-begin, **{axis:round(channel(clip,axis,frame,defaults.get(axis,0))) for axis in fields})
            for frame in range(begin,end)] if fields else []


def replace_shot(sequence, track, former, shots):
    before=effect_signature(sequence)
    index=track["clips"].index(former)
    track["clips"][index:index+1]=shots
    for event in sequence["events"]:
        if event.get("clip")==former["id"]:
            absolute=former["start"]+event["frame"]
            clip=next(c for c in shots if c["start"]<=absolute<c["end"])
            event.update(clip=clip["id"],frame=absolute-clip["start"])
    if effect_signature(sequence)!=before:
        raise ValueError("实际结算或音效时点发生变动，请重新检查片段")


def actor_clip(scene, track, clip):
    actor=next((r for r in scene["tracks"] if r["id"]==track and r["kind"]=="actor"),None)
    chosen=next((r for r in (actor or {}).get("clips",[]) if r["id"]==clip),None)
    if chosen is None or chosen.get("muted"):
        raise ValueError("请选择时间轴中可见的人物片段")
    if chosen["end"]-chosen["start"]>240:
        raise ValueError("当前片段超过 240 帧，请先分段")
    if any(c.get("follow")==clip for t in scene["tracks"] for c in t["clips"]):
        raise ValueError("此片段控制其他片段的相对时长，请先解除跟随绑定")
    return actor, chosen


def local_position(scene, part):
    parent=scene.get(part["parent"])
    if parent is None:
        return ((part["x"]-160)*.78,(part["y"]-320)*.78,part["angle"],78)
    dx,dy=part["x"]-parent["x"],part["y"]-parent["y"]
    angle=parent["angleRadians"]
    return (dx*cos(angle)+dy*sin(angle),dy*cos(angle)-dx*sin(angle),part["angle"]-parent["angle"],100)


def split_baked(sequence, track, clip, motion, assets):
    rig=motion.get("rig2d")
    source=motion.get("clips",{}).get(motion.get("slots",{}).get("attack"),{}).get("frames",[])
    images=clip.get("images",[])
    if (track.get("binding",{}).get("role")!="caster" or not rig or clip.get("parts")
        or [r["asset"] for r in images]!=[r["asset"] for r in source]
        or not images or images[0]["at"]!=0):
        raise ValueError("这个片段并非由当前普攻分件烘焙的同一组原画")
    offsets,_=exposure_starts(source)
    starts=[r["at"] for r in images]
    order=[p["id"] for p in [*rig["parts"],*rig.get("accessoryLayers",[])]]
    frames=[]
    for frame in range(clip["end"]-clip["start"]):
        tick=offsets[bisect_right(starts,frame)-1]
        rows={p["id"]:p for p in pose_layers(rig,"attack",tick)}
        identity=tuple((rows[p]["asset"],tuple(rows[p]["pivot"]),rows[p]["z"]) for p in order)
        frames.append((tick,rows,identity))
    bounds=[0,*[i for i in range(1,len(frames)) if frames[i][2]!=frames[i-1][2]],len(frames)]
    shots=[]
    for left,right in zip(bounds,bounds[1:]):
        at=clip["start"]+left
        identifier=clip["id"] if left==0 else stable_clip_id(sequence,f"part-{at}")
        shot=extract_shot(clip,at,clip["start"]+right,identifier,f"分件 F{at}–F{clip['start']+right-1}")
        shot.pop("asset",None)
        shot.pop("images",None)
        shot["keys"]=samples(clip,at,clip["start"]+right)
        shot["parts"]=[]
        for part_id in order:
            part=frames[left][1][part_id]
            asset=assets[part["asset"]]
            keys=[]
            for i,(_,scene,_) in enumerate(frames[left:right]):
                x,y,angle,scale=local_position(scene,scene[part_id])
                keys.append(dict(at=i,x=round(x),y=round(y),angle=round(angle),scale=scale))
            shot["parts"].append(dict(id=part_id,asset=part["asset"],parent=part["parent"],z=part["z"],
                pivotX=round(100*part["pivot"][0]/asset["width"]),pivotY=round(100*part["pivot"][1]/asset["height"]),keys=keys))
        shots.append(shot)
    replace_shot(sequence,track,clip,shots)
    return {"mode":"split","shots":[dict(id=s["id"],start=s["start"],end=s["end"],parts=len(s["parts"])) for s in shots]}


def edit_part(sequence, track, clip, body, assets):
    part_id=body.get("part")
    original=next((r for r in clip.get("parts",[]) if r["id"]==part_id),None)
    if original is None:
        raise ValueError("请选择已有分件")
    start=integer(body.get("start"),clip["start"],clip["end"]-2,"生效起点")
    peak=integer(body.get("peak"),start+1,clip["end"]-1,"动作峰值")
    end=integer(body.get("end"),peak+1,clip["end"],"生效结束边界")
    asset=body.get("asset") or original["asset"]
    new=assets.get(asset,{})
    old=assets[original["asset"]]
    if not new.get("file","").endswith(".png"):
        raise ValueError("请从素材库选择透明 PNG")
    if (new["width"],new["height"])!=(old["width"],old["height"]):
        raise ValueError(f"请先把替换图注册到同一画布 {old['width']}×{old['height']}，保留原分件轴心")
    offsets={k:integer(body.get(k,0),-limit,limit,k) for k,limit in (("x",80),("y",80),("angle",45))}
    hold=body.get("holdChildren",False)
    if type(hold) is not bool:
        raise ValueError("请选择是否固定当前分件的子关节")
    # For a pose-only edit keep the authored clip and its binding exactly.
    windows=[(clip["start"],clip["end"])] if asset==original["asset"] else [
        (a,b) for a,b in zip([clip["start"],start,end],[start,end,clip["end"]]) if a<b]
    shots=[]
    for begin,finish in windows:
        identity=clip["id"] if begin==clip["start"] else stable_clip_id(sequence,f"{part_id}-{begin}")
        cur=extract_shot(clip,begin,finish,identity,clip.get("label",clip["id"]))
        selected=next(p for p in cur["parts"] if p["id"]==part_id)
        if len(windows)==1 or start<=begin<end:
            selected["asset"]=asset
            fields={k for point in original.get("keys",[]) for k in point if k in KEYS}|offsets.keys()
            selected["keys"]=[]
            for frame in range(begin,finish):
                value={k:channel(original,k,frame-clip["start"],100 if k in ("scale","opacity") else 0) for k in fields}
                rise=(frame-start)/(peak-start) if frame<=peak else (end-frame)/(end-peak)
                t=max(0,min(1,rise))
                weight=t*t*(3-2*t)
                for k,delta in offsets.items():
                    value[k]+=delta*weight
                selected["keys"].append(dict(at=frame-begin,**{k:round(v) for k,v in value.items()}))
            if hold:
                sources={p["id"]:p for p in clip["parts"] if p.get("parent")==part_id}
                for child in (p for p in cur["parts"] if p["id"] in sources):
                    source=sources[child["id"]]
                    child["keys"]=samples(source,begin-clip["start"],finish-clip["start"])
                    if not child["keys"]:
                        child["keys"]=[dict(at=i) for i in range(finish-begin)]
                    for i,(key,pose) in enumerate(zip(child["keys"],selected["keys"])):
                        frame=begin+i-clip["start"]
                        part_at=lambda axis,default:channel(original,axis,frame,default)
                        angle=pose["angle"]-part_at("angle",0)
                        scale=part_at("scale",100)/100
                        rotate=radians(angle)
                        x=channel(source,"x",frame)-((pose["x"]-part_at("x",0))/scale)
                        y=channel(source,"y",frame)-((pose["y"]-part_at("y",0))/scale)
                        key.update(x=round(x*cos(rotate)+y*sin(rotate)),y=round(y*cos(rotate)-x*sin(rotate)),
                                   angle=round(channel(source,"angle",frame)-angle))
        shots.append(cur)
    replace_shot(sequence,track,clip,shots)
    return {"mode":"edit","window":[start,peak,end],"part":part_id,"before":original["asset"],"asset":asset,
            "offsets":offsets,"heldChildren":hold,
            "shots":[dict(id=s["id"],start=s["start"],end=s["end"],parts=len(s["parts"])) for s in shots]}


def image_asset(assets, asset):
    sprite=assets.get(asset,{})
    if not sprite.get("file","").endswith(".png"):
        raise ValueError("请选择制作稿中的透明 PNG")
    return sprite


def angle_or_attachment(sequence, track, clip, body, assets):
    """Share the same shot cut for replacement art and any added child part."""
    start=integer(body.get("start"),clip["start"],clip["end"]-2,"分件起点")
    end=integer(body.get("end"),start+2,clip["end"],"分件结束边界")
    original={part["id"]:part for part in clip.get("parts",[])}
    choices=body.get("bindings",[])
    if not isinstance(choices,list) or len(choices)>8 or any(not isinstance(v,dict) for v in choices):
        raise ValueError("一次最多为八个分件指定同一机位的原画")
    bindings={}
    for row in choices:
        part,asset=row.get("part"),row.get("asset")
        if part not in original or part in bindings:
            raise ValueError("请选择当前片段内互不重复的分件")
        prior=image_asset(assets,original[part]["asset"])
        sprite=image_asset(assets,asset)
        if (prior["width"],prior["height"])!=(sprite["width"],sprite["height"]):
            raise ValueError(f"{part} 需要 {prior['width']}×{prior['height']} 的同画布原画")
        bindings[part]=asset
    child=None
    if body.get("child") is not None:
        setup=body["child"]
        if not isinstance(setup,dict) or len(original)>=32:
            raise ValueError("此片段最多使用 32 个分件")
        name=key(setup.get("id"),"子分件 ID")
        parent=setup.get("parent")
        if name in original or parent not in original:
            raise ValueError("请选择已有父关节并使用独立的子分件 ID")
        sprite=image_asset(assets,setup.get("asset"))
        x=integer(setup.get("x"),-320,320,"相对父关节横向偏移")
        y=integer(setup.get("y"),-320,320,"相对父关节纵向偏移")
        px=integer(setup.get("pivotX"),0,sprite["width"]-1,"分件轴心横向像素")
        py=integer(setup.get("pivotY"),0,sprite["height"]-1,"分件轴心纵向像素")
        if end-start<3:
            raise ValueError("子分件至少需要起势、峰值和收势三帧")
        peak=integer(setup.get("peak"),start+1,end-2,"子分件峰值帧")
        angles=[integer(setup.get(field),-90,90,"子分件角度") for field in ("first","open","last")]
        z=integer(setup.get("z", original[parent].get("z",0)+1),-640,640,"图层顺序")
        poses={0:angles[0],peak-start:angles[1],end-start-1:angles[2]}
        child=dict(id=name,parent=parent,asset=setup["asset"],z=z,
                   pivotX=round(100*px/sprite["width"]),pivotY=round(100*py/sprite["height"]),
                   keys=[dict(at=i,x=x,y=y,angle=angle,ease="smooth") for i,angle in sorted(poses.items())])
    if not bindings and child is None:
        raise ValueError("请先选本机位的原画或一个子分件")
    prefix="linked-angle" if child is None else child["id"]
    windows=[(a,b) for a,b in zip([clip["start"],start,end],[start,end,clip["end"]]) if a<b]
    shots=[]
    for left,right in windows:
        identity=clip["id"] if left==clip["start"] else stable_clip_id(sequence,f"{prefix}-{left}")
        shot=extract_shot(clip,left,right,identity,clip.get("label",clip["id"]))
        if left==start:
            for part in shot["parts"]:
                part["asset"]=bindings.get(part["id"],part["asset"])
            if child is not None:
                shot["parts"].append(child)
        shots.append(shot)
    replace_shot(sequence,track,clip,shots)
    return dict(mode="angle",window=[start,end],bindings=bindings,child=child,
                shots=[dict(id=s["id"],start=s["start"],end=s["end"],parts=len(s["parts"])) for s in shots])


def plan(scene, motion, assets, body):
    result=deepcopy(scene)
    track,clip=actor_clip(result,body.get("track"),body.get("clip"))
    if body.get("op")=="ub-parts-split":
        details=split_baked(result,track,clip,motion,assets)
    elif body.get("op")=="ub-linked-parts":
        details=angle_or_attachment(result,track,clip,body,assets)
    else:
        details=edit_part(result,track,clip,body,assets)
    details.update(token=revision(result),protected=effect_signature(result))
    return details,result

