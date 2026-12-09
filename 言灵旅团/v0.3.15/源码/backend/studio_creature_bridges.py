"""Pose-by-pose editing across the gap between two authored drawings."""
from copy import deepcopy
from hashlib import sha256
from io import BytesIO
import os
from pathlib import Path
import re

from content_runtime import ROOT, atomic_json, integer, read
from studio_creature_cinema import CinemaWorkshop, action_clip, clip_for
from studio_creature_workshop import TYPES
from studio_history import import_blobs
from studio_reliable import revision
from ub_sequence import events_at_frames


EDITION="2026.11.26-creature-cinema-v3"
REVIEW_EDITION="2026.12.04-rpg-review"
REVIEW_RECEIPT="verified-creature-review-runtime.json"
LIBRARY=ROOT/"studio-content/creature-cinema-v3"
ORDINARY={"attack":"普通攻击","idle":"待机","run":"移动","hurt":"受击"}


def user_library():
    return Path(os.environ.get("LOCALAPPDATA",Path.home()/"AppData/Local"))/"YanlingBrigade/StudioLibrary"


def timeline(motion,key):
    if key in ORDINARY:
        _,clip=action_clip(motion,key)
        exposures=[];at=0
        for row in clip["frames"]:
            exposures.append(dict(at=at,**{k:v for k,v in row.items() if k!="ticks"}))
            at+=row["ticks"]
        hit=motion.get("cinemaContact",motion.get("rig2d",{}).get("contact"))
        return dict(key=key,label=ORDINARY[key],start=0,duration=at,poses=exposures,
                    marks=[dict(frame=hit,label="普攻命中")] if key=="attack" and hit is not None else [])
    args=key.split("/")
    if len(args)!=3:raise ValueError("请选择一项动作或 UB 原画轨")
    slot,track,cid=args
    seq=motion["ub_sequences"][slot]
    clip=clip_for(seq,track,cid,("actor","effect"))
    if not clip.get("images") or clip.get("parts"):raise ValueError("请先在演员原画轨绑定可见原画序列")
    start,end=clip["start"],clip["end"]
    clips=next(t for t in seq["tracks"] if t["id"]==track)["clips"]
    others=[c for c in clips if c.get("images") and not c.get("parts") and c["id"]!=cid]
    prev=max((c for c in others if c["end"]<=start),key=lambda c:c["end"],default=None)
    nxt=min((c for c in others if c["start"]>=end),key=lambda c:c["start"],default=None)
    adjacent={}
    for side,c,index in (("prev",prev,-1),("next",nxt,0)):
        if c:
            p=c["images"][index];adjacent[side]=dict(asset=p["asset"],at=c["start"]+p["at"]-start,neighbor=c.get("label") or c["id"])
    return dict(key=key,label=clip.get("label") or cid,start=start,duration=end-start,baseAsset=clip.get("asset"),
                adjacent=adjacent,poses=deepcopy(clip["images"]),marks=[dict(id=e["id"],frame=e["frame"],kind=e["kind"],label=e.get("label") or
                {"damage":"伤害结算","heal":"治疗","shield":"护盾","sound":"声音"}.get(e["kind"],e["kind"]))
                for e in events_at_frames(seq) if start<=e["frame"]<end])


def options(motion):
    rows=[]
    for action in ORDINARY:
        if motion.get("slots",{}).get(action) in motion.get("clips",{}):
            rows.append(dict(key=action,label=ORDINARY[action],kind="action"))
    for slot,seq in motion.get("ub_sequences",{}).items():
        for track in seq["tracks"]:
            if track["kind"] not in ("actor","effect"):continue
            for clip in track["clips"]:
                if clip.get("images") and not clip.get("parts"):
                    rows.append(dict(key="/".join((slot,track["id"],clip["id"])),kind="ub",
                                     label=" · ".join((seq.get("title",slot),track.get("label",track["id"]),clip.get("label",clip["id"])))))
    return rows


