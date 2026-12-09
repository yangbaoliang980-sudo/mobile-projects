"""Bridge a portable role recipe to the existing role editor and Unity trial."""
import base64
from copy import deepcopy
from pathlib import Path
import re
from tempfile import TemporaryDirectory

from content_runtime import atomic_json, freeze, key, read
from motion_rules import TARGETS
from rig2d_rules import ACTIONS, default, validate as validate_rig
from studio_actor_assembly import articulation, design, specification
from studio_actor_workflow import UB, clip, compile_ub, new_recipe
from studio_motions import actor_details
from studio_reliable import merge_edit, scoped_document
from studio_role_recipe import RecipeStore, actions, content_hash, digest, empty, zip_entries
from studio_rig2d import bake, materialize, raw_files
from ub_sequence import ROLE_EFFECTS, SETTLEMENT, TIMED_EFFECTS, events_at_frames

SCOPES = {"identity":"角色名称及数值", "art":"头像、立绘和技能图", "rig":"分件和普通动作", "ub":"独立 UB"}
PICTURES = {"portrait","icon","skill_icon"}
VARIANTS = {f"form-{slot}":slot for slot in ("idle","run","attack")}


def source(studio, identifier):
    if not isinstance(identifier,str) or not re.fullmatch(r"[a-zA-Z0-9_.-]{1,64}",identifier):
        raise ValueError("请选择有效角色")
    details = actor_details("characters/"+identifier, studio.draft_doc())
    return {
        "name": details["name"], "owner":details["id"],
        "pictures":[item for item in details["primary"].values() if item],
        "actions":[{**clip, "count":len(clip["frames"])} for clip in details["clips"]],
    }


def outline(studio, identifier):
    sample = source(studio, identifier)
    value = empty(title=sample["name"]+" · 制作练习")
    for row in value["actions"]:
        found = next((clip for clip in sample["actions"] if clip["id"]==row["slot"]),None)
        if found:
            row.update(source=sample["name"]+" · "+found["label"], tool="只读参考，逐帧查看",
                       missing="选择自有或有使用权的目标素材", verify="同场景下对照重心、接触和收招")
    return value


