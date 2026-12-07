"""Author a side-facing two-hand spear puppet using the workbench's ordinary joint keys."""
from bisect import bisect_right
from copy import deepcopy
from math import atan2, cos, degrees, hypot, radians, sin, sqrt

from rig2d_rules import FOOT, SIZE, geometry
from studio_rig2d import encode, put, render_pose

# hip translation and lean, head angle, spear centre translation and rotation,
# rear (near) boot translation, forward (far) boot translation. Screen Y grows down.
REST = (0,0,0,0,0,0,0,0,0,0,0)
POSES = {
    "idle": [(0,REST),(.23,(1,2,2,1,1,2,2,0,0,0,0)),
             (.52,(-1,-1,-2,-2,-1,-2,-2,0,0,0,0)),(.78,(0,-2,-1,1,0,-2,-1,0,0,0,0)),(1,REST)],
    "run": [(0,REST),(.15,(2,2,4,1,4,0,2,6,-12,-5,0)),(.30,(4,-1,7,3,7,-4,4,18,-21,-10,0)),
            (.48,(3,3,7,1,5,1,3,24,0,-13,-3)),(.60,(0,3,4,-1,3,1,2,15,0,-6,-12)),
            (.77,(-2,-2,3,-4,1,-3,-3,1,0,9,-19)),(.90,(0,2,4,0,2,0,1,-3,0,5,-6)),(1,REST)],
    "attack": [(0,REST),(.24,(-8,9,-9,-5,-11,1,-6,0,0,-3,0)),(.48,(-16,18,-17,-9,-19,-3,-9,0,0,-4,-4)),
               (.70,(3,2,6,3,8,-1,0,0,0,11,-16)),(1,(24,14,24,12,37,6,23,0,0,29,0))],
    "recover": [(0,(24,14,24,12,37,6,23,0,0,29,0)),(.15,(24,15,23,12,38,7,23,0,0,29,0)),
                (.38,(13,9,12,2,18,8,15,0,0,22,0)),(.62,(2,1,1,-4,1,1,0,0,0,7,-7)),(.85,(-1,0,-2,-3,-2,-1,-3,0,0,0,0)),(1,REST)],
    "hurt": [(0,REST),(.16,(-9,4,-15,-13,-12,-1,-10,0,0,-2,-5)),
             (.37,(-12,7,-19,-17,-15,2,-13,0,0,-6,-12)),(.59,(-5,5,-9,-7,-8,1,-6,0,0,-6,0)),
             (.81,(1,2,2,2,1,1,2,0,0,-2,-2)),(1,REST)]
}


def rotate(v, angle):
    c,s=cos(radians(angle)),sin(radians(angle))
    return (c*v[0]-s*v[1],s*v[0]+c*v[1])


def add(a,b): return a[0]+b[0],a[1]+b[1]
def sub(a,b): return a[0]-b[0],a[1]-b[1]
def scaled(v,s): return v[0]*s,v[1]*s
def polar(v): return degrees(atan2(v[1],v[0]))
def around(angle): return (angle+180)%360-180


def sample(keys,t):
    for (a,left),(b,right) in zip(keys,keys[1:]):
        if t<=b:
            f=max(0,min(1,(t-a)/(b-a)));f=f*f*(3-2*f)
            return tuple(x+(y-x)*f for x,y in zip(left,right))
    return keys[-1][1]


def two_bones(rest, upper, lower, end, start, target):
    """Match a painted wrist/sole under a known parent. Retain its original elbow bend."""
    shoulder,elbow=rest[upper][:2],rest[lower][:2]
    v1,v2=sub(elbow,shoulder),sub(end,elbow)
    reach=sub(end,shoulder)
    orientation=1 if reach[0]*v1[1]-reach[1]*v1[0]>=0 else -1
    delta=sub(target,start)
    distance=max(.01,hypot(*delta));direction=scaled(delta,1/distance)
    a,b=hypot(*v1),hypot(*v2)
    length=max(abs(a-b)+.01,min(a+b-.01,distance))
    # Small shoulder/hip travel also keeps fully extended painted limbs joined.
    origin=add(start,scaled(direction,distance-length))
    along=(length*length+a*a-b*b)/(2*length)
    outward=sqrt(max(0,a*a-along*along))*orientation
    hinge=add(origin,add(scaled(direction,along),(-direction[1]*outward,direction[0]*outward)))
    return (*origin,around(polar(sub(hinge,origin))-polar(v1))),(*hinge,around(polar(sub(target,hinge))-polar(v2)))


