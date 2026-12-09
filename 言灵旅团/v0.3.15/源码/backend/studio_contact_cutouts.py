"""Separate parts of a confirmed transparent UB exposure on its original canvas."""
from base64 import b64encode
from copy import deepcopy
from io import BytesIO

from PIL import Image, ImageChops, ImageDraw, ImageFilter

from content_runtime import integer
from studio_cinema_closeup import active, channel
from studio_reliable import revision
from studio_rig2d import encode, put
from ub_sequence import KEYS, events_at_frames, validate


TRACK="workbench-contact-layers"
LABELS={
    "weapon":"武器","guide-hand":"导枪手","push-hand":"推枪手",
    "jaw":"下颌","head":"头颈","shoulder":"肩甲","near-fore":"近侧前肢","far-fore":"远侧前肢",
}


def event_shot(scene, identifier, before):
    hits=[item for item in events_at_frames(scene) if item["kind"] in ("damage","native","shield","heal")]
    impact=next((row for row in hits if row["id"]==identifier),None)
    if not impact:
        raise ValueError("请选择已有的命中或生效事件")
    at=impact["frame"]+integer(before,-5,5,"相对命中的姿势帧")
    director=next((lane for lane in scene["tracks"] if lane["kind"]=="actor" and
                   lane.get("binding",{}).get("role")=="caster" and not lane.get("replacesCaster")),None)
    shot=active(director,at) if director else None
    if not shot or shot.get("parts"):
        raise ValueError("请选择使用透明整图的施放者帧，已有分件可直接在时间轴调整")
    exposure=next((row for row in reversed(shot.get("images",[])) if shot["start"]+row["at"]<=at),shot)
    if not exposure.get("asset"):
        raise ValueError("该帧需要先绑定透明全身 PNG")
    limit=min(n for n in [shot["end"],*(shot["start"]+r["at"] for r in shot.get("images",[]) if shot["start"]+r["at"]>at)])
    return director,shot,impact,at,limit,exposure["asset"]


def read_art(studio, doc, reference):
    asset=doc["assets"].get(reference,{})
    if not asset.get("file","").endswith(".png"):
        raise ValueError("分件来源需要透明 PNG")
    with Image.open(studio.draft.parent/"blobs"/asset["file"],formats=("PNG",)) as art:
        if art.width!=art.height or not 128<=art.width<=1024 or "A" not in art.getbands():
            raise ValueError("请选择 128–1024 像素的正方形透明动作 PNG")
        image=art.convert("RGBA")
    if image.getchannel("A").getextrema()[0]==255:
        raise ValueError("PNG 需要留透明区域，先去除拍摄背景")
    return image


def polygon(raw, size):
    if not isinstance(raw,list) or not 3<=len(raw)<=32:
        raise ValueError("每个圈选区域需要 3–32 个顶点")
    if any(not isinstance(pair,list) or len(pair)!=2 for pair in raw):
        raise ValueError("圈选坐标无效")
    points=[tuple(integer(v,0,size-1,"分件边缘坐标") for v in pair) for pair in raw]
    section=Image.new("L",(size,size))
    ImageDraw.Draw(section).polygon(points,fill=255)
    bounds=section.getbbox()
    if not bounds or min(bounds[2]-bounds[0],bounds[3]-bounds[1])<3:
        raise ValueError("圈选区域太小或顶点共线")
    return section, points


def clipped(source, mask):
    art=source.copy()
    art.putalpha(ImageChops.multiply(source.getchannel("A"),mask))
    return art


def pieces(image, options, backing):
    size=image.width
    if not isinstance(options,list) or not 1<=len(options)<=6 or any(not isinstance(row,dict) for row in options):
        raise ValueError("每次可为当前姿势拆出 1–6 个分件")
    regions=[]
    chosen=set()
    union=Image.new("L",image.size)
    narrow_edges=union.copy()
    for row in options:
        part=row.get("part")
        if part not in LABELS or part in chosen:
            raise ValueError("请选择互不重复的分件")
        chosen.add(part)
        occupied,points=polygon(row.get("points"),size)
        # A pixel can only belong to one piece. The foreground region is chosen first.
        mask=ImageChops.subtract(occupied,union)
        art=clipped(image,mask)
        if not art.getbbox():
            raise ValueError("「"+LABELS[part]+"」区域没有可拆的可见像素")
        pivot=row.get("pivot",points[0])
        if not isinstance(pivot,(tuple,list)) or len(pivot)!=2:
            raise ValueError("分件轴心坐标无效")
        px,py=[integer(v,0,size-1,"轴心坐标") for v in pivot]
        union=ImageChops.lighter(union,occupied)
        # Unity samples adjacent pixels when it scales a sprite. One opaque pixel
        # behind a cut seam keeps the stage color from showing between adjacent layers.
        inner=mask.filter(ImageFilter.MinFilter(3))
        narrow_edges=ImageChops.lighter(narrow_edges,ImageChops.subtract(mask,inner))
        regions.append((part,art,(round(100*px/size),round(100*py/size))))
    solid=image.getchannel("A").point(lambda a:255 if a==255 else 0)
    base_mask=ImageChops.lighter(ImageChops.invert(union),ImageChops.multiply(narrow_edges,solid))
    base=clipped(image,base_mask)
    combined=base.copy()
    for _,art,_ in regions:
        combined.alpha_composite(art)
    # Check the visible RGB and alpha without counting the meaningless RGB of transparent pixels.
    if ImageChops.difference(combined.convert("RGBa"),image.convert("RGBa")).getbbox(alpha_only=False):
        raise ValueError("拆分重组出现像素变化，请重新圈选")
    if backing:
        backing_image, back_mask=backing
        # Only paint behind opaque foreground pixels. At zero movement the original remains exact.
        clean=clipped(backing_image,ImageChops.multiply(ImageChops.multiply(back_mask,solid),union))
        if not clean.getbbox():
            raise ValueError("补底范围没有落在选中的实心分件内")
        clean.alpha_composite(base)
        base=clean
    return [("base",base,(50,100)),*reversed(regions)]


