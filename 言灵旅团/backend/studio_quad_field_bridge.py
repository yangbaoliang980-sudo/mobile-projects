"""Use a four-foot battle rig in the closing window of an illustrated UB."""
from base64 import b64encode
from copy import deepcopy
from hashlib import sha256
from math import cos, hypot, radians, sin

from PIL import Image

from content_runtime import integer, read
from rig2d_rules import FOOT, SIZE
from studio_cinema_closeup import camera, channel
from studio_quadruped_return import LIMBS, motion as gait, toe_anchor
from studio_reliable import revision
from studio_rig2d import encode, put
from studio_ub_turn_body import IDENTITY, applied, local
from ub_sequence import validate


PROFILE={
    "body":(45,37,128), "tail":(29,47,85), "head":(73,51,111),
    "near-thigh":(26,49,108), "near-shin":(19,65,111),
    "far-thigh":(36,55,94), "far-shin":(35,68,94),
    "near-arm":(52,25,126), "near-hand":(54,67,102),
    "far-arm":(69,50,95), "far-hand":(77,68,94),
}


def registered_lanes(parts, reference, settings, fig):
    bounds=reference.getchannel("A").point(lambda a:255 if a>=80 else 0).getbbox()
    if not bounds:
        raise ValueError("实战待机原画需要包含可见轮廓")
    left,top,right,bottom=bounds
    vertical=fig["height"]/reference.height
    layers={}
    for p in parts:
        name=p["id"]
        default=PROFILE.get(name)
        if not default:
            continue
        row=settings.get(name,{})
        x=integer(row.get("x",default[0]),0,100,"分件横向位置 %")
        y=integer(row.get("y",default[1]),0,100,"分件纵向位置 %")
        size=integer(row.get("size",default[2]),55,160,"分件大小 %")
        layers[name]=(fig["footX"]+(left+(right-left)*x/100-FOOT[0])*vertical,
                      fig["footY"]+(top+(bottom-top)*y/100-FOOT[1])*vertical,
                      p["angleRadians"],vertical*size/100)
    for p in parts:
        if p["id"] not in layers and p["parent"] in layers:
            parent=next(row for row in parts if row["id"]==p["parent"])
            # Accessories stay at their existing offset from the registered joint.
            before=(parent["x"],parent["y"],parent["angleRadians"],1.)
            after=(p["x"],p["y"],p["angleRadians"],1.)
            layers[p["id"]]=applied(local(after,before),layers[p["parent"]])
    return layers


def apply_jaw(bones, jaw):
    x,y,angle,scale=bones["head"]
    shift=(jaw["x"]*cos(angle)-jaw["y"]*sin(angle),jaw["x"]*sin(angle)+jaw["y"]*cos(angle))
    bones["jaw"]=x+shift[0]*scale,y+shift[1]*scale,angle,scale*jaw["size"]


def blend(before, after, t):
    return Image.blend(before.convert("RGBa"),after.convert("RGBa"),t).convert("RGBA")


def distance_curve(phase):
    ramp=.14
    if phase<ramp:
        return phase*phase/(2*ramp*(1-ramp))
    if phase>1-ramp:
        return 1-distance_curve(1-phase)
    return (phase-ramp/2)/(1-ramp)


def unproject(center, lens, frame):
    zoom=lens["scale"]/100
    shake=lens["strength"]*.07
    return (lens["x"]+(center[0]-600-sin(frame*1.5)*shake)/zoom,
            lens["y"]+(center[1]-400-sin(frame*1.12)*shake*.45)/zoom)


def source_projection(shot, scene, frame):
    lens=camera(scene["tracks"],frame)
    zoom=lens["scale"]/100
    shake=lens["strength"]*.07
    return (600+(channel(shot,"x",frame,600)-lens["x"])*zoom+sin(frame*1.5)*shake,
            400+(channel(shot,"y",frame,208)-lens["y"])*zoom+sin(frame*1.12)*shake*.45,
            radians(channel(shot,"angle",frame)),250*channel(shot,"scale",frame,100)/100*zoom)


def opening_art(shot, frame):
    exposure=next((row for row in reversed(shot.get("images",())) if row["at"]<=frame-shot["start"]),shot)
    if not exposure.get("asset"):
        raise ValueError("收招首帧需要绑定带透明通道的全身原画")
    return exposure["asset"]


def collision_check(old, new):
    from studio_cinema_parts import effect_signature
    if effect_signature(old)!=effect_signature(new):
        raise ValueError("四足回场会影响已有结算或音效")