def solve(rest, anchors, pose):
    dx,dy,lean,head,gx,gy,turn,nx,ny,fx,fy=pose
    body=add(rest["body"],(dx,dy))
    world={"body":(*body,lean)}
    def mount(slot):
        return add(body,rotate(sub(rest[slot],rest["body"]),lean))
    world["head"]=(*mount("head"),head)
    centre=scaled(add(anchors["nearGrip"],anchors["farGrip"]),.5)
    def shaft(point):
        return add(add(centre,(gx,gy)),rotate(sub(point,centre),turn))
    for side,travel in (("near",(nx,ny)),("far",(fx,fy))):
        arm,hand=side+"-arm",side+"-hand"
        grip=anchors[side+"Grip"]
        world[arm],world[hand]=two_bones(rest,arm,hand,grip,mount(arm),shaft(grip))
        thigh,shin=side+"-thigh",side+"-shin"
        sole=anchors[side+"Sole"]
        world[thigh],world[shin]=two_bones(rest,thigh,shin,sole,mount(thigh),add(sole,travel))
    world["weapon"]=(*shaft(rest["weapon"]),turn)
    return world


def configure(rig,anchors):
    result=deepcopy(rig)
    rest=geometry(result,"rest",0)
    # Keep persistent authoring metadata and any alternate skins independent of the retimed keys.
    result["returnToGuard"]=True
    result["clock"]="authored60"
    result["contactClock"]="receipt-v3"
    # Battle admissions use canonical integers; editable source anchors keep subpixel precision separately.
    stored={name:[round(n) for n in point] for name,point in anchors.items()}
    result.setdefault("hiyoriStyle",{}).update(anchors=stored,version=1)
    part_by_id={part["id"]:part for part in result["parts"]}
    for action,data in result["actions"].items():
        end=data["duration"]-1
        contact=result["contact"]
        # Every displayed knot has a solved grip and sole, including the single contact tick.
        times=sorted({0,end,*range(0,end,2),*([contact] if action=="attack" else [])})
        data["keys"]={name:[] for name in part_by_id}
        for at in times:
            points=POSES[action]
            t=at/max(1,end)
            if action=="attack":
                if at<=contact:t=at/contact
                else:points=POSES["recover"];t=(at-contact)/(end-contact)
            world=solve(rest,anchors,sample(points,t))
            for name,part in part_by_id.items():
                parent=world.get(part["parent"],(0,0,0))
                local=rotate(sub(world[name],parent),-parent[2])
                data["keys"][name].append(dict(at=at,r=round(around(world[name][2]-parent[2])),
                    dx=round(local[0]-part["x"]),dy=round(local[1]-part["y"])))
    return result


def attached(rig,rest,action,at,slot,point):
    joint=geometry(rig,action,at)[slot]
    return add(joint,rotate(sub(point,rest[slot]),degrees(joint[2])))


def image_times(rig,action):
    data=rig["actions"][action]
    end=data["duration"]-1
    return sorted({0,end,*range(0,end,2),
        *(at for rows in data.get("ranges",{}).values() for r in rows for at in (r["start"],r["end"]) if at<=end),
        *([rig["contact"]] if action in ("attack","strike-high","strike-low") else [])})


def strike_variant(rig,anchors,delta,raise_grip):
    """Restyle an edited thrust as a high or low strike, leaving its body, legs and face intact."""
    name="strike-high" if delta<0 else "strike-low"
    action=deepcopy(rig["actions"]["attack"])
    rig["actions"][name]=action
    rest=geometry(rig,"rest",0)
    parts={p["id"]:p for p in rig["parts"]}
    times=image_times(rig,"attack")
    names=("far-arm","far-hand","near-arm","near-hand","weapon")
    keys={slot:[] for slot in names}
    for tick in times:
        pose=geometry(rig,"attack",tick)
        base={slot:(x,y,degrees(r)) for slot,(x,y,r) in pose.items()}
        strength=sin(3.141592653589793*tick/(action["duration"]-1))
        def original(point):
            return add(base["weapon"],rotate(sub(point,rest["weapon"]),base["weapon"][2]))
        centre=scaled(add(original(anchors["nearGrip"]),original(anchors["farGrip"])),.5)
        def offset(point):
            return add(add(centre,(0,raise_grip*strength)),rotate(sub(original(point),centre),delta*strength))
        for side in ("near","far"):
            arm,hand=side+"-arm",side+"-hand"
            end=anchors[side+"Grip"]
            base[arm],base[hand]=two_bones(rest,arm,hand,end,base[arm][:2],offset(end))
        base["weapon"]=(*offset(rest["weapon"]),base["weapon"][2]+delta*strength)
        for slot in names:
            part=parts[slot];parent=base[part["parent"]]
            local=rotate(sub(base[slot],parent),-parent[2])
            keys[slot].append(dict(at=tick,r=round(around(base[slot][2]-parent[2])),
                              dx=round(local[0]-part["x"]),dy=round(local[1]-part["y"])))
    action["keys"].update(keys)
    return name


