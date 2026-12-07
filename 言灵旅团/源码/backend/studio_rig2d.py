"""Local authoring and baking for editable battle puppets."""
import base64
from copy import deepcopy
from hashlib import sha256
from io import BytesIO
from math import cos, degrees, radians, sin
from pathlib import Path
from secrets import token_hex
from zipfile import BadZipFile, ZIP_DEFLATED, ZipFile

from PIL import Image, ImageDraw

from content_runtime import ROOT, key, name, read
from rig2d_rules import ACTIONS, FOOT, LABELS, PARTS, SIZE, TEMPLATES, default, geometry, local_pose, retime_contact, validate


PROOF = ROOT/"rig2d-lessons"
COLORS = {
    "biped": ("#267387","#5de2da","#efb253","#222845"),
    "quadruped": ("#a65342","#fbaa43","#fcdf91","#432c41"),
    "flight": ("#504494","#a994ea","#61e0ec","#232047"),
}
NAMES = {"biped":"汐灯枪卫","quadruped":"赤纹磐兽","flight":"星鳍翼魇"}
ACTION_LABELS = dict(idle="待机",run="移动",attack="普通攻击",hurt="受击")


def encode(img):
    stream=BytesIO()
    img.save(stream,format="PNG")
    return stream.getvalue()


def piece_art(family, slot):
    dark,light,accent,line = COLORS[family]
    if slot.startswith("far"):
        light,dark=dark,line
    img=Image.new("RGBA",(200,200))
    d=ImageDraw.Draw(img)
    if slot=="body":
        if family=="biped":
            d.polygon([(78,61),(122,61),(129,84),(118,125),(130,143),(69,143),(81,124),(67,85)],fill=dark,outline=line,width=4)
            d.polygon([(80,70),(101,85),(124,70),(118,109),(90,118)],fill=light)
            d.rectangle((75,113,125,124),fill=line)
            d.polygon([(94,114),(101,109),(110,114),(105,125),(97,125)],fill=accent,outline=line,width=2)
        else:
            d.ellipse((43, 70,151,137),fill=dark,outline=line,width=5)
            d.polygon([(48,106),(65,68),(82,79),(97,52),(113,69),(129,56),(147,93),(148,118),(93,126)],fill=light,outline=line,width=3)
            for x,y in [(70,100),(92,86),(110,113),(130,78)]:
                d.polygon([(x-9,y),(x,y-8),(x+9,y),(x,y+8)],fill=accent,outline=line,width=2)
    elif slot=="head":
        if family=="biped":
            d.ellipse((71,48,131,108),fill="#ffcea5",outline=line,width=4)
            d.polygon([(70,77),(72,55),(87,40),(111,41),(136,32),(139,67),(129,81),(115,69),(97,79),(85,68),(78,87)],fill=light,outline=line,width=4)
            d.ellipse((107,76,119,91),fill=line);d.ellipse((113,78,116,81),fill="#fff8df")
        else:
            d.polygon([(72,103),(70,72),(80,59),(86,42),(101,64),(111,53),(119,73),(144,82),(150,94),(138,106),(117,105),(104,119)],fill=light,outline=line,width=4)
            d.polygon([(111,78),(128,80),(118,90)],fill=accent,outline=line,width=2)
            d.polygon([(134,99),(143,97),(138,106)],fill="#fff5d9")
    elif slot.endswith(("wing","tip")):
        d.polygon([(139,87),(106,69),(75,53),(42,41),(52,67),(19,55),(46,95),(26,91),(70,127),(96,118),(112,123),(132,108)],
                  fill=light,outline=line,width=4)
        d.line([(138,94),(99,88),(47,58)],fill=accent,width=5)
        d.line([(101,88),(75,103),(45,91)],fill=dark,width=4)
    elif slot=="weapon":
        d.polygon([(81,159),(78,154),(131,45),(140,25),(144,58),(95,154),(100,157),(94,170)],fill=light,outline=line,width=4)
        d.line([(92,145),(137,48)],fill="#f7ffff",width=4)
        d.ellipse((75,139,101,162),fill=accent,outline=line,width=3)
    elif slot=="tail":
        d.polygon([(143,111),(127,97),(104,107),(81,93),(63,69),(33,61),(44,84),(71,119),(101,131),(120,118)],fill=dark,outline=line,width=4)
        d.polygon([(63,70),(35,56),(28,72),(48,86),(66,87)],fill=accent,outline=line,width=3)
    else:
        boot=slot.endswith(("hand","shin")) or slot=="talon"
        d.polygon([(82,69),(110,70),(112,101),(105,108),(111,116),(131,119),(134,132),(79,132),(75,117),(81,97)]
                  if boot else [(85,75),(112,74),(119,88),(107,115),(99,127),(80,120),(76,102)],
                  fill=light,outline=line,width=4)
        d.line([(83,91),(107,94)],fill=accent,width=6)
    return img.crop(img.getbbox())


