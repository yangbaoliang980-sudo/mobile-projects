"""Apply a consistent, silhouette-preserving combat palette to an actor's drawn frames."""

from base64 import b64encode
from io import BytesIO

import numpy as np
from PIL import Image, ImageFilter

from studio_rig2d import encode, put

PROFILE = "colored-ink-v1"
LUMA = np.array((.2126,.7152,.0722),dtype=np.float32)
TONES = (0,.065,.17,.29,.43,.56,.72,.87,1)
RECIPES = {
    "biped": ((.10,.152,.261,.343,.427,.59,.75,.90,.998),2.6,.40,.68),
    "quadruped": ((.12,.173,.269,.354,.431,.602,.751,.894,.998),4.5,.63,.76),
}


def read_sprite(folder, asset):
    if not asset["file"].endswith(".png"):
        raise ValueError("战斗原画须绑定 PNG")
    with Image.open(BytesIO((folder/"blobs"/asset["file"]).read_bytes()),formats=("PNG",)) as raw:
        return raw.convert("RGBA")


def smooth(low,high,signal):
    t=np.clip((signal-low)/(high-low),0,1)
    return t*t*(3-2*t)


def shade(image,family):
    target,radius,plane_strength,line_strength=RECIPES[family]
    pixels=np.asarray(image)
    rgb=pixels[:,:,:3].astype(np.float32)/255
    mask=pixels[:,:,3].astype(np.float32)/255
    # Nearby colors are alpha-weighted, so a transparent pixel cannot tint the line.
    premultiplied=Image.fromarray(np.rint(rgb*mask[:,:,None]*255).astype(np.uint8))
    weighted=np.asarray(premultiplied.filter(ImageFilter.GaussianBlur(radius)),dtype=np.float32)/255
    area=np.asarray(image.getchannel("A").filter(ImageFilter.GaussianBlur(radius)),dtype=np.float32)/255
    neighbors=np.clip(weighted/np.maximum(area[:,:,None],.018),0,1)
    luma=rgb@LUMA
    local_luma=neighbors@LUMA
    alpha_core=np.asarray(image.getchannel("A").filter(ImageFilter.MinFilter(7)),dtype=np.float32)/255
    rim=np.clip(mask-alpha_core,0,1)
    # Simplify mottled interior shading, with less smoothing where local hues
    # separate visually important pieces such as a face, grip, claw or spear.
    chroma=rgb-luma[:,:,None]
    local_chroma=neighbors-local_luma[:,:,None]
    hue_break=np.max(np.abs(chroma-local_chroma),axis=2)
    plane=plane_strength*(1-.65*smooth(.06,.23,hue_break))*(1-.85*rim)
    diffuse=luma+(local_luma-luma)*plane
    mapped=np.interp(diffuse,TONES,target).astype(np.float32)
    # Broad shadow, base and light planes, with soft knees between them.
    steps=.185+.205*smooth(.19,.44,diffuse)+.253*smooth(.43,.66,diffuse)+.333*smooth(.63,.96,diffuse)
    shaped=.74*mapped+.26*steps
    tint=chroma+(.22 if family=="biped" else .40)*(local_chroma-chroma)*(1-smooth(.05,.23,hue_break))[:,:,None]
    colors=shaped[:,:,None]+tint*1.07
    # Retain a thin low-value edge while coloring it from the same material.
    # This is a local grade, without shifting or synthesizing coverage pixels.
    dark_rim=rim*(1-smooth(.16,.44,luma))*line_strength
    ink_light=np.minimum(.46,np.maximum(shaped,np.interp(local_luma,TONES,target)-.17))
    ink=ink_light[:,:,None]+(.43*chroma+.72*local_chroma)
    colored=colors+(ink-colors)*dark_rim[:,:,None]
    out=np.array(pixels)
    out[:,:,:3]=np.where(mask[:,:,None]>0,np.rint(np.clip(colored,0,1)*255).astype(np.uint8),pixels[:,:,:3])
    return Image.fromarray(out)


def bindings(doc,owner,table,actor,state):
    """Only local sprite bindings. UI portraits and cinematic effects use their input art."""
    entry=doc.get("motion",{}).get(owner,{})
    row=next(r for r in doc[table] if r["id"]==actor)
    for field in ("idle","attack") if table=="characters" else ("art",):
        if row.get(field):
            yield row,field
    for clip in entry.get("clips",{}).values():
        for frame in clip.get("frames",[]):
            yield frame,"asset"
    for part in entry.get("rig2d",{}).get("parts",[]):
        if part.get("asset"):
            yield part,"asset"
    for action in entry.get("rig2d",{}).get("actions",{}).values():
        skins=action.get("skins",{})
        for slot in skins:
            yield skins,slot
        for ranges in action.get("ranges",{}).values():
            for part in ranges:
                yield part,"asset"
    for scene in entry.get("ub_sequences",{}).values():
        for track in scene["tracks"]:
            if track["kind"]!="actor":
                continue
            for clip in track["clips"]:
                for frame in (clip,*clip.get("images",[]),*clip.get("parts",[])):
                    if frame.get("asset") and doc["assets"][frame["asset"]]["file"].endswith(".png"):
                        yield frame,"asset"
    for group in state.get("cards",{}).values():
        for row in group.values():
            if row.get("asset"):
                yield row,"asset"
    for locked in state.get("ranges",{}).values():
        for row in (locked.get("leftPose"),locked.get("rightPose"),*locked.get("candidates",[])):
            if row and row.get("asset"):
                yield row,"asset"


def sample(local,doc,meta,state):
    model=doc.get("motion",{}).get(meta["owner"],{})
    slot=model.get("slots",{}).get("idle")
    if not slot or slot not in model.get("clips",{}):
        raise ValueError("先绑定待机和完整战斗原画")
    asset=model["clips"][slot]["frames"][0]["asset"]
    family="biped" if meta["table"]=="characters" else "quadruped"
    previous=next((source for source,bound in state.get("combatPaint",{}).get("map",{}).items() if bound==asset),None)
    image=read_sprite(local.draft.parent,doc["assets"][asset])
    shown=image if previous else shade(image,family)
    return dict(original=previous or asset,png=b64encode(encode(shown)).decode())


def apply(local,doc,meta,state):
    if state.get("combatPaint"):
        raise ValueError("本制作稿已套用统一战斗着色")
    model=doc.get("motion",{}).get(meta["owner"],{})
    if not model.get("ub_sequences") or not model.get("slots",{}).get("idle"):
        raise ValueError("先绑定待机、动作和 UB 原画")
    targets=[(holder,field,holder[field]) for holder,field in
             bindings(doc,meta["owner"],meta["table"],meta["actor"],state)]
    identifiers=dict.fromkeys(source for _,_,source in targets)
    family="biped" if meta["table"]=="characters" else "quadruped"
    remap={}
    for source in identifiers:
        img=read_sprite(local.draft.parent,doc["assets"][source])
        render=shade(img,family)
        if img.getchannel("A").tobytes()!=render.getchannel("A").tobytes():
            raise ValueError("检查着色失败：原画透明轮廓发生变化")
        remap[source]=put(local,doc,"细色线 "+doc["assets"][source]["name"],encode(render),render.size)
    for holder,field,source in targets:
        holder[field]=remap[source]
    state["combatPaint"]=dict(profile=PROFILE,map=remap,references=len(targets))
    return len(remap)