def bind_scene(sequence,poses,contact):
    """Re-expose the puppet without changing damage events, cameras, cues, or the return clock."""
    from ub_sequence import events_at_frames
    hits=[e["frame"] for e in events_at_frames(sequence) if e["kind"]=="damage"]
    attack=poses["attack"];idle=poses["idle"]
    last=attack[-1][0]
    def at(rows,t):
        return rows[max(0,bisect_right([r[0] for r in rows],t)-1)][1]
    for track in sequence["tracks"]:
        if track["kind"]!="actor" or track.get("binding",{}).get("role")!="caster":continue
        for clip in track["clips"]:
            start,end=clip["start"],clip["end"]
            duration=end-start
            match=next(((i,h-start) for i,h in enumerate(hits) if start<=h<end),None)
            samples=[]
            prior=None
            stamps={0,duration-1,*range(0,duration,2)}
            if match:stamps.add(match[1])
            for t in sorted(stamps):
                p=t/max(1,duration-1)
                if match:
                    number,hit=match
                    rows=poses[("strike-high","strike-low","attack")[number%3]]
                    entry=contact*.42 if number==0 else 0
                    exit_tick=contact+(last-contact)*.34 if number==len(hits)-1 else last
                    sample_tick=(entry+(contact-entry)*t/max(1,hit) if t<=hit else
                        contact+(exit_tick-contact)*(t-hit)/max(1,duration-1-hit))
                elif clip.get("phase")=="recovery":
                    rows=attack if p<.65 else idle
                    sample_tick=contact+(last-contact)*(.34+.66*min(1,p/.65)) if p<.65 else (1-p)*16
                elif p<.55:
                    rows=idle;sample_tick=t%(idle[-1][0]+1)
                else:
                    rows=poses["strike-high"];sample_tick=(p-.55)/.45*contact*.42
                asset=at(rows,round(sample_tick))
                if asset!=prior:samples.append(dict(at=t,asset=asset));prior=asset
            clip.pop("parts",None)
            clip.pop("source",None)
            clip["asset"]=samples[0]["asset"]
            clip["images"]=samples

def apply_motion(studio,document,owner,rig,anchors):
    motion=document.setdefault("motion",{}).setdefault(owner,dict(clips={},slots={},skills=[]))
    clip_bank=motion.setdefault("clips",{})
    slots=motion.setdefault("slots",{})
    rig=deepcopy(rig)
    rest=geometry(rig,"rest",0)
    render_rig=deepcopy(rig)
    if motion.get("ub_sequences"):
        strike_variant(render_rig,anchors,-13,-4)
        strike_variant(render_rig,anchors,12,5)
    rendered={}
    for action in render_rig["actions"]:
        rendered[action]=[(at,render_pose(studio,document,render_rig,action,at)[0]) for at in image_times(render_rig,action)]
    # Unity scales a custom image by the full texture height. Use a single baseline and
    # a common painted extent across the whole actor, preserving gait and planted feet.
    bounds=[img.getchannel("A").getbbox() for rows in rendered.values() for _,img in rows]
    top=max(0,min(box[1] for box in bounds)-2)
    bottom=min(SIZE,max(box[3] for box in bounds)+2)
    height=bottom-top
    pose_assets={}
    for action,rows in rendered.items():
        frames=[];pose_assets[action]=[]
        stop=render_rig["actions"][action]["duration"]
        for i,(at,image) in enumerate(rows):
            crop=image.crop((0,top,SIZE,bottom))
            asset=put(studio,document,f"{owner} {action} {at:03}.png",encode(crop),crop.size)
            pose_assets[action].append((at,asset))
            end=rows[i+1][0] if i+1<len(rows) else stop
            frames.append(dict(asset=asset,ticks=end-at,pivotX=FOOT[0],pivotY=FOOT[1]-top))
        name="rig2d-"+action
        clip_bank[name]=dict(frames=frames)
        if action in rig["actions"]:slots[action]=name
    # Retrace the walk without turning away from the enemy.
    clip_bank["footwork-retreat"]=dict(frames=list(reversed(clip_bank[slots["run"]]["frames"])))
    path=rig.setdefault("footwork",dict(advance=[dict(at=0,travel=0),dict(at=100,travel=100)],
                                        retreat=[dict(at=0,travel=100),dict(at=100,travel=0)]))
    path["retreatClip"]="footwork-retreat"
    tip=attached(rig,rest,"attack",rig["contact"],"weapon",anchors["weaponTip"])
    for name,point in (("strikePin",tip),("hurtPin",rest["far-arm"])):
        rig[name]=dict(x=round(max(0,min(1,point[0]/SIZE)),5),y=round(max(0,min(1,(point[1]-top)/height)),5))
    motion["rig2d"]=rig
    for seq in motion.get("ub_sequences",{}).values():bind_scene(seq,pose_assets,rig["contact"])
    record=next(row for row in document[owner.split("/")[0]] if row["id"]==owner.split("/")[1])
    record["idle"]=pose_assets["idle"][0][1]
    record["attack"]=next(asset for at,asset in pose_assets["attack"] if at==rig["contact"])
    return motion
