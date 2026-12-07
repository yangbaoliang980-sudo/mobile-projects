"""Private working copies for authoring a playable creature from parts."""
import base64
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
from io import BytesIO
import json
from zipfile import ZipFile, ZIP_DEFLATED
import re
from secrets import token_hex
from tempfile import TemporaryDirectory

from content_runtime import ROOT, atomic_json, freeze, initial, integer, key, name, read, validate
from studio_history import import_blobs
from studio_reliable import clean_doc, revision, scoped_document
from studio_rig2d import bank
from studio_actor_workflow import ActorWorkflow
from studio_asset_guide import AssetGuide

EXAMPLES = ROOT / "studio-content/creature-workshop"
TYPES = {"lingzhi": ("characters", "铃枝"), "kilnbeast": ("bosses", "窑火驮兽")}
SLOTS = {"characters": ("portrait","icon","skill_icon","idle","attack"), "bosses": ("portrait","icon","art")}
DRAFT_ZIP_LIMIT = 64 * 1024 * 1024


def swap_owner(value, source, target, table):
    if isinstance(value, dict):
        return {swap_owner(k,source,target,table):swap_owner(v,source,target,table) for k,v in value.items()}
    if isinstance(value, list):
        return [swap_owner(v,source,target,table) for v in value]
    if isinstance(value,str):
        return {source:target,table+"/"+source:table+"/"+target,
                "CONTENT_CHAR_"+source.upper():"CONTENT_CHAR_"+target.upper(),
                "CONTENT_BOSS_"+source.upper():"CONTENT_BOSS_"+target.upper()}.get(value,value)
    return value