def sample_files(family, form):
    result={}
    for slot,_,x,y,px,py in TEMPLATES[family]:
        crop=piece_art(family,slot)
        if slot.endswith("tip"):
            crop=crop.resize((round(crop.width*.59),round(crop.height*.59)),Image.Resampling.LANCZOS)
        if form=="canvas":
            layer=Image.new("RGBA",(SIZE,SIZE))
            layer.alpha_composite(crop,(x-round(crop.width*px/100),y-round(crop.height*py/100)))
        else:
            layer=crop
        result[slot]=encode(layer)
    return result


def put(studio, document, label, data, size=None):
    digest=sha256(data).hexdigest()
    identifier="rig2d-"+digest[:31]
    if identifier not in document["assets"]:
        filename=digest+".png"
        folder=studio.draft.parent/"blobs"
        folder.mkdir(parents=True,exist_ok=True)
        path=folder/filename
        if not path.is_file():
            temporary=folder/("rig-"+token_hex(8)+".tmp")
            temporary.write_bytes(data)
            temporary.replace(path)
        document["assets"][identifier]=dict(name=label,file=filename,width=size[0],height=size[1])
    return identifier


def image_from(raw):
    if len(raw)>4*1024*1024:
        raise ValueError("单张分件 PNG 上限 4 MiB")
    with Image.open(BytesIO(raw),formats=("PNG",)) as img:
        if any(n>1024 for n in img.size):
            raise ValueError("分件 PNG 上限为 1024×1024")
        img=img.convert("RGBA")
    if not img.getbbox():
        raise ValueError("分件是全透明图")
    return img


def specification(family):
    rig=default(family)
    return dict(name=NAMES[family],family=family,canvas=SIZE,foot=FOOT,
                parts=[dict(id=id,label=PARTS[id],parent=parent,x=x,y=y,ax=ax,ay=ay)
                       for id,parent,x,y,ax,ay in TEMPLATES[family]],rig=rig)


def kit(family,form):
    if family not in TEMPLATES or form not in ("canvas","trim"):
        raise ValueError("请选择分件样例体型和图片方式")
    stream=BytesIO()
    spec=specification(family)
    with ZipFile(stream,"w",ZIP_DEFLATED) as bundle:
        for slot,data in sample_files(family,form).items():
            bundle.writestr(slot+".png",data)
        lines=[NAMES[family]+" · "+LABELS[family],f"统一画布 {SIZE}×{SIZE}，足底基准 {FOOT}。小人面朝右。",
               "统一画布请保留透明边距。单独裁切时，保留连接关节需要的重叠部分。"]
        for entry in spec["parts"]:
            lines.append(f"{entry['id']}.png　{entry['label']}　接到 {entry['parent'] or '总骨架'}，"
                         f"画布轴心 {entry['x']},{entry['y']}，裁切轴心约为 {entry['ax']}%,{entry['ay']}%。")
        bundle.writestr("操作说明.txt","\r\n".join(lines))
    return stream.getvalue()