def plan(studio,document,scene,body):
    director,shot,impact,at,limit,reference=event_shot(scene,body.get("event"),body.get("offset",0))
    original=read_art(studio,document,reference)
    selected=body.get("art") or reference
    image=original if selected==reference else read_art(studio,document,selected)
    if image.size!=original.size:
        raise ValueError("替换原画应使用同样的画布大小和脚底基准")
    if body.get("read"):
        current=next((t for t in scene["tracks"] if t["id"]==TRACK),None)
        occupied=active(current,at) if current else None
        return dict(frame=at,limit=limit,asset=selected,original=reference,imageSize=image.width,parts=LABELS,
                    exists=occupied and occupied["id"],impact=impact["frame"],
                    backings=[(key,row["name"]) for key,row in document["assets"].items()
                              if key!=reference and row["file"].endswith(".png") and
                              (row["width"],row["height"])==image.size])
    end=limit if body.get("hold") is True else at+integer(body.get("length",1),1,limit-at,"分件保留帧数")
    track=next((t for t in scene["tracks"] if t["id"]==TRACK),None)
    former=active(track,at) if track else None
    if track and any(shot_ is not former and at<shot_["end"] and shot_["start"]<end for shot_ in track["clips"]):
        raise ValueError("这个区间与其他已拆分的姿势重叠，请先缩小区间")
    if former and (former["start"],former["end"])!=(at,end):
        raise ValueError("要重新拆分现有区间，请沿用这一段原来的起止帧")
    backing=None
    if body.get("backing"):
        data=body["backing"]
        if not isinstance(data,dict):
            raise ValueError("补底设置无效")
        picture=read_art(studio,document,data.get("asset") or selected)
        if picture.size!=image.size:
            raise ValueError("补底原画应与当前命中图同画布、同机位")
        move=data.get("offset",[0,0])
        if not isinstance(move,list) or len(move)!=2:
            raise ValueError("补底位移无效")
        dx,dy=[integer(value,1-image.width,image.width-1,"补底位移") for value in move]
        if dx or dy:
            picture=picture.transform(image.size,Image.Transform.AFFINE,(1,0,-dx,0,1,-dy))
        mask,_=polygon(data.get("points"),image.width)
        backing=picture,mask
    split=pieces(image,body.get("regions"),backing)
    baked=[(name,encode(art),pivot) for name,art,pivot in split]
    token=revision(dict(scene=scene,source=selected,window=[at,end],regions=body["regions"],backing=body.get("backing")))
    report=dict(token=token,frame=at,limit=end,asset=selected,original=reference,impact=impact["frame"],imageSize=image.width,
                splits=[dict(part=key,label=LABELS.get(key,"角色底图"),pivot=coords) for key,_,coords in baked])
    if not body.get("confirm"):
        for row,(_,blob,_) in zip(report["splits"],baked):
            row["png"]=b64encode(blob).decode("ascii")
        return report
    if token!=body.get("token"):
        raise ValueError("命中原画或选择区域已有改动，请重新预览")
    if not track:
        track=dict(id=TRACK,kind="actor",label="命中原画分件",binding=deepcopy(director["binding"]),replacesCaster=True,clips=[])
        scene["tracks"].insert(scene["tracks"].index(director)+1,track)
    frames=[]
    attributes={k for point in shot.get("keys",[]) for k in point if k in KEYS}
    defaults=dict(x=600,y=208,scale=100,opacity=100)
    for frame in range(at,end):
        values={k:round(channel(shot,k,frame,defaults.get(k,0))) for k in attributes}
        frames.append(dict(at=frame-at,**values))
    parts=[]
    for z,(key,blob,(px,py)) in enumerate(baked):
        art=put(studio,document,LABELS.get(key,"角色底图")+f" F{at}.png",blob,image.size)
        x=round(image.width*px/100)-image.width//2
        y=round(image.height*py/100)-image.height
        parts.append(dict(id=key,asset=art,pivotX=px,pivotY=py,z=z,keys=[dict(at=i,x=x,y=y) for i in range(end-at)]))
    rest=[{field:part[field] for field in ("id","asset","pivotX","pivotY","z")} for part in parts]
    entry=dict(id=former["id"] if former else f"contact-cutouts-{at}",start=at,end=end,
               label=f"分件 F{at}–F{end-1}",phase=shot.get("phase","impact"),
               sourceCanvas=image.width,keys=frames,parts=parts,originalArt=reference,cutoutArt=selected,
               asset=selected,restParts=rest)
    if at==impact["frame"] and not impact.get("contact"):
        entry["contact"]=impact["id"]
    if "flipX" in shot:
        entry["flipX"]=shot["flipX"]
    if former:
        track["clips"].remove(former)
    track["clips"].append(entry)
    track["clips"].sort(key=lambda row:row["start"])
    validate(scene,document["assets"],native=body["slot"]=="native")
    return report
