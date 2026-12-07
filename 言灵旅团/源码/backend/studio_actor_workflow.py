"""Compile the fill-in actor workflow into the existing content and UB formats."""
from copy import deepcopy
from secrets import token_hex

from content_runtime import atomic_json, freeze, initial, integer, key, name, read, validate_route, validate_rule
from ub_sequence import events_at_frames, validate as validate_ub

UB = "workflow-ub"
TARGETS = {"front":"敌方前排", "rear":"敌方后排", "enemies":"全部敌人",
           "self":"自己", "weakest":"生命最低友方", "allies":"全部友方"}
KINDS = {"damage":"伤害", "heal":"治疗", "shield":"护盾", "strip":"破盾", "status":"持续伤害",
         "break":"破甲", "knockup":"击飞", "energy":"回能", "form":"武器形态"}
ENTRIES = {"portrait":"点击角色", "inspect":"查看详情", "encounter":"进入挑战", "phase":"进入第二阶段"}


def new_recipe(table):
    boss = table == "bosses"
    return {
        "ub": {"enabled":True, "title":"暮潮裂光" if boss else "晨星回响", "duration":108,
               "trigger":"phase" if boss else "always", "at":2 if boss else 1, "once":boss,
               "sound":"BattleAudio/attack", "background":"StageFields/tower-battle-source" if boss else "StageFields/plaza-battle-source",
               "events":[{"frame":42,"kind":"damage","target":"front","value":150,"linked":True},
                         {"frame":66,"kind":"shield","target":"self","value":35,"linked":False}]},
        "placement":{"mode":"unplaced","table":"adventure","route":"","node":"","title":"暮潮观测站","reward":5,"difficulty":1,"text":"",
                     "event":{"enabled":False,"name":"战前补给","text":"潮声从观测站后方传来。你要如何准备？","options":[
                         {"label":"领取补给","note":"获得 40 远征金币","cost":0,"reward":40},
                         {"label":"整理行装","note":"整理现有补给，再前往挑战","cost":0,"reward":0}]}},
        "interaction":{"start":"welcome","entry":"encounter" if boss else "portrait",
                       "nodes":[{"id":"welcome","text":"风暴要来了。你准备好了吗？" if boss else "今天要一起练习吗？","choices":[
                           {"label":"看看招式","action":"ub","next":"ending","require":""},
                           {"label":"继续对话","action":"talk","next":"ending","require":""}]},
                           {"id":"ending","text":"准备好了就出发。","choices":[{"label":"返回","action":"end","next":"","require":""}]}]},
    }


def interaction_spec(value):
    if not isinstance(value, dict) or value.get("entry") not in ENTRIES:
        raise ValueError("请选择交互的触发入口")
    nodes = value.get("nodes")
    if not isinstance(nodes,list) or not 1 <= len(nodes) <= 20:
        raise ValueError("交互须有 1 到 20 个对话节点")
    node_ids = set()
    for node in nodes:
        identifier = key(node["id"],"对话节点 ID")
        if identifier in node_ids:
            raise ValueError("对话节点 ID 重复 · " + identifier)
        node_ids.add(identifier)
        name(node["text"],"对话节点 "+identifier)
        choices = node["choices"]
        if not isinstance(choices,list) or not 1 <= len(choices) <= 6:
            raise ValueError("每个对话节点须有 1 到 6 个可选按钮")
        for choice in choices:
            name(choice["label"],"选项名称")
            if choice["action"] not in ("talk","ub","facts","end"):
                raise ValueError("未识别的交互操作")
            if choice.get("require"):
                key(choice["require"],"所需会话标记")
            if choice.get("flag"):
                key(choice["flag"],"设置的会话标记")
    if value.get("start") not in node_ids:
        raise ValueError("请选择一个有效的起始对话")
    for node in nodes:
        for choice in node["choices"]:
            if choice["action"] != "end" and choice.get("next") not in node_ids:
                raise ValueError("对话 "+node["id"]+" 的按钮「"+choice["label"]+"」需要有效的去向")
    return value


def track(identifier, label, kind, *clips, **options):
    return {"id":identifier,"label":label,"kind":kind,"clips":list(clips),**options}


def clip(identifier, start, end, **options):
    return {"id":identifier,"start":start,"end":end,**options}