def materialize(studio, document, rig, form, files, action=None):
    if form not in ("canvas","trim"):
        raise ValueError("请选择统一画布或单独裁切")
    shape={row[0]:row for row in TEMPLATES[rig["family"]]}
    for slot,raw in files.items():
        if slot not in shape:
            raise ValueError(f"{slot} 不属于当前骨架")
        _,_,x,y,ax,ay=shape[slot]
        part=next(node for node in rig["parts"] if node["id"]==slot)
        if rig.get("hiyoriStyle"):
            x,y=geometry(rig,"rest",0)[slot][:2]
        png=image_from(raw)
        box=png.getbbox()
        if form=="canvas":
            if png.size!=(SIZE,SIZE):
                raise ValueError(f"{slot} 须使用 {SIZE}×{SIZE} 统一画布")
            pivot=(round(x-box[0]),round(y-box[1]))
            png=png.crop(box)
        else:
            pivot=(round(png.width*ax/100),round(png.height*ay/100))
            previous=document["assets"].get(part["asset"])
            if rig.get("hiyoriStyle") and previous:
                pivot=(round(part["px"]*png.width/previous["width"]),round(part["py"]*png.height/previous["height"]))
        identifier=put(studio,document,slot+".png",encode(png),png.size)
        if action:
            # Animated overrides have their own image pivot, independent of the base part.
            rig["actions"][action]["skins"][slot]=identifier
            rig["actions"][action].setdefault("pivots",{})[slot]=list(pivot)
        else:
            part.update(asset=identifier,px=pivot[0],py=pivot[1])


def pose_layers(rig, action, frame):
    points=geometry(rig,action,frame)
    move=rig["actions"].get(action,{})
    layers = list(rig["parts"])
    local_values = {p["id"]: local_pose(move, p["id"], frame, move.get("keys", {}).get(p["id"], ())) for p in layers}
    for accessory in rig.get("accessoryLayers", ()):
        px, py = accessory["pivot"]
        layers.append(dict(accessory, px=px, py=py))
        origin_x, origin_y, angle = points[accessory["parent"]]
        values = local_pose(move, accessory["id"], frame, accessory["motion"].get(action, ()))
        local_values[accessory["id"]] = values
        rotation, dx, dy = values
        x, y = accessory["x"] + dx, accessory["y"] + dy
        points[accessory["id"]] = (origin_x+x*cos(angle)-y*sin(angle),
                                    origin_y+x*sin(angle)+y*cos(angle), angle+radians(rotation))
    result = []
    for part in sorted(layers,key=lambda row:row["z"]):
        slot=part["id"]
        override = move.get("canvasLayers", {}).get(slot, {}).get(str(frame))
        if not override:
            override=next((row for row in move.get("ranges",{}).get(slot,())
                           if row["start"]<=frame<row["end"]),None)
        asset=override["asset"] if override else move.get("skins",{}).get(slot,part["asset"])
        pivot=override["pivot"] if override else move.get("pivots",{}).get(slot,(part["px"],part["py"]))
        x,y,angle=points[slot]
        r,dx,dy=local_values[slot]
        parent_angle=points[part["parent"]][2] if part["parent"] else 0
        result.append(dict(id=slot, parent=part["parent"], asset=asset, x=x, y=y, angle=degrees(angle), angleRadians=angle,
                           parentAngle=degrees(parent_angle), r=r, dx=dx, dy=dy, pivot=list(pivot), z=part["z"]))
    return result


def draw_pose_layer(img,part):
    x,y,angle=part["x"],part["y"],part["angleRadians"]
    px,py=part["pivot"]
    scale=part.get("displayScale",1.)
    c,s=cos(angle)/scale,sin(angle)/scale
    matrix=(c,s,px-c*x-s*y,-s,c,py+s*x-c*y)
    return img.transform((SIZE,SIZE),Image.Transform.AFFINE,matrix,Image.Resampling.BICUBIC)


