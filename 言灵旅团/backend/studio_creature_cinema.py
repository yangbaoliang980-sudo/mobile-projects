"""Edit renderer-consumed illustration frames, shot timing and effect paths in private drafts."""
from copy import deepcopy
from pathlib import Path
from secrets import token_hex
import base64
import json
import re
import shutil
import time

from content_runtime import ROOT, atomic_json, integer, read, validate, key, name
from studio_creature_workshop import Workshop, TYPES, swap_owner
from studio_history import import_blobs
from studio_reliable import clean_doc, scoped_document, revision
from ub_sequence import events_at_frames, validate as validate_scene

LIBRARY=ROOT/"studio-content/creature-cinema-v2"
CLOSEUP_LIBRARY = ROOT / "studio-content/rpg-closeup"
CLOSEUP_COMPARISONS = ("lingzhi-continuity", "shuangqiao-continuity", "rpg-grounded", "rpg-follow-through", "rpg-part-ranges",
                       "rpg-turn-strike", "rpg-pose-group", "rpg-pose-return", "rpg-pose-return-transfer",
                       "rpg-silhouette", "rpg-silhouette-transfer", "rpg-action-match", "rpg-action-match-transfer",
                       "rpg-closeup-poses", "rpg-closeup-poses-transfer", "rpg-perspective", "rpg-perspective-transfer",
                       "rpg-whole-turn", "rpg-whole-turn-transfer", "rpg-cloth-follow", "rpg-cloth-follow-transfer",
                       "rpg-ready-turn", "rpg-ready-turn-transfer", "rpg-spear-return", "rpg-spear-return-transfer",
                       "rpg-field-link", "rpg-field-link-transfer", "rpg-expression", "rpg-expression-transfer",
                       "rpg-hurt-motion", "rpg-hurt-motion-transfer",
                       "rpg-attack-continuity", "rpg-attack-continuity-transfer",
                       "rpg-guard-loop", "rpg-guard-loop-transfer")
CLOSEUP_REVIEW = ("lingzhi", "kilnbeast", "shuangqiao", "tide-lantern", "rpg-polished", "rpg-pose-editor",
                  "rpg-pose-span", *CLOSEUP_COMPARISONS)
CLOSEUP_MATERIALS = ("materials.zip", "rpg-grounded-materials.zip", "rpg-follow-through-materials.zip",
                     "rpg-part-ranges-materials.zip", "rpg-turn-strike-materials.zip")
ACTIONS=("idle","run","attack","hurt")


def serve_closeup_review(handler, relative):
    from studio_creature_lessons import serve_file
    if (relative not in CLOSEUP_MATERIALS
            and relative not in {name+"-ub.mp4" for name in CLOSEUP_REVIEW}
            and relative not in {name+"-compare.mp4" for name in CLOSEUP_COMPARISONS}):
        raise ValueError("没有这套近景实战录像或素材")
    folder = CLOSEUP_LIBRARY.resolve()
    file = (folder / relative).resolve(strict=True)
    if not file.is_relative_to(folder) or not file.is_file():
        raise ValueError("近景实战资料路径无效")
    serve_file(handler, file)


def serve_lesson(handler,relative):
    from studio_creature_lessons import serve_file
    if relative in ("kit.zip","exposure.mp4","contact-points.mp4") or re.fullmatch(r"(lingzhi|kilnbeast)/(angles|timing|trail|comparison)\.mp4",relative):
        directory=(LIBRARY/"lessons").resolve()
    elif re.fullmatch(r"(lingzhi|kilnbeast)/source-kit\.zip",relative) or re.fullmatch(r"(lingzhi|kilnbeast)/evidence/(?:(?:base|variant|before|compare)-(?:attack|ub)\.mp4|paired-(?:before|after)\.mp4|verified\.json)",relative):
        directory=LIBRARY.resolve()
    else:raise ValueError("没有这堂课")
    file=(directory/relative).resolve(strict=True)
    if not file.is_relative_to(directory):raise ValueError("课程路径无效")
    serve_file(handler,file)


def sections(seq):
    c=seq.get("cinema")
    if not c:return None
    return [0,c["openingEnd"],c["closingStart"],c["returnAt"],seq["duration"]]


