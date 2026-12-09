"""Create auditionable UB sounds and transparent impact animation in a private workshop."""
from array import array
from base64 import b64encode
from colorsys import hsv_to_rgb
from copy import deepcopy
from hashlib import sha256
from io import BytesIO
from math import cos, exp, pi, sin
from random import Random
import wave

from PIL import Image, ImageDraw, ImageFilter

from content_runtime import integer
from studio_rig2d import encode
from ub_sequence import events_at_frames, validate


SOUNDS = {"bell":"亮铃","thud":"闷击","breath":"喷息"}
VISUALS = {"impact":"冲击火花","trail":"斩击拖尾","ripple":"震荡波"}


def parameters(kind, supplied):
    available = SOUNDS if kind=="sound" else VISUALS
    preset = supplied.get("preset")
    if preset not in available:
        raise ValueError("请选择当前类型的音色或特效")
    values = dict(preset=preset,intensity=integer(supplied.get("intensity",70),1,100,"力度"))
    if kind=="sound":
        values.update(pitch=integer(supplied.get("pitch",100),40,200,"音高"),
                      duration=integer(supplied.get("duration",450),80,1800,"余音毫秒"))
    else:
        values.update(hue=integer(supplied.get("hue",38),0,360,"颜色角度"),
                      spread=integer(supplied.get("spread",70),10,100,"扩散范围"))
    return values


def synthesize(p):
    kind=p["preset"]
    rate=22050
    seconds=p["duration"]/1000
    freq=p["pitch"]/100*{"bell":660,"thud":54,"breath":128}[kind]
    amplitude=p["intensity"]/100
    rng=Random(9161)
    pcm=array("h")
    low=0.
    length=round(rate*seconds)
    for n in range(length):
        t=n/rate
        f=t/seconds
        noise=rng.uniform(-1,1)
        low+=.22*(noise-low)
        if kind=="bell":
            signal=sum(a*sin(2*pi*freq*t*ratio)*exp(-f*d) for ratio,a,d in
                       [(1,.55,4),(2.71,.22,6.2),(4.1,.12,9.2),(5.43,.06,13)])+.08*noise*exp(-f*63)
        elif kind=="thud":
            signal=.70*sin(2*pi*(freq*t+1.1*(1-exp(-f*10))))*exp(-f*5)+low*exp(-f*7)
        else:
            signal=(1.6*low+.21*noise+.10*sin(2*pi*freq*t+.8*sin(t*130)))*(1-exp(-f*25))*exp(-f*3.4)
        envelope=min(1,n/24,(length-n)/100)
        pcm.append(round(32767*max(-.98,min(.98,amplitude*envelope*signal))))
    out=BytesIO()
    with wave.open(out,"wb") as wav:
        wav.setparams((1,2,rate,0,"NONE",""))
        wav.writeframes(pcm.tobytes())
    return out.getvalue()


def fx_frame(p, portion):
    # Render a transparent premultiplied-downsampled layer. Geometry is in sprite pixels.
    size=192
    ss=2
    layer=Image.new("RGBA",(size*ss,size*ss))
    draw=ImageDraw.Draw(layer)
    rng=Random(431)
    t=portion
    radius=30+p["spread"]*.57
    alpha=round(245*(.35+.65*p["intensity"]/100)*(1-t*.95))
    color=tuple(round(v*255) for v in hsv_to_rgb(p["hue"]%360/360,.83,1))+(alpha,)
    light=tuple(round(v*255) for v in hsv_to_rgb(p["hue"]%360/360,.30,1))+(alpha,)
    def line(points,fill,width):
        draw.line([(round(x*ss),round(y*ss)) for x,y in points],fill=fill,width=max(1,round(width*ss)),joint="curve")
    if p["preset"]=="impact":
        for i in range(22):
            a=2*pi*(i+rng.uniform(-.26,.26))/22
            r=radius*rng.uniform(.55,1)
            begin=r*t*.80
            end=r*(.25+.70*t)
            line([(96+cos(a)*begin,96+sin(a)*begin),(96+cos(a)*end,96+sin(a)*end)],color,4.2*(1-t)+.6)
            line([(96+cos(a)*begin,96+sin(a)*begin),(96+cos(a)*(end*.75),96+sin(a)*(end*.75))],light,1.5)
    elif p["preset"]=="trail":
        for i in range(4):
            rr=radius*(.78+.071*i)
            pts=[(91+rr*cos(a*pi/180),104+rr*.72*sin(a*pi/180)-.16*rr*cos(a*pi/180))
                 for a in range(int(168+t*114),int(222+t*144)+1,2)]
            line(pts,light if i==1 else color,7*(1-t)+1)
    else:
        for i in range(3):
            rr=(.12+.85*t)*radius*(1-i*.14)
            line([(96+rr*cos(a*pi/90),103+rr*.58*sin(a*pi/90)) for a in range(181)],
                 light if i==1 else color,max(1,5*(1-t)))
    glow=layer.filter(ImageFilter.GaussianBlur(5))
    glow.alpha_composite(layer)
    return encode(glow.resize((size,size),Image.Resampling.LANCZOS))