def render_pose(studio,document,rig,action,frame,*,image_overrides=None):
    result=Image.new("RGBA",(SIZE,SIZE))
    layers = pose_layers(rig, action, frame)
    if rig.get("fieldProportions"):
        from studio_field_proportions import project
        layers=project(layers,{key:value/100 for key,value in rig["fieldProportions"].items()})
    for part in layers:
        slot,asset=part["id"],part["asset"]
        if not asset:
            continue
        filename=document["assets"][asset]["file"]
        path=studio.draft.parent/"blobs"/filename
        if image_overrides and slot in image_overrides:
            img=image_overrides[slot]
        else:
            with Image.open(path) as original:
                img=original.convert("RGBA")
        result.alpha_composite(draw_pose_layer(img,part))
    points = {row["id"]:(round(row["x"]),round(row["y"])) for row in layers}
    return result,[(part["id"], *points[part["id"]]) for part in rig["parts"]]


def bake(studio,document,rig):
    clips={}
    for action,row in rig["actions"].items():
        length=row["duration"]
        bounds={time for ranges in row.get("ranges",{}).values() for item in ranges
                for time in (item["start"],item["end"]) if time<length}
        times = {*range(0,length,2), *bounds}
        for section in ("canvasKeys", "canvasVacated", "canvasLayers", "canvasContacts","groupPoseOffsets"):
            for slot in row.get(section, {}).values():
                for frame in map(int, slot):
                    times.add(frame)
                    if frame+1 < length:
                        times.add(frame+1)
        for spans in row.get("canvasSpans", {}).values():
            for span in spans:
                times.update(range(span["points"][0]["at"],span["points"][-1]["at"]+1))
        if rig.get("jointMotion", {}).get(action) or any(action in layer["motion"] for layer in rig.get("accessoryLayers", ())):
            times.update(range(length))
        if action == "attack":
            times.add(rig["contact"])
        if rig.get("followThrough") and action in ("attack", "hurt"):
            times.add(length-1)
        times = sorted(times)
        frames=[]
        for at,end in zip(times,times[1:]+[length]):
            img,_=render_pose(studio,document,rig,action,at)
            frames.append(dict(asset=put(studio,document,action+f" {at:03d}.png",encode(img),img.size),
                               ticks=end-at,pivotX=FOOT[0],pivotY=FOOT[1]))
        clips["rig2d-"+action]=dict(frames=frames)
    return clips


def raw_files(body,rig):
    if body.get("sample"):
        return sample_files(rig["family"],body["form"])
    if body.get("archive"):
        data=base64.b64decode(body["archive"],validate=True)
        allowed={row["id"]+".png":row["id"] for row in rig["parts"]}
        output={}
        try:
            with ZipFile(BytesIO(data)) as bundle:
                entries=bundle.infolist()
                if len(entries)>80 or sum(row.file_size for row in entries)>32*1024*1024:
                    raise ValueError("ZIP 上限为 80 项、解压 32 MiB")
                for row in entries:
                    if row.is_dir():
                        continue
                    basename=Path(row.filename).name.lower()
                    if basename not in allowed:
                        if basename.endswith(".png"):
                            raise ValueError("无法匹配分件文件 "+basename)
                        continue
                    slot=allowed[basename]
                    if slot in output or row.file_size>4*1024*1024:
                        raise ValueError("ZIP 中的分件重复或超出单张大小上限")
                    output[slot]=bundle.read(row)
        except BadZipFile as error:
            raise ValueError("无法读取分件 ZIP") from error
        return output
    parts=body.get("files",{})
    if not isinstance(parts,dict) or len(parts)>len(rig["parts"]):
        raise ValueError("请选择当前体型的分件 PNG")
    return {slot:base64.b64decode(raw,validate=True) for slot,raw in parts.items()}