def adjusted_timing(sequence,dest):
    """Map clips, local keys and semantic events together using the same five shot boundaries."""
    source=sections(sequence)
    if source is None:raise ValueError("请先在完整时间轴启用分段回场")
    end=[0]+[integer(n,1,1800,"分镜边界") for n in dest]
    if len(end)!=5 or any(b<a for a,b in zip(end,end[1:])) or end[-2]>=end[-1]:
        raise ValueError("请按时间先后填写四个边界，回场后至少保留一帧")
    if any(a==b and c!=d for a,b,c,d in zip(source,source[1:],end,end[1:])):
        raise ValueError("原本为空的分段不能直接拉长，请先在完整时间轴添加镜头")
    def convert(frame):
        for a,b,c,d in zip(source,source[1:],end,end[1:]):
            if frame<=b:
                return c if a==b else c+round((frame-a)*(d-c)/(b-a))
        return end[-1]
    out=deepcopy(sequence);before={};after={}
    for t in out["tracks"]:
        for clip in t["clips"]:
            old=clip["start"];new=convert(old);finish=convert(clip["end"])
            if new>=finish:raise ValueError("该时长会压掉片段 "+clip["id"]+"，请延长所在分段")
            before[clip["id"]]=old;after[clip["id"]]=new
            for layer in [clip,*clip.get("parts",[])]:
                for field in ("keys","images"):
                    if field not in layer:continue
                    values={}
                    for row in layer[field]:
                        at=min(finish-new-1,max(0,convert(old+row["at"])-new))
                        values[at]=dict(row,at=at)
                    layer[field]=list(values.values())
            clip.update(start=new,end=finish)
    for event in out["events"]:
        cid=event.get("clip")
        absolute=convert(event["frame"]+before.get(cid,0))
        if cid:
            clip=next(c for t in out["tracks"] for c in t["clips"] if c["id"]==cid)
            absolute=min(absolute,clip["end"]-1)
        event["frame"]=max(0,min(end[-1]-1,absolute)-after.get(cid,0))
    out["duration"]=end[-1]
    if "fieldAt" in out["cinema"]:
        out["cinema"]["fieldAt"]=convert(out["cinema"]["fieldAt"])
    out["cinema"].update(openingEnd=end[1],closingStart=end[2],returnAt=end[3],clock="authored60")
    return out


def action_clip(motion,action):
    if action not in ACTIONS:raise ValueError("请选择待机、跑动、普攻或受击")
    cid="rig2d-attack" if action=="attack" and motion.get("rig2d") else motion.get("slots",{}).get(action)
    clip=motion.get("clips",{}).get(cid)
    if not clip:raise ValueError("请先保存分件骨架或导入一份已有动作的制作稿")
    return cid,clip


def clip_for(scene,tid,cid,kind):
    track=next((t for t in scene["tracks"] if t["id"]==tid and t["kind"] in kind),None)
    clip=next((c for c in (track or {}).get("clips",[]) if c["id"]==cid),None)
    if not clip:raise ValueError("目标轨道或片段已经变化，请重新选择")
    return clip


def reference_groups(scene):
    angles=[];paths=[]
    for t in scene["tracks"]:
        for c in t["clips"]:
            if t["kind"] in ("actor","effect") and c.get("images"):
                angles.append((t["id"],c["id"]))
            if t["kind"]=="effect" and ("trail" in c["id"] or c.get("anchor") or t["id"] in ("rush","sweep","wake","stage-travel") or c.get("program")=="trail"):
                paths.append((t["id"],c["id"]))
    return angles,paths