def as_action(poses,duration):
    return [dict(ticks=(poses[i+1]["at"] if i+1<len(poses) else duration)-p["at"],
                 **{k:v for k,v in p.items() if k!="at"}) for i,p in enumerate(poses)]


def put_poses(motion,key,poses,duration):
    if key in ORDINARY:
        cid,clip=action_clip(motion,key)
        clip["frames"]=as_action(poses,duration)
        motion.setdefault("slots",{})[key]=cid
    else:
        slot,track,cid=key.split("/")
        clip_for(motion["ub_sequences"][slot],track,cid,("effect","actor"))["images"]=poses


def serve_lesson(handler,relative):
    from studio_creature_lessons import serve_file
    if relative in ("kit.zip","online-bridge.mp4") or re.fullmatch(r"(lingzhi|kilnbeast)/(action-bridges|shot-bridges|impact-bridges|seams|comparison)\.mp4",relative):
        directory=LIBRARY/"lessons"
    elif re.fullmatch(r"(lingzhi|kilnbeast)/(source-kit\.zip|evidence/((base|variant|before|compare)-(attack|ub)\.mp4|verified\.json))",relative):
        directory=LIBRARY
    else:raise ValueError("找不到这份过渡姿势教程")
    p=(directory/relative).resolve(strict=True)
    if not p.is_relative_to(directory.resolve()):raise ValueError("教程文件路径无效")
    serve_file(handler,p)


