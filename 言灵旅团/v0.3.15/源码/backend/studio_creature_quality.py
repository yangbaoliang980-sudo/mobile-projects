"""Inspect the pixels baked for combat and the actual timing declarations of one working copy."""
from hashlib import sha256
import re

from PIL import Image
from ub_sequence import events_at_frames


ACTIONS = {"idle":"待机","run":"跑动","attack":"普攻","hurt":"受击"}


def baked_image(studio,assets,identifier,cache):
    record=assets.get(identifier,{})
    filename=record.get("file","")
    if filename in cache:return cache[filename]
    if not re.fullmatch("[0-9a-f]{64}[.]png",filename):
        return {"error":"没有绑定可读取的 PNG"}
    folder=studio.draft.parent/"blobs"
    path=folder/filename
    try:
        if path.resolve().parent!=folder.resolve():raise ValueError("图像越出当前制作稿")
        with Image.open(path,formats=("PNG",)) as source:
            if source.width>4096 or source.height>4096:raise ValueError("图片超过工作台尺寸限制")
            image=source.convert("RGBA")
            box=image.getchannel("A").point(lambda value:255 if value>40 else 0).getbbox()
            if not box:result={"error":"整张图没有可见主体（透明度均不超过 40/255）"}
            else:
                margin=min(box[0],box[1],image.width-box[2],image.height-box[3])
                pixels=image.convert("RGBa").tobytes()
                result={"shape":sha256(str(image.size).encode()+pixels).hexdigest(),"margin":margin}
    except (OSError,ValueError,Image.DecompressionBombError):
        result={"error":"PNG 文件缺失或无法解码"}
    cache[filename]=result
    return result


def action_quality(studio,doc,motion):
    cache={}
    report=[]
    for action,label in ACTIONS.items():
        slot=motion.get("slots",{}).get(action)
        rows=motion.get("clips",{}).get(slot,{}).get("frames",[])
        issues=[];unique=set();at=0;minimum=None;first=None
        for item in rows:
            length=item.get("ticks",1)
            if type(length) is not int or length<1:length=1
            asset=item.get("asset") or ""
            found=baked_image(studio,doc["assets"],asset,cache)
            issue=found.get("error")
            if not issue:
                unique.add(found["shape"])
                if first is None:first=asset
                if minimum is None or found["margin"]<minimum:minimum=found["margin"]
                if found["margin"]==0:issue="可见像素触到画布边缘"
            if issue:
                if issues and issues[-1]["reason"]==issue and issues[-1]["end"]==at-1:
                    issues[-1]["end"]=at+length-1
                else:issues.append(dict(start=at,end=at+length-1,asset=asset,reason=issue))
            at+=length
        if not rows:issues.append(dict(start=0,end=0,reason="缺少已烘焙的动作帧",asset=""))
        elif not any("PNG" in d["reason"] or "透明度" in d["reason"] for d in issues) and len(unique)==1:
            issues.append(dict(start=0,end=max(0,at-1),reason="整段仅有一种可见姿势，确认是否需要运动",asset=first))
        report.append(dict(action=action,label=label,duration=at,distinct=len(unique),minimum=minimum,issues=issues))
    return report


def resolve_audio(studio,assets,event):
    if event.get("muted"):return "已设静音"
    if event.get("source"):
        from content_runtime import ROOT
        source=event["source"]
        if re.fullmatch("BattleAudio/[A-Za-z0-9_-]+",source) and (ROOT/"UnityProject/Assets/Resources"/(source+".wav")).is_file():
            return ""
        return "原声音频未找到"
    filename=assets.get(event.get("asset"),{}).get("file","")
    if re.fullmatch("[0-9a-f]{64}[.]wav",filename) and (studio.draft.parent/"blobs"/filename).is_file():return ""
    return "WAV 缺失"


def timeline_quality(studio,doc,motion):
    report=[]
    for slot,seq in motion.get("ub_sequences",{}).items():
        tracks=seq.get("tracks",[])
        clips={c["id"]:(t,c) for t in tracks for c in t.get("clips",[])}
        events=seq.get("events",[])
        times={e["id"]:e["frame"] for e in events_at_frames(seq)}
        rows=[]
        for e in events:
            if e["kind"]=="sound":continue
            ident=e["id"]
            track,clip=clips.get(e.get("clip"),({},{}))
            nominal=e["frame"]+clip.get("start",0)
            frame=times.get(ident,nominal)
            deferred=e.get("timing")=="return"
            links=[]
            for sound in events:
                if sound["kind"]!="sound" or sound.get("contact")!=ident:continue
                soundTrack,soundClip=clips.get(sound.get("clip"),({},{}))
                raw=sound["frame"]+soundClip.get("start",0)
                actual=times.get(sound["id"])
                reason=resolve_audio(studio,doc["assets"],sound)
                status="muted" if sound.get("muted") else "missing" if reason else "same" if actual==frame else "offset"
                links.append(dict(id=sound["id"],label=sound.get("label","命中音"),kind="sound",authored=raw,
                                  actual=actual,status=status,note=reason,track=soundTrack.get("id","")))
            for t,c in clips.values():
                if c.get("contact")!=ident or t["kind"]!="actor":continue
                binding=t.get("binding",{}).get("role","")
                if c.get("pose")!="hurt" and not (c.get("phase")=="impact" and binding in ("target","enemy","ally")):continue
                # The renderer suppresses an early hurt pose when settlement is deferred to the return.
                actual=None if deferred or c.get("muted") else c["start"]
                status="return" if deferred else "muted" if c.get("muted") else "same" if actual==frame else "offset"
                links.append(dict(id=c["id"],label=t.get("label","受击"),kind="hurt",authored=c["start"],
                                  actual=actual,status=status,note="回场受击请在实战确认" if deferred else "",track=t["id"]))
            reason=""
            if e.get("muted"):status="muted";reason="结算事件已关闭"
            elif any(l["status"] in ("missing","offset") for l in links):status="review";reason="检查链接帧或音源，确认偏移是否符合设计"
            elif deferred:status="return";reason="显式配置为回场结算"
            elif not links:status="manual";reason="没有显式关联的演出，需实看时机"
            elif not any(l["status"]=="same" for l in links):status="manual";reason="所有关联演出均已关闭，需目测结算时机"
            elif e["kind"]=="damage" and not any(l["kind"]=="hurt" and l["status"]=="same" for l in links):status="manual";reason="没有启用的受击演出，需在实战查看"
            else:status="same"
            rows.append(dict(id=ident,kind=e["kind"],label=e.get("label",""),target=e.get("target",""),value=e.get("value"),
                             frame=frame,authored=nominal,track=track.get("id",""),deferred=deferred,
                             status=status,note=reason,links=links))
        report.append(dict(slot=slot,title=seq["title"],duration=seq["duration"],events=rows,
                           intro=next((t["id"] for t in tracks if t["kind"]=="effect" and any(c.get("images") for c in t["clips"])),None)))
    return report


def inspect(workshop,body):
    studio,meta,doc,version=workshop.context(body)
    motion=doc.get("motion",{}).get(meta["owner"],{})
    return dict(project=meta["id"],version=version,contact=motion.get("cinemaContact",motion.get("rig2d",{}).get("contact")),
                actions=action_quality(studio,doc,motion),timelines=timeline_quality(studio,doc,motion))