def plan(studio, document, motion, scene, body, fig, settings, caster, shot, start, end, texture):
    """The middle clip stays layered and is editable in the standard UB timeline."""
    from studio_field_link import TRACK, ease, idle_bones, painted

    if not settings:
        raise ValueError("请先设置回位步数、抬蹄与压肩")
    guard_end=end
    guard=2
    locked=guard_end-guard
    if not 2<=guard<=8 or locked-start<23:
        raise ValueError("收招分镜需要留出至少 23 帧给四足卸重，同时保留命中与回场时间")

    rig=motion["rig2d"]
    layers,_=idle_bones(rig,fig,0)
    hierarchy={p["id"]:p for p in layers}
    accessories=rig.get("accessoryLayers",())
    ordered=[hierarchy[p["id"]] for p in (*rig["parts"], *accessories)]
    toes={p:toe_anchor(p,texture,hierarchy[p]) for _,p,_ in LIMBS}
    ready=motion["clips"][motion["slots"]["idle"]]["frames"][0]
    bound=texture(ready["asset"])
    piv=(ready.get("pivotX",FOOT[0]),ready.get("pivotY",FOOT[1]))
    shape=body["template"].get("quadFit",{})
    if not isinstance(shape,dict) or set(shape)-PROFILE.keys() or any(not isinstance(v,dict) for v in shape.values()):
        raise ValueError("请检查四足分件定位参数")
    target=registered_lanes(ordered,bound,shape,fig)
    state=studio.directory/"turn-authoring.json"
    jaw_source=(read(state).get("cards",{}).get("parts",{}).get("11") if state.is_file() else None)
    jaw=None
    if jaw_source and jaw_source.get("approved") and jaw_source["asset"] in document["assets"]:
        head=hierarchy["head"]
        sprite=texture(jaw_source["asset"])
        jaw=dict(asset=jaw_source["asset"],id="jaw",parent="head",z=head["z"]-1,
                 x=13,y=-3,size=texture(head["asset"]).width*.90/sprite.width)
        jaw["pivot"]=[round(sprite.width*.22),round(sprite.height*.28)]
        ordered.append(jaw)
        layers=sorted((*layers,jaw),key=lambda row:row["z"])
        apply_jaw(target,jaw)
    start_file=opening_art(shot,start)
    first=texture(start_file)
    if first.width!=first.height or first.size!=(SIZE,SIZE):
        raise ValueError(f"请将收招第一张全身原画放入 {SIZE}×{SIZE} 的动作画布")
    ox,oy,oa,oh=source_projection(shot,scene,start)
    factor=oh/fig["height"]
    # The square full-body textures use the same foot baseline throughout the sheet.
    source_root=(ox,oy-(SIZE-FOOT[1])*oh/SIZE)
    delta=source_root[0]-fig["footX"],source_root[1]-fig["footY"]
    direction=1 if delta[0]<=0 else -1
    foot_shifts=[]
    motion_frames={}
    picture_keys={}
    layers_data={p["id"]:dict(id=p["id"],parent=p["parent"],asset=p["asset"],
        pivotX=round(100*p["pivot"][0]/texture(p["asset"]).width),
        pivotY=round(100*p["pivot"][1]/texture(p["asset"]).height),z=p["z"],keys=[]) for p in ordered}
    fade_in=min(8,(locked-start)//5)
    fade_out=min(6,(locked-start)//6)
    layered_start=start+fade_in
    layered_end=locked-fade_out
    side=640
    shortfall=0.
    clips=[]
    pin_error=0.
    support_frames=0

    def along_route(phase):
        progress=distance_curve(phase)
        size=factor+(1-factor)*progress
        foot=(fig["footX"]+delta[0]*(1-progress),fig["footY"]+delta[1]*(1-progress))
        return {k:(foot[0]+(v[0]-fig["footX"])*size,foot[1]+(v[1]-fig["footY"])*size,
                   v[2],v[3]*size) for k,v in target.items()}

    def rgba(bones, center):
        art=Image.new("RGBA",(side,side))
        for p in layers:
            painted(art,texture(p["asset"]),p["pivot"],bones[p["id"]],center,1.)
        return art

    def picture_at(frame, current, anchor, progress):
        if frame<layered_start:
            t=ease((frame-start)/fade_in)
            original=Image.new("RGBA",(side,side))
            foot=(fig["footX"]+delta[0]*(1-progress),fig["footY"]+delta[1]*(1-progress))
            ratio=(factor+(1.-factor)*progress)*fig["height"]/SIZE
            painted(original,first,FOOT,(*foot,oa*(1-progress),ratio),anchor,1.)
            return blend(original,current,t)
        if frame>=layered_end:
            t=ease((frame-layered_end+1)/max(1,locked-layered_end))
            standing=Image.new("RGBA",(side,side))
            painted(standing,bound,piv,(fig["footX"],fig["footY"],0,fig["height"]/bound.height),anchor,1.)
            return blend(current,standing,t)
        return current

    for frame in range(start,locked):
        phase=(frame-start)/max(1,locked-start-1)
        travel=distance_curve(phase)
        foot=(fig["footX"]+delta[0]*(1-travel),fig["footY"]+delta[1]*(1-travel))
        source=along_route(phase)
        pins={}
        bones,gap=gait(source,toes,phase,settings,direction,route=along_route,planted=pins)
        shortfall=max(shortfall,gap)
        pin_error=max(pin_error,*(row[3] for row in pins.values())) if pins else pin_error
        support_frames+=bool(pins)
        for p in accessories:
            offset=local(source[p["id"]],source[p["parent"]])
            bones[p["id"]]=applied(offset,bones[p["parent"]])
        if jaw:
            apply_jaw(bones,jaw)
        if layered_start<=frame<layered_end:
            lens=camera(scene["tracks"],frame)
            zoom=lens["scale"]/100
            root=unproject(bones["body"],lens,frame)
            for p in ordered:
                k=p["id"]
                values=local(bones[k],bones.get(p["parent"],IDENTITY))
                if not p["parent"]:
                    values.update(x=root[0],y=root[1],scale=bones[k][3]*100/zoom)
                layers_data[k]["keys"].append(dict(at=frame-layered_start,**{axis:round(value) for axis,value in values.items()}))
        foot_shifts.append([frame,round(foot[0],2),round(foot[1],2)])
        center=(round(bones["body"][0]),round(bones["body"][1]))
        picture_keys[frame]=center
        if frame<layered_start or frame>=layered_end or frame==((layered_start+layered_end)//2):
            motion_frames[frame]=encode(picture_at(frame,rgba(bones,center),center,travel))
    if shortfall>8:
        raise ValueError(f"最大蹄尖可达差距 {shortfall:.1f} 像素。先增加回位步数，再检查抬蹄高度与步幅。")

    token=revision(dict(scene=scene,guard=ready,first=start_file,parts=layers_data,settings=settings,field=fig,
                        blends=[sha256(blob).hexdigest() for blob in motion_frames.values()]))
    examples={t:motion_frames[t] for t in (start,(layered_start+layered_end)//2,locked-1)}
    report=dict(token=token,window=[start,guard_end],editable=[layered_start,layered_end],
                guardFrom=locked,steps=settings["hoofSteps"],maxShortfall=round(shortfall,2),
                pinnedSoleError=round(pin_error,3),supportFrames=support_frames,
                newProjectionError=0.,finalPoseGap=0.,
                contact=motion.get("cinemaContact",rig["contact"]),previousWindow=None,
                distance=round(hypot(*delta),2),parts=list(layers_data),path=foot_shifts)
    if not body.get("confirm"):
        report["registration"]={name:{**dict(x=x,y=y,size=size),**shape.get(name,{})}
                                for name,(x,y,size) in PROFILE.items()}
        report["frames"]=[dict(frame=t,after=b64encode(blob).decode("ascii")) for t,blob in examples.items()]
        report["field"]=b64encode(encode(bound)).decode("ascii")
        return report
    if token!=body.get("token"):
        raise ValueError("骨架、收招或待机素材已有更新，请重新预览")

    def pictures(id, begin, until):
        keys=[]
        images=[]
        for frame in range(begin,min(until,locked)):
            lens=camera(scene["tracks"],frame)
            center=picture_keys[frame]
            x,y=unproject((center[0],center[1]+side/2),lens,frame)
            keys.append(dict(at=frame-begin,x=round(x),y=round(y),scale=round(side*10000/(250*lens["scale"]))))
            images.append(dict(at=frame-begin,asset=put(studio,document,f"四足回场 F{frame}.png",
                                                        motion_frames[frame],(side,side))))
        return dict(id=id,start=begin,end=until,keys=keys,images=images)

    clips.append(pictures("start-from-art",start,layered_start))
    clips.append(dict(id="adjustable-hooves",label="分件回位 · 肩甲、四蹄与尾巴",start=layered_start,end=layered_end,
                      keys=[dict(at=0,x=0,y=0,scale=100)],parts=list(layers_data.values())))
    clips.append(pictures("field-idle",layered_end,guard_end))
    updated=deepcopy(scene)
    updated["cinema"]["fieldGuardFrames"]=guard
    if any(track["id"]==TRACK for track in scene["tracks"]):
        raise ValueError("先回到应用四足接续前的版本，再整段重算")
    index=next(i for i,track in enumerate(updated["tracks"]) if track["id"]==caster["id"])+1
    updated["tracks"].insert(index,dict(id=TRACK,kind="actor",label="四足分件收招回场",replacesCaster=True,
                                        binding=deepcopy(caster["binding"]),clips=clips))
    validate(updated,document["assets"],native=body["slot"]=="native")
    collision_check(scene,updated)
    motion["ub_sequences"][body["slot"]]=updated
    return report
