"""Turn a single private PNG into a replaceable effect sequence in the cinema workbench."""
from base64 import b64encode
from copy import deepcopy
from hashlib import sha256
from io import BytesIO
import json
import math

from PIL import Image, ImageDraw, ImageFilter

from content_runtime import integer
from studio_rig2d import encode, put
from ub_sequence import validate


def settings(options):
    direction=options.get("direction","right")
    if direction not in ("right","left","center","up"):
        raise ValueError("选择伸展方向")
    return dict(direction=direction,spread=integer(options.get("spread",100),20,100,"张开幅度"),
                peak=integer(options.get("peak",43),10,90,"峰值位置"),
                afterglow=integer(options.get("afterglow",45),0,100,"余晖"))


def source_png(local,doc,asset):
    src=doc["assets"].get(asset,{})
    filename=src.get("file","")
    if not filename.endswith(".png"):
        raise ValueError("先选择或导入一张透明 PNG 原画")
    path=local.draft.parent/"blobs"/filename
    if not path.is_file():
        raise ValueError("这张原画的导入副本缺失，请在此重新选入 PNG")
    with Image.open(path) as image:
        im=image.convert("RGBA")
    alpha=im.getchannel("A")
    bounds=alpha.point(lambda p:255 if p>12 else 0).getbbox()
    if not bounds:raise ValueError("原画全透明，请换一张有可见内容的 PNG")
    if alpha.getextrema()[0]>=250:
        raise ValueError("这张 PNG 没有透明背景，请选入已抠出轮廓的原画")
    return im.crop(bounds),src


def build_exposures(source,length,p):
    if length<3:raise ValueError("片段至少需要 3 帧才能呈现展开、峰值和消退")
    count=min(12,length)
    slots=[round(i*(length-1)/(count-1)) for i in range(count)]
    peak=round(p["peak"]*(length-1)/100)
    high=min(range(1,count-1),key=lambda n:abs(slots[n]-peak))
    slots[high]=max(slots[high-1]+1,min(slots[high+1]-1,peak))
    peak=slots[high]
    art=source.copy()
    art.thumbnail((864,512),Image.Resampling.LANCZOS)
    w,h=art.size
    margin=max(3,min(12,round(min(w,h)*.04)))
    width,height=w+2*margin,h+2*margin
    result=[]
    for pos in slots:
        before=pos<=peak
        t=pos/peak if before else (pos-peak)/(length-1-peak)
        # Fast attack and a longer low-opacity decay with more afterglow.
        shape=math.sin(t*math.pi/2) if before else (1-t)**(.48+.36*(1-p["afterglow"]/100))
        amount=p["spread"]/100
        factor=(.10+.90*shape)*amount
        transverse=(.22+.78*shape**.65)*(.62+.38*amount)
        if p["direction"]=="center":
            sw,sh=w*factor,h*(.14+.86*math.sqrt(shape))*amount
        elif p["direction"]=="up":
            sw,sh=w*transverse,h*factor
        else:
            sw,sh=w*factor,h*transverse
        stamp=art.resize((max(1,round(sw)),max(1,round(sh))),Image.Resampling.LANCZOS)
        x=margin if p["direction"]=="right" else width-margin-stamp.width if p["direction"]=="left" else (width-stamp.width)//2
        y=height-margin-stamp.height if p["direction"]=="up" else (height-stamp.height)//2
        sprite=Image.new("RGBA",(width,height))
        sprite.alpha_composite(stamp,(x,y))
        alpha=(.23+.77*shape) if before else max(.03,(1-t)**(1.48-.94*p["afterglow"]/100))
        if p["afterglow"] and .01<shape:
            light=sprite.filter(ImageFilter.GaussianBlur(min(6,1+min(w,h)*.018)))
            light.putalpha(light.getchannel("A").point(lambda n:round(n*.67*p["afterglow"]/100)))
            light.alpha_composite(sprite);sprite=light
        sprite.putalpha(sprite.getchannel("A").point(lambda n:round(n*alpha)))
        result.append((dict(at=pos,spread=round(100*factor),opacity=round(100*alpha),peak=pos==peak),sprite))
    return result


def contact_sheet(frames):
    cols=min(4,len(frames))
    sheet=Image.new("RGB",(cols*152,math.ceil(len(frames)/cols)*87),"#dfe9ee")
    pen=ImageDraw.Draw(sheet)
    for i,(info,raw) in enumerate(frames):
        x=(i%cols)*152;y=(i//cols)*87
        pen.rectangle((x+2,y+2,x+149,y+65),fill="#31444c")
        shot=raw.copy();shot.thumbnail((143,61),Image.Resampling.LANCZOS)
        sheet.paste(shot,(x+(152-shot.width)//2,y+3+(61-shot.height)//2),shot)
        pen.text((x+7,y+68),f"F{info['at']}   {info['spread']}%"+("  *" if info["peak"] else ""),fill="#173343")
    out=BytesIO();sheet.save(out,format="PNG")
    return b64encode(out.getvalue()).decode("ascii")


def handle(workshop,body):
    op=body.get("op")
    if op not in ("preview","apply"):raise ValueError("请选择预览或应用")
    local,meta,doc,rev=workshop.context(body,check=op=="apply")
    slot,track,clip=(body.get(k) for k in ("slot","track","clip"))
    scene=doc.get("motion",{}).get(meta["owner"],{}).get("ub_sequences",{}).get(slot)
    row=next((t for t in (scene or {}).get("tracks",[]) if t["id"]==track and t["kind"]=="effect"),None)
    target=next((c for c in (row or {}).get("clips",[]) if c["id"]==clip),None)
    if target is None:raise ValueError("请选择当前 UB 的一个特效片段")
    asset=body.get("asset")
    image,src=source_png(local,doc,asset)
    params=settings(body.get("options") or {})
    frames=build_exposures(image,target["end"]-target["start"],params)
    context=[meta["id"],rev,slot,track,clip,target["start"],target["end"],src["file"],params]
    token=sha256(json.dumps(context,ensure_ascii=False,sort_keys=True).encode()).hexdigest()
    if op=="preview":
        return dict(receipt=token,sheet=contact_sheet(frames),frames=[f for f,_ in frames],
                    source=src["name"],width=frames[0][1].width,height=frames[0][1].height)
    if token!=body.get("receipt"):raise ValueError("原图、参数或片段已经改变，请重新预览后再应用")
    old=deepcopy(doc)
    cells=[]
    for n,(info,picture) in enumerate(frames):
        label=f"{src['name'].removesuffix('.png')} · 曝光 {n+1:02d}.png"
        value=put(local,doc,label,encode(picture),picture.size)
        cells.append(dict(at=info["at"],asset=value))
    target["images"]=cells;target["asset"]=cells[0]["asset"]
    target["exposureSource"]=dict(asset=asset,options=params)
    validate(scene,doc["assets"],native=slot=="native")
    workshop.checkpoint(local,old,"由单张原画替换当前特效前")
    local.save(doc)
    return workshop.finish(local,meta)
