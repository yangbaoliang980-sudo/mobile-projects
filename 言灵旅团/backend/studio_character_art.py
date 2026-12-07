"""Review matching portraits, avatar crops and UB expressions in private character drafts."""
from base64 import b64encode
from copy import deepcopy

from PIL import Image

from content_runtime import integer
from studio_cinema_closeup import active, channel
from studio_cinema_parts import effect_signature
from studio_reliable import revision
from studio_rig2d import encode, put
from ub_sequence import events_at_frames


def raster(studio, assets, asset):
    spec=assets.get(asset,{})
    if not spec.get("file","").lower().endswith(".png"):
        raise ValueError("请选择透明 PNG 素材")
    with Image.open(studio.draft.parent/"blobs"/spec["file"]) as image:
        return image.convert("RGBA")


def data(image):
    return b64encode(encode(image)).decode()


def portrait(studio,document,owner,body):
    if owner["table"]!="characters":
        raise ValueError("立绘裁取头像适用于角色制作稿")
    actor=next(a for a in document["characters"] if a["id"]==owner["actor"])
    asset=body.get("asset",actor["portrait"])
    image=raster(studio,document["assets"],asset)
    alpha=image.getchannel("A")
    bounds=alpha.getbbox()
    if image.width<768 or image.height<1024 or not bounds or alpha.getextrema()[0]>0:
        raise ValueError("请导入至少 768 × 1024 的透明全身立绘")
    size=integer(body.get("size"),96,min(image.size),"头像裁剪尺寸")
    x=integer(body.get("x"),0,image.width-size,"头像裁剪横坐标")
    y=integer(body.get("y"),0,image.height-size,"头像裁剪纵坐标")
    icon=image.crop((x,y,x+size,y+size)).resize((384,384),Image.Resampling.LANCZOS)
    if icon.getchannel("A").histogram()[0]>384*384*.8:
        raise ValueError("选框内有效内容太少，请将框移到角色五官")
    plan=dict(asset=asset,oldPortrait=actor["portrait"],oldIcon=actor["icon"],
              crop=[x,y,size],dimensions=list(image.size),bounds=list(bounds))
    token=revision(plan)
    if not body.get("confirm"):
        return dict(plan,token=token,icon=data(icon))
    if body.get("token")!=token:
        raise ValueError("先核对当前裁框和原立绘")
    actor["portrait"]=asset
    actor["icon"]=put(studio,document,actor["name"]+" · 同源头像.png",encode(icon),icon.size)


def smooth(x):
    x=max(0,min(1,x))
    return x*x*(3-2*x)


def head_sequence(scene,track_id):
    track=next((t for t in scene["tracks"] if t["id"]==track_id and t.get("binding",{}).get("role")=="caster"),None)
    if not track:
        raise ValueError("请选择分件施放者")
    return track


def head_reaction(studio,document,scene,b):
    out=deepcopy(scene)
    track=head_sequence(out,b["track"])
    start=integer(b.get("from"),0,scene["duration"]-7,"神态起始帧")
    end=integer(b.get("to"),start+6,scene["duration"]-1,"恢复原神态帧")
    peak=integer(b.get("peak"),start+2,end-2,"视线和转头峰值")
    angle=integer(b.get("angle"),-16,16,"头部跟进角度")
    contacts={e["frame"] for e in events_at_frames(scene) if e["kind"] in ("damage","native","heal","shield")}
    if any(start<f<end for f in contacts):
        raise ValueError("已确认的命中或生效帧在区间内，请调整起止帧")
    clip=active(track,start)
    if clip is None or clip["end"]<=end:
        raise ValueError("神态区间须落在同一个分件镜头里")
    parts=clip.get("parts",[])
    head=next((part for part in parts if part["id"]=="head" and part.get("asset")),None)
    if head is None:
        raise ValueError("请先给演员轨绑定头部 PNG")
    asset=b.get("asset")
    former=head["asset"]
    old=raster(studio,document["assets"],former)
    reading=raster(studio,document["assets"],asset) if asset else None
    if reading is not None and (reading.size!=old.size or reading.getchannel("A").getextrema()[0]!=0):
        raise ValueError(f"表情须沿用当前头部的透明画布 {old.width} × {old.height}")
    if not (reading or angle):
        raise ValueError("请选择表情图或调整头部角度")
    if reading and ({"head-base","head-expression"}&{p["id"] for p in parts} or len(parts)>30):
        raise ValueError("当前镜头已有表情层或分件已满，请先从历史修改表情")
    local_end=clip["end"]-clip["start"]
    yaw=head.get("keys",[])
    source=deepcopy(head)
    if angle:
        # Retain existing channels and only author the new single-frame head orientation.
        keys={k["at"]: k.copy() for k in yaw}
        for frame in range(start,end+1):
            factor=smooth((frame-start)/(peak-start)) if frame<=peak else smooth((end-frame)/(end-peak))
            t=frame-clip["start"]
            keys.setdefault(t,{"at":t})["angle"]=round(channel(source,"angle",t,0)+angle*factor)
        head["keys"]=[keys[t] for t in sorted(keys)]
    if reading:
        # The moving head is a transform. Its two image children share that same neck pivot.
        pivot={k:head[k] for k in ("pivotX","pivotY") if k in head}
        head.pop("asset")
        alternate_tint=[]
        start_local,end_local=start-clip["start"],end-clip["start"]
        peak_local=peak-clip["start"]
        opening=max(start_local+1,peak_local-4)
        closing=min(end_local-1,peak_local+6)
        for t,value in sorted({0:0,start_local:0,opening:100,closing:100,end_local:0,local_end-1:0}.items()):
            alternate_tint.append(dict(at=t,opacity=value,ease="smooth"))
        for suffix,key,curve in (("base",former,[]),("expression",asset,alternate_tint)):
            parts.append(dict(id="head-"+suffix,parent="head",asset=key,z=head.get("z",0),
                              keys=curve,**pivot))
    if effect_signature(scene)!=effect_signature(out):
        raise ValueError("表情变更影响了命中或声音")
    report=dict(token=revision(out),window=[start,peak,end],size=list(old.size),
                asset=asset,former=former,angle=angle,protected=sorted(contacts))
    if not b.get("confirm"):
        from studio_ub_turn_body import preview
        report["frames"]=preview(studio,document["assets"],b["track"],scene,out,[start,peak,end])
        return report,out
    if b.get("token")!=report["token"]:
        raise ValueError("请重新核对当前镜头的神态预览")
    return report,out