def handle(workshop, body):
    op=body.get("op")
    if op not in ("preview","apply"):
        raise ValueError("请选择预览或应用")
    kind=body.get("kind")
    if kind not in ("sound","effect"):
        raise ValueError("请选择音效事件或特效片段")
    local,meta,doc,_=workshop.context(body,check=op=="apply")
    motion=doc.get("motion",{}).get(meta["owner"],{})
    sequence=motion.get("ub_sequences",{}).get(body.get("slot"))
    if not sequence:
        raise ValueError("请先选择一段已创建的 UB")
    options=sequence["events"] if kind=="sound" else [c for tr in sequence["tracks"] if tr["kind"]=="effect" for c in tr["clips"]]
    target=next((r for r in options if r["id"]==body.get("target") and (kind!="sound" or r["kind"]=="sound")),None)
    if target is None:
        raise ValueError("原来的事件或特效片段已移除，请重新选择")
    settings=parameters(kind,body.get("parameters") or {})
    length=target["end"]-target["start"] if kind=="effect" else 1
    if kind=="sound":
        frames=[(0,synthesize(settings))]
        mime="audio/wav"
    else:
        count=min(10,length)
        frames=[(i*length//count,fx_frame(settings,i/max(1,count-1))) for i in range(count)]
        mime="image/png"
    digest=sha256()
    for frame,data in frames:
        digest.update(frame.to_bytes(4,"big"))
        digest.update(data)
    receipt=digest.hexdigest()
    if op=="preview":
        return dict(receipt=receipt,mime=mime,length=length,frames=[dict(at=f,data=b64encode(raw).decode("ascii")) for f,raw in frames])
    if body.get("receipt")!=receipt:
        raise ValueError("参数或片段时长已经变化，请先重新预览")
    original=deepcopy(doc)
    old_asset=target.get("asset")
    new=[]
    for i,(pos,data) in enumerate(frames):
        asset="workfx-"+sha256(data).hexdigest()[:32]
        label=(SOUNDS if kind=="sound" else VISUALS)[settings["preset"]]
        filename=label+".wav" if kind=="sound" else f"{label}-{i:02d}.png"
        if asset not in doc["assets"]:
            local.image(dict(id=asset,name=filename,image=b64encode(data).decode("ascii")),doc)
        new.append(dict(at=pos,asset=asset))
    target["asset"]=new[0]["asset"]
    target.pop("source",None)
    target["workshopSynth"]=settings
    if kind=="effect":
        target.pop("program",None)
        target["images"]=new
    else:
        stamp=next(e["frame"] for e in events_at_frames(sequence) if e["id"]==target["id"]) if not target.get("muted") else None
        skill=next((s for s in motion.get("skills",[]) if s["id"]==body["slot"]),{})
        copies=[e for e in skill.get("events",[]) if e["kind"]=="sound" and e["frame"]==stamp and e.get("asset")==old_asset]
        if len(copies)==1:copies[0]["asset"]=target["asset"]
    validate(sequence,doc["assets"],native=body["slot"]=="native")
    workshop.checkpoint(local,original,"替换单项音效或打击特效前")
    local.save(doc)
    return workshop.finish(local,meta)
