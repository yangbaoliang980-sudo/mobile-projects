"""Create and rebind an editable side-facing puppet in a private workshop project."""
from copy import copy, deepcopy
from base64 import b64decode
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import math
import zipfile

from content_runtime import ROOT, atomic_json, integer, read
from rig2d_rules import default, geometry, validate
from studio_history import import_blobs
from studio_reliable import scoped_document
from studio_rig2d import encode, image_from, put

LIBRARY = ROOT / "studio-content/hiyori-style"
ANCHORS = ("nearGrip", "farGrip", "weaponTip", "nearSole", "farSole")
STYLE = "hiyoriStyle"


def check_anchors(raw):
    if not isinstance(raw, dict):
        raise ValueError("请确认双手、武器尖和双脚的五个定位点")
    result = {}
    for key in ANCHORS:
        point = raw.get(key)
        if not isinstance(point, (list, tuple)) or len(point) != 2:
            raise ValueError("定位点缺少两项坐标：" + key)
        if any(type(v) not in (int,float) or not math.isfinite(v) for v in point):
            raise ValueError("定位点坐标应为数字")
        result[key] = [integer(round(v), -320, 640, "定位点坐标") for v in point]
    return result


def inferred_anchors(local, doc, rig):
    known = rig.get(STYLE, {}).get("anchors")
    if known:
        return check_anchors(known)
    joints = geometry(rig, "rest", 0)
    parts = {p["id"]: p for p in rig["parts"]}
    result = {}
    for tag, slot in zip(ANCHORS, ("near-hand", "far-hand", "weapon", "near-shin", "far-shin")):
        part = parts[slot]
        raw = (local.draft.parent/"blobs"/doc["assets"][part["asset"]]["file"]).read_bytes()
        alpha = image_from(raw).getchannel("A")
        # Find the visible end of the limb on its original drawing.
        points = [(x,y) for y in range(alpha.height) for x in range(alpha.width) if alpha.getpixel((x,y)) >= 64]
        if not points:
            raise ValueError("分件没有可见像素：" + slot)
        if tag == "weaponTip":
            x,y = max(points, key=lambda p:(p[0]-part["px"])**2+(p[1]-part["py"])**2)
        else:
            low = max(p[1] for p in points)
            xs = sorted(p[0] for p in points if p[1] >= low - 1)
            x,y = xs[len(xs)//2],low
        result[tag] = [round(joints[slot][0]+x-part["px"]),round(joints[slot][1]+y-part["py"])]
    return check_anchors(result)


def read_parts(local, doc, spec, image_bytes):
    rig = default("biped")
    rows = {row["id"]:row for row in spec["parts"]}
    if set(rows) != {p["id"] for p in rig["parts"]} or len(rows) != len(spec["parts"]):
        raise ValueError("铃枝分件表须逐一包含 11 个骨架部位")
    for part in rig["parts"]:
        row = rows[part["id"]]
        parent = rows.get(part["parent"], {"x":0,"y":0})
        leaf = str(row["file"])
        if not leaf.startswith("parts/") or len(leaf.split("/"))!=2 or not leaf.lower().endswith(".png") or "\\" in leaf:
            raise ValueError("分件图必须位于素材包的 parts 目录")
        raw = image_bytes(leaf)
        img = image_from(raw)
        part.update(asset=put(local,doc,part["id"]+".png",raw,img.size),
                    x=row["x"]-parent["x"], y=row["y"]-parent["y"],
                    px=row["px"], py=row["py"], z=row.get("z",part["z"]))
    validate(rig,doc["assets"])
    return rig,check_anchors(spec["anchors"]) if spec.get("anchors") else inferred_anchors(local,doc,rig)


def imported_rig(local, doc):
    folder = LIBRARY / "lingzhi"
    rig,anchors=read_parts(local,doc,read(folder/"manifest.json"),lambda name:(folder/name).read_bytes())
    from studio_hiyori_faces import attach_example_faces
    attach_example_faces(local,doc,rig)
    return rig,anchors


def uploaded_parts(local, doc, data):
    raw=b64decode(data,validate=True)
    if len(raw)>19*1024*1024:
        raise ValueError("请使用 19 MiB 以内的分件 ZIP")
    with zipfile.ZipFile(BytesIO(raw)) as archive:
        files=archive.infolist()
        if len(files)>100 or len(set(archive.namelist()))!=len(files) or sum(f.file_size for f in files)>48*1024*1024:
            raise ValueError("分件包的文件数或解压大小超出限制")
        if archive.getinfo("manifest.json").file_size>1024*1024:
            raise ValueError("分件清单过大")
        return read_parts(local,doc,json.loads(archive.read("manifest.json")),archive.read)


def edit_head(local,doc,rig,b):
    action=b["action"]
    if action not in rig["actions"]:raise ValueError("请选择动作")
    clip=rig["actions"][action]
    start=integer(b["start"],0,clip["duration"]-1,"开始帧")
    end=integer(b["end"],start+1,clip["duration"],"结束帧")
    spans=clip.setdefault("ranges",{}).setdefault("head",[])
    result=[]
    for span in spans:
        if span["end"]<=start or span["start"]>=end:result.append(span)
        else:
            if span["start"]<start:result.append(dict(span,end=start))
            if span["end"]>end:result.append(dict(span,start=end))
    if b.get("image"):
        head=next(p for p in rig["parts"] if p["id"]=="head")
        old=doc["assets"][head["asset"]]
        new=image_from(b64decode(b["image"],validate=True))
        from PIL import Image
        new=new.resize((old["width"],old["height"]),Image.Resampling.LANCZOS)
        asset=put(local,doc,"区间表情.png",encode(new),new.size)
        result.append(dict(asset=asset,pivot=[head["px"],head["py"]],start=start,end=end))
    clip["ranges"]["head"]=sorted(result,key=lambda span:span["start"])


def bind(local, doc, owner, rig, anchors, *, initialize):
    from studio_hiyori_motion import apply_motion, configure
    validate(rig, doc["assets"])
    if rig["family"] != "biped":
        raise ValueError("日和动作参考使用双足人形。请在双足角色制作稿中打开。")
    anchors = check_anchors(anchors)
    if initialize:
        previous_mark=deepcopy(rig.get(STYLE,{}))
        rig = configure(rig, anchors)
        rig[STYLE].update(previous_mark)
        if rig.get(STYLE,{}).get("faces"):
            from studio_hiyori_faces import install_example_ranges
            install_example_ranges(rig)
    prior = rig.get(STYLE, {})
    marker = dict(prior, version=1, anchors=anchors)
    inputs = local.directory / "turn-authoring.json"
    if inputs.is_file():
        source = read(inputs).get("input")
        if source in doc["assets"]:
            marker["source"] = source
    rig[STYLE] = marker
    sequences=doc["motion"].get(owner,{}).get("ub_sequences",{})
    # A snapshot created in the UB editor has its own bones, frame keys and event tracks.
    independent={slot:deepcopy(sequences[slot]) for slot in marker.get("independentUBs",[]) if slot in sequences}
    apply_motion(local,doc,owner,rig,anchors)
    if independent:
        doc["motion"][owner]["ub_sequences"].update(independent)
    validate(doc["motion"][owner]["rig2d"],doc["assets"])


def operation(workshop, body):
    op = body.get("op")
    if op in ("trace-import","trace-save","trace-bind"):
        from studio_hiyori_cut import handle
        return handle(workshop,body)
    if op == "example":
        bookmark=workshop.root/"hiyori-example.json"
        if bookmark.is_file():
            remembered=read(bookmark).get("project","")
            if len(remembered)==16 and all(c in "0123456789abcdef" for c in remembered) and (workshop.root/remembered/"work.json").is_file():
                return workshop.open({"project":remembered})
        # Start from the live role's public content so its skills and UB timings survive.
        current = read(workshop.studio.manifest)
        pack = Path(current["content_pack"])
        live = read(pack)
        owner = "characters/lingzhi"
        if owner not in live.get("motion",{}):
            pack = ROOT/"studio-content/creature-turn/lingzhi/example/document.json"
            live = read(pack)
        live["resource_overrides"] = {}
        doc = scoped_document(live, [owner])
        workshop.root.mkdir(parents=True,exist_ok=True)
        with TemporaryDirectory(dir=workshop.root,prefix="preparing-") as temp:
            stage=copy(workshop)
            stage.root=Path(temp)
            stage.locals={}
            created=stage.create(dict(example="lingzhi",actor="lingzhi",name="铃枝"))
            project=created["project"]["id"]
            local,meta,_,_=stage.context({"project":project})
            import_blobs(doc,pack.parent,local.draft.parent)
            rig,anchors=imported_rig(local,doc)
            bind(local,doc,owner,rig,anchors,initialize=True)
            local.save(doc)
            stage.finish(local,meta)
            local.directory.rename(workshop.root/project)
        atomic_json(bookmark,{"project":project})
        return workshop.open({"project":project})
    local,meta,doc,_ = workshop.context(body,check=op not in ("info","facePoll"))
    owner = meta["owner"]
    if op=="parts":
        rig,anchors=uploaded_parts(local,doc,body["data"])
        workshop.checkpoint(local,local.draft_doc(),"导入新分件及关节前")
        bind(local,doc,owner,rig,anchors,initialize=True)
        local.save(doc)
        return workshop.finish(local,meta)
    rig = doc.get("motion",{}).get(owner,{}).get("rig2d")
    if not rig or rig["family"]!="biped":
        raise ValueError("请先在本稿的骨架编辑器确认双足角色的 11 个分件")
    if op=="info":
        return {"anchors":inferred_anchors(local,doc,rig)}
    if op in ("faceStart","facePoll","faceAccept","head-range"):
        from studio_hiyori_faces import start,poll,accept
        if op=="faceStart":return start(local,doc,rig,body.get("direction",""))
        if op=="facePoll":return poll(local,body["job"])
        workshop.checkpoint(local,doc,"修改当前动作的头部前")
        if op=="head-range":edit_head(local,doc,rig,body)
        else:
            accept(local,doc,rig,body["job"])
            from studio_hiyori_faces import install_example_ranges
            install_example_ranges(rig)
        bind(local,doc,owner,rig,inferred_anchors(local,doc,rig),initialize=False)
        local.save(doc)
        return workshop.finish(local,meta)
    if op!="bind":
        raise ValueError("未知的侧身小人操作")
    anchors = body.get("anchors") or inferred_anchors(local,doc,rig)
    workshop.checkpoint(local,doc,"套用侧身动作前")
    bind(local,doc,owner,deepcopy(rig),anchors,initialize=True)
    local.save(doc)
    return workshop.finish(local,meta)


def save_edits(workshop, body):
    local,meta,doc,_ = workshop.context(body,check=True)
    data = body["data"]
    owner = meta["owner"]
    prior = doc["motion"][owner]["rig2d"]
    if data.get("base")!=prior:
        raise ValueError("骨架已在另一窗口更新，请重新打开后核对")
    rig = deepcopy(data["rig"])
    marker = prior[STYLE]
    workshop.checkpoint(local,doc,"修改侧身小人关节与关键帧前")
    rig[STYLE] = marker
    bind(local,doc,owner,rig,marker["anchors"],initialize=False)
    document = local.save(doc)
    (local.directory/"pending-rig.json").unlink(missing_ok=True)
    return dict(id=meta["actor"],rig=rig,document=document,work=workshop.finish(local,meta))


def export_bundle(workshop, project, stream):
    local,meta,doc,_ = workshop.context({"project":project})
    with zipfile.ZipFile(stream,"w",zipfile.ZIP_DEFLATED,compresslevel=1) as archive:
        spec = dict(schema=1,example=meta["example"],actor=meta["actor"],brief=meta.get("brief",""))
        for name, data in (("recipe.json",spec),("document.json",doc)):
            archive.writestr(name,json.dumps(data,ensure_ascii=False).encode("utf8"))
        for file in {a["file"] for a in doc["assets"].values()}:
            archive.write(local.draft.parent/"blobs"/file,"blobs/"+file)
        for name in ("turn-authoring.json","pending-rig.json"):
            path = local.directory/name
            if path.is_file():
                archive.write(path,name)
    stream.seek(0)
