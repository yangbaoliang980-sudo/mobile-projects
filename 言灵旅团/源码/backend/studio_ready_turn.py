"""Attach an editable, anchored spear stance and weight transfer to an existing biped."""
from base64 import b64encode
from copy import deepcopy
from math import atan2, hypot, radians

from content_runtime import integer
from rig2d_precision import pack, unpack
from rig2d_rules import geometry, local_pose, validate as validate_rig
from studio_cinema_closeup import active
from studio_cinema_parts import effect_signature
from studio_reliable import revision
from studio_rig2d import bake, encode, render_pose
from studio_ub_turn_body import IDENTITY, LIMBS, applied, local, local_sample, ramp, world_sample
from ub_sequence import events_at_frames, validate as validate_scene

PRESET=dict(rear=8, bend=8, profile=28, turn=19, wind=30, hips=60, shoulders=84)
BOUNDS=dict(rear=(2,12),bend=(1,10),profile=(4,32),turn=(4,22),
            wind=(18,40),hips=(47,70),shoulders=(72,88))
MOVING=("body","head",*(name for pair in LIMBS for name in pair))
LOCKED=("near-shin","far-shin","near-hand","far-hand","weapon")


def settings(source):
    if not isinstance(source,dict):
        raise ValueError("请选择侧身出枪模板")
    return {key:integer(source.get(key,PRESET[key]),*bounds,key) for key,bounds in BOUNDS.items()}


def timing(start,end,figures):
    if end-start<10:
        raise ValueError("接触前至少需要 10 帧给蓄势与换重")
    flight=end-start
    wind=start+round(flight*figures["wind"]/100)
    hips=start+round(flight*figures["hips"]/100)
    shoulders=start+round(flight*figures["shoulders"]/100)
    return dict(start=start,wind=wind,hips=hips,shoulders=max(hips+1,shoulders),end=end)


def phase(frame,markers):
    start,wind,hips,shoulders,end=(markers[k] for k in ("start","wind","hips","shoulders","end"))
    return (ramp(start,wind,hips,frame),
            ramp(wind,hips,end,frame),
            ramp(wind,shoulders,end,frame))


def solve(tree, fig, staging, unit, *, guard=False):
    """Move the upper joints around the existing distal points with fixed segment lengths."""
    load,hip,shoulder=staging
    width=abs(tree["near-arm"][0]-tree["far-arm"][0])
    depth=width*fig["profile"]/100
    body=tree["body"]
    lean=fig["turn"]*(.36 if guard else -.71*load+.69*shoulder+.14*hip)
    x=unit*fig["rear"]*(hip-.9*load)
    y=unit*fig["bend"]*(load+.45*hip)
    updated=dict(tree,body=(body[0]+x,body[1]+y,body[2]+radians(lean),body[3]))
    skull=local(tree["head"],body)
    skull["angle"]-=lean*.70
    updated["head"]=applied(skull,updated["body"])
    for upper,lower in LIMBS:
        rest,tip=tree[upper],tree[lower]
        pose=local(rest,body)
        side=1 if upper.startswith("near-") else -1
        if upper.endswith("arm"):
            pose["x"]+=side*depth*(1.05 if guard else .9*load+.43*shoulder)
            pose["y"]+=side*2*unit*(.8 if guard else load-shoulder)
        else:
            pose["x"]+=side*2.4*unit*(load-hip)
            pose["y"]+=side*1.3*unit*hip
        target=applied(pose,updated["body"])
        updated[upper]=relocate_limb(rest,tip,target)
    return updated


def relocate_limb(rest,tip,target):
    dx,dy=rest[0]-tip[0],rest[1]-tip[1]
    nx,ny=target[0]-tip[0],target[1]-tip[1]
    length,reach=hypot(dx,dy),hypot(nx,ny)
    if min(length,reach)<1:
        raise ValueError("分件骨架的关节重合，无法固定支撑脚或握点")
    return (tip[0]+nx*length/reach,tip[1]+ny*length/reach,
            rest[2]+atan2(ny,nx)-atan2(dy,dx),rest[3])


