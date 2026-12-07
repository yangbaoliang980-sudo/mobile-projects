"""Mark polygons on one transparent drawing and bind its pixels to the biped rig."""
from base64 import b64decode
from copy import deepcopy
from io import BytesIO
from PIL import Image, ImageChops, ImageDraw
from content_runtime import integer, read
from rig2d_rules import default
from studio_rig2d import encode, put
from studio_hiyori_workshop import LIBRARY, STYLE, bind, inferred_anchors


def hull(points):
    def side(a,b,c):
        return (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])
    points=sorted(set(points))
    def chain(items):
        out=[]
        for p in items:
            while len(out)>=2 and side(out[-2],out[-1],p)<=0:
                out.pop()
            out.append(p)
        return out
    return chain(points)[:-1]+chain(reversed(points))[:-1]


def guide():
    folder=LIBRARY/"lingzhi"
    parts={}
    bounds=[]
    for p in read(folder/"manifest.json")["parts"]:
        with Image.open(folder/p["file"]) as image:
            mask=image.convert("RGBA").getchannel("A").point(lambda a:255 if a>60 else 0)
        ox,oy=p["x"]-p["px"],p["y"]-p["py"]
        boundary=[]
        for y in range(mask.height):
            span=mask.crop((0,y,mask.width,y+1)).getbbox()
            if span:
                boundary.extend(((ox+span[0],oy+y),(ox+span[2]-1,oy+y)))
        poly=hull(boundary)
        bounds.extend(poly)
        parts[p["id"]]=dict(polygon=poly,joint=[p["x"],p["y"]],z=p["z"])
    xs,ys=zip(*bounds)
    return parts,(min(xs),min(ys),max(xs)+1,max(ys)+1)


def selections(parts):
    ids=[p["id"] for p in default("biped")["parts"]]
    if set(parts)!=set(ids):
        raise ValueError("请核对 11 个分件")
    def point(p):
        if not isinstance(p,(list,tuple)) or len(p)!=2:
            raise ValueError("部位定位点需要 X 和 Y")
        return [integer(n,-64,384,"画布坐标") for n in p]
    out={}
    for key in ids:
        row=parts[key]
        if not 3<=len(row["polygon"])<=180:
            raise ValueError("请用至少三个点圈出 "+key)
        out[key]=dict(joint=point(row["joint"]),z=integer(row["z"],-100,100,"图层"),
                      polygon=[point(p) for p in row["polygon"]])
    return out


def handle(workshop,b):
    op=b["op"]
    local,m,doc,_=workshop.context(b,check=True)
    notes=doc.setdefault("workshop_notes",{})
    if op=="trace-import":
        raw=b64decode(b["image"],validate=True)
        if len(raw)>16*1024*1024:
            raise ValueError("请使用不超过 16 MiB 的透明 PNG")
        with Image.open(BytesIO(raw),formats=("PNG",)) as src:
            if max(src.size)>4096:
                raise ValueError("设定图最长边须不超过 4096 像素")
            img=src.convert("RGBA")
        alpha=img.getchannel("A");box=alpha.getbbox()
        if not box or alpha.getextrema()[0]>0:
            raise ValueError("请使用透明背景的单人侧身站姿；完整设定板可用「从一张设定图做分件」")
        parts,area=guide()
        crop=img.crop(box);crop.thumbnail((area[2]-area[0],area[3]-area[1]),Image.Resampling.LANCZOS)
        artwork=Image.new("RGBA",(320,320))
        artwork.alpha_composite(crop,((area[0]+area[2]-crop.width)//2,area[3]-crop.height))
        source=put(local,doc,"圈选使用的侧身站姿.png",encode(artwork),artwork.size)
        notes["puppetCut"]=dict(source=source,parts=parts)
    else:
        state=notes.get("puppetCut")
        if not state:
            marker=doc.get("motion",{}).get(m["owner"],{}).get("rig2d",{}).get(STYLE,{})
            if marker.get("selection") and marker.get("source") in doc["assets"]:
                state=notes["puppetCut"]=dict(source=marker["source"],parts=deepcopy(marker["selection"]))
        if not state:
            raise ValueError("先导入要圈选的侧身原图")
        parts=selections(b["parts"])
        state["parts"]=parts
        if op=="trace-bind":
            source=state["source"]
            file=local.draft.parent/"blobs"/doc["assets"][source]["file"]
            with Image.open(file) as src: artwork=src.convert("RGBA")
            rig=default("biped")
            for part in rig["parts"]:
                row=parts[part["id"]];mask=Image.new("L",artwork.size)
                ImageDraw.Draw(mask).polygon([tuple(p) for p in row["polygon"]],fill=255)
                cut=artwork.copy();cut.putalpha(ImageChops.multiply(mask,artwork.getchannel("A")))
                box=cut.getbbox()
                if not box:
                    raise ValueError("此圈选没有截取到可见像素："+part["id"])
                cut=cut.crop(box);x,y=row["joint"]
                parent=parts[part["parent"]]["joint"] if part["parent"] else [0,0]
                part.update(asset=put(local,doc,part["id"]+".png",encode(cut),cut.size),
                            px=x-box[0],py=y-box[1],x=x-parent[0],y=y-parent[1],z=row["z"])
            rig[STYLE]={"source":source,"selection":deepcopy(parts)}
            anchors=inferred_anchors(local,doc,rig)
            workshop.checkpoint(local,local.draft_doc(),"用单张侧身原图重建分件前")
            bind(local,doc,m["owner"],rig,anchors,initialize=True)
        elif op!="trace-save":
            raise ValueError("未识别的圈选操作")
    local.save(doc)
    return workshop.finish(local,m)
