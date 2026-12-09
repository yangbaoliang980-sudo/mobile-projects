"""Keep a costume or weapon layer's shape and add independent follow-through to UB authoring."""
from base64 import b64encode
from copy import deepcopy
from math import atan2, cos, degrees, sin

from PIL import Image, ImageChops, ImageDraw

from content_runtime import integer, key
from studio_cinema_closeup import active, channel
from studio_cinema_parts import effect_signature
from studio_reliable import revision
from studio_rig2d import encode, put
from studio_ub_turn_body import applied, local_sample, world_sample


BODY_POINTS={"body","head","near-hand","far-hand","near-shin","far-shin","weapon","jaw",
             "fore-near-hoof","fore-far-hoof","hind-near-hoof","hind-far-hoof"}


def coordinates(value, image):
    if not isinstance(value,list) or len(value)!=2:
        raise ValueError("请从原图上选择像素坐标")
    return [integer(value[i],0,image.size[i]-1,"原图坐标") for i in (0,1)]


def source_art(studio, document, asset):
    spec=document["assets"].get(asset,{})
    if not spec.get("file","").endswith(".png"):
        raise ValueError("请先给这个分件绑定透明 PNG")
    with Image.open(studio.draft.parent/"blobs"/spec["file"]) as file:
        return file.convert("RGBA")