def bank(studio,body):
    table=body["table"]
    if table not in ("characters","bosses"):
        raise ValueError("请选择角色或 Boss")
    doc=studio.draft_doc()
    identifier=body.get("id") or ""
    owner=table+"/"+identifier
    family=body.get("family","biped" if table=="characters" else "quadruped")
    command=body["command"]
    saved=doc.get("motion",{}).get(owner,{}).get("rig2d")
    if command=="open":
        return dict(specification(family),stored=saved,label=LABELS)
    rig=deepcopy(body["rig"])
    validate(rig,doc["assets"],complete=command not in ("import","pose"))
    if command=="import":
        action=body.get("action")
        if action is not None and action not in ACTIONS:
            raise ValueError("动作槽无效")
        data=raw_files(body,rig)
        if not data:
            raise ValueError("请先选择要导入的分件")
        materialize(studio,doc,rig,body["form"],data,action)
        studio.save(doc)
        return {"rig":rig,"changed":list(data)}
    if command=="pose":
        action=body.get("action","rest")
        image,joints=render_pose(studio,doc,rig,action,body.get("frame",0))
        return dict(image=base64.b64encode(encode(image)).decode(),joints=joints)
    if command=="contact":
        return {"rig":retime_contact(rig,body["frame"])}
    if command=="save":
        if saved!=body.get("base"):
            raise ValueError("骨架已被另一个窗口修改，当前输入仍保留，请先重新核对")
        if not identifier:
            identifier="rig-"+token_hex(5)
            owner=table+"/"+identifier
        row=next((row for row in doc[table] if row["id"]==identifier),None)
        new=row is None
        if new:
            if body.get("id"):
                raise ValueError("找不到对应的草稿条目")
            from studio_actor_assembly import articulation, design
            chosen=design(table,"")
            chosen["name"]=name(body.get("name"),"名称")
            if table=="characters":
                chosen["equipment"]="spear"
            row,_=articulation(table,chosen,identifier)
            if table=="bosses":
                row["rules"]=[]
            doc[table].append(row)
        entry=doc.setdefault("motion",{}).setdefault(owner,dict(clips={},skills=[]))
        clips=bake(studio,doc,rig)
        entry["clips"].update(clips)
        entry.setdefault("slots",{}).update({kind:"rig2d-"+kind for kind in ACTIONS})
        entry["rig2d"]=rig
        if new:
            idle=clips["rig2d-idle"]["frames"][0]["asset"]
            attack=next(row["asset"] for index,row in enumerate(clips["rig2d-attack"]["frames"]) if
                        sum(f["ticks"] for f in clips["rig2d-attack"]["frames"][:index])==rig["contact"])
            row.update(portrait=idle,icon=idle)
            if table=="bosses":
                row["art"]=idle
            else:
                row.update(idle=idle,attack=attack,skill_icon=idle)
        return dict(id=identifier,rig=rig,document=studio.save(doc))
    if not saved:
        raise ValueError("请先保存骨架和动作")
    if command=="trial":
        from studio_asset_guide import AssetGuide
        from studio_actor_workflow import ActorWorkflow
        _,pack,stage=ActorWorkflow(AssetGuide(studio)).trial_document(table,key(identifier,"条目"),full=doc)
        from studio_actor_runtime import select
        candidate = select(studio.directory,studio.ub_player(),pack,"preview")
        seed=dict(stage=stage,level=10,tokens=0)
        if table=="characters":
            seed["team"]=["CONTENT_CHAR_"+identifier.upper()]
        return studio.start_preview({"mode":"custom","seed":seed},document_override=pack,player_override=candidate)
    if command=="snapshot":
        from studio_rig_snapshot import snapshot
        return snapshot(studio,doc,owner,body)
    raise ValueError("未知分件小人操作")