def frames_by_tick(clip):
    return [row for row in clip["frames"] for _ in range(row["ticks"])]


def ordinary_motion(rig,motion,fig):
    planned=deepcopy(rig)
    touched={}
    report={}
    maximum=0.
    hit=motion.get("cinemaContact",rig["contact"])
    for action in ("idle","attack"):
        source=rig["actions"][action]
        row=planned["actions"][action]
        clip=motion["clips"][motion["slots"][action]]
        length=source["duration"]
        if sum(frame["ticks"] for frame in clip["frames"])!=length:
            raise ValueError("这段战斗原画的时长与分件骨架不同，请先在普通动作建立对应关系")
        unpack(row)
        offsets=row.setdefault("groupPoseOffsets",{})
        touched[action]=set()
        markers=timing(0,hit,fig) if action=="attack" else None
        report[action]=markers or dict(guard=0,rest=length//2)
        for tick in range(length):
            if action=="attack" and not 0<tick<hit:
                continue
            at=str(tick)
            if any(at in source.get("canvasKeys",{}).get(part,{}) for part in MOVING):
                continue
            base={name:(x,y,angle,1.) for name,(x,y,angle) in geometry(rig,action,tick).items()}
            weight=phase(tick,markers) if markers else (.86,.13,0.)
            adjusted=solve(base,fig,weight,1.,guard=action=="idle")
            for part in rig["parts"]:
                slot,parent=part["id"],part["parent"]
                if slot not in MOVING:
                    continue
                current=local_pose(source,slot,tick,source["keys"].get(slot,()))
                pose=local(adjusted[slot],adjusted[parent] if parent else IDENTITY)
                old=offsets.get(slot,{}).get(at,(0,0,0))
                correction=(pose["angle"]-current[0],pose["x"]-part["x"]-current[1],pose["y"]-part["y"]-current[2])
                offsets.setdefault(slot,{})[at]=[round(a+b,7) for a,b in zip(old,correction)]
            touched[action].add(tick)
            new=geometry(planned,action,tick)
            maximum=max(maximum,max(hypot(new[p][0]-base[p][0],new[p][1]-base[p][1]) for p in LOCKED))
        pack(row)
    if maximum>.002:
        raise ValueError("当前骨架的锁点不能随此模板保持，请先检查原画的脚和手是否已绑到分件")
    return planned,touched,report,round(maximum,5)


def ub_motion(scene,track_id,fig):
    changed=deepcopy(scene)
    track=next((t for t in changed["tracks"] if t["id"]==track_id and t["kind"]=="actor"),None)
    if not track or track.get("binding",{}).get("role")!="caster":
        raise ValueError("请选择分件施放者")
    events=events_at_frames(scene)
    contacts=[e["frame"] for e in events if e["kind"] in ("damage","native")]
    if not contacts:
        raise ValueError("请先在 UB 放入实际的命中事件")
    first=contacts[0]
    start=max(0,first-120)
    markers=timing(start,first,fig)
    original=next(t for t in scene["tracks"] if t["id"]==track_id)
    originals={c["id"]:c for c in original["clips"]}
    maximum={part:0. for part in LOCKED}
    moved=[]
    writes={}
    for frame in range(start+1,first):
        shot=active(track,frame)
        if shot is None:
            raise ValueError("起手到命中之间缺少演员画面")
        slots={p["id"]:p for p in shot.get("parts",())}
        if set(MOVING+LOCKED)-slots.keys():
            raise ValueError("请先把起手和出枪的原画拆为同一套双足骨架")
        tick=frame-shot["start"]
        source=originals[shot["id"]]
        poses=local_sample(source["parts"],tick)
        before=world_sample(source["parts"],poses)
        after=solve(before,fig,phase(frame,markers),before["body"][3])
        preview=deepcopy(poses)
        for slot in MOVING:
            p=slots[slot]
            keys=p.get("keys",())
            # Preserve the existing keys on the edges when only a portion of a clip is edited.
            if shot["end"]>first:
                last=max((k["at"] for k in keys if k["at"]<=first-shot["start"]),default=0)
                if tick>=last:
                    break
            if shot["start"]<start:
                entry=min((k["at"] for k in keys if k["at"]>=start-shot["start"]),default=shot["end"]-shot["start"])
                if tick<=entry:
                    break
            result=local(after[slot],after[p["parent"]] if p.get("parent") else IDENTITY)
            preview[slot].update({axis:round(value) for axis,value in result.items()})
        else:
            live=world_sample(shot["parts"],preview)
            for slot in LOCKED:
                u,v=before[slot],live[slot]
                maximum[slot]=max(maximum[slot],hypot(u[0]-v[0],u[1]-v[1]))
            for slot in MOVING:
                writes.setdefault((shot["id"],slot),{})[tick]={k:preview[slot][k] for k in ("x","y","angle","scale")}
            moved.append(frame)
            continue
    for shot in track["clips"]:
        for part in shot.get("parts",()):
            edits=writes.get((shot["id"],part["id"]))
            if edits:
                keys={p["at"]:p for p in part["keys"]}
                for t,pose in edits.items():
                    keys.setdefault(t,dict(at=t)).update(pose)
                part["keys"]=[keys[t] for t in sorted(keys)]
    if not moved or max(maximum.values())>2.5:
        raise ValueError("请先用分件编辑补齐起手到命中的轨道，或减小站姿与转体幅度")
    if effect_signature(changed)!=effect_signature(scene):
        raise ValueError("命中或声音时序发生变化")
    for frame in contacts:
        a=active(original,frame)
        b=active(track,frame)
        if a and local_sample(a["parts"],frame-a["start"])!=local_sample(b["parts"],frame-b["start"]):
            raise ValueError("命中帧的演员姿势发生变化")
    return changed,markers,{slot:round(error,2) for slot,error in maximum.items()},moved,contacts


def plan(studio,document,motion,scene,body):
    if motion.get("rig2d",{}).get("family")!="biped":
        raise ValueError("侧身持长兵器模板需要双足分件骨架")
    fig=settings(body.get("template",{}))
    rig,touched,markers,drift=ordinary_motion(motion["rig2d"],motion,fig)
    validate_rig(rig,document["assets"])
    changed,ub,ub_drift,frames,contacts=ub_motion(scene,body.get("track"),fig)
    validate_scene(changed,document["assets"],native=body["slot"]=="native")
    markers["ub"]=ub
    result=dict(template=fig,markers=markers,ordinaryDrift=drift,ubDrift=ub_drift,frames=frames,
                contact=motion.get("cinemaContact",rig["contact"]),ubContacts=contacts,
                token=revision(dict(rig=rig,sequence=changed)))
    if not body.get("confirm"):
        from studio_ub_turn_body import preview
        shots=[]
        for action in ("idle","attack"):
            for t in sorted(set(markers[action].values())):
                before,after=(render_pose(studio,document,r,action,t)[0] for r in (motion["rig2d"],rig))
                shots.append(dict(action=action,frame=t,before=b64encode(encode(before)).decode(),
                                  after=b64encode(encode(after)).decode()))
        result["shots"]=shots+[
            dict(action="ub",**item) for item in preview(studio,document["assets"],body["track"],scene,changed,
            sorted(set(ub.values()) & ({*frames,ub["start"],ub["end"]})))
        ]
        return result
    if body.get("token")!=result["token"]:
        raise ValueError("请先用当前制作稿重新检查站姿与转体")
    for action in touched:
        slot=motion["slots"][action]
        original=frames_by_tick(motion["clips"][slot])
        one=deepcopy(rig)
        one["actions"]={action:one["actions"][action]}
        generated=frames_by_tick(bake(studio,document,one)["rig2d-"+action])
        poses=[]
        for at,row in enumerate(generated):
            selected=dict(row if at in touched[action] else original[at])
            selected["ticks"]=1
            if poses and all(poses[-1].get(key)==value for key,value in selected.items() if key!="ticks"):
                poses[-1]["ticks"]+=1
            else:
                poses.append(selected)
        motion["clips"][slot]["frames"]=poses
    motion["rig2d"]=rig
    motion["ub_sequences"][body["slot"]]=changed
    return result