class Workshop:
    library=EXAMPLES
    receipt_name="verified-creature-workshop-runtime.json"

    def __init__(self,studio):
        self.studio=studio
        self.root=studio.directory/"creature-projects"
        self.locals={}

    def routes(self):
        return {"/api/creature-workshop/"+n:getattr(self,n.replace("-","_")) for n in
                ("catalog","create","open","assemble","edit","rig","ub","image","trial","resume","return-frame",
                 "history","restore","apply","image-start","image-poll","export","receive","effects","remember","quality")}

    def quality(self,b):
        from studio_creature_quality import inspect
        return inspect(self,b)

    def remember(self,b):
        self.folder(b["project"])
        atomic_json(self.root/"last-open.json",dict(project=b["project"],step=integer(b["step"],1,7,"步骤")))
        return {}

    def effects(self,b):
        from studio_creature_effects import handle
        return handle(self,b)

    def catalog(self,_):
        rows=[]
        for ex,(table,label) in TYPES.items():
            folder=self.library/ex
            file=folder/"pack/document.json"
            row=next((r for r in read(file)[table] if r["id"]==ex),{}) if file.is_file() else {}
            rows.append(dict(id=ex,table=table,name=row.get("name",label),ready=bool(row)))
        saved=[read(p) for p in self.root.glob("*/work.json") if p.is_file()]
        last=self.root/"last-open.json"
        return dict(examples=rows,projects=sorted(saved,key=lambda m:m.get("modified",""),reverse=True),last=read(last) if last.is_file() else None)

    def folder(self,project):
        if not isinstance(project,str) or not re.fullmatch("[a-f0-9]{16}",project):
            raise ValueError("请选择一份制作稿")
        path=self.root/project
        if not (path/"work.json").is_file():
            raise ValueError("制作稿不存在")
        return path

    def local(self,project):
        folder=self.folder(project)
        if project not in self.locals:
            local=self.studio.__class__(folder,self.studio.manifest)
            local.reliable=True
            local.ub_player=lambda isolated=True:self.player() if isolated else None
            local.ready=local.ub_player
            self.locals[project]=local
        return self.locals[project]

    def player(self):
        receipt=self.studio.directory/self.receipt_name
        return read(receipt)["player"] if receipt.is_file() else self.studio.ub_player()

    def create(self,body):
        from studio_actor_assembly import articulation, design
        example=body.get("example")
        if example not in TYPES:
            raise ValueError("请选择一种体型样例")
        table=TYPES[example][0]
        title=name(body["name"],"名称").strip()
        actor=key(body.get("actor") or ("cw-"+token_hex(5)),"条目 ID")
        brief=str(body.get("brief",""))[:2000]
        spec=design(table,brief)
        spec["name"]=title
        row,_=articulation(table,spec,actor)
        doc=initial()
        doc[table]=[row]
        doc["workshop_notes"]={"brief":brief}
        project=token_hex(8)
        folder=self.root/project
        formal=self.studio.draft_doc()
        owner=table+"/"+actor
        baseline=self.binding(formal,table,actor)
        now=datetime.now(timezone.utc).isoformat()
        atomic_json(folder/"draft/document.json",doc)
        atomic_json(folder/"work.json",dict(id=project,actor=actor,owner=owner,example=example,table=table,
                    name=title,brief=brief,baseline=revision(baseline),modified=now))
        return self.open({"project":project})

    @staticmethod
    def binding(doc,table,actor):
        return dict(row=next((r for r in doc[table] if r["id"]==actor),None),motion=doc.get("motion",{}).get(table+"/"+actor))

    def context(self,b,*,check=False):
        local=self.local(b["project"])
        meta=read(local.directory/"work.json")
        doc=clean_doc(local.draft_doc())
        current=revision(doc)
        if check and b.get("base")!=current:
            raise ValueError("另一窗口已修改这份制作稿。当前输入仍保留，请重新打开制作稿核对版本后再提交。")
        return local,meta,doc,current

    def open(self,b):
        local,m,doc,rev=self.context(b)
        from studio_actor_workflow import placement_choices
        guide=EXAMPLES/m["example"]/"guide.json"
        return dict(project=m,base=rev,document=doc,guide=read(guide).get("steps",[]) if guide.is_file() else [],
                    routes=placement_choices(self.studio.draft_doc()) if m["table"]=="bosses" else {},
                    imageJobs=read(local.directory/"image-selection.json") if (local.directory/"image-selection.json").is_file() else {},
                    sessions=read(local.directory/"sessions.json")
                    if (local.directory/"sessions.json").is_file() else {},frameReturn=
                    (self.studio.directory/self.receipt_name).is_file())

    def checkpoint(self,local,doc,label):
        doc=clean_doc(doc)
        marker=local.directory/"history"/(revision(doc)+".json")
        if not marker.exists():
            atomic_json(marker,dict(label=label,at=datetime.now(timezone.utc).isoformat(),document=doc))

    def finish(self,local,m):
        row=next(r for r in local.draft_doc()[m["table"]] if r["id"]==m["actor"])
        m.update(name=row["name"],brief=read(local.draft).get("workshop_notes",{}).get("brief",m["brief"]),
                 modified=datetime.now(timezone.utc).isoformat())
        atomic_json(local.directory/"work.json",m)
        return self.open({"project":m["id"]})

    def assemble(self,b):
        local,m,doc,_=self.context(b,check=True)
        source=self.library/m["example"]/("variant-pack" if b.get("variant") else "pack")
        if not (source/"document.json").is_file():
            raise ValueError("对应样例资源包尚未安装")
        from studio_creature_examples import build_example
        loaded=build_example(local,m["example"],variant=bool(b.get("variant")),library=self.library)
        raw=scoped_document(loaded,[m["table"]+"/"+m["example"]])
        out=swap_owner(raw,m["example"],m["actor"],m["table"])
        out[m["table"]][0]["name"]=m["name"]
        out["workshop_notes"]=dict(doc.get("workshop_notes",{"brief":m["brief"]}))
        self.checkpoint(local,doc,"套入样例前")
        local.save(out)
        return self.finish(local,m)

    def edit(self,b):
        local,m,doc,_=self.context(b,check=True)
        row=next(r for r in doc[m["table"]] if r["id"]==m["actor"])
        if "name" in b:
            row["name"]=name(b["name"],"名称")
        if "brief" in b:
            m["brief"]=str(b["brief"])[:2000]
            doc.setdefault("workshop_notes",{})["brief"]=m["brief"]
        stats=b.get("stats",{})
        if m["table"]=="characters":
            for field in ("hp","attack_power","defense","speed","growth","skill_power"):
                if field in stats:row[field]=integer(stats[field],1,1000 if field=="skill_power" else 99999,field)
            for field,allowed in (("affinity",("physical","magic")),("position",("front","middle","back"))):
                if field in stats:
                    if stats[field] not in allowed:raise ValueError("未知"+field)
                    row[field]=stats[field]
            if "skill" in stats:row["skill"]=name(stats["skill"],"技能名称")
        elif "level" in stats:
            index=integer(stats["level"],1,len(row["levels"]),"难度")-1
            for f,lo,hi in (("hp",1,10000000),("attack",1,1000000),("armour",0,90),("phase_bonus",0,1000000),("enrage_turn",1,300)):
                if f in stats:row["levels"][index][f]=integer(stats[f],lo,hi,f)
        if m["table"]=="bosses":
            from content_runtime import validate_rule
            if "rules" in b:
                if not isinstance(b["rules"],list) or len(b["rules"])>32:raise ValueError("最多支持 32 个机制")
                for rule in b["rules"]:validate_rule(rule)
                row["rules"]=b["rules"]
            if "placement" in b:
                from studio_actor_workflow import set_placement
                plan=dict(b["placement"])
                if plan.get("mode") not in ("unplaced","new","existing"):raise ValueError("请选择有效的出场方式")
                target=clean_doc(self.studio.draft_doc())
                target["bosses"]=[r for r in target["bosses"] if r["id"]!=m["actor"]]+[row]
                plan["before"]=self.placement_version(target,m["actor"],plan)
                set_placement(target,row,plan)
                doc["workshop_placement"]=plan
        self.checkpoint(local,clean_doc(local.draft_doc()),"修改设计前")
        local.save(doc)
        return self.finish(local,m)

    @staticmethod
    def placement_version(doc,actor,plan):
        table=plan.get("table")
        if table not in ("adventure","dawn"):return revision(None)
        routeid=plan.get("route") if plan.get("mode")=="existing" else "boss-"+actor[:36]
        route=next((r for r in doc[table] if r["id"]==routeid),None)
        target=next((n for n in (route or {}).get("nodes",[]) if n["id"]==plan.get("node")),None) if plan.get("mode")=="existing" else route
        return revision(target)

    def rig(self,b):
        payload=dict(b["data"])
        action=payload.get("command")
        write=action in ("save","import","snapshot")
        if action in ("pending","discard-pending"):
            from rig2d_rules import validate as validate_rig
            local,m,doc,_=self.context(b)
            file=local.directory/"pending-rig.json"
            if action=="discard-pending":
                if file.exists() and read(file).get("base")==payload.get("base"):file.unlink()
                return {}
            state=payload["state"]
            current=doc.get("motion",{}).get(m["owner"],{}).get("rig2d")
            if current!=state.get("base"):
                raise ValueError("动作制作稿的基础版本已变化，请保留此窗口并重新核对。")
            validate_rig(state["rig"],doc["assets"],complete=False)
            atomic_json(file,state)
            return {}
        local,m,doc,_=self.context(b,check=write)
        if action=="trial":
            return self.trial(dict(b,mode="custom",action=payload.get("action","attack")))
        if write:self.checkpoint(local,doc,"修改分件与动作前")
        result=bank(local,dict(payload,table=m["table"],id=m["actor"]))
        if action=="open":
            file=local.directory/"pending-rig.json"
            result["pending"]=read(file) if file.is_file() else None
        if action=="save":
            (local.directory/"pending-rig.json").unlink(missing_ok=True)
            generated=result["document"]
            entry=generated["motion"][m["owner"]]
            row=generated[m["table"]][0]
            idle=entry["clips"]["rig2d-idle"]["frames"][0]["asset"]
            if m["table"]=="bosses" and not row.get("art"):row["art"]=idle
            if m["table"]=="characters":
                if not row.get("idle"):row["idle"]=idle
                if not row.get("attack"):
                    at=0
                    for f in entry["clips"]["rig2d-attack"]["frames"]:
                        if at<=entry["rig2d"]["contact"]<at+f["ticks"]:
                            row["attack"]=f["asset"]
                            break
                        at+=f["ticks"]
            result["document"]=local.save(generated)
        if write:result["work"]=self.finish(local,m)
        return result

    def ub(self,b):
        op=b["op"]
        payload=dict(b.get("data",{}))
        write=op in ("save","video","baked")
        local,m,doc,_=self.context(b,check=write)
        payload["owner"]=m["owner"]
        if op=="read":return local.ub_info(m["owner"],payload["slot"])
        if op=="render-status":
            import shutil
            proc=local.launches.get("ub-edit")
            free=shutil.disk_usage(local.directory).free
            if free<64*1024*1024:message="磁盘可用空间不足 64 MiB；腾出空间后可以重试同一帧。"
            elif proc and proc.poll() is not None:message="Unity 渲染器已经退出（"+str(proc.returncode)+"），重试会重新启动同一帧。"
            else:message="Unity 仍未返回这一帧，可在当前帧点「重新渲染当前帧」。"
            return {"message":message}
        if op=="play":
            return local.start_preview(dict(payload,mode="ub-play"))
        import studio_ub_media
        ops={"save":local.ub_save,"contact-plan":local.ub_contact_plan,"choreography":local.ub_choreography,
             "render":local.ub_render,"baked":local.ub_baked,"video":lambda d:studio_ub_media.ingest(local,d),
             "video-plan":lambda d:studio_ub_media.replacement(d["sequence"],doc["assets"],d)}
        if op not in ops:raise ValueError("未知时间轴操作")
        if write:self.checkpoint(local,doc,"修改 UB 前")
        result=ops[op](payload)
        if write:result["work"]=self.finish(local,m)
        return result

    def image(self,b):
        local,m,doc,_=self.context(b,check=True)
        slot=b.get("slot")
        if slot and slot not in SLOTS[m["table"]]:
            raise ValueError("当前条目没有这个图片位")
        asset="cw-"+token_hex(12)
        self.checkpoint(local,doc,"替换素材前")
        local.image(dict(id=asset,name=b["name"],image=b["image"]),doc)
        if slot:
            if not doc["assets"][asset]["file"].endswith(".png"):
                raise ValueError("该位置需要图片")
            doc[m["table"]][0][slot]=asset
        local.save(doc)
        return dict(asset=asset,work=self.finish(local,m))

    def media(self,project,asset):
        local=self.local(project)
        doc=read(local.draft)
        row=doc["assets"].get(asset)
        if not row:raise ValueError("找不到该素材")
        return local.draft.parent/"blobs"/row["file"]

    def ub_frame(self,project,session,stamp):
        local=self.local(project)
        if getattr(local,"ub_session",None)!=session:raise ValueError("实机帧不属于当前制作稿")
        data=(local.preview/session/"ub-frame.jpg").read_bytes()
        if data[:16]!=stamp.encode("ascii"):raise ValueError("实机正在绘制此帧")
        return data[16:]

    def export(self,b):
        local,m,doc,_=self.context(b)
        stream=BytesIO()
        with ZipFile(stream,"w",ZIP_DEFLATED) as z:
            for filename,data in (("recipe.json",{"schema":1,"example":m["example"],"actor":m["actor"],"brief":m["brief"]}),("document.json",doc)):
                z.writestr(filename,json.dumps(data,ensure_ascii=False).encode("utf-8"))
            for filename in sorted({a["file"] for a in doc["assets"].values()}):
                z.write(local.draft.parent/"blobs"/filename,"blobs/"+filename)
            pending=local.directory/"pending-rig.json"
            if pending.is_file():z.write(pending,"pending-rig.json")
        raw=stream.getvalue()
        if len(raw)>DRAFT_ZIP_LIMIT:raise ValueError("制作稿超过 64 MiB，请拆分后导出")
        return dict(name=m["actor"]+".zip",data=base64.b64encode(raw).decode("ascii"))

    def receive(self,b):
        raw=base64.b64decode(b["data"],validate=True)
        if len(raw)>DRAFT_ZIP_LIMIT:raise ValueError("制作稿 ZIP 最大 64 MiB")
        self.root.mkdir(parents=True,exist_ok=True)
        with ZipFile(BytesIO(raw)) as z, TemporaryDirectory(dir=self.root) as temp:
            members=z.infolist()
            if len(members)>4200 or sum(f.file_size for f in members)>96*1024*1024:
                raise ValueError("制作稿解压后最大 96 MiB、4200 项")
            names={f.filename for f in members}
            if len(names)!=len(members):raise ValueError("制作稿 ZIP 中有重复路径")
            folder=Path(temp)
            for entry in members:
                fn=entry.filename
                if fn not in ("recipe.json","document.json","pending-rig.json") and not re.fullmatch("blobs/[0-9a-f]{64}[.](png|wav|mp4)",fn):
                    raise ValueError("制作稿包含不支持的文件")
                if entry.file_size>32*1024*1024:raise ValueError("单项文件过大")
                p=folder/fn;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(z.read(entry))
            spec=read(folder/"recipe.json")
            if spec.get("schema")!=1 or spec.get("example") not in TYPES:raise ValueError("制作稿规格不符")
            doc=clean_doc(read(folder/"document.json"))
            validate(doc,folder,complete=False,hashes=True)
            table=TYPES[spec["example"]][0]
            actor=key(spec.get("actor"),"条目 ID")
            if len(doc[table])!=1 or doc[table][0].get("id")!=actor:raise ValueError("单项制作稿必须包含对应的唯一条目")
            if set(doc)-{"schema","home","assets","resource_overrides","builtin","characters","bosses","adventure","dawn","motion","workshop_notes","workshop_placement"}:
                raise ValueError("单项制作稿包含其他编辑范围")
            if doc["bosses" if table=="characters" else "characters"] or set(doc.get("motion",{}))-{table+"/"+actor}:
                raise ValueError("此制作稿包含其他角色或 Boss")
            project=token_hex(8)
            prepared=folder/"prepared"
            pending=folder/"pending-rig.json"
            if pending.is_file():
                from rig2d_rules import validate as validate_rig
                queued=read(pending)
                validate_rig(queued["rig"],doc["assets"],complete=False)
                atomic_json(prepared/"pending-rig.json",queued)
            meta=dict(id=project,actor=actor,owner=table+"/"+actor,example=spec["example"],table=table,
                      name=name(doc[table][0]["name"],"名称"),brief=str(spec.get("brief",""))[:2000],
                      baseline=revision(self.binding(self.studio.draft_doc(),table,actor)),modified=datetime.now(timezone.utc).isoformat())
            atomic_json(prepared/"draft/document.json",doc)
            atomic_json(prepared/"work.json",meta)
            if (folder/"blobs").is_dir():(folder/"blobs").rename(prepared/"draft/blobs")
            prepared.rename(self.root/project)
            return self.open({"project":project})

    def image_start(self,b):
        from studio_creature_images import start
        local,m,doc,_=self.context(b)
        source=self.media(m["id"],b["asset"]).read_bytes() if b.get("asset") else None
        slot=str(b.get("slot",""))[:96]
        result=start(local.directory,str(b.get("prompt",""))[:4000],slot,source)
        path=local.directory/"image-selection.json"
        jobs=read(path) if path.is_file() else {}
        jobs[slot]=dict(job=result["job"],asset=b.get("asset"),base=self.context(b)[3])
        atomic_json(path,jobs)
        return result

    def image_poll(self,b):
        from studio_creature_images import poll
        return poll(self.local(b["project"]).directory,b["job"])

    def preview_player(self,doc):
        from studio_actor_runtime import select
        return select(self.studio.directory,self.player(),doc,"preview")

    def trial(self,b):
        local,m,doc,version=self.context(b,check=True)
        mode=b.get("mode")
        if mode not in ("custom","copy"):raise ValueError("请选择隔离试玩方式")
        _,pack,stage=ActorWorkflow(AssetGuide(local)).trial_document(m["table"],m["actor"],b.get("difficulty",1),full=doc)
        motion=pack.get("motion",{}).get(m["owner"],{})
        if not motion.get("rig2d"):raise ValueError("先导入分件并在骨架编辑器中保存动作")
        mark=dict(id=m["id"],owner=m["owner"],actor=m["actor"],revision=version,difficulty=b.get("difficulty",1),
                  action=str(b.get("action","attack"))[:32],frame=max(0,min(int(b.get("frame",0)),10000)),
                  track=str(b.get("track","actor"))[:120])
        with TemporaryDirectory(dir=local.directory) as tmp:
            folder=Path(tmp)
            import_blobs(pack,local.draft.parent,folder)
            if mode=="copy":
                if self.studio.offline_exercise:
                    from studio_creature_practice import exercise_source
                    path=exercise_source(self.studio)/"pack/document.json"
                else:path=read(self.studio.manifest).get("content_pack")
                if path:
                    baseline=read(path)
                    import_blobs(baseline,Path(path).parent,folder)
                    for table in ("characters","bosses","adventure"):
                        additions={r["id"]:r for r in pack[table]}
                        baseline[table]=[r for r in baseline[table] if r["id"] not in additions]+list(additions.values())
                    for table in ("assets","motion"):baseline.setdefault(table,{}).update(pack.get(table,{}))
                    pack=baseline
            only_actions = getattr(self.studio, "creature_turn", False) and b.get("onlyActions") is True
            if only_actions:
                from studio_turn_authoring import diagnostic_projection
                pack = diagnostic_projection(pack, m["owner"])
                mark["onlyActions"] = True
            freeze(pack,folder)
            seed={"stage":stage}
            if mode=="custom":
                seed["level"]=10
                if m["table"]=="characters":seed["team"]=["CONTENT_CHAR_"+m["actor"].upper()]
            player=self.preview_player(pack)
            result=self.studio.start_preview(dict(mode=mode,seed=seed),document_override=pack,player_override=player,
                             copy_seed=mode=="copy",source_override=folder,workshop=mark)
        path=local.directory/"sessions.json"
        sessions=read(path) if path.is_file() else {}
        sessions[mode]=result["id"]
        atomic_json(path,sessions)
        return result

    def session(self,b):
        local,m,_,_=self.context(b)
        sessions=local.directory/"sessions.json"
        sid=read(sessions).get(b.get("mode","custom")) if sessions.exists() else None
        if not sid:raise ValueError("请先启动这份制作稿的隔离试玩")
        path=self.studio.preview/sid
        desc=read(path/"session.json")
        if desc.get("workshop",{}).get("id")!=m["id"]:raise ValueError("隔离会话与制作稿不匹配")
        return path,desc

    def resume(self,b):
        path,desc=self.session(b)
        proc=self.studio.launches.get(desc["mode"])
        if proc and proc.poll() is None:raise ValueError("请先从 Unity 正常退出同类型试玩")
        from content_studio import player_for
        player_for(desc["player"],True)
        return self.studio.run_session(path/"session.json",desc["mode"])

    def return_frame(self,b):
        path,desc=self.session(b)
        record=path/"workshop-return.json"
        if not record.is_file():raise ValueError("Unity 尚未返回帧。请在实战按 F8，选择轨道后点「返回此帧编辑」。")
        mark=read(record)
        origin=desc["workshop"]
        if any(mark.get(k)!=origin[k] for k in ("id","owner","revision")):raise ValueError("返回帧所属版本与此场试玩不匹配")
        return dict(bookmark=mark,changed=self.context(b)[3]!=origin["revision"])

    def history(self,b):
        local,_,_,current=self.context(b)
        rows=[]
        for file in (local.directory/"history").glob("*.json"):
            entry=read(file)
            if file.stem!=current:rows.append(dict(base=file.stem,label=entry["label"],at=entry["at"]))
        return dict(items=sorted(rows,key=lambda r:r["at"],reverse=True))

    def restore(self,b):
        local,m,doc,_=self.context(b,check=True)
        rev=b["target"]
        if not re.fullmatch("[0-9a-f]{12,64}",rev):raise ValueError("历史版本无效")
        entry=read(local.directory/"history"/(rev+".json"))
        self.checkpoint(local,doc,"恢复历史前")
        local.save(entry["document"])
        return self.finish(local,m)

    def apply(self,b):
        local,m,doc,_=self.context(b,check=True)
        if m.get("recoveryLesson"):
            raise ValueError("这份制作稿属于独立练习，请从原制作稿应用内容")
        owner,table,actor=m["owner"],m["table"],m["actor"]
        pack=scoped_document(doc,[owner])
        freeze(pack,local.draft.parent)
        dest=clean_doc(self.studio.draft_doc())
        present=self.binding(dest,table,actor)
        new=self.binding(pack,table,actor)
        plan=doc.get("workshop_placement")
        route_changed=False
        route_before=None
        if plan and plan.get("mode")!="unplaced":
            from studio_actor_workflow import set_placement
            route_before=self.placement_version(dest,actor,plan)
            edited=deepcopy(dest)
            edited[table]=[r for r in edited[table] if r["id"]!=actor]+[new["row"]]
            set_placement(edited,new["row"],plan)
            route_changed=route_before!=self.placement_version(edited,actor,plan)
            if route_changed and route_before!=plan.get("before") and route_before!=m.get("appliedPlacement"):
                raise ValueError("要绑定的挑战已由其他窗口改动，请重新选择并核对挑战。")
        if present==new and not route_changed:return dict(unchanged=True)
        if revision(present)!=m["baseline"]:raise ValueError("目标条目已另行修改。请新建另一个条目 ID 或恢复目标版本再应用。")
        if not b.get("confirm"):
            return dict(target=owner,name=new["row"]["name"],assets=len(pack["assets"]),
                        actions=list(new["motion"].get("slots",{})) if new["motion"] else [],placement=plan if route_changed else None,base=b["base"])
        import_blobs(pack,local.draft.parent,self.studio.draft.parent)
        dest[table]=[r for r in dest[table] if r["id"]!=actor]+[deepcopy(new["row"])]
        for asset,data in pack["assets"].items():
            if asset in dest["assets"] and dest["assets"][asset]["file"]!=data["file"]:
                raise ValueError("目标条目已有不同文件使用相同素材 ID："+asset)
            dest["assets"][asset]=data
        if new["motion"] is not None:dest.setdefault("motion",{})[owner]=new["motion"]
        if route_changed:
            set_placement(dest,new["row"],plan)
            m["appliedPlacement"]=self.placement_version(dest,actor,plan)
        self.studio.save(dest)
        m["baseline"]=revision(new)
        atomic_json(local.directory/"work.json",m)
        return dict(applied=True,target=owner)