class BridgeWorkshop(CinemaWorkshop):
    library=LIBRARY
    receipt_name="verified-creature-cinema-v3-runtime.json"

    def __init__(self,studio):
        super().__init__(studio)
        from content_studio import STUDIO
        if getattr(studio,"creature_turn",False):
            for name in (REVIEW_RECEIPT,"verified-creature-footwork-runtime.json","verified-creature-facing-runtime.json"):
                if (studio.directory/name).is_file():
                    self.receipt_name=name
                    break
        self.root=(user_library()/"creature-cinema-v3-drafts" if studio.directory==STUDIO.resolve()
                   else studio.directory/"bridge-projects")

    def local(self,project):
        local=super().local(project)
        if not getattr(local,"bridge_editor",False):
            write=local.save
            owner=read(local.directory/"work.json")["owner"]
            def save(doc):
                rig=doc.get("motion",{}).get(owner,{}).get("rig2d")
                if rig and rig.get("clock") == "authored60":
                    rig["contactClock"]="receipt-v3"
                return write(doc)
            local.save=save
            local.bridge_editor=True
        return local

    def routes(self):
        out={k.replace("/creature-cinema/","/creature-bridges/"):v for k,v in super().routes().items()}
        out["/api/creature-bridges/bridge"]=self.bridge
        out["/api/creature-bridges/bridge-drawing"]=self.drawing
        from studio_bridge_seams import handle
        out["/api/creature-bridges/seam"]=lambda b:handle(self,b)
        if getattr(self.studio, "creature_turn", False):
            from studio_turn_authoring import handle as author_turn
            from studio_cinema_gizmo import handle as edit_gizmo
            from studio_pose_patterns import handle as pose_pattern
            from studio_pose_connections import handle as pose_connections
            from studio_impact_grip import handle as impact_grip
            from studio_hiyori_workshop import operation
            out["/api/creature-bridges/turn"]=lambda body:author_turn(self,body)
            out["/api/creature-bridges/gizmo"]=lambda body:edit_gizmo(self,body)
            out["/api/creature-bridges/pose-pattern"]=lambda body:pose_pattern(self,body)
            out["/api/creature-bridges/pose-connections"]=lambda body:pose_connections(self,body)
            out["/api/creature-bridges/impact-grip"]=lambda body:impact_grip(self,body)
            out["/api/creature-bridges/hiyori"]=lambda body:operation(self,body)
        return out

    def rig(self,b):
        if b.get("data",{}).get("command")=="save":
            local,meta,doc,_=self.context(b,check=True)
            saved=doc.get("motion",{}).get(meta["owner"],{}).get("rig2d",{})
            # Field proportion drafts bake on the original full canvas and retain live UB tracks.
            if saved.get("hiyoriStyle") and not saved.get("fieldProportions"):
                from studio_hiyori_workshop import save_edits
                return save_edits(self,b)
        return super().rig(b)

    def catalog(self,body):
        result=super().catalog(body)
        if getattr(self.studio,"creature_turn",False):
            doc=self.studio.draft_doc()
            if (any(row["id"]=="lingzhi" for row in doc["characters"])
                and any(row["id"]=="kilnbeast" for row in doc["bosses"])
                and any(row["id"]=="kilnwork-duel" for row in doc["adventure"])):
                result["duelDraft"]=True
            from studio_turn_authoring import transition_library
            library=transition_library(self.studio)
            marker=library/"transition-accepted.json"
            if marker.is_file():
                result["transitionReady"]=all((library/example/"transition"/"document.json").is_file()
                    for example in TYPES)
                result["transitionReference"]=(library/"transition-reference.mp4").is_file()
                reference=read(marker).get("reference", {})
                if result["transitionReference"] and reference.get("identityEvidence"):
                    filename="transition-reference-identity"+Path(reference["identityEvidence"]).suffix.lower()
                    result["transitionReferenceDetails"]={
                        "boss": reference["boss"],
                        "mode": reference.get("mode", "日服训练"),
                        "phases": reference["phases"],
                        "audio": reference.get("audio", False),
                        "identity": filename if (library/filename).is_file() else None,
                    }
        return result

    def drawing(self,b):
        from PIL import Image,ImageOps
        from studio_creature_images import start
        local,m,doc,_=self.context(b)
        key=str(b["key"]);t=timeline(doc["motion"][m["owner"]],key)
        at=integer(b["at"],0,t["duration"]-1,"片段内逻辑帧")
        first,second=b["before"],b["after"]
        sides=[]
        for identifier in (first,second):
            meta=doc["assets"].get(identifier,{})
            if not meta.get("file","").endswith(".png"):raise ValueError("请选择制作稿内的两张 PNG 作为参照")
            with Image.open(self.media(m["id"],identifier)) as raw:
                sides.append(ImageOps.contain(raw.convert("RGBA"),(512,420),Image.Resampling.LANCZOS))
        strip=Image.new("RGBA",(1024,420))
        for i,img in enumerate(sides):
            strip.alpha_composite(img,(i*512+(512-img.width)//2,(420-img.height)//2))
        out=BytesIO();strip.save(out,format="PNG")
        prompt=str(b.get("prompt","")).strip()
        if not prompt:raise ValueError("请描述从前姿到后姿时应当发生的动作")
        prompt=("左图是过渡前姿，右图是过渡后姿。只画一张夹在两者之间的全新过渡原画。不要拼图、重复角色、边框、题注。"
                "沿用轮廓、朝向、机位关系和原图透明背景或完整场景，确保动作向下一张自然过渡。用户要求："+prompt[:2800])
        slot="bridge-"+sha256(key.encode()).hexdigest()[:14]+"-"+str(at)
        result=start(local.directory,prompt,slot,out.getvalue())
        path=local.directory/"image-selection.json";jobs=read(path) if path.is_file() else {}
        jobs[slot]=dict(job=result["job"],before=first,after=second,at=at,key=key)
        atomic_json(path,jobs);return dict(result,slot=slot)

    def legacy(self,b):
        old=CinemaWorkshop(self.studio)
        return {"items":old.catalog({})["projects"]}

    def import_legacy(self,b):
        old=CinemaWorkshop(self.studio)
        local,m,doc,_=old.context(b)
        w=self.create(dict(example=m["example"],name=m["name"],actor=m["actor"],brief=m.get("brief","")))
        dest,target,_,_=self.context({"project":w["project"]["id"]})
        import_blobs(doc,local.draft.parent,dest.draft.parent);dest.save(doc)
        return self.finish(dest,target)

    def lesson(self,b):
        if not b.get("start"):return super().lesson(b)
        ex=b["example"];variant=bool(b.get("variant"))
        if ex not in TYPES:raise ValueError("请选择角色或 Boss")
        guide_file=self.library/ex/"bridge-lessons.json"
        guide=read(guide_file) if guide_file.is_file() else {}
        w=self.create(dict(example=ex,name=b["name"],actor=b.get("actor")))
        w=self.assemble(dict(project=w["project"]["id"],base=w["base"],variant=variant))
        local,m,doc,_=self.context({"project":w["project"]["id"]});motion=doc["motion"][m["owner"]]
        candidates=options(motion)
        keys=guide.get("targets",[])
        if not keys:
            keys=["attack"]+[o["key"] for o in candidates if o["kind"]=="ub" and
                             ("/caster/" in o["key"] or "angle-exposures" in o["key"] or "/key-art/" in o["key"])]
        selected=[]
        for entry in keys:
            key=entry if isinstance(entry,str) else entry["key"]
            t=timeline(motion,key)
            if len(t["poses"])>=2 and key not in selected:selected.append(key)
        # Caster shots carry the interactive battle poses; keep them editable even in older course manifests.
        for o in candidates:
            key=o["key"]
            if "/caster/" in key and key not in selected and len(timeline(motion,key)["poses"])>=2:selected.append(key)
        if not selected:raise ValueError("当前同款没有可复做的过渡姿势")
        m["lessonVariant"]=variant;m["bridgeTargets"]=selected
        atomic_json(local.directory/"lesson-source.json",doc)
        from studio_bridge_seams import make_exercise
        m["seamTasks"]={slot:make_exercise(seq) for slot,seq in motion["ub_sequences"].items()}
        for seq in motion["ub_sequences"].values():
            cinema=seq.get("cinema",{})
            cinema.pop("facing",None);cinema.pop("fieldAt",None)
        for key in selected:
            t=timeline(motion,key)
            endpoints=[t["poses"][0]] if len(t["poses"])==2 else [t["poses"][0],t["poses"][-1]]
            put_poses(motion,key,endpoints,t["duration"])
        local.save(doc)
        return self.finish(local,m)

    def bridge(self,b):
        op=b.get("op","read");local,m,doc,_=self.context(b,check=op=="save")
        motion=doc["motion"].get(m["owner"],{})
        choices=options(motion);key=b.get("key")
        if not key:return {"items":choices}
        data=timeline(motion,key)
        data["trackRevision"]=revision(data["poses"])
        if op=="read":
            pinned=local.directory/"lesson-source.json"
            if key in m.get("bridgeTargets",[]) and pinned.is_file():
                original=read(pinned)["motion"][m["owner"]]
                data["reference"]=timeline(original,key)["poses"]
            return data
        if op!="save":raise ValueError("请选择查看或保存过渡姿势")
        if b.get("trackRevision")!=data["trackRevision"]:
            raise ValueError("这段曝光已被另一个窗口编辑，请重新打开该片段，核对后再保存。")
        rows=b.get("poses")
        if not isinstance(rows,list) or not 1<=len(rows)<=(900 if key in ORDINARY else 180):raise ValueError("姿势数量超出片段范围")
        poses=[];previous=-1
        for row in rows:
            at=integer(row["at"],0,data["duration"]-1,"曝光起始帧")
            if at<=previous or not poses and at!=0 and key in ORDINARY:raise ValueError("普通动作首张从第 0 帧开始，每次曝光须按帧递增")
            if not doc["assets"].get(row["asset"],{}).get("file","").endswith(".png"):
                raise ValueError("请选入本制作稿中的 PNG 原画")
            p={"asset":row["asset"],"at":at}
            for field in ("pivotX","pivotY") if key in ORDINARY else ():
                if field in row:p[field]=integer(row[field],-4096,8192,"脚底位置")
            poses.append(p);previous=at
        if key in ORDINARY:
            return self.author(dict(b,op="action",action=key,frames=as_action(poses,data["duration"])))
        slot,track,cid=key.split("/")
        return self.author(dict(b,op="sequence",slot=slot,track=track,clip=cid,images=poses))
