"""Fit approved, upright cutout cells to a right-facing two-handed polearm stance."""
from math import atan2, cos, degrees, hypot, sin
from statistics import median

from PIL import Image
from rig2d_rules import SIZE, default
from studio_rig2d import encode, put


def landmark(image, fraction, *, vertical=False):
    """Center of the visible silhouette on a cross-section through this segment."""
    alpha=image.getchannel("A").point(lambda a:255 if a>=80 else 0)
    box=alpha.getbbox()
    if not box:
        raise ValueError("分件没有可见轮廓")
    x0,y0,x1,y1=box
    if vertical:
        x=round(x0+(x1-1-x0)*fraction)
        for col in sorted(range(x0,x1),key=lambda col:abs(x-col)):
            ys=[y for y in range(y0,y1) if alpha.getpixel((col,y))]
            if ys:return (col,median(ys))
    else:
        y=round(y0+(y1-1-y0)*fraction)
        for row in sorted(range(y0,y1),key=lambda row:abs(y-row)):
            xs=[x for x in range(x0,x1) if alpha.getpixel((x,row))]
            if xs:return (median(xs),row)
    raise ValueError("分件轮廓不连续，请检查透明边缘与关节")


def transform(piece, pivot, scale, angle, target):
    """Paint one source layer into its rest position, retaining an editable pivot."""
    co,si=cos(angle)/scale,sin(angle)/scale
    x,y=target
    matrix=(co/2,si/2,pivot[0]-x*co-y*si,-si/2,co/2,pivot[1]+x*si-y*co)
    image=piece.transform((SIZE*2,SIZE*2),Image.Transform.AFFINE,matrix,Image.Resampling.BICUBIC)
    image=image.resize((SIZE,SIZE),Image.Resampling.LANCZOS)
    box=image.getchannel("A").getbbox()
    if not box:
        raise ValueError("装配位置超出骨架，请检查分件方向")
    def project(point):
        dx,dy=point[0]-pivot[0],point[1]-pivot[1]
        return [round(x+scale*(cos(angle)*dx-sin(angle)*dy)),round(y+scale*(sin(angle)*dx+cos(angle)*dy))]
    return image.crop(box),[x-box[0],y-box[1]],project


def align_polearm(piece):
    """Level a diagonal cutout whose shaft already points toward the right."""
    if piece.width>=piece.height*1.3:
        return piece
    alpha=piece.getchannel("A").point(lambda a:255 if a>=96 else 0)
    left,top,right,bottom=alpha.getbbox() or (0,0,0,0)
    if right-left<24 or bottom-top<12:
        raise ValueError("枪杆轮廓太短，请上传完整的长柄武器")
    p=landmark(piece,.17,vertical=True)
    q=landmark(piece,.77,vertical=True)
    angle=degrees(atan2(q[1]-p[1],q[0]-p[0]))
    if abs(angle)>63:
        raise ValueError("这张长柄图接近竖直，请换成尖端朝右的斜放或横放原画")
    leveled=piece.rotate(angle,Image.Resampling.BICUBIC,expand=True)
    leveled=leveled.crop(leveled.getchannel("A").getbbox())
    if leveled.width<leveled.height*1.3:
        raise ValueError("无法从这张图分辨枪柄与枪尖，请上传独立的长柄武器")
    return leveled


def fit_approved_polearm(local, doc, pictures):
    """Use only this author's eleven images. Fist and shaft share both grip points."""
    rig=default("biped")
    near,far=(127,210),(194,184)
    anchors=dict(nearGrip=list(near),farGrip=list(far))
    # The first two points are rig-space joint and joint-end targets. Fractions
    # refer to alpha bounds of an individual upright cell, not the full atlas.
    bones={
        "near-arm":((143,175),(119,190),.12,.88),
        "near-hand":((119,190),near,.08,.90),
        "far-arm":((164,171),(177,196),.12,.88),
        "far-hand":((177,196),far,.08,.90),
        "near-thigh":((147,207),(135,239),.10,.90),
        "near-shin":((135,239),(126,276),.09,.995),
        "far-thigh":((159,208),(178,239),.10,.90),
        "far-shin":((178,239),(185,276),.09,.995),
        "weapon":(near,far,.28,.64),
    }
    order=("far-shin","near-shin","far-thigh","near-thigh","far-arm","body","head",
           "near-arm","weapon","far-hand","near-hand")
    joints={}
    for part in rig["parts"]:
        key=part["id"]
        piece=pictures[key]
        if key in ("body","head"):
            head=key=="head"
            start=(154,159) if head else (153,203)
            pivot=landmark(piece,.96 if head else .57)
            scale=min((118 if head else 84)/piece.width,(98 if head else 78)/piece.height)
            angle=0
        else:
            start,end,begin,finish=bones[key]
            horizontal=key=="weapon"
            if horizontal:
                piece=align_polearm(piece)
            pivot=landmark(piece,begin,vertical=horizontal)
            tip=landmark(piece,finish,vertical=horizontal)
            dx,dy=tip[0]-pivot[0],tip[1]-pivot[1]
            tx,ty=end[0]-start[0],end[1]-start[1]
            scale=hypot(tx,ty)/max(1,hypot(dx,dy))
            angle=atan2(ty,tx)-atan2(dy,dx)
        texture,pin,project=transform(piece,pivot,scale,angle,start)
        if key=="weapon":
            anchors["weaponTip"]=project(landmark(piece,.995,vertical=True))
        if key.endswith("shin"):
            origin=(start[0]-pin[0],start[1]-pin[1])
            floor=landmark(texture,1)
            anchors[key.split("-")[0]+"Sole"]=[round(origin[i]+floor[i]) for i in (0,1)]
        parent=joints.get(part["parent"],(0,0))
        part.update(x=start[0]-parent[0],y=start[1]-parent[1],px=pin[0],py=pin[1],z=order.index(key),
                    asset=put(local,doc,key+".png",encode(texture),texture.size))
        joints[key]=start
    return rig,anchors