def extract(image, polygon, anchor):
    """Allocate an original texel to the base or the cutout, keeping solid overlap at the pin."""
    switch=Image.new("L",image.size)
    ImageDraw.Draw(switch).polygon([tuple(p) for p in polygon],fill=255)
    alpha=image.getchannel("A")
    cut=ImageChops.multiply(alpha,switch)
    if cut.histogram()[0]>image.width*image.height-10:
        raise ValueError("所选范围内的可见像素太少")
    ax,ay=anchor
    if not cut.getpixel((ax,ay)):
        raise ValueError("轴心须落在截取的可见区域内")
    # The overlap hides a crack at the hinge on the first few degrees of rotation.
    hinge=Image.new("L",image.size)
    ImageDraw.Draw(hinge).ellipse((ax-3,ay-3,ax+3,ay+3),fill=255)
    retained=ImageChops.multiply(ImageChops.multiply(switch,hinge),alpha.point(lambda x:255 if x==255 else 0))
    remaining=ImageChops.lighter(ImageChops.multiply(alpha,ImageChops.invert(switch)),retained)
    if remaining.getbbox() is None:
        raise ValueError("拆分后主分件为空，请保留主要轮廓")
    base=image.copy();base.putalpha(remaining)
    piece=image.copy();piece.putalpha(cut)
    # Multiples of 100 permit exact integer percentage pivots in the Unity data.
    x0,y0,x1,y1=piece.getbbox()
    cropped=piece.crop((x0,y0,x1,y1))
    texture=Image.new("RGBA",((cropped.width+99)//100*100,(cropped.height+99)//100*100))
    texture.paste(cropped,(0,0))
    return base,texture,(ax-x0,ay-y0),cut.getbbox()


def detach(studio,doc,scene,body,save=False):
    track=next((t for t in scene["tracks"] if t["kind"]=="actor" and t["id"]==body.get("track")),None)
    clip=next((c for c in (track or {}).get("clips",[]) if c["id"]==body.get("clip")),None)
    parent=next((p for p in (clip or {}).get("parts",[]) if p["id"]==body.get("part")),None)
    if parent is None:
        raise ValueError("请选择实际绑定的演员分件")
    name=key(body.get("child"),"新分件 ID")
    original=parent["asset"]
    image=source_art(studio,doc,original)
    polygon=body.get("polygon")
    if not isinstance(polygon,list) or not 3<=len(polygon)<=32:
        raise ValueError("请用 3–32 个点标出拆分区")
    polygon=[coordinates(p,image) for p in polygon]
    anchor=coordinates(body.get("anchor"),image)
    base,sprite,pivot,rect=extract(image,polygon,anchor)
    matched=[(c,p) for c in track["clips"] for p in c.get("parts",[])
             if p["id"]==parent["id"] and p["asset"]==original]
    if any(len(c.get("parts",[]))>=32 or any(t["id"]==name for t in c["parts"]) for c,p in matched):
        raise ValueError("部分片段已有同名子分件，或分件数量已满")
    z=integer(body.get("z",parent.get("z",0)),-640,640,"绘制层级")
    raw=dict(source=original,track=track["id"],child=name,parent=parent["id"],anchor=anchor,
             polygon=polygon,z=z,rect=rect,clips=[c["id"] for c,p in matched])
    report=dict(raw,token=revision(raw))
    if not save:
        report["images"]=[b64encode(encode(x)).decode() for x in (image,base,sprite)]
        return report
    if report["token"]!=body.get("token"):
        raise ValueError("分割配置已变更，请重新预览")
    base_id=put(studio,doc,body["part"]+" · 本体.png",encode(base),base.size)
    sprite_id=put(studio,doc,name+" · 可动分件.png",encode(sprite),sprite.size)
    for target,old in matched:
        x=round(anchor[0]-image.width*old.get("pivotX",50)/100)
        y=round(anchor[1]-image.height*old.get("pivotY",50)/100)
        old["asset"]=base_id
        target["parts"].append(dict(id=name,parent=old["id"],asset=sprite_id,z=z,
            pivotX=round(100*pivot[0]/sprite.width),pivotY=round(100*pivot[1]/sprite.height),
            keys=[dict(at=0,x=x,y=y,angle=0)]))
    return report


def rotate_gap(a,b):
    return degrees(atan2(sin(a-b),cos(a-b)))


def lagged_track(scene, body):
    result=deepcopy(scene)
    track=next((t for t in result["tracks"] if t["kind"]=="actor" and t["id"]==body.get("track")),None)
    if track is None:
        raise ValueError("请选择有分件的演员")
    start=integer(body.get("start"),0,result["duration"]-5,"余势开始")
    end=integer(body.get("end"),start+4,min(start+260,result["duration"]-1),"余势结束")
    settings=body.get("parts")
    if not isinstance(settings,list) or not 1<=len(settings)<=6 or any(not isinstance(r,dict) for r in settings):
        raise ValueError("请选择 1–6 个可动分件")
    options={}
    for item in settings:
        name=key(item.get("part"),"可动分件 ID")
        if name in BODY_POINTS:
            raise ValueError("请在演员原画调整关节和握点，这里只给衣料和饰件添加余势")
        if name in options:
            raise ValueError("同一分件只设置一次")
        side=item.get("side",-1)
        if type(side) is not int or side not in (-1,1):
            raise ValueError("请选择拖向动作的前方或后方")
        options[name]=dict(delay=integer(item.get("delay"),1,16,"延迟帧"),
                           limit=integer(item.get("limit"),1,32,"最大摆幅"),
                           gain=integer(item.get("gain"),25,200,"跟随强度"),
                           side=side)
    poses={}
    chosen={}
    for frame in range(start,end+1):
        clip=active(track,frame)
        if not clip or not clip.get("parts"):
            raise ValueError(f"F{frame} 缺少连续的分件演出")
        origin=applied({k:channel(clip,k,frame,default) for k,default in
                        dict(x=600,y=208,angle=0,scale=100).items()})
        poses[frame]=world_sample(clip["parts"],local_sample(clip["parts"],frame-clip["start"]),origin)
        chosen[frame]=(clip,{part["id"]:part for part in clip["parts"]})
    rows={}
    signals={}
    amplitude={}
    for name,params in options.items():
        values,sp,velocity={},0.,0.
        for frame,(clip,parts) in chosen.items():
            part=parts.get(name)
            if not part or not part.get("parent"):
                raise ValueError(f"F{frame} 的 {name} 未安装到父分件")
            if any(p.get("parent")==name for p in parts.values()):
                raise ValueError("请选择没有子关节的衣料或饰件，避免改变握点或支撑腿")
            previous=max(start,frame-params["delay"])
            parent=part["parent"]
            if parent not in poses[previous]:
                raise ValueError(f"F{previous} 缺少父分件 {parent}")
            a,b=poses[frame][parent],poses[previous][parent]
            drive=rotate_gap(a[2],b[2])+(a[0]-b[0])*.28
            volume=max(-params["limit"],min(params["limit"],drive*params["side"]*params["gain"]/100))
            velocity=(velocity+(volume-sp)*.23)*.71
            sp=max(-params["limit"],min(params["limit"],sp+velocity))
            gate=min(1,(frame-start)/4,(end-frame)/max(6,params["delay"]))
            n=round(sp*gate)
            values[frame]=n
            rows.setdefault((clip["id"],name),{})[frame]=n
        amplitude[name]=max(abs(v) for v in values.values())
        signals[name]=[dict(frame=f,angle=values[f]) for f in range(start,end+1)]
    if not any(amplitude.values()):
        raise ValueError("选中的区间里驱动分件没有可用的动作，请选上步、命中或收招附近")
    for clip in track["clips"]:
        for part in clip.get("parts",[]):
            offsets=rows.get((clip["id"],part["id"]))
            if not offsets:
                continue
            if clip["end"]-clip["start"]>240:
                raise ValueError("当前片段超过 240 帧，请先分段")
            curve=part.get("keys",[])
            channels={k for point in curve for k in point if k not in ("at","ease")}|{"angle"}
            defaults=dict(scale=100,opacity=100)
            part["keys"]=[dict(at=t,**{field:round(channel({"keys":curve},field,t,defaults.get(field,0))
                +(offsets.get(t+clip["start"],0) if field=="angle" else 0)) for field in channels})
                for t in range(clip["end"]-clip["start"])]
    if effect_signature(result)!=effect_signature(scene):
        raise ValueError("余势不能改变命中或声音事件")
    return dict(window=[start,end],maximum=amplitude,signals=signals,protected=effect_signature(result),
                token=revision(result)),result

