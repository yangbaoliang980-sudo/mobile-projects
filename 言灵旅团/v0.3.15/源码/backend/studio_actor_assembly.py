"""Assemble authored actors through the existing content, motion and preview ports."""
import base64
from copy import deepcopy
from io import BytesIO
import json
from pathlib import Path
import re
from secrets import token_hex
from zipfile import ZIP_DEFLATED, ZipFile
from PIL import Image
from studio_creator import CloudPlan, configured_script, invoke, local_status, local_image

from content_runtime import freeze, integer, key, name, read, validate_rule
from motion_rules import validate_motion
from studio_actor_workflow import UB, compile_ub, new_recipe
from studio_assembly_art import flash, hit_audio, sprite, stage_art, still
from studio_asset_guide import SLOTS, inspect_image, png
from studio_motions import actor_details
from studio_reliable import EditConflict, revision


ACTION_LABELS = {"idle":"待机", "run":"移动", "attack":"普攻", "hurt":"受击", "death":"倒地", "victory":"胜利"}
UB_LANES = {"background":"background", "portrait":"portrait", "effect":"effect", "caster":"actor"}
MODELS = {"spine":"Spine 源工程与运行包","live2d":"Live2D 源工程与运行包"}


def specification(table):
    boss = table == "bosses"
    size = 512 if boss else 384
    slots = []
    for field, spec in SLOTS[table].items():
        width, height = spec["size"]
        subject = {
            "portrait":"站立全身，武器与鞋底完整，透明背景。",
            "icon":"从定稿头像裁出正脸，脸部居中，保留辨识度最高的配饰。",
            "idle":"按定稿绘制面朝右的战斗小人，脚底对齐标线。",
            "attack":"同一小人做普攻击中姿势，保留外观、武器和脚底基准。",
            "skill_icon":"画技能的单一易辨图形，无文字，轮廓避开边缘。",
            "art":"按定稿绘制面向左的 Boss 战斗小人，盾牌完整，脚底对齐标线。",
        }[field]
        slots.append(dict(id="art-"+field,label=spec["label"],group="外观",kind="image",required=spec["required"],
                          path=f"art/{field}.png",size=[width,height],purpose=spec["purpose"],
                          prompt=f"使用【外观基准】中的脸、配色和装备。{subject} 输出 {width}×{height} PNG。"))
    for action, label in ACTION_LABELS.items():
        poses = {"idle":"呼吸循环","run":"左右交替迈步","attack":"蓄势、前冲、命中、回位",
                 "hurt":"受力后仰并回稳","death":"重心放低并倒地","victory":"举起武器并定格"}[action]
        slots.append(dict(id="motion-"+action,label=label,group="普通动作",kind="frames",required=False,
                          path=f"actions/{action}/0001.png",size=[size,size],purpose=f"{label}逐帧素材",
                          prompt=f"沿用【战斗小人】的外观与朝向。画出{poses}。每张为 {size}×{size} 透明 PNG，"
                          "脚底基准一致，0001 起连续编号。"))
    for slot_id,label,kind,path,size,prompt,purpose in (
        ("background","UB 背景","image","ub/background.png",[1200,416],"画灯光穿过的拱形镜厅，舞台留空，无文字或人物。","背景轨，可在时间轴按区间编辑"),
        ("portrait","UB 立绘切入","image","ub/portrait.png",[768,1024],"沿用定稿立绘，人物朝镜头露出武器或盾牌，透明背景。","切入轨"),
        ("caster","UB 施放者","frames","ub/caster/0001.png",[size,size],"沿用战斗小人，蓄势、出手、命中、收势，透明 PNG 连续编号。","施放者轨，保留镜头、角色绑定和命中事件"),
        ("effect","UB 命中特效","image","ub/hit-effect.png",[256,256],"绘制由一个命中中心扩散的尖锐光裂，透明背景。","命中特效轨"),
        ("sound","UB 命中音效","audio","ub/hit.wav",None,"制作短促打击，随后金属鸣响或冰裂，无人声与配乐，导出 16 位 PCM WAV。","命中音效事件"),
    ):
        slots.append(dict(id="ub-"+slot_id,label=label,group="技能与 UB",kind=kind,required=False,
                          path=path,size=size,prompt=prompt,purpose=purpose))
    return slots


def design(table, brief):
    boss = table == "bosses"
    colour = "#387fa9" if boss else "#4b4b92"
    for word, value in (("紫","#63449a"),("红","#9a4055"),("青","#287e73"),("绿","#437a49"),("金","#927340")):
        if word in brief:
            colour=value
            break
    if match := re.search(r"#[0-9a-fA-F]{6}\b",brief):
        colour=match[0]
    title = "冻镜守门人" if boss else "星灯巡卫"
    if match := re.search(r"(?:名称|名字|叫作|叫做)\s*[：:=]?\s*「?([^\n，。；」]{1,28})",brief):
        title = match[1].strip()
    if match := re.search(r"「([^」]{1,28})」",brief):
        title = match[1]
    phase = 50
    if match := re.search(r"(\d{1,3})\s*[%％]",brief):
        phase = min(100,max(1,int(match[1])))
    equipment = "staff" if "法杖" in brief else "shield" if boss or "盾" in brief else "spear"
    return dict(name=title, colour=colour, equipment=equipment, threshold=phase, chime="铃" in brief or "鸣" in brief,
                route="adventure" if "冒险" in brief else "dawn")