class RoleWorkflow:
    def __init__(self, studio):
        self.studio = studio
        self.store = RecipeStore(studio.directory/"role-workflows", merge_edit)

    def routes(self):
        return actions(self.store) | {
            "source":lambda body:source(self.studio, body["id"]),
            "from-reference":lambda body:{"value":outline(self.studio, body["id"])},
            "specification":lambda _:specification("characters"),
            "check":self.check,
            "apply":self.apply,
            "trial":self.trial,
        }

    def selection(self, body):
        recipe = self.store.get(body["id"])
        if recipe["revision"]!=body.get("revision"):
            raise ValueError("制作稿已更新，请重新读取差异")
        names = body.get("selection",[])
        if not isinstance(names,list) or not names or any(name not in SCOPES for name in names):
            raise ValueError("请选择要应用的绑定")
        selected = set(names)
        author = recipe["profile"][0]
        identifier = key(author["id"],"角色 ID")
        owner = "characters/"+identifier
        doc = self.studio.draft_doc()
        actor = next((row for row in doc["characters"] if row["id"]==identifier),None)
        prior = {scope: deepcopy(actor) if scope in ("identity","art") else
                 deepcopy(doc.get("motion",{}).get(owner)) for scope in selected}
        errors = []
        if not actor and not {"identity","rig"} <= selected:
            errors.append("新角色需要同时选身份、分件和普通动作")
        if not author.get("name"):
            errors.append("请先填写角色名称")
        assets = {row["id"]:row for row in recipe["materials"]}
        required = []
        if "rig" in selected:
            required.extend([(row["id"],row) for row in recipe["actions"]
                             if row.get("slot") in (*ACTIONS,*VARIANTS) and row.get("material")])
            required.extend([(row["id"],row) for row in recipe["keys"] if row.get("material") and any(
                a["id"]==row.get("action") and a.get("slot") in (*ACTIONS,*VARIANTS) for a in recipe["actions"])])
            rigs = [row for row in assets.values() if row.get("kind") in ("rig-canvas","rig-trim")]
            if len(rigs)!=1:
                errors.append("分件制作须上传且只选一套统一画布或裁切 ZIP")
            required.extend((row["id"],{"material":row["id"]}) for row in rigs)
        if "art" in selected:
            pictures = [row for row in assets.values() if row.get("kind") in PICTURES]
            required.extend((row["id"],{"material":row["id"]}) for row in pictures)
            if not pictures:
                errors.append("请添加要替换的立绘、头像或技能图")
        if "ub" in selected:
            required.extend((row["id"],row) for row in recipe["effects"] if row.get("material"))
        for slot,row in required:
            media = assets.get(row["material"],{})
            fingerprint = media.get("sha256")
            if not fingerprint or not self.store.asset(recipe["id"],fingerprint).is_file():
                errors.append(f"{slot} 缺少已随制作稿导入的文件")
        if "ub" in selected and any(row.get("kind") not in (*SETTLEMENT,"sound","hurt","flash")
                                    for row in recipe["effects"] if any(c["id"]==row.get("contact")
                                    and next((a.get("slot") for a in recipe["actions"] if a["id"]==c.get("action")),None)=="ub"
                                    for c in recipe["contacts"])):
            errors.append("存在当前运行器未声明支持的 UB 机制。允许保留在制作稿供 Codex 接入")
        related = {row["id"] for row in recipe["actions"] if row.get("slot") in
                   (set(ACTIONS) if "rig" in selected else set()) | ({"ub"} if "ub" in selected else set())}
        if any(row.get("trigger") not in ("always","order","turn","hp","phase","switch-weapon")
               for row in recipe["conditions"] if not row.get("action") or row["action"] in related):
            errors.append("条件类型无效")
        forms=[row for row in recipe["conditions"] if row.get("trigger")=="switch-weapon"]
        variants=[row for row in recipe["actions"] if row.get("slot") in VARIANTS]
        if "rig" in selected and (forms or variants):
            names=[row["slot"] for row in variants]
            ordinary=next((row["id"] for row in recipe["actions"] if row.get("slot")=="attack"),None)
            if len(forms)!=1 or "form-attack" not in names or len(names)!=len(set(names)):
                errors.append("武器形态需要一条切换规则和一组独立的变体普攻")
            elif forms[0].get("fallback") not in (None,ordinary):
                errors.append("武器形态结束后需回到当前角色的常态普攻")
            for row in variants:
                if not row.get("material") and not any(point.get("action")==row["id"] for point in recipe["keys"]):
                    errors.append(f"{row['id']} 需要变体关键帧或单独的逐帧包")
        if "ub" in selected and any(e.get("kind")=="form" for e in recipe["effects"]):
            if (not forms or not variants) and not ((doc.get("motion",{}).get(owner) or {}).get("form")):
                errors.append("选中 UB 切换形态前，请先在同一条目应用变体动作")
            if variants and "rig" not in selected and not (doc.get("motion",{}).get(owner) or {}).get("form"):
                errors.append("首次切换需同时选中分件和普通动作")
        if any(row.get("times",1)!=1 for row in recipe["effects"] if row.get("kind") in SETTLEMENT):
            errors.append("每次效果须登记独立接触事件。当前运行器按事件各结算一次")
        if "rig" in selected:
            for row in recipe["actions"]:
                if row.get("slot") in (*ACTIONS,*VARIANTS) and row.get("material"):
                    media=assets.get(row["material"],{})
                    if media.get("kind")!="frames-zip":
                        errors.append(f"{row['id']} 请先在骨骼工程编辑区核对并导出透明 PNG 序列，再以 frames-zip 接入")
                    if any(point.get("action")==row["id"] for point in recipe["keys"]):
                        errors.append(f"{row['id']} 使用整帧序列。关节关键帧须在母本修改后重新导出")
        proof = digest([recipe, sorted(selected), prior])
        return recipe, selected, owner, doc, actor, list(dict.fromkeys(errors)), proof

    def check(self, body):
        recipe, scopes, owner, doc, actor, errors, proof = self.selection(body)
        current = doc.get("motion",{}).get(owner,{})
        art = {row.get("kind"):row.get("path") for row in recipe["materials"] if row.get("kind") in PICTURES}
        motions = [f"{row.get('label',row['id'])} · {row.get('binding') or row.get('slot','')}" for row in recipe["actions"]
                   if row.get("slot") in (*ACTIONS,*VARIANTS)]
        return {"receipt":proof,"target":owner,"errors":errors,
                "changes":[{"scope":scope,"label":SCOPES[scope],"before":(
                    {field:actor.get(field) for field in ("name","position","affinity","hp","attack_power","growth","skill","skill_power","unlock")}
                    if actor and scope=="identity" else
                    {field:actor.get(field) for field in art} if actor and scope=="art" else
                    list(current.get("ub_sequences",{})) if scope=="ub" else list(current.get("slots",{}))),
                            "after":art if scope=="art" else motions if scope=="rig" else
                            [row.get("label") for row in recipe["actions"] if row.get("slot")=="ub"] if scope=="ub" else
                            {field:recipe["profile"][0].get(field) for field in ("name","position","affinity","hp","attack","growth","skill","power","unlock")}}
                           for scope in SCOPES if scope in scopes]}

    def binary(self, recipe, media):
        return self.store.asset(recipe["id"],media["sha256"]).read_bytes()

    def attach(self, recipe, doc, media):
        raw = self.binary(recipe,media)
        identifier = "role-media-"+media["sha256"][:31]
        self.studio.image(dict(id=identifier,name=Path(media["path"]).name,
                               image=base64.b64encode(raw).decode("ascii")),doc)
        doc["assets"][identifier]["source_path"] = media.get("source") or media["path"]
        return identifier

    def sequence_frames(self, recipe, doc, spec, duration):
        files = zip_entries(self.binary(recipe,spec))
        rows=[]
        for filename, raw in files.items():
            match = re.fullmatch(r"(\d{1,8})\.png",Path(filename).name,re.IGNORECASE)
            if match:
                rows.append((int(match[1]),raw))
        rows.sort(key=lambda row:row[0])
        if not 2<=len(rows)<=duration or len({n for n,_ in rows})!=len(rows):
            raise ValueError("逐帧 ZIP 需要按数字编号的透明 PNG，至少两张且张数不得超过动作刻数")
        if [n for n,_ in rows]!=list(range(rows[0][0],rows[0][0]+len(rows))):
            raise ValueError("逐帧 PNG 编号有断号")
        bounds=[i*duration//len(rows) for i in range(len(rows)+1)]
        frames=[]
        size=None
        from PIL import Image
        from io import BytesIO
        for index,(_,raw) in enumerate(rows):
            with Image.open(BytesIO(raw),formats=("PNG",)) as frame:
                if not ("A" in frame.getbands() or "transparency" in frame.info):
                    raise ValueError("逐帧动作需要有透明通道")
                if size is None:
                    size=frame.size
                if frame.size!=size:
                    raise ValueError("逐帧动作中存在不同画布大小")
            asset="role-frame-"+content_hash(raw)[:31]
            self.studio.image(dict(id=asset,name=f"{index+1:04d}.png",
                                   image=base64.b64encode(raw).decode()),doc)
            frames.append(dict(asset=asset,ticks=bounds[index+1]-bounds[index],
                               pivotX=round(size[0]/2),pivotY=round(size[1]*334/384)))
        return frames

    def rig(self, recipe, doc, actor, entry, assets):
        family = recipe["profile"][0].get("family","biped")
        if family!="biped":
            raise ValueError("角色工作流当前支持双足。四足和飞行可从现有 Boss 分件入口制作")
        rig = default(family)
        pack = next(row for row in assets.values() if row.get("kind") in ("rig-canvas","rig-trim"))
        archive = self.binary(recipe,pack)
        form = pack["kind"].split("-",1)[1]
        materialize(self.studio,doc,rig,form,raw_files({"archive":base64.b64encode(archive).decode()},rig))
        parts = {part["id"]:part for part in rig["parts"]}
        mapping = {row["id"]:row["slot"] for row in recipe["actions"] if row.get("slot") in ACTIONS}
        for part in (row for row in recipe["keys"] if row.get("action")=="rest"):
            joint = parts.get(part.get("part"))
            if joint is None:
                raise ValueError(f"未知关节 {part.get('part')}")
            for field,target in (("x","x"),("y","y"),("z","z"),("pivotX","px"),("pivotY","py")):
                if field in part:
                    joint[target]=part[field]
        def prepare_move(rig,row,slot):
            base = row.get("base") or slot
            if base not in ACTIONS:
                raise ValueError(f"{row['id']} 的基础动作须使用 idle、run、attack 或 hurt")
            move = deepcopy(default(family)["actions"][base])
            rig["actions"][slot] = move
            if "duration" in row and row["duration"]!=move["duration"]:
                old = move["duration"]
                move["duration"] = row["duration"]
                for bone, keys in move["keys"].items():
                    points = {round(k["at"]*(row["duration"]-1)/(old-1)):k for k in keys}
                    move["keys"][bone] = [dict(k,at=tick) for tick,k in sorted(points.items())]
            edits = {}
            for point in (p for p in recipe["keys"] if p.get("action")==row["id"]):
                bone = point.get("part")
                if bone not in parts:
                    raise ValueError(f"未知关节 {bone}")
                at = point.get("tick",0)
                if "material" in point:
                    raw = self.binary(recipe,assets[point["material"]])
                    temp = deepcopy(rig)
                    materialize(self.studio,doc,temp,assets[point["material"]].get("format","canvas"),{bone:raw},slot)
                    asset = temp["actions"][slot]["skins"][bone]
                    pivot = temp["actions"][slot]["pivots"][bone]
                    if "end" in point:
                        move.setdefault("ranges",{}).setdefault(bone,[]).append(
                            {"start":at,"end":point["end"],"asset":asset,"pivot":pivot})
                    else:
                        move["skins"][bone] = asset
                        move.setdefault("pivots",{})[bone] = pivot
                else:
                    edits.setdefault(bone,{})[at] = {"at":at,"r":point.get("rotation",0),"dx":point.get("x",0),"dy":point.get("y",0)}
            for bone, points in edits.items():
                move["keys"][bone]=[points[tick] for tick in sorted(points)]
        for row in recipe["actions"]:
            if row["id"] in mapping:
                prepare_move(rig,row,mapping[row["id"]])
        contacts = [c for c in recipe["contacts"] if mapping.get(c.get("action"))=="attack"]
        if len(contacts)>1 or any(c.get("settle")=="return" for c in contacts):
            raise ValueError("普通攻击使用一个原生接触点。多段或延迟结算请使用独立技能")
        if contacts:
            rig["contact"]=contacts[0]["tick"]
            ordinary = [row for row in recipe["effects"] if row.get("contact")==contacts[0]["id"]]
            if ordinary:
                raise ValueError("普通攻击沿用原生伤害、受击和声音。自定义效果请放在技能或 UB")
        validate_rig(rig,doc["assets"])
        clips=bake(self.studio,doc,rig)
        for row in recipe["actions"]:
            if row["id"] in mapping and row.get("material"):
                slot=mapping[row["id"]]
                clips["rig2d-"+slot]["frames"]=self.sequence_frames(
                    recipe,doc,assets[row["material"]],rig["actions"][slot]["duration"])
        entry["clips"].update(clips)
        entry.setdefault("slots",{}).update({kind:"rig2d-"+kind for kind in ACTIONS})
        entry["rig2d"]=rig
        variants=[row for row in recipe["actions"] if row.get("slot") in VARIANTS]
        if variants:
            alternate=deepcopy(rig)
            alternative_slots={}
            attack_variant=next(row for row in variants if row.get("slot")=="form-attack")
            hit=next((row["tick"] for row in recipe["contacts"] if row.get("action")==attack_variant["id"]),None)
            for row in variants:
                slot=VARIANTS[row["slot"]]
                prepare_move(alternate,row,slot)
                alternative_slots[slot]="role-form-"+slot
            if hit is not None:
                alternate["contact"]=hit
            validate_rig(alternate,doc["assets"])
            variant_clips=bake(self.studio,doc,alternate)
            for row in variants:
                slot=VARIANTS[row["slot"]]
                variant=variant_clips["rig2d-"+slot]
                if row.get("material"):
                    variant=dict(frames=self.sequence_frames(recipe,doc,assets[row["material"]],
                                                             alternate["actions"][slot]["duration"]))
                entry["clips"][alternative_slots[slot]]=variant
            rule=next(row for row in recipe["conditions"] if row.get("trigger")=="switch-weapon")
            entry["form"]=dict(name=rule.get("notes") or attack_variant.get("label") or "武器形态",
                               contact=alternate["contact"],slots=alternative_slots)
        idle = clips["rig2d-idle"]["frames"][0]["asset"]
        strike = clips["rig2d-attack"]["frames"]
        at = 0
        actor["idle"]=idle
        for frame in strike:
            if at<=rig["contact"]<at+frame["ticks"]:
                actor["attack"]=frame["asset"]
                break
            at+=frame["ticks"]
        for field in PICTURES:
            if not actor.get(field):
                actor[field]=idle

    def ub(self, recipe, doc, actor, entry, assets):
        action = next((row for row in recipe["actions"] if row.get("slot")=="ub"),None)
        if action is None or not actor.get("attack"):
            raise ValueError("请先设置 UB 动作和可用的施放者小人")
        duration = action.get("duration",150)
        closing = duration-55
        return_at = duration-15
        contacts = sorted((c for c in recipe["contacts"] if c.get("action")==action["id"]),key=lambda row:row.get("tick",0))
        if not contacts or any(not 30 <= c["tick"] < closing for c in contacts):
            raise ValueError("请设置 UB 中段接触点，刻数介于 30 和收招起点之间")
        if any(b["tick"]-a["tick"]<2 for a,b in zip(contacts,contacts[1:])):
            raise ValueError("同一刻的多项效果请写在同一接触点，相邻两段至少间隔两刻")
        rows = {c["id"]:[e for e in recipe["effects"] if e.get("contact")==c["id"]] for c in contacts}
        settlements = [
            dict(id=e["id"],kind=e["kind"],value=e.get("value",0),
                 target=e.get("target") or c.get("target","front"),frame=c["tick"],
                 **({"turns":e.get("duration",2)} if e["kind"] in TIMED_EFFECTS else {}),
                 **({"timing":"return"} if (e.get("when") or c.get("settle"))=="return" else {}))
            for c in contacts for e in rows[c["id"]] if e.get("kind") in SETTLEMENT
        ]
        if not settlements or any(e["target"] not in TARGETS for e in settlements):
            raise ValueError("UB 需要至少一个写明真实目标的结算")
        authored = new_recipe("characters")["ub"]
        authored.update(title=action.get("label") or "原创 UB",duration=duration,events=settlements)
        compile_ub(doc,"characters",actor,authored,lambda *_: None)
        sequence = entry["ub_sequences"][UB]
        sequence["cinema"] = dict(openingEnd=30,closingStart=closing,returnAt=return_at,
                                  summary="total",showHits=True,hideStudy=True)
        sequence["events"]=settlements
        caster,target,effect = (next(t for t in sequence["tracks"] if t["id"]==identifier)
                                for identifier in ("caster","target","impact"))
        caster["clips"]=[]
        target["clips"]=[]
        effect["clips"]=[]
        regions=[0,30,*[int((a["tick"]+b["tick"])/2) for a,b in zip(contacts,contacts[1:])], closing,duration]
        for index,(start,end) in enumerate(zip(regions,regions[1:])):
            contact = contacts[index-1]["tick"] if 0<index<len(regions)-2 else None
            if contact is None:
                move = entry["clips"].get("rig2d-idle",{}).get("frames",[])
                pos = (475, 518) if index==0 else (690, 485)
            else:
                move = entry["clips"].get("rig2d-attack",{}).get("frames",[])
                pos = (518,700) if index==1 else (685,701)
            point = lambda at,x: dict(at=at,x=x,y=375,scale=92,ease="smooth")
            count=end-start
            keys=[point(0,pos[0])]
            if contact is not None:
                keys.append(point(contact-start,pos[1]))
            if count-1>keys[-1]["at"]:
                keys.append(point(count-1,pos[1] if contact is None else 685))
            poses=[]
            if move:
                head = entry.get("rig2d",{}).get("contact",0)
                source_total=sum(frame["ticks"] for frame in move)
                at=0
                samples={}
                for frame in move:
                    if contact is not None and 0<head<source_total-1:
                        hit=contact-start
                        relative=round(hit*at/head) if at<=head else hit+round((count-1-hit)*(at-head)/(source_total-1-head))
                    else:
                        relative=round((count-1)*at/max(1,source_total-1))
                    samples[relative]=frame["asset"]
                    at+=frame["ticks"]
                poses=[dict(at=tick,asset=value) for tick,value in sorted(samples.items())]
            caster["clips"].append(clip(f"approach-{index}",start,end,pose="attack" if contact is not None else "idle",
                                        keys=keys,**({"images":poses} if poses else {"asset":actor["attack"]})))
        reactions=[]
        for contact in contacts:
            outcomes=rows[contact["id"]]
            lead=next((row["id"] for row in settlements if row["frame"]==contact["tick"] and row["id"] in
                       {e["id"] for e in outcomes}),None)
            for event in outcomes:
                kind=event.get("kind")
                timing=contact["tick"]
                if kind=="sound":
                    data = {"asset":self.attach(recipe,doc,assets[event["material"]])} if event.get("material") else {"source":"BattleAudio/attack"}
                    sequence["events"].append(dict(id=event["id"],kind="sound",frame=timing,ticks=1,
                                                   **({"contact":lead} if lead and event.get("notes")!="fixed" else {}),**data))
                if kind=="hurt":
                    reactions.append((return_at if contact.get("settle")=="return" else timing,lead,event["id"],
                                      any(e["kind"]=="knockup" for e in outcomes)))
                if kind=="flash":
                    effect["clips"].append(clip(event["id"],timing,min(timing+6,duration),program="flash",
                                                keys=[dict(at=0,x=825,y=245,scale=90,strength=95)]))
            if any(e["kind"]=="knockup" for e in outcomes) and not any(e["kind"]=="hurt" for e in outcomes):
                reactions.append((return_at if contact.get("settle")=="return" else contact["tick"],
                                  lead,"lift-"+contact["id"],True))
        previous=0
        reactions.sort(key=lambda row:row[0])
        for index,(start,lead,identifier,lift) in enumerate(reactions):
            end=min(start+10,duration,reactions[index+1][0] if index+1<len(reactions) else duration)
            if start>previous:
                target["clips"].append(clip(f"ready-{index}",previous,start,pose="idle",keys=[dict(at=0,x=825,y=375)]))
            if end>start:
                keys=[dict(at=0,x=832,y=364 if lift else 375)]
                if lift and end-start>=6:
                    keys.extend([dict(at=4,x=840,y=329,ease="smooth"),
                                 dict(at=end-start-1,x=843,y=375,ease="smooth")])
                target["clips"].append(clip(identifier,start,end,pose="hurt",phase="impact",
                                            keys=keys,**({"contact":lead} if lead else {})))
            previous=end
        if previous<duration:
            target["clips"].append(clip("return-idle",previous,duration,pose="idle",keys=[dict(at=0,x=825,y=375)]))
        for skill in entry["skills"]:
            if skill["id"]==UB:
                skill["events"]=[{k:e[k] for k in ("kind","value","target","frame","turns") if k in e}
                                 for e in events_at_frames(sequence) if e["kind"] in SETTLEMENT]

    def assemble(self, body, *, apply=False):
        recipe, scopes, owner, doc, original, errors, proof = self.selection(body)
        if apply and body.get("receipt")!=proof:
            raise ValueError("角色草稿或制作稿已变化，请重新检查差异")
        if errors:
            raise ValueError("。".join(errors))
        profile = recipe["profile"][0]
        actor = original
        if actor is None:
            actor,_ = articulation("characters",dict(design("characters",""),name=profile["name"]),profile["id"])
            doc["characters"].append(actor)
        if "identity" in scopes:
            for target, field in (("name","name"),("affinity","affinity"),("position","position"),("hp","hp"),
                                  ("attack_power","attack"),("growth","growth"),("skill","skill"),("skill_power","power"),
                                  ("unlock","unlock")):
                if field in profile:
                    actor[target]=profile[field]
        entry = doc.setdefault("motion",{}).setdefault(owner,dict(clips={},skills=[]))
        assets = {row["id"]:row for row in recipe["materials"]}
        if "rig" in scopes:
            self.rig(recipe,doc,actor,entry,assets)
        if "art" in scopes:
            for media in assets.values():
                if media.get("kind") in PICTURES:
                    actor[media["kind"]]=self.attach(recipe,doc,media)
        if "ub" in scopes:
            self.ub(recipe,doc,actor,entry,assets)
        doc.setdefault("assembly",{}).setdefault(owner,{})["roleRecipe"]=recipe["id"]
        freeze(scoped_document(doc,[owner]),self.studio.draft.parent)
        return doc,actor,owner

    def apply(self, body):
        doc,actor,_ = self.assemble(body,apply=True)
        return {"id":actor["id"],"draft":self.studio.save(doc)}

    def trial(self, body):
        from studio_actor_runtime import capabilities, required, select
        from studio_actor_workflow import ActorWorkflow
        from studio_asset_guide import AssetGuide
        from studio_history import import_blobs
        _,_,owner,doc,_,errors,proof = self.selection(body)
        if proof!=body.get("receipt"):
            raise ValueError("制作稿或草稿已变化，请重新检查试玩范围")
        if errors:
            raise ValueError("。".join(errors))
        formal_copy = body.get("mode")=="copy"
        self.studio.preview.mkdir(parents=True,exist_ok=True)
        with TemporaryDirectory(prefix="role-build-",dir=self.studio.preview) as temporary:
            folder=Path(temporary)
            snapshot=scoped_document(doc,[owner])
            draft=folder/"draft"
            import_blobs(snapshot,self.studio.draft.parent,draft)
            atomic_json(draft/"document.json",snapshot)
            local=self.studio.__class__(folder,self.studio.manifest)
            workflow=RoleWorkflow(local)
            workflow.store=self.store
            doc,actor,_=workflow.assemble(body)
            _,pack,stage = ActorWorkflow(AssetGuide(local)).trial_document("characters",actor["id"],full=doc)
            if formal_copy:
                published=read(self.studio.manifest).get("content_pack")
                if published:
                    source=Path(published)
                    baseline=read(source)
                    import_blobs(baseline,source.parent,draft)
                    for table in ("characters","adventure"):
                        additions={row["id"]:row for row in pack[table]}
                        baseline[table]=[row for row in baseline[table] if row["id"] not in additions]+list(additions.values())
                    for table in ("assets","motion"):
                        baseline.setdefault(table,{}).update(pack.get(table,{}))
                    pack=baseline
            candidate=self.studio.ready(True)
            if not candidate or not required(pack)<=capabilities(candidate):
                candidate=self.studio.ub_player()
            player = select(self.studio.directory,candidate,pack,"preview")
            seed = {"stage":stage} if formal_copy else {"level":1,"stage":stage,"team":["CONTENT_CHAR_"+actor["id"].upper()]}
            return self.studio.start_preview(dict(mode="copy" if formal_copy else "custom",seed=seed),
                document_override=pack,player_override=player,copy_seed=formal_copy,source_override=draft)


def draft_only_roles(doc):
    for actor in doc["characters"]:
        owner="characters/"+actor["id"]
        if not doc.get("assembly",{}).get(owner,{}).get("roleRecipe"):
            continue
        missing=[label for field,label in (("portrait","立绘"),("icon","头像"),("skill_icon","技能图标"))
                 if not actor.get(field) or actor[field]==actor.get("idle")]
        if not doc.get("motion",{}).get(owner,{}).get("ub_sequences"):
            missing.append("独立 UB")
        if missing:
            yield actor["id"],actor["name"],"第二阶段还缺 "+ "、".join(missing)
