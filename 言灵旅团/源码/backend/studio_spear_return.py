"""Edit the recovery of a two-handed weapon with exact inherited boot and grip transforms."""
from copy import deepcopy
from math import radians

from content_runtime import integer
from studio_cinema_closeup import active
from studio_cinema_parts import effect_signature
from studio_ready_turn import LOCKED, relocate_limb
from studio_reliable import revision
from studio_ub_turn_body import IDENTITY, LIMBS, applied, local, local_sample, ramp, world_sample
from ub_sequence import events_at_frames

DEFAULTS=dict(pull=9,shift=10,depth=23,turn=15,release=38,settle=69)
BOUNDS=dict(pull=(2,16),shift=(2,16),depth=(4,36),turn=(4,24),release=(22,48),settle=(56,82))
UPPER=("body","head",*(upper for upper,_ in LIMBS))
FIELDS=("x","y","angle","scale")
PREFIX="spear-pin-"
CHANNELS=dict(x=0,y=0,angle=0,scale=100,opacity=100)


def part_map(clip):
    return {p["id"]:p for p in clip.get("parts",())}


def remember(clip, source, slots, family):
    """Copy the exact integer hierarchy so interpolation takes place before any edited joint."""
    current=part_map(clip)
    origin=part_map(source)
    pending={}
    def anchor(name):
        if not name:
            return ""
        if name in pending:
            return pending[name]["id"]
        part=origin[name]
        parent=anchor(part.get("parent"))
        named=PREFIX+family+"-"+name.removeprefix(PREFIX+family+"-")
        pending[name]=dict(id=named,parent=parent,keys=deepcopy(part.get("keys",[])))
        return named

    if all(current.get(slot,{}).get("parent","").startswith(PREFIX+family+"-") for slot in slots):
        return
    if any(slot not in current or slot not in origin for slot in slots):
        raise ValueError("锁点参考缺少这组脚或握点分件")
    for slot in slots:
        now,prior=current[slot],origin[slot]
        for field in ("asset","source","pivotX","pivotY"):
            if now.get(field)!=prior.get(field):
                raise ValueError("参考脚图或轴心与当前片段不同")
        now["parent"]=anchor(prior.get("parent"))
        now["keys"]=deepcopy(prior.get("keys",[]))
    if set(p["id"] for p in pending.values())&current.keys():
        raise ValueError("当前片段存在同名锁点")
    clip["parts"]=[*pending.values(),*clip["parts"]]


def segment_locks(clip, protected):
    frames=set()
    for part in clip["parts"]:
        if part["id"] not in UPPER:
            continue
        for tick in protected:
            local_tick=tick-clip["start"]
            if not 0<=local_tick<clip["end"]-clip["start"]:
                continue
            for channel in FIELDS:
                at=[key["at"] for key in part.get("keys",()) if channel in key]
                before=max((t for t in at if t<=local_tick),default=local_tick)
                after=min((t for t in at if t>=local_tick),default=local_tick)
                frames.update(range(clip["start"]+before,clip["start"]+after+1))
    return frames


def contribution(fig,phase,frame):
    start,end=phase["start"],phase["end"]
    if not start<frame<end:
        return (0.,0.,0.)
    peak,release,settle=phase["follow"],phase["release"],phase["settle"]
    return (ramp(start,peak,settle,frame),ramp(peak,release,end,frame),ramp(release,settle,end,frame))