class CinemaWorkshop(Workshop):
    library=LIBRARY
    receipt_name="verified-creature-cinema-v2-runtime.json"

    def __init__(self,studio):
        super().__init__(studio)
        self.root=studio.directory/"cinema-projects"

    def routes(self):
        routes={k.replace("/creature-workshop/","/creature-cinema/"):v for k,v in super().routes().items()}
        routes.update({"/api/creature-cinema/"+n:getattr(self,n.replace("-","_")) for n in
                       ("lesson","author","legacy","import-legacy","package-file","package","exposure","delivery")})
        if getattr(self.studio,"creature_turn",False):
            from studio_recovery_lessons import practice, review
            routes["/api/creature-cinema/recovery-practice"]=lambda body:practice(self,body)
            routes["/api/creature-cinema/recovery-review"]=lambda body:review(self,body)
        return routes

    def delivery(self,b):
        from studio_cinema_release import scope
        _,meta,doc,_=self.context(b)
        return {"cinema":scope(self.studio.directory,scoped_document(doc,[meta["owner"]])),
                "active":read(self.studio.manifest).get("player"),"exercise":self.studio.offline_exercise}

    def catalog(self,b):
        result=super().catalog(b)
        if getattr(self.studio,"creature_turn",False):
            from studio_recovery_lessons import public
            result["recoveryReview"]=[]
            for project in result["projects"]:
                lesson=public(self.studio,project)
                if lesson and not lesson["isPractice"]:
                    result["recoveryReview"].append(dict(project=project["id"],name=lesson["name"],
                        id=lesson["id"],path=lesson["path"],audioVerified=lesson["audioVerified"]))
        return result

    def image(self,b):
        if b.get("byContent") is not True or b.get("slot"):return super().image(b)
        from hashlib import sha256
        raw=base64.b64decode(b["image"],validate=True)
        if not raw or len(raw)>20*1024*1024 or not str(b["name"]).lower().endswith(".png"):raise ValueError("请选择不超过20 MiB的 PNG")
        identifier="cine-"+sha256(raw).hexdigest()[:32]
        local,m,doc,version=self.context(b)
        if identifier in doc["assets"]:return dict(asset=identifier,work=self.open({"project":m["id"]}))
        if b.get("base")!=version:raise ValueError("制作稿已变更，请重新打开后再导入")
        self.checkpoint(local,doc,"导入动作原画前")
        local.image(dict(id=identifier,name=b["name"],image=b["image"]),doc)
        local.save(doc)
        return dict(asset=identifier,work=self.finish(local,m))

    def exposure(self,b):
        from studio_cinema_exposure import handle
        return handle(self,b)

    def upload_file(self,identifier):
        if not re.fullmatch(r"[0-9a-f]{24}",identifier or ""):raise ValueError("源包传输编号无效")
        return self.root/"uploads"/(identifier+".upload")

    def package_file(self,b):
        if b.get("begin"):
            total=integer(b["size"],1,256*1024*1024,"源包字节数（最大256 MiB）")
            identifier=token_hex(12);dest=self.upload_file(identifier)
            dest.parent.mkdir(parents=True,exist_ok=True)
            for old in dest.parent.glob("*.upload"):
                if re.fullmatch(r"[a-f0-9]{24}\.upload",old.name) and old.stat().st_mtime<time.time()-86400:old.unlink(missing_ok=True)
            if shutil.disk_usage(dest.parent).free<total+16*1024*1024:raise ValueError("临时磁盘空间不足，请改为输入本机 ZIP 路径")
            dest.touch(exist_ok=False)
            return {"id":identifier,"offset":0}
        p=self.upload_file(b.get("id"))
        if b.get("cancel"):
            p.unlink(missing_ok=True);return {}
        offset=integer(b.get("offset"),0,256*1024*1024,"文件位置")
        data=base64.b64decode(b.get("data",""),validate=True)
        if not 1<=len(data)<=2*1024*1024 or offset+len(data)>256*1024*1024:raise ValueError("源包分块大小无效")
        if p.stat().st_size==offset:
            with p.open("ab") as out:out.write(data)
        elif p.stat().st_size>=offset+len(data):
            with p.open("rb") as inp:
                inp.seek(offset)
                if inp.read(len(data))!=data:raise ValueError("该位置已有不同数据，请重新选择 ZIP")
        else:raise ValueError("传输位置不连续，请重选源包")
        return {"offset":offset+len(data)}

    def package(self,b):
        source=self.upload_file(b.get("id")) if b.get("id") else Path(str(b.get("path","")).strip('"'))
        if not source.is_absolute() or not source.is_file() or (not b.get("id") and source.suffix.lower()!=".zip"):
            raise ValueError("请选择本机 ZIP 或填入其完整路径")
        from studio_actor_batch_import import handle
        return handle(self, b, source)

    def legacy(self,_):
        old=Workshop(self.studio)
        return {"items":old.catalog({})["projects"]}

    def import_legacy(self,b):
        old=Workshop(self.studio);local,meta,doc,_=old.context(b)
        project=self.create(dict(example=meta["example"],name=meta["name"],actor=meta["actor"],brief=meta.get("brief","")))
        own,m,_,_=self.context({"project":project["project"]["id"]})
        import_blobs(doc,local.draft.parent,own.draft.parent)
        own.save(doc)
        return self.finish(own,m)

    def player(self):
        receipt=self.studio.directory/self.receipt_name
        if receipt.is_file():
            path=read(receipt).get("player")
            if path and Path(path).is_file():return path
        return None

    def preview_player(self,doc):
        from hashlib import sha256
        from content_studio import player_for
        path=player_for(self.player(),True)
        declared=read(self.studio.directory/self.receipt_name)
        checked=declared.get("playerAssemblySha256")
        if checked and sha256((path.parent/"Brigade_Data/Managed/Assembly-CSharp.dll").read_bytes()).hexdigest()!=checked.lower():
            raise ValueError("隔离候选程序集与该工作台已验指纹不一致，请重新核对运行器")
        return str(path)

    def open(self,b):
        view=super().open(b);view["cinemaTrial"]=bool(self.player())
        if getattr(self.studio,"creature_turn",False):
            from studio_recovery_lessons import public, review_status
            lesson=public(self.studio,view["project"])
            if lesson:
                if "workflowVerified" in lesson and not lesson["isPractice"]:
                    lesson["userReviewed"]=review_status(self.local(view["project"]["id"]),lesson,view["base"])
                view["recoveryLesson"]=lesson
        return view

    def trial(self,b):
        if not self.player():raise ValueError("此版本的 Unity 隔离运行器尚未通过校验，当前可先制作或检查草稿")
        return super().trial(b)

    def reference(self,m,variant,*,installed=False):
        src=self.library/m["example"]/("variant-pack" if variant else "pack")
        pinned=self.root/m["id"]/"lesson-source.json"
        if not installed and pinned.is_file() and variant==m.get("lessonVariant"):
            doc=read(pinned)
            return src,doc,doc["motion"][m["owner"]]
        raw=scoped_document(read(src/"document.json"),[m["table"]+"/"+m["example"]])
        doc=swap_owner(raw,m["example"],m["actor"],m["table"])
        return src,doc,doc["motion"][m["owner"]]

    def lesson(self,b):
        variant=bool(b.get("variant"))
        if b.get("start"):
            p=self.create(dict(example=b["example"],name=b["name"],actor=b.get("actor")))
            p=self.assemble(dict(project=p["project"]["id"],base=p["base"],variant=variant))
            local,m,doc,_=self.context(dict(project=p["project"]["id"]))
            m["lessonVariant"]=variant
            atomic_json(local.directory/"lesson-source.json",doc)
            motion=doc["motion"][m["owner"]]
            for action in ACTIONS:
                _,clip=action_clip(motion,action);frames=clip["frames"]
                total=sum(r["ticks"] for r in frames)
                clip["frames"]=[dict(frames[0],ticks=min(600,total))]
            for scene in motion["ub_sequences"].values():
                angles,paths=reference_groups(scene)
                for tid,cid in angles:
                    c=clip_for(scene,tid,cid,("actor","effect"));c["images"]=c["images"][:1]
                for tid,cid in paths:
                    c=clip_for(scene,tid,cid,("effect",));c.pop("anchor",None)
                    for k in c.get("keys",[]):
                        k["x"]=600;k["y"]=220
                if scene.get("cinema") and scene["duration"]<1792:scene["duration"]+=8
            local.save(doc)
            return self.finish(local,m)
        local,m,doc,_=self.context(b)
        src,ref,model=self.reference(m,m.get("lessonVariant",variant),installed=bool(b.get("installed")))
        current=doc["motion"].get(m["owner"],{})
        # Display only IDs whose source pixels are present in this working copy, throughout arbitrary projects.
        return dict(source=m["example"],actions={a:action_clip(model,a)[1]["frames"] for a in ACTIONS},
                    scenes=model["ub_sequences"],localSlots=list(current.get("ub_sequences",{})),
                    sourceContact=model.get("cinemaContact",model.get("rig2d",{}).get("contact")))

    def author(self,b):
        local,m,doc,current=self.context(b)
        receipt=local.directory/"author-receipt.json"
        request_hash=revision(b)
        if b.get("base")!=current:
            applied=read(receipt) if receipt.is_file() else {}
            if applied.get("request")==request_hash and applied.get("result")==current:
                return self.open(b)
            raise ValueError("另一窗口已修改这份制作稿。当前输入仍保留，请重新核对基础版本。")
        motion=doc.get("motion",{}).get(m["owner"],{})
        op=b["op"];label=""
        if op in ("field-proportion-preview","material-preview","stride-connection","retreat-connection","field-guard") and not self.studio.authoring_preview:
            raise ValueError("此工具正在隔离工作台验收")
        if op=="field-proportion-preview":
            from studio_field_proportions import preview
            return preview(local,doc,motion,b)
        elif op=="material-preview":
            from studio_material_palette import preview
            return preview(local,doc,b)
        elif op=="guard-loop":
            from studio_guard_loop import build
            report=build(local,doc,motion,b)
            if not b.get("confirm"):return report
            label="双脚着地待机循环"
        elif op=="retreat-match":
            from studio_retreat_match import match
            report=match(local,doc,motion,b)
            if not b.get("confirm"):return report
            label="普攻撤步与待机接续"
        elif op=="hurt-motion":
            from studio_hurt_template import plan
            report=plan(local,doc,motion,b)
            if not b.get("confirm"):return report
            label="受击承力与回稳"
        elif op=="stride-connection":
            from studio_stride_connection import plan
            report=plan(local,doc,motion,b)
            if not b.get("confirm"):return report
            label="上步蹬地与落脚接续"
        elif op=="retreat-connection":
            from studio_retreat_connection import plan
            report=plan(local,doc,motion,b)
            if not b.get("confirm"):return report
            label="收枪后撤单帧调整" if b.get("edit") else "收枪卸力与后撤接续"
        elif op=="portrait-icon":
            from studio_character_art import portrait
            report=portrait(local,doc,m,b)
            if not b.get("confirm"):return report
            label="立绘与同源头像"
        elif op=="head-atlas":
            from studio_head_atlas import apply
            report=apply(local,doc,motion,b,owner=m["owner"])
            if not b.get("confirm"):return report
            label="共用轴心的四格头部表情"
        elif op=="outfit-atlas":
            from studio_outfit_atlas import plan
            report=plan(local,doc,motion,b,owner=m["owner"])
            if not b.get("confirm"):return report
            label="按既有轴心替换枪与靴" if b.get("kit")=="equipment" else "按既有轴心替换服装分件"
        elif op=="spear-grip-continuity":
            from studio_grip_continuity import plan
            report=plan(local,doc,motion,b,owner=m["owner"])
            if not b.get("confirm"):return report
            label="右手送枪与左手导枪"
        elif op=="pins":
            rig=motion.get("rig2d")
            if not rig:raise ValueError("请先保存分件骨架或导入已有动作")
            for kind in ("strikePin","hurtPin"):
                coord=b[kind]
                if coord is None:
                    rig.pop(kind,None);continue
                if not isinstance(coord,dict) or set(coord)!={"x","y"} or any(type(v) not in (float,int) or not 0<=v<=1 for v in coord.values()):
                    raise ValueError("接触坐标须在原图内，横纵轴范围均为 0–1")
                rig[kind]={k:round(float(coord[k]),6) for k in ("x","y")}
            label="校准普攻接触位置"
        elif op=="use-rig":
            from studio_rig2d import bake
            action=b["action"];old,clip=action_clip(motion,action);rig=deepcopy(motion["rig2d"])
            rig["actions"]={action:rig["actions"][action]}
            generated=bake(local,doc,rig)
            motion["clips"][old]=generated["rig2d-"+action]
            motion["cinemaActionOverrides"]=[a for a in motion.get("cinemaActionOverrides",[]) if a!=action]
            if action=="attack":motion.pop("cinemaContact",None)
            label="恢复骨架驱动动作"
        elif op=="action":
            action=b["action"];cid,clip=action_clip(motion,action)
            rows=b["frames"]
            if not isinstance(rows,list) or not 1<=len(rows)<=900:raise ValueError("一次动作需要 1–900 张 PNG")
            frames=[]
            for row in rows:
                asset=doc["assets"].get(row.get("asset"),{})
                if not asset.get("file","").endswith(".png"):raise ValueError("请选择当前制作稿中的 PNG")
                f=dict(asset=row["asset"],ticks=integer(row.get("ticks"),1,600,"持帧"))
                for k in ("pivotX","pivotY"):
                    if row.get(k) is not None:f[k]=integer(row[k],-4096,8192,"脚底坐标")
                frames.append(f)
            rig=motion.get("rig2d")
            if action=="attack" and rig:
                default=motion.get("cinemaContact",motion["rig2d"]["contact"])
                hit=integer(b.get("contact",default),8,sum(f["ticks"] for f in frames)-10,"普攻命中帧（前留8帧，后留10帧）")
                if hit!=rig["contact"] or "cinemaContact" in motion:motion["cinemaContact"]=hit
            if not rig:
                actor=next(row for row in doc[m["table"]] if row["id"]==m["actor"])
                existing=clip["frames"][0]["asset"]
                dimensions={(doc["assets"][f["asset"]].get("width"),doc["assets"][f["asset"]].get("height")) for f in frames}
                expected=doc["assets"][existing]
                if dimensions!={(expected.get("width"),expected.get("height"))}:
                    raise ValueError("帧图必须沿用当前画布尺寸与脚底基准。")
                if m["table"]=="characters" and action=="attack":
                    former=next((i for i,f in enumerate(frames,1) if f["asset"]==actor.get("attack")),len(frames)//2+1)
                    pose=integer(b.get("attackPose",former),1,len(frames),"普攻接触图编号")
                    actor["attack"]=frames[pose-1]["asset"]
                if m["table"]=="characters" and action=="idle":actor["idle"]=frames[0]["asset"]
                if m["table"]=="bosses" and action=="idle" and actor.get("art")==existing:
                    actor["art"]=frames[0]["asset"]
            clip["frames"]=frames;motion.setdefault("slots",{})[action]=cid
            if rig:
                overrides=motion.setdefault("cinemaActionOverrides",[])
                if action not in overrides:overrides.append(action)
            label="独立动作原画"
        else:
            slot=b["slot"];scene=motion.get("ub_sequences",{}).get(slot)
            if not scene:raise ValueError("该条目尚未建立这个 UB，请先在第五步创建独立时间轴")
            if op=="sequence":
                clip=clip_for(scene,b["track"],b["clip"],("actor","effect"))
                count=len(b["images"])
                if not 1<=count<=180:raise ValueError("请准备 1–180 张角度原画")
                clip["images"]=[dict(asset=row["asset"],at=integer(row["at"],0,clip["end"]-clip["start"]-1,"原画帧")) for row in b["images"]]
                if clip.get("parts"):
                    if not b.get("replaceParts"):raise ValueError("当前片段使用分件。请确认本片段以导入的角度原画代替分件显示。")
                    clip.pop("parts")
                label="UB 角度原画"
            elif op=="stage-contact":
                from studio_shot_contact import plan
                report,changed=plan(scene,b)
                validate_scene(changed,doc["assets"],native=slot=="native")
                if not b.get("confirm"):return report
                if b.get("token")!=report["token"]:raise ValueError("请先核对本段命中位置的画面调整")
                motion["ub_sequences"][slot]=scene=changed
                label="调整 UB 接触画面位置"
            elif op=="contact-cutouts":
                from studio_contact_cutouts import plan
                report=plan(local,doc,scene,b)
                if not b.get("confirm"):return report
                label="将命中原画拆成可调分件"
            elif op=="title":
                old=scene["title"]
                text=name(str(b["title"]).strip(),"UB 名称")
                scene["title"]=text
                for skill in motion.get("skills",[]):
                    if skill["id"]==slot:
                        skill["name"]=text
                for track in scene["tracks"]:
                    if track["kind"]=="caption":
                        for clip in track["clips"]:
                            if clip.get("text")==old:
                                clip["text"]=text
                label="修改 UB 名称"
            elif op=="timing":
                if b.get("lessonTiming") and "lessonVariant" in m:
                    _,_,original=self.reference(m,m["lessonVariant"])
                    same=original["ub_sequences"][slot]
                    changed=deepcopy(scene)
                    changed.update(duration=same["duration"],cinema=deepcopy(same["cinema"]))
                    for t in same["tracks"]:
                        for c in t["clips"]:
                            dest=clip_for(changed,t["id"],c["id"],(t["kind"],))
                            dest["start"]=c["start"];dest["end"]=c["end"]
                    origin={e["id"]:e for e in same["events"]}
                    for e in changed["events"]:
                        if e["id"] in origin:e["frame"]=origin[e["id"]]["frame"]
                else:changed=adjusted_timing(scene,b["bounds"])
                validate_scene(changed,doc["assets"],native=slot=="native")
                report=dict(before=sections(scene),after=sections(changed),oldEvents=events_at_frames(scene),events=events_at_frames(changed))
                if not b.get("confirm"):return report
                motion["ub_sequences"][slot]=scene=changed;label="分镜节奏"
            elif op in ("ub-detach-part","ub-follow-through"):
                from studio_ub_follow_through import detach,lagged_track
                if op=="ub-detach-part":
                    report=detach(local,doc,scene,b,save=bool(b.get("confirm")))
                    if not b.get("confirm"):return report
                    label="衣料与饰件拆分"
                else:
                    report,changed=lagged_track(scene,b)
                    validate_scene(changed,doc["assets"],native=slot=="native")
                    if not b.get("confirm"):
                        from studio_ub_turn_body import preview
                        peaks=[max(rows,key=lambda row:abs(row["angle"]))["frame"] for rows in report["signals"].values()]
                        report["frames"]=preview(local,doc["assets"],b["track"],scene,changed,report["window"]+peaks)
                        return report
                    if b.get("token")!=report["token"]:raise ValueError("请先重新检查余势预览")
                    motion["ub_sequences"][slot]=scene=changed
                    label="衣料与饰件余势"
            elif op=="head-reaction":
                from studio_character_art import head_reaction
                report,changed=head_reaction(local,doc,scene,b)
                validate_scene(changed,doc["assets"],native=slot=="native")
                if not b.get("confirm"):return report
                motion["ub_sequences"][slot]=scene=changed
                label="UB 视线与表情"
            elif op in ("field-link","field-pullback"):
                from studio_field_link import plan
                report=plan(local,doc,motion,scene,b)
                if not b.get("confirm"):return report
                scene=motion["ub_sequences"][slot]
                label="收招镜头提前回拉" if op=="field-pullback" else "回到战斗待机并接续普攻"
            elif op=="field-guard":
                from studio_field_link import TRACK
                cinema=scene.get("cinema",{})
                return_at=cinema.get("returnAt")
                field_at=cinema.get("fieldAt",return_at)
                layer=next((t for t in scene["tracks"] if t["id"]==TRACK and t.get("binding",{}).get("role")=="caster"),{})
                handoff=next((c for c in layer.get("clips",[]) if c["end"]==field_at and not c.get("muted")),None)
                rig=motion.get("rig2d",{})
                idle=motion.get("clips",{}).get(motion.get("slots",{}).get("idle"),{}).get("frames",[])
                if handoff is None or not idle or rig.get("contactClock")!="receipt-v3":
                    raise ValueError("先将收招接到真实战场，并绑定这个角色的待机原画")
                count=integer(b.get("frames"),0,min(8,field_at-handoff["start"]),"接续帧数")
                changed=deepcopy(scene)
                if count:
                    changed["cinema"]["fieldGuardFrames"]=count
                else:
                    changed["cinema"].pop("fieldGuardFrames",None)
                validate_scene(changed,doc["assets"],native=slot=="native")
                token=revision(dict(scene=scene,idle=idle[0],frames=count))
                if not b.get("confirm"):
                    return dict(token=token,asset=idle[0]["asset"],guardFrom=field_at-count,fieldAt=field_at,
                                returnAt=return_at,sceneFrom=handoff["start"],events=events_at_frames(scene))
                if b.get("token")!=token:raise ValueError("UB 或实战待机已更新，请重新核对接续预览")
                motion["ub_sequences"][slot]=scene=changed
                label="UB 回场消除施放者重影"
            elif op=="spear-return":
                from studio_spear_return import plan
                from studio_ub_turn_body import preview
                from studio_cinema_closeup import active
                reference=None
                reference_id=m.get("readyTurnSupport")
                if m.get("closeupReview")=="rpg-ready-turn" and not reference_id:
                    comparison=local.directory/"gizmo-comparisons.json"
                    reference_id=read(comparison).get("attack",{}).get("beforeRevision") if comparison.is_file() else None
                if b.get("useHistory",True) and reference_id and re.fullmatch("[0-9a-f]{64}",reference_id):
                    source=local.directory/"history"/(reference_id+".json")
                    if source.is_file():
                        archive=read(source)["document"]
                        reference=archive["motion"][m["owner"]]["ub_sequences"].get(slot)
                changed,report=plan(scene,b.get("track"),b.get("template",{}),reference)
                validate_scene(changed,doc["assets"],native=slot=="native")
                if not b.get("confirm"):
                    target=next(t for t in scene["tracks"] if t["id"]==b["track"])
                    last=report["windows"][-1]
                    points={*last.values(),report["contacts"][0]}
                    report["historicSupport"]=bool(reference)
                    report["frames"]=preview(local,doc["assets"],b["track"],scene,changed,
                                             [frame for frame in points if active(target,frame)])
                    return report
                if b.get("token")!=report["token"]:raise ValueError("请重新检查此稿的收枪与脚点")
                motion["ub_sequences"][slot]=scene=changed
                label="持枪卸力与回位"
            elif op=="ready-turn":
                from studio_ready_turn import plan
                report=plan(local,doc,motion,scene,b)
                if not b.get("confirm"):return report
                scene=motion["ub_sequences"][slot]
                label="持枪站姿与肩胯换重"
            elif op=="ub-body-turn":
                from studio_ub_turn_body import plan, preview
                report,changed=plan(scene,b)
                validate_scene(changed,doc["assets"],native=slot=="native")
                if not b.get("confirm"):
                    frames=[report["window"][key] for key in ("start","peak","hipPeak","end")]
                    report["frames"]=preview(local,doc["assets"],b["track"],scene,changed,frames)
                    return report
                if b.get("token")!=report["token"]:raise ValueError("请先核对转体预览，再确认应用")
                motion["ub_sequences"][slot]=scene=changed;label="演出转体"
            elif op in ("ub-parts-split", "ub-part-edit", "ub-linked-parts"):
                from studio_cinema_parts import plan
                report,changed=plan(scene,motion,doc["assets"],b)
                validate_scene(changed,doc["assets"],native=slot=="native")
                if not b.get("confirm"):return report
                if b.get("token")!=report["token"]:raise ValueError("请检查本次分件预览后再应用")
                motion["ub_sequences"][slot]=scene=changed
                label={"ub-parts-split":"演出骨架","ub-part-edit":"演出分件",
                       "ub-linked-parts":"演出机位分件"}[op]
            elif op=="headroom":
                from studio_closeup_headroom import plan
                report,changed=plan(local,doc["assets"],scene,b)
                validate_scene(changed,doc["assets"],native=slot=="native")
                if not b.get("confirm"):return report
                if b.get("token")!=report["token"]:raise ValueError("请重新预检当前镜头")
                motion["ub_sequences"][slot]=scene=changed
                label="近景保留头顶"
            elif op in ("closeup", "art-match"):
                from studio_cinema_closeup import plan
                from studio_cinema_continuity import plan_art_match
                report,changed=(plan_art_match if op == "art-match" else plan)(scene,b)
                validate_scene(changed,doc["assets"],native=slot=="native")
                if not b.get("confirm"):return report
                if b.get("token")!=report["token"]:raise ValueError("请先检查本次取景预览，再确认应用")
                motion["ub_sequences"][slot]=scene=changed;label="同材质近景接续" if op == "art-match" else "近景接续"
            elif op=="path":
                clip=clip_for(scene,b["track"],b["clip"],("effect",));raw=b.get("anchor")
                if raw:
                    person=next((t for t in scene["tracks"] if t["kind"]=="actor" and t["id"]==raw["track"]),None)
                    if not person:raise ValueError("指定的角色轨道不存在")
                    anchor={k:integer(raw.get(k,0),-2400,2400,"局部锚点") for k in ("x","y")};anchor["track"]=person["id"]
                    if raw.get("part"):
                        linked=[c for c in person["clips"] if c["end"]>clip["start"] and c["start"]<clip["end"]]
                        if not linked or any(raw["part"] not in {p["id"] for p in c.get("parts",[])} for c in linked):
                            raise ValueError("所选时间段的角色片段缺少这个骨点，请改用脚底加偏移或切分特效")
                        anchor["part"]=raw["part"]
                    clip["anchor"]=anchor
                else:clip.pop("anchor",None)
                if not isinstance(b["keys"],list) or len(b["keys"])>240:raise ValueError("每段最多 240 个轨迹关键帧")
                clip["keys"]=deepcopy(b["keys"]);label="特效锚点与拖尾路径"
            else:raise ValueError("未识别的分镜编辑操作")
            validate_scene(scene,doc["assets"],native=slot=="native")
        self.checkpoint(local,local.draft_doc(),"编辑"+label+"前")
        atomic_json(receipt,{"request":request_hash,"result":revision(clean_doc(doc))})
        local.save(doc)
        if op=="ready-turn" and not m.get("readyTurnSupport"):
            m["readyTurnSupport"]=current
            atomic_json(local.directory/"work.json",m)
        elif op in ("field-link","field-pullback"):
            m["fieldLinkBase"]=current
            atomic_json(local.directory/"work.json",m)
        return self.finish(local,m)

    def rig(self,b):
        data=b.get("data",{})
        if data.get("command")!="save":return super().rig(b)
        local,m,doc,_=self.context(b,check=True)
        prior=doc.get("motion",{}).get(m["owner"],{})
        overrides=prior.get("cinemaActionOverrides",[])
        previous_rig=prior.get("rig2d",{})
        requested_rig=data.get("rig",{})
        if previous_rig.get("strideConnection") and requested_rig.get("strideConnection"):
            if requested_rig["actions"]["run"]["duration"]!=previous_rig["actions"]["run"]["duration"]:
                raise ValueError("请保留上步时长，锁定的落脚画面才能对应")
        result=super().rig(b)
        if overrides:
            now=local.draft_doc();entry=now["motion"][m["owner"]]
            for action in overrides:
                cid,clip=action_clip(prior,action)
                if action=="run" and prior["rig2d"].get("strideConnection") and entry["rig2d"].get("strideConnection"):
                    from studio_ready_turn import frames_by_tick
                    field=entry["clips"][entry["slots"][action]]
                    old,new=frames_by_tick(clip),frames_by_tick(field)
                    locked=set(prior["rig2d"]["strideConnection"]["locked"])
                    clip=dict(clip,frames=[dict(a if index in locked else b,ticks=1)
                                          for index,(a,b) in enumerate(zip(old,new,strict=True))])
                entry["clips"][cid]=clip;entry["slots"][action]=cid
            entry["cinemaActionOverrides"]=overrides
            if "cinemaContact" in prior:entry["cinemaContact"]=prior["cinemaContact"]
            result["document"]=local.save(now);result["work"]=self.finish(local,m)
        return result