def articulation(table, data, identifier):
    title = name(data["name"],"条目名称")
    recipe = new_recipe(table)
    boss = table == "bosses"
    if boss:
        phase = data["threshold"]
        actor = dict(id=identifier,name=title,art="",portrait="",icon="",script="",levels=[
            dict(hp=hp,attack=atk,armour=armour,phase_bonus=bonus,enrage_turn=turn)
            for hp,atk,armour,bonus,turn in ((640,19,10,5,8),(1060,27,15,9,7),(1860,39,22,14,6))],
            rules=[dict(trigger="hp_below",threshold=phase,effect="summon",amount=1,turns=1)])
        recipe["placement"].update(mode="new",table=data["route"],title=title+" · 镜厅挑战",
                                   text=f"生命达到 {phase}% 时召唤一个分身。")
        recipe["ub"].update(title="断镜回响",trigger="hp",at=phase)
    else:
        actor = dict(id=identifier,name=title,portrait="",icon="",idle="",attack="",skill_icon="",
                     affinity="magic" if data["equipment"]=="staff" else "physical",position="middle",
                     hp=168,attack_power=25,defense=10,speed=14,growth=5,skill="提灯前刺",skill_power=130,unlock="onboarding")
        recipe["ub"].update(title="点星逐影")
    return actor, recipe


def assets_for(table, data, slots):
    colour, equipment = data["colour"], data["equipment"]
    boss = table == "bosses"
    files={}
    for spec in slots:
        slot=spec["id"]
        if slot.startswith("art-") or slot=="ub-portrait":
            files[spec["path"]]=still(slot.removeprefix("art-"),spec["size"],colour,boss,equipment)
        elif spec["kind"]=="frames":
            action=slot.removeprefix("motion-") if slot.startswith("motion-") else "ub"
            folder=spec["path"].rsplit("/",1)[0]
            for index in range(6):
                files[f"{folder}/{index+1:04}.png"]=png(sprite(spec["size"][0],colour,boss,action,index/5,equipment))
        elif slot=="ub-background":
            files[spec["path"]]=stage_art(colour,boss)
        elif slot=="ub-effect":
            files[spec["path"]]=flash(colour)
        elif slot=="ub-sound":
            files[spec["path"]]=hit_audio(boss,"chime" if data["chime"] else "hit")
    return files


def verify_design(table, value):
    if not isinstance(value,dict):
        raise ValueError("生成工具须返回设计对象")
    check = dict(design(table,""), **{k:v for k,v in value.items() if k in design(table,"")})
    name(check["name"],"条目名称")
    if not re.fullmatch(r"#[0-9a-fA-F]{6}",check["colour"]):
        raise ValueError("主色应为 #RRGGBB")
    if check["equipment"] not in ("spear","shield","staff") or check["route"] not in ("adventure","dawn"):
        raise ValueError("生成工具返回了未支持的武器或关卡类型")
    integer(check["threshold"],1,100,"Boss 触发阈值")
    return check


