"""Stage a planted, two-handed hurt reaction inside the field renderer's reaction window."""
from base64 import b64encode
from copy import deepcopy
from math import atan2, cos, hypot, radians, sin

from content_runtime import integer
from rig2d_precision import pack
from rig2d_rules import FOOT, geometry, validate
from studio_reliable import revision
from studio_rig2d import encode, put, render_pose
from studio_ub_turn_body import local

DEFAULTS=dict(shove=15,dip=12,lean=19,weapon=11,peak=3,catch=7,settle=14)
BOUNDS=dict(shove=(6,24),dip=(4,18),lean=(8,25),weapon=(3,16),peak=(2,5),catch=(6,9),settle=(12,15))
HANDS=("near-hand","far-hand","weapon")
BOOTS=("near-shin","far-shin")
LIMBS=(("near-arm","near-hand"),("far-arm","far-hand"),("near-thigh","near-shin"),("far-thigh","far-shin"))
FIELD_REACTION_TICKS=15
REST=(0.,0.,0.,1.)


def pulse(a,b,c,t,initial=0):
    if t>=c:
        return 0.
    if t<=b:
        value=max(0,(t-a)/(b-a))
        return initial+(1-initial)*value*value*(3-2*value)
    value=(c-t)/(c-b)
    return value*value*(3-2*value)


def rotate(pivot,point,angle,move):
    x,y=point[0]-pivot[0],point[1]-pivot[1]
    co,si=cos(angle),sin(angle)
    return (pivot[0]+x*co-y*si+move[0],pivot[1]+x*si+y*co+move[1],
            point[2]+angle,point[3])


def fit(upper,distal,target,locked):
    dx,dy=upper[0]-distal[0],upper[1]-distal[1]
    x,y=target[0]-locked[0],target[1]-locked[1]
    original,reach=hypot(dx,dy),hypot(x,y)
    if min(original,reach)<1:
        raise ValueError("分件的两个关节重合，请先调整相应的关节轴心")
    return (locked[0]+x*original/reach,locked[1]+y*original/reach,
            upper[2]+atan2(y,x)-atan2(dy,dx),upper[3]),abs(reach-original)


def authored(tree,fig,t):
    chest=pulse(0,fig["peak"],fig["settle"]-2,t,.32)
    ground=pulse(0,fig["catch"],fig["settle"],t,.08)
    recoil=pulse(0,fig["peak"]+1,fig["settle"],t,.23)
    neck=pulse(0,fig["peak"]+2,fig["settle"],t,.09)
    torso=tree["body"]
    angle=radians(-fig["lean"]*(.74*chest+.19*ground))
    shift=(-fig["shove"]*(.47*chest+.53*ground),fig["dip"]*(.18*chest+.82*ground))
    stance=dict(tree,body=rotate(torso,torso,angle,shift))
    face=rotate(torso,tree["head"],angle,shift)
    stance["head"]=(face[0],face[1],face[2]+radians(fig["lean"]*(.25*chest-.33*neck)),face[3])
    grip_turn=radians(fig["weapon"]*(.15*ground-.82*recoil))
    grip_shift=(shift[0]*.70,shift[1]*.68)
    for key in HANDS:
        stance[key]=rotate(tree["near-hand"],tree[key],grip_turn,grip_shift)
    strain=0.
    for upper,lower in LIMBS:
        wanted=rotate(torso,tree[upper],angle,shift)
        if upper.endswith("arm"):
            wanted=(wanted[0]-ground*1.7,wanted[1]+chest*(1.7 if upper.startswith("near") else .6),*wanted[2:])
        stance[upper],extra=fit(tree[upper],tree[lower],wanted,stance[lower])
        strain=max(strain,extra)
    return stance,strain