def timing(contacts,return_at,fig):
    windows=[]
    for start,end in zip(contacts,[*contacts[1:],return_at]):
        if end-start<8:
            continue
        length=end-start
        release=start+round(length*fig["release"]/100)
        settle=start+round(length*fig["settle"]/100)
        follow=start+max(1,(release-start)//2)
        windows.append(dict(start=start,follow=follow,release=release,settle=settle,end=end))
    if not windows or windows[-1]["end"]!=return_at:
        raise ValueError("最后一次命中到回场需要至少八帧供卸力和回位")
    return windows


def shifted(tree, fig, impulse, *, final):
    follow,pull,settle=impulse
    shell=tree["body"]
    unit=shell[3]
    turn=fig["turn"]*(.34*follow-.72*pull+.16*settle)
    x=unit*(fig["pull"]*.35*follow-fig["shift"]*settle)
    if not final:
        x*=.54
        turn*=.63
    y=unit*(fig["shift"]*.20*follow+fig["shift"]*.45*pull-fig["shift"]*.19*settle)
    changed=dict(tree,body=(shell[0]+x,shell[1]+y,shell[2]+radians(turn),unit))
    skull=local(tree["head"],shell)
    skull["angle"]-=turn*.65
    changed["head"]=applied(skull,changed["body"])
    depth=abs(tree["near-arm"][0]-tree["far-arm"][0])*fig["depth"]/100
    for upper,lower in LIMBS:
        pose=local(tree[upper],shell)
        side=1 if upper.startswith("near-") else -1
        if upper.endswith("arm"):
            pose["x"]+=side*depth*(.24*follow+.88*pull+.21*settle)
            pose["x"]-=unit*fig["pull"]*.60*pull
            pose["y"]+=side*unit*1.7*pull
        else:
            pose["x"]+=side*unit*fig["shift"]*.24*settle
            pose["y"]+=side*unit*fig["shift"]*.13*pull
        target=applied(pose,changed["body"])
        changed[upper]=relocate_limb(tree[upper],tree[lower],target)
    return changed


def edit_clip(clip,windows,protected,fig):
    prior=deepcopy(clip["parts"])
    locked=segment_locks(clip,protected)
    writes={slot:{} for slot in UPPER}
    for frame in range(clip["start"],clip["end"]):
        if frame in locked:
            continue
        window=next((p for p in windows if p["start"]<frame<p["end"]),None)
        if window is None:
            continue
        tick=frame-clip["start"]
        old=world_sample(prior,local_sample(prior,tick))
        revised=shifted(old,fig,contribution(fig,window,frame),final=window is windows[-1])
        for part in prior:
            slot=part["id"]
            if slot in writes:
                goal=local(revised[slot],revised.get(part.get("parent"),IDENTITY))
                writes[slot][tick]={k:round(goal[k]) for k in FIELDS}
    for part in clip["parts"]:
        edits=writes.get(part["id"])
        if edits:
            keys={key["at"]:key for key in part.get("keys",())}
            for tick,pose in edits.items():
                keys.setdefault(tick,dict(at=tick)).update(pose)
            part["keys"]=[keys[k] for k in sorted(keys)]
    return [clip["start"]+t for t in writes["body"]]


def world(clip, frame):
    return world_sample(clip["parts"],local_sample(clip["parts"],frame-clip["start"]))


def compact(part):
    # Unity interpolates each property independently. Coalesce identical channels and collinear segments.
    original=part.get("keys",())
    keys={}
    for field,fallback in CHANNELS.items():
        points=[(k["at"],k[field],k.get("ease","linear")) for k in original if field in k]
        if not points:
            continue
        if all(value==points[0][1] for _,value,_ in points):
            if points[0][1]==fallback:
                continue
            points=points[:1]
        kept=[]
        for point in points:
            kept.append(point)
            while len(kept)>=3:
                a,b,c=kept[-3:]
                if not (a[1]==b[1]==c[1] or a[2]==b[2]=="linear" and
                        (b[1]-a[1])*(c[0]-b[0])==(c[1]-b[1])*(b[0]-a[0])):
                    break
                kept.pop(-2)
        for at,value,ease in kept:
            row=keys.setdefault(at,dict(at=at))
            row[field]=value
            if ease!="linear":
                row["ease"]=ease
    part["keys"]=[keys[t] for t in sorted(keys)]


def matches(a,b):
    return all(abs(x-y)<1e-9 for x,y in zip(a,b))


def check_clip(before,result,support,protected):
    for frame in range(result["start"],result["end"]):
        old=world(before,frame)
        base=world(support,frame)
        current=world(result,frame)
        if any(not matches(current[slot],base[slot]) for slot in LOCKED[:2]):
            raise ValueError("有一帧脚点离开了已锁定轨迹")
        if any(not matches(current[slot],old[slot]) for slot in LOCKED[2:]):
            raise ValueError("有一帧握点或枪杆离开了原有轨迹")
        if frame in protected and any(not matches(current[slot],old[slot]) for slot in old
                                      if slot in current and slot not in LOCKED[:2]):
            raise ValueError(f"F{frame} 是锁定帧，无法在不影响该姿势的条件下修改")
        if frame in protected and any(not matches(base[slot],old[slot]) for slot in LOCKED[:2]):
            raise ValueError(f"F{frame} 的参考脚点和已锁定姿势不同")


def plan(scene,track_id,settings,support_scene=None):
    if not isinstance(settings,dict):
        raise ValueError("请选择收枪与回位模板")
    fig={key:integer(settings.get(key,DEFAULTS[key]),*bounds,key) for key,bounds in BOUNDS.items()}
    result=deepcopy(scene)
    origin=next((t for t in scene["tracks"] if t["id"]==track_id and t.get("binding",{}).get("role")=="caster"),None)
    if origin is None:
        raise ValueError("请选择分件的施放者轨道")
    actor=next(t for t in result["tracks"] if t["id"]==track_id)
    ref=origin if support_scene is None else next((t for t in support_scene["tracks"] if t["id"]==track_id),None)
    if ref is None:
        raise ValueError("姿势历史缺少对应的演员轨道")
    source={c["id"]:c for c in ref["clips"]}
    contacts=sorted({e["frame"] for e in events_at_frames(scene) if e["kind"] in ("damage","native")})
    if not contacts:
        raise ValueError("请先为 UB 设置命中")
    end=scene.get("cinema",{}).get("returnAt",scene["duration"]-1)
    windows=timing(contacts,end,fig)
    # Preserve authored contacts and hand-off marks without changing the camera or any event.
    protected=set(contacts)|{0,end}
    if closing:=scene.get("cinema",{}).get("closingStart"):
        protected.add(closing)
    moved=[]
    pinned=0
    for before,clip in zip(origin["clips"],actor["clips"]):
        if clip.get("muted"):
            continue
        base=source.get(clip["id"])
        if not base or any(base[k]!=clip[k] for k in ("start","end")):
            raise ValueError("参考与当前场景的片段边界不同，请使用同一版已确认的脚点")
        if set(UPPER+LOCKED)-part_map(clip).keys():
            raise ValueError("回位需要同一套双臂、腿部和枪杆分件")
        remember(clip,base,LOCKED[:2],"foot")
        remember(clip,before,LOCKED[2:4],"hand")
        moved.extend(edit_clip(clip,windows,protected,fig))
        for part in clip["parts"]:
            compact(part)
        check_clip(before,clip,base,protected)
        pinned+=clip["end"]-clip["start"]
    if not moved or effect_signature(scene)!=effect_signature(result):
        raise ValueError("没有可应用的回位区间，或结算时间轴发生变化")
    return result,dict(template=fig,windows=windows,contacts=contacts,protected=sorted(protected),
                       edited=len(moved),pinned=pinned,footDrift=0.,gripDrift=0.,token=revision(result))