class Assembly:
    def __init__(self,guide):
        self.guide=guide
        self.studio=guide.studio
        self.cloud=CloudPlan()

    def address(self,body,*,allow_builtin=False):
        table=body["table"]
        if table not in SLOTS:
            raise ValueError("请选择角色或 Boss")
        identifier=body.get("id") or ""
        if allow_builtin and identifier:
            from studio_catalog import game_records
            if any(row["id"]==identifier for row in game_records()[table]):
                return table,identifier
        return table,key(identifier,"条目 ID") if identifier else ""

    def current_slot(self,doc,table,row,slot):
        owner=table+"/"+row["id"]
        entry=doc.get("motion",{}).get(owner,{})
        if slot.startswith("art-"):
            value=row.get(slot[4:],"")
            return [value] if value in doc["assets"] else []
        if slot.startswith("motion-"):
            action=slot[7:]
            clip=entry.get("clips",{}).get(entry.get("slots",{}).get(action,"assembly-"+action),{})
            return [frame["asset"] for frame in clip.get("frames",[])]
        sequence=entry.get("ub_sequences",{}).get(UB,{})
        lane=slot[3:]
        if lane=="sound":
            return [event["asset"] for event in sequence.get("events",[]) if event["kind"]=="sound" and event.get("asset")]
        clips=[clip for track in sequence.get("tracks",[]) if track["kind"]==UB_LANES[lane]
               for clip in track["clips"] if lane!="caster" or clip["id"]=="cast-action"]
        return [image["asset"] for clip in clips for image in clip.get("images",[])] if lane=="caster" else [
            clip["asset"] for clip in clips if clip.get("asset")]

    def inspect(self,body):
        table,identifier=self.address(body,allow_builtin=True)
        doc=self.studio.draft_doc()
        owner=table+"/"+identifier
        row=next((row for row in doc[table] if row["id"]==identifier),None)
        specs=specification(table)
        if identifier and row is None:
            return {"original":actor_details(owner,doc),"slots":specs}
        meta=doc.get("assembly",{}).get(owner,{})
        current={}
        if row:
            for spec in specs:
                values=self.current_slot(doc,table,row,spec["id"])
                current[spec["id"]]={"assets":[{"id":value,**doc["assets"][value]} for value in values if value in doc["assets"]],
                                      "base":revision(values)}
        summon=next((rule for rule in row["rules"] if rule["effect"]=="summon" and rule["trigger"]=="hp_below"),None) if row and table=="bosses" else None
        from studio_motion_import import imports_for, spine_tool
        return dict(slots=specs,current=current,actor=row,profile=meta.get("design",design(table,"")),
                    prompts=meta.get("prompts",{}),runtime=bool(self.studio.ready(True)),quickUb=True,
                    ruleBase=revision(row["rules"]) if row and table=="bosses" else "",
                    summon=summon,
                    modelAssignments=meta.get("models",{}),
                    modelProjects=[dict(id=entry["id"],family=entry["family"],ready=entry.get("ready",False),
                                        motions=entry.get("motions",[]),source=bool(entry.get("source")))
                                   for entry in imports_for(self.studio.directory,owner)] if row else [],
                    spineEditor=bool(spine_tool()),cubismExporter=bool(configured_script("YL_STUDIO_CUBISM_EXPORT_SCRIPT")),
                    sources=[{"id":r["id"],"name":r["name"]} for r in doc[table] if r["id"]!=identifier],
                    generator=bool(configured_script("YL_STUDIO_CREATOR_SCRIPT")),
                    localAI=local_status(),cloudAI=bool(configured_script("YL_STUDIO_CLOUD_CREATOR_SCRIPT")),
                    library=[dict(id=k,name=v.get("name") or v["file"],audio=v["file"].endswith(".wav"))
                             for k,v in doc["assets"].items()])

    def request(self,body,slots):
        return dict(schema=1,table=body["table"],brief=str(body.get("brief",""))[:3000],slots=slots,
                    design=body.get("design"),prompts=body.get("prompts",{}),models=MODELS)

    def cloud_job(self,body):
        table,id=self.address(body)
        spec=next((row for row in specification(table) if row["id"]==body.get("slot")),None)
        if not spec:
            raise ValueError("云端确认支持一次处理一个素材位")
        prompt=str(body.get("prompts",{}).get(spec["id"]) or spec["prompt"])[:3000]
        job={"schema":1,"table":table,"brief":str(body.get("brief",""))[:3000],"slots":[dict(spec,prompt=prompt)]}
        if body.get("reference"):
            doc=self.studio.draft_doc()
            actor=next((row for row in doc[table] if row["id"]==id),None)
            asset=body["reference"]
            if not actor or asset not in self.current_slot(doc,table,actor,spec["id"]):
                raise ValueError("只能选择该素材位当前已保存的素材")
            item=doc["assets"][asset]
            data=(self.studio.draft.parent/"blobs"/item["file"]).read_bytes()
            if len(data)>5*1024*1024:
                raise ValueError("云端参考素材超过 5 MiB")
            job["reference"]={"id":asset,"name":item.get("name",item["file"]),"sha":item["file"],
                              "data":base64.b64encode(data).decode("ascii")}
        return job

    def cloud_confirm(self,body):
        return self.cloud.confirmable(self.cloud_job(body),self.address(body))

    def generate(self,body):
        table,_=self.address(body)
        slots=[spec for spec in specification(table) if not body.get("slot") or spec["id"]==body["slot"]]
        if not slots:
            raise ValueError("找不到要生成的素材位")
        brief=str(body.get("brief",""))[:3000]
        mode=body.get("mode","sample")
        profile=verify_design(table,body.get("design") or design(table,brief))
        files={}
        if mode in ("provider","cloud"):
            if mode=="cloud":
                with self.studio.lock:
                    job=self.cloud_job(body)
                    script=self.cloud.consume(body.get("confirmation"),job,self.address(body))
            else:
                script=configured_script("YL_STUDIO_CREATOR_SCRIPT")
                job=self.request(body,slots)
            if script is None:
                raise ValueError("尚未配置生成工具。可用本机原创样例，或下载 Codex 工作包。")
            payload=invoke(script,job,self.studio.directory)
            profile=verify_design(table,payload.get("design",profile))
            from studio_asset_guide import bundle_files
            files=bundle_files(payload.get("files",[]))
        elif mode=="local-ai":
            if len(slots)!=1 or slots[0]["kind"]!="image":
                raise ValueError("本机图像模型需要选择一处静态素材位")
            spec=slots[0]
            prompt=str(body.get("prompts",{}).get(spec["id"]) or brief or spec["prompt"])[:3000]
            raw=local_image(spec,prompt,integer(body.get("seed",42),0,2**31-1,"生成种子"))
            source,_=inspect_image(raw)
            files={spec["path"]:png(source.resize(spec["size"],Image.Resampling.LANCZOS))}
        elif mode in ("sample","brief"):
            files=assets_for(table,profile,slots)
        else:
            raise ValueError("请选择生成方式")
        mappings={}
        for spec in slots:
            known=[spec["path"]]
            if spec["kind"]=="frames":
                prefix=spec["path"].rsplit("/",1)[0]+"/"
                known=sorted(path for path in files if re.fullmatch(re.escape(prefix)+r"\d{4}\.png",path))
            matches=[path for path in known if path in files]
            if matches:
                mappings[spec["id"]]=matches
        if not mappings:
            raise ValueError("生成结果没有符合素材位路径的文件")
        accepted={path:files[path] for paths in mappings.values() for path in paths}
        with self.studio.lock:
            stage=self.guide.stage(accepted,table)["stage"]
        return dict(stage=stage,mapping=mappings,design=profile,source=mode)

    def borrow(self,body):
        table,identifier=self.address(body)
        target=body["slot"]
        spec=next((item for item in specification(table) if item["id"]==target and item["kind"]=="frames"),None)
        if not spec:
            raise ValueError("请选择普通动作或 UB 施放者")
        doc=self.studio.draft_doc()
        original=next((row for row in doc[table] if row["id"]==body["source"]),None)
        if not original:
            raise ValueError("请选择已有的自建条目")
        donor=self.current_slot(doc,table,original,target)
        if not donor:
            raise ValueError("参考条目尚未配置这个动作")
        if body.get("mode")=="original":
            return {"items":[{"asset":asset} for asset in donor],"note":"整套复用会带入参考条目的外观。"}
        row=next((row for row in doc[table] if row["id"]==identifier),None)
        asset=doc["assets"].get((row or {}).get("art" if table=="bosses" else "idle"))
        if not asset:
            raise ValueError("先放入自己的战斗小人，再借用动作节奏")
        source=inspect_image((self.studio.draft.parent/"blobs"/asset["file"]).read_bytes())[0].convert("RGBA")
        source.thumbnail(spec["size"],Image.Resampling.LANCZOS)
        prefix=spec["path"].rsplit("/",1)[0]
        frames={}
        for i in range(len(donor)):
            frame=Image.new("RGBA",spec["size"])
            offset=round(10*(1-abs(2*i/max(1,len(donor)-1)-1)))
            pose=source.rotate(-offset,Image.Resampling.BICUBIC,center=(source.width/2,source.height*.87))
            frame.alpha_composite(pose,((frame.width-pose.width)//2,(frame.height-pose.height)//2))
            frames[f"{prefix}/{i+1:04}.png"]=png(frame)
        stage=self.guide.stage(frames,table)["stage"]
        return {"items":[dict(stage=stage,file=file) for file in frames],
                "note":"沿用参考帧数，使用自己的小人预览。平移和旋转帧可继续换成逐姿势成品。"}

    def rule(self,body):
        table,identifier=self.address(body)
        if table!="bosses" or not identifier:
            raise ValueError("请先保存 Boss 草稿")
        doc=self.studio.draft_doc()
        row=next((r for r in doc[table] if r["id"]==identifier),None)
        if not row:
            raise ValueError("只能给自建首领套用机制")
        if revision(row["rules"])!=body.get("base"):
            raise EditConflict([dict(path="Boss 规则",base="打开时的规则",mine="冰镜分身",current=row["rules"])])
        threshold=integer(body.get("threshold"),1,100,"分身触发阈值")
        existing=next((rule for rule in row["rules"] if rule["effect"]=="summon" and rule["trigger"]=="hp_below"),None)
        rule=dict(existing or dict(trigger="hp_below",effect="summon",amount=1,turns=1),threshold=threshold)
        if "units" in body:
            from boss_summons import ASSETS
            units=deepcopy(body["units"])
            if not isinstance(units,list) or not 1<=len(units)<=3 or not all(isinstance(unit,dict) for unit in units):
                raise ValueError("请配置 1 至 3 个独立增援")
            for unit in units:
                for field in ASSETS:
                    if isinstance(unit.get(field),dict):
                        unit[field]=self.selections(doc,{"kind":"image"},[unit[field]])[0]
            rule.update(amount=len(units),units=units)
        def art(value,field,required):
            asset=doc["assets"].get(value)
            if not asset or asset["file"].endswith(".wav"):
                raise ValueError(field+"需要已入库图片")
        validate_rule(rule,art)
        if existing is None:
            row["rules"].append(rule)
        else:
            row["rules"][row["rules"].index(existing)]=rule
        return self.studio.save(doc)

    def model(self,body):
        from studio_motion_import import imports_for
        table,id=self.address(body)
        doc=self.studio.draft_doc()
        if not any(row["id"]==id for row in doc[table]):
            raise ValueError("请先保存自建条目")
        slot=body["slot"]
        allowed={"home","dialogue","ub-portrait","ub-caster",*("motion-"+k for k in ACTION_LABELS)}
        if slot not in allowed:
            raise ValueError("请选择骨骼制作位置")
        family=body["family"]
        if family not in ("auto","frames","spine","live2d"):
            raise ValueError("请选择制作格式")
        owner=table+"/"+id
        configured=doc.setdefault("assembly",{}).setdefault(owner,{}).setdefault("models",{})
        if configured.get(slot)!=body.get("base"):
            raise EditConflict([dict(path=slot,base=body.get("base"),mine=family,current=configured.get(slot))])
        item={"family":family}
        if body.get("project"):
            effective=("live2d" if slot in ("home","dialogue","ub-portrait") else "spine") if family=="auto" else family
            package=next((entry for entry in imports_for(self.studio.directory,owner)
                          if entry["id"]==body["project"] and entry["family"]==effective),None)
            if not package:
                raise ValueError("请选择同一条目下匹配的骨骼工程")
            item["project"]=package["id"]
            if body.get("animation"):
                if body["animation"] not in package.get("motions",[]):
                    raise ValueError("动作尚未在运行包中出现")
                item["animation"]=body["animation"]
        configured[slot]=item
        return self.studio.save(doc)

    def selections(self,doc,spec,items):
        if not isinstance(items,list) or not items or len(items)>180 or spec["kind"]!="frames" and len(items)!=1:
            raise ValueError("请为这个素材位选择有效文件")
        ids=[]
        dimensions=set()
        audio=spec["kind"]=="audio"
        for selection in items:
            if selection.get("asset"):
                identifier=selection["asset"]
                item=doc["assets"].get(identifier)
                if not item or item["file"].endswith(".wav")!=audio:
                    raise ValueError("所选素材的类型不符合此位置")
                content=self.studio.draft.parent/"blobs"/item["file"]
                if not audio:
                    dimensions.add(inspect_image(content.read_bytes())[0].size)
            else:
                raw=self.guide.staged_file(selection["stage"],selection["file"])
                if not audio:
                    dimensions.add(inspect_image(raw)[0].size)
                identifier=self.guide.load_asset(doc,selection,audio=audio)
            ids.append(identifier)
        if len(dimensions)>1:
            raise ValueError("同一动作所有帧须使用一致的画布尺寸")
        return ids

    def store_clip(self,doc,owner,action,ids,ticks):
        entry=doc.setdefault("motion",{}).setdefault(owner,{"clips":{},"skills":[]})
        pivot=[]
        for identifier in ids:
            item=doc["assets"][identifier]
            raw=(self.studio.draft.parent/"blobs"/item["file"]).read_bytes()
            width,height=inspect_image(raw)[0].size
            # Battle admission persists the motion snapshot in the integer-only save format.
            pivot.append(dict(asset=identifier,ticks=ticks,pivotX=width//2,pivotY=round(height*334/384)))
        tag="assembly-"+action
        entry["clips"][tag]={"frames":pivot}
        if action!="victory":
            entry.setdefault("slots",{})[action]=tag

    def update_ub(self,doc,owner,component,ids,index):
        entry=doc["motion"][owner]
        sequence=entry["ub_sequences"][UB]
        if component=="sound":
            options=[event for event in sequence["events"] if event["kind"]=="sound"]
            if index>=max(1,len(options)):
                raise ValueError("找不到这个音效事件")
            if options:
                event=options[index]
                event.pop("source",None)
                event["asset"]=ids[0]
            else:
                first=next((event for event in sequence["events"] if event["kind"]=="damage"),sequence["events"][0])
                sequence["events"].append(dict(id="assembly-audio",kind="sound",frame=first["frame"],
                                                ticks=1,asset=ids[0],**({"clip":first["clip"]} if first.get("clip") else {})))
            return
        clips=[clip for track in sequence["tracks"] if track["kind"]==UB_LANES[component]
               for clip in track["clips"] if component!="caster" or clip["id"]=="cast-action"]
        if index>=len(clips):
            raise ValueError("先在详细时间轴创建这个轨道片段")
        clip=clips[index]
        if component!="caster":
            for field in ("source","program"):
                clip.pop(field,None)
            clip["asset"]=ids[0]
            return
        span=clip["end"]-clip["start"]
        if len(ids)>span:
            raise ValueError("图片张数多于该片段的可用帧")
        existing=clip.get("images",[])
        offsets=[frame["at"] for frame in existing] if len(existing)==len(ids) else [i*span//len(ids) for i in range(len(ids))]
        clip["images"]=[dict(at=at,asset=asset) for at,asset in zip(offsets,ids)]
        entry["clips"][UB]["frames"]=[dict(asset=asset,ticks=end-start)
                                   for asset,start,end in zip(ids,offsets,offsets[1:]+[span])]

    def prepare(self,body,doc,*,temporary=False):
        table,id=self.address(body)
        profile=verify_design(table,body.get("design") or design(table,body.get("brief","")))
        owner=table+"/"+(id or ("actor-"+token_hex(5)))
        identifier=owner.split("/")[1]
        specs={row["id"]:row for row in specification(table)}
        replacing=body.get("slots",{})
        if not isinstance(replacing,dict) or not set(replacing)<=set(specs):
            raise ValueError("素材位不在制作清单中")
        current=next((row for row in doc[table] if row["id"]==identifier),None)
        if current is None:
            if id:
                raise ValueError("只能修改现有自建草稿")
            actor,recipe=articulation(table,profile,identifier)
            if body.get("empty"):
                recipe["ub"]["enabled"]=False
                recipe["placement"]["mode"]="unplaced"
            doc[table].append(actor)
        else:
            actor=current
            recipe=None
            if not temporary:
                for slot in replacing:
                    latest=self.current_slot(doc,table,actor,slot)
                    if body.get("bases",{}).get(slot)!=revision(latest):
                        raise EditConflict([dict(path=slot,base="打开时的素材",mine="新选素材",current=latest)])
        entry=doc.get("motion",{}).get(owner,{})
        saved_ub=entry.get("ub_sequences",{}).get(UB)
        ub={}
        deliver={}
        for slot,items in replacing.items():
            deliver[slot]=self.selections(doc,specs[slot],items)
        if temporary:
            missing=[spec for slot,spec in specs.items() if slot not in deliver and not self.current_slot(doc,table,actor,slot)]
            if missing:
                files=assets_for(table,profile,missing)
                stage=self.guide.stage(files,table)["stage"]
                for spec in missing:
                    path=spec["path"]
                    choices=[f for f in files if f.startswith(path.rsplit("/",1)[0]+"/")] if spec["kind"]=="frames" else [path]
                    deliver[spec["id"]]=self.selections(doc,spec,[dict(stage=stage,file=f) for f in sorted(choices)])
        for slot,values in deliver.items():
            family,component=slot.split("-",1)
            if family=="art":
                actor[component]=values[0]
            elif family=="motion":
                self.store_clip(doc,owner,component,values,integer(body.get("ticks",6),1,600,"每张显示帧数"))
            else:
                ub[component]=values if component=="caster" else values[0]
        if saved_ub and ub:
            part=integer(body.get("part",0),0,200,"轨道片段")
            for component,value in ub.items():
                self.update_ub(doc,owner,component,value if isinstance(value,list) else [value],
                               part)
            if part==0:
                recipe=deepcopy(self.guide.workflow.all().get(owner))
                if recipe:
                    recipe["ub"].setdefault("kitAssets",{}).update(ub)
                    if "background" in ub and recipe["ub"].get("backgroundAsset"):
                        recipe["ub"]["backgroundAsset"]=ub["background"]
                    if "caster" in ub:
                        recipe["ub"].pop("poseAsset",None)
        elif ub:
            if recipe is None:
                recipe=deepcopy(self.guide.workflow.all().get(owner)) or new_recipe(table)
            recipe["ub"].update(enabled=True,kitAssets=ub)
            compile_ub(doc,table,actor,recipe["ub"],self.guide.load_asset)
        if recipe is not None and current is None and table=="bosses":
            from studio_actor_workflow import set_placement
            set_placement(doc,actor,recipe["placement"])
        if recipe is not None and recipe["ub"].get("enabled") and not ub and not saved_ub:
            recipe["ub"]["enabled"]=False
        validate_motion(doc.get("motion",{}),doc["assets"])
        meta=doc.setdefault("assembly",{}).setdefault(owner,{})
        if current is None or body.get("design"):
            meta["design"]=profile
        prompts=body.get("prompts",{})
        if not isinstance(prompts,dict) or len(prompts)>90:
            raise ValueError("提示词目录无效")
        meta.setdefault("prompts",{}).update({k:str(v)[:3000] for k,v in prompts.items()})
        return table,identifier,recipe

    def apply(self,body):
        doc=self.studio.draft_doc()
        if body.get("useSampleForMissing"):
            raise ValueError("临时样例只能随隔离试玩使用；确认后请逐项应用素材")
        table,identifier,recipe=self.prepare(body,doc)
        from content_runtime import atomic_json, read
        workflow=self.guide.workflow
        journal=self.guide.transaction
        if recipe is not None:
            atomic_json(journal,{path.name:read(path) if path.is_file() else None
                                 for path in (self.studio.draft,self.guide.bindings,workflow.path)})
        try:
            result=self.studio.save(doc)
            if recipe is not None:
                workflow.record(table+"/"+identifier,recipe)
        except (ValueError,OSError,TypeError,KeyError):
            if recipe is not None:
                self.guide.recover()
            raise
        if recipe is not None:
            journal.unlink()
        return {"id":identifier,"draft":result}

    def trial(self,body):
        doc=self.studio.draft_doc()
        table,identifier,_=self.prepare(body,doc,temporary=body.get("quick") is True)
        owner,pack,stage=self.guide.workflow.trial_document(table,identifier,body.get("difficulty",1),full=doc)
        sequence=pack.get("motion",{}).get(owner,{}).get("ub_sequences",{}).get(UB)
        if body.get("kind")=="ub":
            if not sequence:
                raise ValueError("请先组装 UB 素材")
            if body.get("quick"):
                from studio_actor_runtime import select
                player=select(self.studio.directory,self.studio.ready(True),pack,"preview")
                result=self.studio.start_preview(dict(mode="ub-play",owner=owner,slot=UB,sequence=sequence),
                                                 document_override=pack,player_override=player)
                return {**result,"temporary":True}
            return self.guide.workflow.play(dict(body, table=table,id=identifier,kind="ub"))
        seed=dict(stage=stage,level=10,difficulty=1,tokens=0)
        if table=="characters":
            seed["team"]=["CONTENT_CHAR_"+identifier.upper()]
        else:
            seed["bossHp"]=integer(body.get("bossHp",100),1,100,"Boss 起始血量")
        from studio_actor_runtime import select
        player=select(self.studio.directory,self.studio.ready(True),pack,"preview")
        data=self.studio.start_preview({"mode":"custom","seed":seed},document_override=pack,player_override=player)
        return {**data,"temporary":body.get("quick") is True}

    def work_package(self,body):
        table,identifier=self.address(body)
        info=self.inspect(body)
        slots=specification(table)
        request=self.request(body,slots)
        request["current"]=info.get("current",{})
        request["known_design"]=info.get("profile",design(table,""))
        buffer=BytesIO()
        with ZipFile(buffer,"w",ZIP_DEFLATED) as archive:
            archive.writestr("制作任务.json",json.dumps(request,ensure_ascii=False,indent=2))
            archive.writestr("给Codex的任务.md",
                "# 组装角色或 Boss\n\n读取 制作任务.json。按素材位的 path 输出 PNG 序列或 PCM WAV，保持同一角色外观与脚底点。"
                "把实际成果连同 design.json 放进 ZIP。只使用已授权素材。请保留空缺及原因，"
                "将动画源工程和运行包另放。使用管理器导入、试听并启动隔离测试。用户确认发布前保留草稿。\n")
            profile=verify_design(table,body.get("design") or request["known_design"])
            archive.writestr("样例/design.json",json.dumps(profile,ensure_ascii=False,indent=2))
            for path,raw in assets_for(table,profile,slots).items():
                archive.writestr("样例/"+path,raw)
            for spec,state in request["current"].items():
                for index,asset in enumerate(state["assets"][:12],1):
                    file=asset["file"]
                    archive.writestr(f"当前素材/{spec}/{index:04}-{Path(file).name}",
                                     (self.studio.draft.parent/"blobs"/file).read_bytes())
        return dict(file="角色与Boss制作工作包.zip",data=base64.b64encode(buffer.getvalue()).decode("ascii"))

    def receive(self,body):
        table,_=self.address(body)
        stage=body["stage"]
        files=self.guide.get_stage(stage)
        mappings={}
        for root in ("","样例/"):
            for spec in specification(table):
                path=root+spec["path"]
                if spec["kind"]=="frames":
                    prefix=path.rsplit("/",1)[0]+"/"
                    paths=sorted(file for file in files if re.fullmatch(re.escape(prefix)+r"\d{4}\.png",file))
                else:
                    paths=[path] if path in files else []
                if paths:
                    mappings[spec["id"]]=paths
            if mappings:
                break
        if not mappings:
            raise ValueError("包内没有与制作清单匹配的文件。请让 art、actions 和 ub 位于 ZIP 根目录。")
        design_file=root+"design.json"
        data=json.loads(files[design_file]) if design_file in files else None
        unused=sorted(set(files)-{file for rows in mappings.values() for file in rows}-{design_file})
        return dict(stage=stage,mapping=mappings,design=verify_design(table,data) if data else None,
                    unmatched=unused[:18])

    def referenced_rows(self,doc,table,identifier,*,include_routes=True):
        """Return the actor and the routes and bosses needed to load it."""
        found={}
        actor=next((r for r in doc[table] if r["id"]==identifier),None)
        if actor is None:
            return found
        found[table,identifier]=actor
        if not include_routes:
            return found
        for group in ("adventure","dawn"):
            for route in doc[group]:
                hosts=table=="bosses" and any(n.get("boss")==identifier for n in route["nodes"])
                unlock=table=="characters" and group=="adventure" and actor.get("unlock")==route["id"]
                if hosts or unlock:
                    found[group,route["id"]]=route
                    for node in route["nodes"]:
                        if node.get("kind")=="boss":
                            found.update(self.referenced_rows(doc,"bosses",node["boss"],include_routes=False))
        return found

    def release_plan(self,body):
        from content_studio import player_for
        from studio_history import document, event, import_blobs, public_history
        from studio_reliable import asset_ids
        requested=body.get("addresses")
        if requested is None:
            addresses=[self.address(body)]
        else:
            if not isinstance(requested,list) or not 1<=len(requested)<=20 or any(not isinstance(row,dict) for row in requested):
                raise ValueError("请选择需要一起发布的角色和 Boss")
            addresses=sorted(set(self.address(row) for row in requested))
        if any(not identifier for _,identifier in addresses):
            raise ValueError("请先保存自建条目")
        build=read(self.studio.manifest)
        player=player_for(build.get("player",""),False)
        if read(player.parent/"Backend/backend-manifest.json").get("content_runtime",0)<6:
            raise ValueError("当前正式桌面运行器不支持这一版内容包")
        live=document(build)
        if build.get("content_pack"):
            import_blobs(live,Path(build["content_pack"]).parent,self.studio.draft.parent)
        action=body.get("action","publish")
        if action=="rollback":
            historical=event(build,body["origin"])
            source=document({"content_pack":historical.get("pack")})
            if historical.get("pack"):
                import_blobs(source,Path(historical["pack"]).parent,self.studio.draft.parent)
        elif action=="publish":
            source=self.studio.draft_doc()
            from studio_role_workflow import draft_only_roles
            blockers={("characters",identifier):reason for identifier,_,reason in draft_only_roles(source)}
            for address in addresses:
                if address in blockers:raise ValueError(blockers[address])
        else:
            raise ValueError("未知发布操作")
        next_doc=deepcopy(live)
        before,selected={},{}
        for table,identifier in addresses:
            before.update(self.referenced_rows(live,table,identifier))
            content=self.referenced_rows(source,table,identifier)
            if action=="publish":
                if not content:raise ValueError("找不到选定的草稿条目")
                if table=="bosses" and not any(group in ("adventure","dawn") for group,_ in content):
                    raise ValueError("请先把 Boss 挂到冒险或黎明界关卡")
            selected.update(content)
        changes=[]
        scopes=set(selected)
        if action=="rollback":
            scopes.update(key for key in before if key[0] in ("adventure","dawn") or key in addresses)
        bosses={identifier for table,identifier in addresses if table=="bosses"}
        for group,id in sorted(scopes):
            rows=next_doc[group]
            row=selected.get((group,id))
            index=next((i for i,value in enumerate(rows) if value["id"]==id),len(rows))
            if action=="rollback" and row is None and group in ("adventure","dawn"):
                row=next((r for r in source[group] if r["id"]==id),None)
                if row is None and index<len(rows) and any(node.get("boss") not in (None,"",*bosses)
                                                          for node in rows[index]["nodes"]):
                    raise ValueError("该路线已被其他 Boss 共用。请先调整共用节点，再回退此条目。")
            if row:
                rows[index:index+1]=[deepcopy(row)]
                changes.append({"id":group+"/"+id,"name":row["name"],"action":"写入"})
            elif index<len(rows):
                old=rows.pop(index)
                changes.append({"id":group+"/"+id,"name":old["name"],"action":"恢复为未发布"})
            address=group+"/"+id
            if group in SLOTS:
                motion=source.get("motion",{}).get(address)
                output=next_doc.setdefault("motion",{})
                if motion and row:
                    output[address]=deepcopy(motion)
                else:
                    output.pop(address,None)
        all_assets={**live["assets"],**source["assets"]}
        references=set(asset_ids({k:v for k,v in next_doc.items() if k!="assets"},all_assets))
        next_doc["assets"]={**live["assets"],**{id:all_assets[id] for id in references}}
        frozen=freeze(next_doc,self.studio.draft.parent)
        from studio_actor_runtime import select
        from studio_cinema_release import target as cinema_target
        player=cinema_target(self.studio.directory,frozen,player)
        player=player_for(select(self.studio.directory,player,frozen,"formal"),False)
        scope="、".join(table+"/"+identifier for table,identifier in addresses)
        receipt=revision([build.get("content_pack"),str(player),frozen["revision"],action,scope])
        report=dict(receipt=receipt,player=player.parent.name,previousPlayer=Path(build["player"]).parent.name,
                    changes=changes,history=public_history(build),
                    action=action,dependencies=len(references-set(live["assets"])),scope=scope)
        return player,build,frozen,report

    def check_release(self,body):
        return self.release_plan(body)[3]

    def release(self,body):
        from economy.service import file_lock
        action=body.get("action","publish")
        if action not in ("publish","rollback") or body.get("confirmation")!=action:
            raise ValueError("请确认发布或回退范围")
        with file_lock(self.studio.directory/"publish.lock",timeout=10):
            player,build,doc,report=self.release_plan(body)
            if report["receipt"]!=body.get("receipt"):
                raise ValueError("正式版或草稿已发生变化，请重新检查")
            return self.studio.activate(build,doc,player,action,scope=report["scope"],origin=body.get("origin"))