def compile_ub(doc, table, actor, user, load_asset):
    """Build an ordinary UB sequence that the existing timeline editor can reopen."""
    title = name(user.get("title"),"UB 名称")
    duration = integer(user.get("duration"),36,600,"UB 总帧数")
    trigger = user.get("trigger")
    allowed = ("always","order") if table == "characters" else ("always","turn","hp","phase")
    if trigger not in allowed:
        raise ValueError("选择此条目可以使用的 UB 释放条件")
    at = integer(user.get("at"),1,3 if trigger=="phase" else 100 if trigger=="hp" else 300,"触发数值")
    if type(user.get("once")) is not bool:
        raise ValueError("仅触发一次的配置无效")
    events = user.get("events")
    if not isinstance(events,list) or not 1 <= len(events) <= 20:
        raise ValueError("UB 需要 1 到 20 个结算点")
    shots = []
    for index, event in enumerate(events):
        frame = integer(event.get("frame"),1,duration-1,"结算帧")
        kind = event.get("kind")
        target = event.get("target")
        if kind not in KINDS or target not in TARGETS:
            raise ValueError("为结算点选择有效的效果和目标")
        value = integer(event.get("value"),0,10000,"结算倍率")
        shot = {"id":"beat-"+str(index+1),"kind":kind,"target":target,"value":value,"frame":frame}
        if event.get("linked"):
            shot["clip"] = "cast-action"
        if kind in ("status","break","knockup","form"):
            shot["turns"] = integer(event.get("turns",2),1,30,"持续回合")
        shots.append(shot)
    contact = min(row["frame"] for row in shots if row["kind"] in ("damage","strip","status")) if any(
        row["kind"] in ("damage","strip","status") for row in shots) else min(row["frame"] for row in shots)
    body = actor.get("attack") or actor.get("idle") or actor.get("art")
    imported=user.get("kitAssets") or {}
    art = imported.get("portrait") or actor.get("portrait") or body
    if not body or body not in doc["assets"]:
        raise ValueError("先给施放者配置战斗小人或攻击图片")
    pose = load_asset(doc,user["poseImage"]) if user.get("poseImage") else user.get("poseAsset")
    poses=[pose] if pose else imported.get("caster") or [body]
    if len(poses)>duration:
        raise ValueError("施放者图片张数不能多于 UB 总帧数，请延长 UB 时长")
    bounds=[index*duration//len(poses) for index in range(len(poses)+1)]
    if user.get("backgroundImage"):
        background = {"asset":load_asset(doc,user["backgroundImage"])}
    elif user.get("backgroundAsset"):
        background = {"asset":user["backgroundAsset"]}
    elif imported.get("background"):
        background = {"asset":imported["background"]}
    else:
        background = {"source":user.get("background","StageFields/plaza-battle-source")}
    points = {
        0:{"x":428,"y":366,"scale":115},
        contact:{"x":550,"y":365,"scale":130,"ease":"smooth"},
        duration-1:{"x":445,"y":366,"scale":115,"ease":"smooth"},
    }
    cast = clip("cast-action",0,duration,pose="attack",images=[{"at":at,"asset":asset} for at,asset in zip(bounds,poses)],
                keys=[{"at":frame,**coordinate} for frame,coordinate in sorted(points.items())])
    targets = [
        clip("target-idle",0,contact,pose="idle",keys=[{"at":0,"x":820,"y":378}]),
        clip("target-hit",contact,min(duration,contact+16),pose="hurt",keys=[{"at":0,"x":841,"y":380}]),
    ]
    if contact+16<duration:
        targets.append(clip("target-reset",contact+16,duration,pose="idle",keys=[{"at":0,"x":820,"y":378}]))
    sequence = {
        "version":1,"title":title,"duration":duration,
        "tracks":[
            track("back","背景","background",clip("set",0,duration,**background)),
            track("portrait","立绘切入","portrait",clip("reveal",0,24,asset=art,keys=[
                {"at":0,"x":240,"y":199,"scale":56,"opacity":8},{"at":9,"x":322,"y":199,"scale":72,"opacity":100},
                {"at":23,"x":345,"y":198,"scale":76,"opacity":0}])),
            track("caption","技能名条","caption",clip("title",0,36,text=title,keys=[{"at":0,"x":600,"y":63,"scale":100}])),
            track("caster","施放者","actor",cast,binding={"role":"caster"}),
            track("target","主目标","actor",*targets,binding={"role":"target"}),
            track("impact","命中特效","effect",clip("impact-flash",contact,min(duration,contact+15),
                  keys=[{"at":0,"x":820,"y":240,"scale":90,"strength":115}],
                  **({"asset":imported["effect"]} if imported.get("effect") else {"program":"flash"}))),
            track("camera","镜头","camera",clip("shot",0,duration,keys=[
                {"at":0,"x":600,"y":208,"scale":100},{"at":contact,"x":610,"y":211,"scale":110,"strength":75},
                *([{"at":duration-1,"x":600,"y":208,"scale":100,"strength":0}] if contact<duration-1 else [])])),
        ],
        "events":shots,
    }
    if imported.get("sound") or user.get("sound"):
        source={"asset":imported["sound"]} if imported.get("sound") else {"source":user["sound"]}
        sequence["events"].append({"id":"hit-audio","kind":"sound","ticks":1,"clip":"cast-action","frame":contact,**source})
    validate_ub(sequence,doc["assets"])
    owner=table+"/"+actor["id"]
    data=doc.setdefault("motion",{}).setdefault(owner,{"clips":{},"skills":[]})
    data["clips"][UB]={"frames":[{"asset":asset,"ticks":bounds[index+1]-bounds[index]} for index,asset in enumerate(poses)]}
    compiled={"id":UB,"kind":"ub","name":title,"clip":UB,"duration":duration,
              "trigger":{"type":trigger,"at":at,"priority":80,"once":user["once"]},
              "events":[{k:v for k,v in event.items() if k not in ("id","clip")}
                        for event in events_at_frames(sequence) if event["kind"]!="sound"]}
    data["skills"]=[row for row in data["skills"] if row["id"]!=UB]+[compiled]
    data.setdefault("ub_sequences",{})[UB]=sequence
    return background.get("asset"),pose


def placement_choices(doc):
    return {table:[{"id":route["id"],"name":route["name"],
                    "nodes":[{"id":node["id"],"name":node["name"],"boss":node.get("boss")}
                             for node in route["nodes"] if node["kind"]=="boss"]}
                   for route in doc[table]] for table in ("adventure","dawn")}


def set_placement(doc, actor, plan):
    if plan.get("mode") == "unplaced":
        return
    table=plan.get("table")
    if table not in ("adventure","dawn"):
        raise ValueError("请选择冒险或黎明界")
    if plan.get("mode")=="new":
        identifier="boss-"+actor["id"][:36]
        title=name(plan.get("title"),"新路线名称")
        former=next((row for row in doc[table] if row["id"]==identifier),None)
        if former is not None and (not {row["id"] for row in former["nodes"]} <= {"challenge","prelude"} or
                not any(row["id"]=="challenge" and row.get("boss")==actor["id"] for row in former["nodes"])):
            raise ValueError("同名路线已被用于其他节点，请选择现有路线")
        node={"id":"challenge","name":actor["name"],"kind":"boss","area":0,"column":0,"row":0,
              "next":[],"boss":actor["id"],"difficulty":plan.get("difficulty",1),"reward":plan.get("reward",5),
              "text":str(plan.get("text",""))[:500],"art":""}
        nodes=[node]
        event=plan.get("event") or {}
        if table=="dawn" and event.get("enabled") is True:
            options=event.get("options")
            if not isinstance(options,list) or not 1<=len(options)<=3:
                raise ValueError("战前事件至少需要一个选项，最多三个")
            node["column"]=1
            nodes.insert(0,{"id":"prelude","name":name(event.get("name"),"战前事件名称"),"kind":"event","area":0,
                            "column":0,"row":0,"next":[node["id"]],"difficulty":1,"reward":0,"art":"",
                            "text":str(event.get("text",""))[:500],"options":deepcopy(options)})
        prepared={row["id"]:row for row in (former or {}).get("nodes",[])}
        for row in nodes:
            if row["id"] in prepared:
                row["art"]=prepared[row["id"]].get("art","")
        route={"id":identifier,"name":title,"art":(former or {}).get("art",""),"nodes":nodes}
        if former is None:
            doc[table].append(route)
        else:
            doc[table][doc[table].index(former)]=route
    elif plan.get("mode")=="existing":
        route=next((row for row in doc[table] if row["id"]==plan.get("route")),None)
        node=next((row for row in (route or {}).get("nodes",[]) if row["id"]==plan.get("node") and row["kind"]=="boss"),None)
        if node is None:
            raise ValueError("请选择有效的 Boss 节点")
        if node.get("boss") and node["boss"]!=actor["id"] and plan.get("replace") is not True:
            raise ValueError("这个节点已有其他 Boss，先确认替换")
        node["boss"]=actor["id"]
        if plan.get("text"):
            node["text"]=str(plan["text"])[:500]
    else:
        raise ValueError("请选择 Boss 出场方式")
    validate_route(route,table,{row["id"]:row for row in doc["bosses"]},doc["assets"])


class ActorWorkflow:
    def __init__(self, guide):
        self.guide=guide
        self.studio=guide.studio
        self.path=self.studio.directory/"actor-workflows.json"

    def all(self):
        return read(self.path) if self.path.is_file() else {}

    def inspect(self, body):
        table=body["table"]
        if table not in ("characters","bosses"):
            raise ValueError("请选择角色或 Boss")
        identifier=key(body["id"],"条目 ID")
        doc=self.studio.draft_doc()
        owner=table+"/"+identifier
        current=self.all().get(owner)
        entry=doc.get("motion",{}).get(owner,{})
        sequence=entry.get("ub_sequences",{}).get(UB)
        replay=None
        if sequence:
            events = events_at_frames(sequence)
            replay={"title":sequence["title"],"duration":sequence["duration"],
                    "events":[event for event in events if event["kind"]!="sound"],
                    "soundEvents":[event for event in events if event["kind"]=="sound"]}
            background=next((clip for row in sequence["tracks"] if row["kind"]=="background"
                             for clip in row["clips"]),{})
            if "asset" in background:
                replay["backgroundAsset"]=background["asset"]
            elif "source" in background:
                replay["background"]=background["source"]
        recipe=current or new_recipe(table)
        recipe["placement"].setdefault("event",new_recipe(table)["placement"]["event"])
        return {"recipe":recipe,"stored":current is not None,"baseWorkflow":self.all().get(owner),
                "baseMotion":doc.get("motion",{}).get(owner),"baseModel":self.guide.bound().get(owner),
                "routes":placement_choices(doc),
                "ub":bool(sequence),"replay":replay,"runtime":bool(self.studio.ready(True))}

    def starter(self, body):
        from studio_asset_guide import SLOTS, sample_image
        import base64
        table=body["table"]
        templates=SLOTS[table]
        files=[]
        for field,spec in templates.items():
            filename=spec["aliases"][0]+".png"
            image=sample_image(spec["size"],field.upper())
            files.append({"name":filename,"data":base64.b64encode(image).decode("ascii")})
        return self.guide.upload({"files":files,"table":table})

    def prepare(self, doc, table, actor, source):
        owner=table+"/"+actor["id"]
        old=self.all().get(owner,{})
        recipe=deepcopy(source)
        ub=recipe.get("ub",{})
        interaction_spec(recipe.get("interaction"))
        if table=="bosses":
            for rule in actor["rules"]:
                validate_rule(rule)
            set_placement(doc,actor,recipe["placement"])
        elif actor.get("unlock")!="onboarding" and not any(row["id"]==actor.get("unlock") for row in doc["adventure"]):
            raise ValueError("获取条件需要选择有效的冒险章节")
        if source.get("generate") and ub.get("enabled"):
            kit=ub.pop("kitStage",None)
            if kit:
                if not getattr(self.guide,"production",None):
                    raise ValueError("请从新版管理器应用制作模板")
                from studio_production_kits import load_ub_kit
                incoming=load_ub_kit(self.guide,doc,kit)
                ub["kitAssets"]={**ub.get("kitAssets",{}),**incoming}
            for lane in ub.pop("kitIgnore",[]):
                ub.get("kitAssets",{}).pop(lane,None)
            resource=ub.get("background")
            if not ub.get("backgroundImage") and not ub.get("backgroundAsset") and not ub.get("kitAssets",{}).get("background") and resource not in self.studio.resources():
                raise ValueError("请选择已有的 UB 背景")
            if ub.get("sound") not in ("","BattleAudio/attack","BattleAudio/phase"):
                raise ValueError("请选择已有的命中音效")
            backdrop,pose=compile_ub(doc,table,actor,ub,self.guide.load_asset)
            if backdrop:
                ub["backgroundAsset"]=backdrop
            if pose:
                ub["poseAsset"]=pose
        elif source.get("generate") and not ub.get("enabled"):
            entry=doc.get("motion",{}).get(owner)
            if entry:
                entry["skills"]=[row for row in entry["skills"] if row["id"]!=UB]
                entry.get("ub_sequences",{}).pop(UB,None)
                # Keep the clip when a separately authored skill or action uses it.
                if not any(row["clip"]==UB for row in entry["skills"]) and UB not in entry.get("slots",{}).values():
                    entry["clips"].pop(UB,None)
        ub.pop("poseImage",None)
        ub.pop("backgroundImage",None)
        ub.pop("kitStage",None)
        ub.pop("kitIgnore",None)
        recipe.pop("generate",None)
        if not source.get("generate") and old.get("ub") and old["ub"].get("backgroundAsset") and not ub.get("backgroundAsset"):
            ub["backgroundAsset"]=old["ub"]["backgroundAsset"]
        return recipe

    def record(self, owner, recipe):
        records=self.all()
        records[owner]=recipe
        atomic_json(self.path,records)

    def trial_document(self, table, identifier, difficulty=1, *, full=None):
        full=self.studio.draft_doc() if full is None else full
        actor=next((row for row in full[table] if row["id"]==identifier),None)
        if actor is None:
            raise ValueError("请先保存这个条目")
        owner=table+"/"+identifier
        doc=initial()
        entry=full.get("motion",{}).get(owner)
        if entry:
            doc["motion"]={owner:entry}
        trial=deepcopy(actor)
        doc[table]=[trial]
        route="workflow-trial"
        if table=="bosses":
            difficulty=integer(difficulty,1,len(actor["levels"]),"试玩难度档")
        else:
            difficulty=1
        stage={"id":"target","name":actor["name"]+" · 隔离试验关","area":0,"column":0,"row":0,
               "kind":"boss" if table=="bosses" else "normal","boss":identifier,"next":[],
               "difficulty":difficulty,"hp":600,"attack":7,"count":1,"reward":0,"art":"",
               "text":"使用专项隔离存档验证编队、首领与技能。"}
        doc["adventure"]=[{"id":route,"name":"内容管理器专项试玩","art":"","nodes":[stage]}]
        if table=="characters":
            trial["unlock"]="onboarding"
        def used_assets(value):
            if isinstance(value,dict):
                for child in value.values():
                    yield from used_assets(child)
            elif isinstance(value,list):
                for child in value:
                    yield from used_assets(child)
            elif isinstance(value,str) and value in full["assets"]:
                yield value
        doc["assets"]={identifier:full["assets"][identifier] for identifier in sorted(set(used_assets(doc)))}
        return owner,doc,"CONTENT_STAGE_"+route.upper()+"."+stage["id"].upper()

    def check(self, body):
        table=body["table"]
        if table not in ("characters","bosses"):
            raise ValueError("请选择角色或 Boss")
        identifier=key(body["id"],"条目 ID")
        owner,doc,stage=self.trial_document(table,identifier)
        frozen=freeze(doc,self.studio.draft.parent)
        actor=doc[table][0]
        current=self.studio.draft_doc()
        sequence=doc.get("motion",{}).get(owner,{}).get("ub_sequences",{}).get(UB)
        routes=[{"table":kind,"route":row["name"],"node":node["name"]}
                for kind in ("adventure","dawn") for row in current[kind] for node in row["nodes"]
                if node.get("kind")=="boss" and node.get("boss")==identifier] if table=="bosses" else []
        return {"version":frozen["revision"],"actor":actor["name"],"owner":owner,"stage":stage,"routes":routes,
                "unlock":next((route["name"] for route in current["adventure"] if route["id"]==
                    next(row["unlock"] for row in current["characters"] if row["id"]==identifier)),"初始加入") if table=="characters" else "",
                "ub":{"title":sequence["title"],"tracks":len(sequence["tracks"]),"events":events_at_frames(sequence)} if sequence else None,
                "runtime":bool(self.studio.ready(True))}

    def play(self, body):
        report=self.check(body)
        table,id=report["owner"].split("/")
        _,doc,stage=self.trial_document(table,id,body.get("difficulty",1))
        if body.get("kind")=="ub":
            if not report["ub"]:
                raise ValueError("此草稿还没有生成 UB")
            return self.studio.start_preview({"mode":"ub-play","owner":report["owner"],"slot":UB},document_override=doc)
        if body.get("kind")!="battle":
            raise ValueError("请选择演出或对战")
        seed={"stage":stage,"level":10,"difficulty":1,"tokens":0}
        if table=="characters":
            seed["team"]=["CONTENT_CHAR_"+id.upper()]
        else:
            seed["bossHp"]=integer(body.get("bossHp",100),1,100,"Boss 起始血量百分比")
        return self.studio.start_preview({"mode":"custom","seed":seed},document_override=doc)
