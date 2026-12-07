"""Cut timing and foreground overlays in the same UB tracks consumed by Unity."""
from copy import deepcopy
from secrets import token_hex
from content_runtime import integer,read
from studio_reliable import revision
from ub_sequence import KEYS,events_at_frames,validate

FIELDS=("keys","start","end","muted","asset")
def clip_at(seq,track,clip):
    row=next((t for t in seq["tracks"] if t["id"]==track),None)
    if row:
        part=next((c for c in row["clips"] if c["id"]==clip),None)
        if part is not None:return row,part
    raise ValueError("所选轨道或片段不存在")

def channel(clip,key,frame,fallback):
    before=None
    for entry in clip.get("keys",[]):
        if key not in entry:continue
        if entry["at"]>frame:
            if before is None:return fallback
            if before.get("ease")=="hold":return before[key]
            v=(frame-before["at"])/(entry["at"]-before["at"])
            if before.get("ease")=="smooth":v=v*v*(3-2*v)
            return round(before[key]+(entry[key]-before[key])*v)
        before=entry
    return fallback if before is None else before[key]

def lessons(seq):
    shots=[]
    for tid,cid in (("angle-exposures","angle-4-b"),("caster","gather"),("target","target-stand-1"),
                    ("key-art","actor-outro"),("caster","regain"),("atmosphere","closing-plate"),
                    ("handoff-stroke","open-to-field"),("handoff-stroke","field-to-outro"),("handoff-stroke","outro-to-field")):
        try:_,c=clip_at(seq,tid,cid)
        except ValueError:continue
        shots.append((tid,cid))
    return shots

def make_exercise(seq):
    if not any(t["id"]=="handoff-stroke" for t in seq["tracks"]):return []
    rows=lessons(seq)
    for tid,cid in rows:
        _,c=clip_at(seq,tid,cid)
        if tid=="handoff-stroke":c["muted"]=True
        elif tid=="atmosphere":c.pop("muted",None)
        else:
            for k in c.get("keys",[]):
                if "opacity" in k:k["opacity"]=53
    return ["/".join(k) for k in rows]

def same_events(before,after):
    if events_at_frames(before)!=events_at_frames(after):
        raise ValueError("改变这段起止会移动结算或音效，请改用完整时间轴复核跟随事件")

def handle(w,b):
    op=b.get("op","read");local,m,doc,_=w.context(b,check=op!="read")
    owner=m["owner"];slot=b["slot"];scene=doc["motion"][owner]["ub_sequences"][slot]
    frame=integer(b.get("frame",0),0,scene["duration"]-1,"逻辑帧")
    authored=revision(scene)
    if op=="read":
        layers=[]
        for t in scene["tracks"]:
            for c in t["clips"]:
                at=frame-c["start"];active=0<=at<c["end"]-c["start"]
                pic=next((f["asset"] for f in reversed(c.get("images",[])) if f["at"]<=at),c.get("asset"))
                layers.append(dict(track=t["id"],clip=c["id"],kind=t["kind"],label=(t.get("label") or t["id"])+" / "+(c.get("label") or c["id"]),
                                   start=c["start"],end=c["end"],active=active,muted=bool(c.get("muted")),asset=pic,
                                   program=c.get("program"),anchor=c.get("anchor"),keys=deepcopy(c.get("keys",[])),
                                   values={k:channel(c,k,at,v) for k,v in (("x",600),("y",208),("scale",100),("angle",0),("opacity",100))}))
        return dict(layers=layers,sceneRevision=authored,duration=scene["duration"],cuts=scene.get("cinema",{}),
                    exercises=m.get("seamTasks",{}).get(slot,[]))
    if b.get("sceneRevision")!=authored:raise ValueError("该演出已经变化，请重读接缝再保存")
    before=deepcopy(scene)
    if op=="stage":
        cinema=scene.get("cinema")
        if not cinema:raise ValueError("请先在完整时间轴设置 UB 的前段、后段与回场")
        facing=b.get("facing")
        if facing=="caster-side":cinema["facing"]=facing
        elif facing in ("authored",None):cinema.pop("facing",None)
        else:raise ValueError("请选择导演原方向或跟随施放者阵营")
        if b.get("fieldAt") in ("",None):cinema.pop("fieldAt",None)
        else:cinema["fieldAt"]=integer(b["fieldAt"],cinema["closingStart"],cinema["returnAt"],"切回真实战场帧")
    elif op=="new":
        asset=b.get("asset")
        if not doc["assets"].get(asset,{}).get("file","").endswith(".png"):raise ValueError("请选择一张制作稿内的透明遮挡 PNG")
        start=integer(b["start"],0,scene["duration"]-2,"遮挡起帧");end=integer(b["end"],start+2,scene["duration"],"遮挡结束边界")
        x=integer(b["fromX"],-2400,3600,"起点");dest=integer(b["toX"],-2400,3600,"终点");y=integer(b["y"],-1600,2400,"纵向位置");scale=integer(b["scale"],1,800,"缩放")
        identity="wipe-"+token_hex(4)
        track=dict(id=identity,kind="effect",label="方向遮挡",clips=[dict(id=identity+"-image",label="横扫交接",
                   start=start,end=end,asset=asset,keys=[dict(at=0,x=x,y=y,scale=scale,opacity=100),dict(at=end-start-1,x=dest,y=y,scale=scale,opacity=100)])])
        caption=next((i for i,t in enumerate(scene["tracks"]) if t["kind"]=="caption"),len(scene["tracks"]));scene["tracks"].insert(caption,track)
    else:
        tid,cid=b["track"],b["clip"];track,c=clip_at(scene,tid,cid)
        if op=="set":
            col=b["channel"]
            if col not in ("x","y","scale","angle","opacity"):raise ValueError("请选择位置、缩放、旋转或可见度")
            at=integer(frame-c["start"],0,c["end"]-c["start"]-1,"片段相对帧")
            keys=c.setdefault("keys",[]);k=next((j for j in keys if j["at"]==at),None)
            if k is None:k={"at":at};keys.append(k);keys.sort(key=lambda n:n["at"])
            k[col]=integer(b["value"],*KEYS[col],"关键帧值")
            if b.get("ease") not in ("linear","hold","smooth"):raise ValueError("请选择转场的插值方式")
            k["ease"]=b["ease"]
        elif op=="visibility":c["muted"]=bool(b["muted"])
        elif op=="range":
            c["start"]=integer(b["start"],0,scene["duration"]-1,"入场帧")
            c["end"]=integer(b["end"],c["start"]+1,scene["duration"],"退出边界")
        elif op=="reference":
            if tid+"/"+cid not in m.get("seamTasks",{}).get(slot,[]):raise ValueError("这是自主编辑的片段，没有同款参数")
            original=read(local.directory/"lesson-source.json")["motion"][owner]["ub_sequences"][slot]
            _,source=clip_at(original,tid,cid)
            for k in FIELDS:
                if k in source:c[k]=deepcopy(source[k])
                else:c.pop(k,None)
        else:raise ValueError("未知接缝操作")
    same_events(before,scene);validate(scene,doc["assets"],native=slot=="native")
    w.checkpoint(local,local.draft_doc(),"编辑镜头接缝前");local.save(doc);return w.finish(local,m)