def design(rig,fig):
    result=deepcopy(rig)
    idle=rig["actions"]["idle"]
    original=rig["actions"]["hurt"]
    guard={k:(x,y,angle,1.) for k,(x,y,angle) in geometry(rig,"idle",0).items()}
    hurt=dict(duration=original["duration"],keys={},skins=deepcopy(idle.get("skins",{})))
    if idle.get("pivots"):
        hurt["pivots"]=deepcopy(idle["pivots"])
    faces=original.get("ranges",{}).get("head",[])
    if faces:
        # Read the already approved impact expression. Recover the open-eye guard before leaving the slot.
        hurt["ranges"]={"head":[dict(faces[0],start=0,end=fig["catch"]+1)]}
    result["actions"]["hurt"]=hurt
    offsets=hurt.setdefault("groupPoseOffsets",{})
    max_strain=0.
    for t in range(hurt["duration"]):
        stance,strain=authored(guard,fig,t)
        max_strain=max(max_strain,strain)
        for part in result["parts"]:
            k=part["id"]
            pose=local(stance[k],stance.get(part["parent"],REST))
            offsets.setdefault(k,{})[str(t)]=[round(pose["angle"],7),round(pose["x"]-part["x"],7),
                                             round(pose["y"]-part["y"],7)]
    for item in result.get("accessoryLayers",[]):
        former=item["motion"].get("hurt")
        if former:
            length=hurt["duration"]-1
            values={round(p["at"]*fig["settle"]/length):p for p in former}
            item["motion"]["hurt"]=[dict(values[t],at=t) for t in sorted(values)]
    pack(hurt)
    return result,guard,max_strain


def plan(studio,document,motion,b):
    if motion.get("rig2d",{}).get("family")!="biped" or not isinstance(b.get("template"),dict):
        raise ValueError("受击回稳模板需要已有的双足分件骨架")
    fig={key:integer(b["template"].get(key,DEFAULTS[key]),*bounds,key) for key,bounds in BOUNDS.items()}
    rig=motion["rig2d"]
    validate(rig,document["assets"])
    if rig["actions"]["hurt"]["duration"]<=FIELD_REACTION_TICKS or not motion["slots"].get("hurt"):
        raise ValueError("受击动作需覆盖完整的实战受击时间")
    result,guard,strain=design(rig,fig)
    validate(result,document["assets"])
    if strain>21:
        raise ValueError("这个幅度会把手肘或膝盖拉离当前骨架，请降低后坐和转体角度")
    floor=0.
    for t in range(result["actions"]["hurt"]["duration"]):
        pose=geometry(result,"hurt",t)
        floor=max(floor,*(hypot(pose[k][0]-guard[k][0],pose[k][1]-guard[k][1]) for k in BOOTS))
        for hand in HANDS[:2]:
            now=hypot(pose[hand][0]-pose["weapon"][0],pose[hand][1]-pose["weapon"][1])
            same=hypot(guard[hand][0]-guard["weapon"][0],guard[hand][1]-guard["weapon"][1])
            if abs(now-same)>.001:
                raise ValueError("当前击退幅度改变了双手握点")
    if floor>.001:
        raise ValueError("受击会让脚掌离开已确认的站姿")
    final=geometry(result,"hurt",FIELD_REACTION_TICKS)
    end_gap=max(hypot(final[k][0]-guard[k][0],final[k][1]-guard[k][1]) for k in ("body","head",*HANDS))
    original_gap=max(hypot(p[0]-guard[k][0],p[1]-guard[k][1]) for k,p in
                     geometry(rig,"hurt",FIELD_REACTION_TICKS).items() if k in ("body","head",*HANDS))
    if end_gap>.001:
        raise ValueError("受击曲线没有在场内切回待机前收稳")
    props=dict(template=fig,footDrift=round(floor,5),settledGap=round(end_gap,5),
               oldSettledGap=round(original_gap,3),strain=round(strain,2),cut=FIELD_REACTION_TICKS)
    token=revision(dict(reaction=result["actions"]["hurt"],profile=fig))
    if not b.get("confirm"):
        previews=[]
        for t in sorted({0,fig["peak"],fig["catch"],fig["settle"],FIELD_REACTION_TICKS}):
            values=[b64encode(encode(render_pose(studio,document,r,"hurt",t)[0])).decode() for r in (rig,result)]
            previews.append(dict(frame=t,before=values[0],after=values[1]))
        return dict(props,token=token,frames=previews)
    if b.get("token")!=token:
        raise ValueError("请先核对本次受击和回稳预览")
    slot=motion["slots"]["hurt"]
    frames=[]
    for t in range(fig["settle"]):
        sprite=render_pose(studio,document,result,"hurt",t)[0]
        asset=put(studio,document,f"受击回稳 F{t}.png",encode(sprite),sprite.size)
        frames.append(dict(asset=asset,ticks=1,pivotX=FOOT[0],pivotY=FOOT[1]))
    guard_image=motion["clips"][motion["slots"]["idle"]]["frames"][0]
    frames.append(dict(guard_image,ticks=result["actions"]["hurt"]["duration"]-fig["settle"]))
    motion["clips"][slot]=dict(frames=frames)
    motion["rig2d"]=result
    return props

