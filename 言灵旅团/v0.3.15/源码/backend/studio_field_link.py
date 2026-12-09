"""Match the outgoing UB pose to the battle rig and carry its grip into the next attack."""
from base64 import b64encode
from copy import deepcopy
from hashlib import sha256
from io import BytesIO
from math import atan2, cos, exp, hypot, log, radians, sin

from PIL import Image

from content_runtime import integer
from rig2d_precision import pack, unpack
from rig2d_rules import FOOT, SIZE, geometry, local_pose, validate as validate_rig
from studio_cinema_closeup import active, camera, channel
from studio_cinema_parts import effect_signature
from studio_ready_turn import frames_by_tick
from studio_reliable import revision
from studio_rig2d import bake, encode, pose_layers, put
from studio_ub_turn_body import applied, local
from ub_sequence import events_at_frames, validate

TRACK="workbench-field-handoff"
UPPER=("body","head","near-arm","far-arm","near-hand","far-hand","weapon")
FEET=("near-shin","far-shin")
CHECK=("body","near-arm","far-arm","near-thigh","far-thigh","near-hand","far-hand","weapon",*FEET)
DEFAULTS=dict(span=24,footX=568,footY=468,height=171,ready=75)
BOUNDS=dict(span=(10,38),footX=(90,1120),footY=(275,600),height=(90,290),ready=(35,100))
EDGE=480
PULLBACK_EDGE=640
PULLBACK_SPAN=51
# Authored challenge bosses use the 210-unit large enemy rig at 112% in the collapsed battle layout.
QUADRUPED_FIELD=dict(DEFAULTS,footX=270,footY=460,height=235)
QUADRUPED_KEYS=("body","head","near-hand","far-hand","near-shin","far-shin","tail")
QUADRUPED_STEP={"hoofSteps":5,"toeTravel":22,"hoofLift":10,"shoulderDip":9,"tailSwing":12}
QUADRUPED_LIMITS={"hoofSteps":(2,8),"toeTravel":(6,42),"hoofLift":(3,19),"shoulderDip":(0,16),"tailSwing":(0,24)}


def ease(x):
    x=max(0,min(1,x))
    return x*x*(3-2*x)


def tween(before,after,t):
    a=after[2]-before[2]
    return (before[0]+(after[0]-before[0])*t,
            before[1]+(after[1]-before[1])*t,
            before[2]+atan2(sin(a),cos(a))*t,
            before[3]+(after[3]-before[3])*t)


def shot_layers(actor,tracks,frame):
    from studio_spear_return import world
    clip=active(actor,frame)
    if clip is None or not clip.get("parts"):
        raise ValueError("请先保留收招末段的分件原画")
    source=world(clip,frame)
    lens=camera(tracks,frame)
    zoom=lens["scale"]/100
    scale=channel(clip,"scale",frame,100)/100
    dx=channel(clip,"x",frame,600)
    dy=channel(clip,"y",frame,208)
    turn=radians(channel(clip,"angle",frame))
    c,s=cos(turn),sin(turn)
    shake=lens["strength"]*.07
    sx,sy=sin(frame*1.5)*shake,sin(frame*1.12)*shake*.45
    bones={}
    opacity={}
    for part in clip["parts"]:
        pid=part["id"]
        x,y,angle,ratio=source[pid]
        world_x=dx+(c*x-s*y)*scale
        world_y=dy+(s*x+c*y)*scale
        bones[pid]=(600+(world_x-lens["x"])*zoom+sx,400+(world_y-lens["y"])*zoom+sy,
                    angle+turn,ratio*zoom*scale)
        opacity[pid]=opacity.get(part.get("parent"),1)*channel(part,"opacity",frame-clip["start"],100)/100
    return clip,bones,opacity


def idle_bones(rig,fig,tick):
    size=fig["height"]/SIZE
    layers=pose_layers(rig,"idle",tick)
    return layers,{p["id"]:(fig["footX"]+(p["x"]-FOOT[0])*size,
                           fig["footY"]+(p["y"]-FOOT[1])*size,p["angleRadians"],size) for p in layers}


def pullback_profile(scene,caster,start,end,target,rig,texture):
    _,first,_=shot_layers(caster,scene["tracks"],start)
    _,prior,_=shot_layers(caster,scene["tracks"],start-1)
    a,b=log(first["body"][3]),log(target["body"][3])
    duration=end-start-1
    velocity=duration*log(first["body"][3]/prior["body"][3])
    velocity=min(3*(b-a),max(0,velocity)) if b>=a else max(3*(b-a),min(0,velocity))
    foot="near-hand" if rig["family"]=="quadruped" else "near-shin"
    point=rig.get("hiyoriStyle",{}).get("anchors",{}).get("nearSole")
    if point:
        x,y,_=geometry(rig,"rest",0)[foot]
        px,py=point[0]-x,point[1]-y
    else:
        layer=next(p for p in pose_layers(rig,"idle",0) if p["id"]==foot)
        alpha=texture(layer["asset"]).getchannel("A").point(lambda p:255 if p>=128 else 0)
        bounds=alpha.getbbox()
        if not bounds:
            raise ValueError("近侧支撑脚缺少可见原画，请先绑定脚部素材")
        _,_,_,bottom=bounds
        sole=alpha.crop((0,max(0,bottom-3),alpha.width,bottom)).getbbox()
        px,py=(sole[0]+sole[2]-1)/2-layer["pivot"][0],bottom-1-layer["pivot"][1]

    def adjust(frame,bones):
        t=(frame-start)/duration
        ratio=exp(a+(b-a)*ease(t)+velocity*t*(1-t)**2)/bones["body"][3]
        x,y,angle,size=bones[foot]
        c,s=cos(angle),sin(angle)
        fx,fy=x+(px*c-py*s)*size,y+(px*s+py*c)*size
        return {k:(fx+(xx-fx)*ratio,fy+(yy-fy)*ratio,roll,scale*ratio)
                for k,(xx,yy,roll,scale) in bones.items()}

    return adjust


def toe_step(a,b,ratio,side,cycles):
    if cycles<2:
        return tween(a,b,ease(ratio))
    beat=ratio*cycles
    prior=sum(i%2==side for i in range(int(beat)))
    total=(cycles+1-side)//2
    current=beat%1 if int(beat)%2==side else 0
    t=min(1,(prior+ease(current))/total)
    x,y,angle,scale=tween(a,b,t)
    lift=sin(current*3.141592653589793)*min(9,hypot(b[0]-a[0],b[1]-a[1])/max(1,cycles)*.40)
    return x,y-lift,angle,scale


def transformed(atlas,sprite,pivot,pose,center,alpha=1.):
    x,y,angle,scale=pose
    ox,oy=center
    x=x-ox+atlas.width/2;y=y-oy+atlas.height/2
    px,py=pivot
    c,s=cos(angle)/scale,sin(angle)/scale
    area=sprite.transform(atlas.size,Image.Transform.AFFINE,(c,s,px-c*x-s*y,-s,c,py+s*x-c*y),
                          Image.Resampling.BICUBIC)
    if alpha<.9999:
        area.putalpha(area.getchannel("A").point(lambda p:round(p*alpha)))
    return area


def painted(atlas,sprite,pivot,pose,center,alpha):
    if alpha>0:
        atlas.alpha_composite(transformed(atlas,sprite,pivot,pose,center,alpha))


def project_clip(scene,actor,start,end,idle,texture,*,adjust_pose=None,edge=EDGE,quadruped=False,steps=None):
    layers,target=idle
    standard={p["id"]:p for p in layers}
    _,opening,_=shot_layers(actor,scene["tracks"],start)
    distance=hypot(target["body"][0]-opening["body"][0],target["body"][1]-opening["body"][1])
    cycles=min(4,max(2,round(distance/40))) if distance>48 and not quadruped else 0
    captures={}
    keys=[]
    overlays=[]
    stop_pose={}
    quad_shortfall=0.
    if steps:
        from studio_quadruped_return import LIMBS, motion as quadruped_motion, toe_anchor
        toes={p:toe_anchor(p,texture,standard[p]) for _,p,_ in LIMBS}
        direction=1 if target["body"][0]>=opening["body"][0] else -1
    for frame in range(start,end):
        ratio=(frame-start)/(end-start-1)
        weight=ease(ratio)
        authored,source,visible=shot_layers(actor,scene["tracks"],frame)
        bones={k:tween(v,target.get(k,v),weight) for k,v in source.items()}
        if cycles:
            for i,name in enumerate(FEET):
                p=toe_step(opening[name],target[name],ratio,i,cycles)
                bones[name]=p
                upper=name.replace("shin","thigh")
                a=bones[upper]
                swing=atan2(p[1]-a[1],p[0]-a[0])-atan2(source[name][1]-source[upper][1],source[name][0]-source[upper][0])
                if 0<ratio<1:
                    bones[upper]=(a[0],a[1],a[2]+swing*sin(ratio*3.14159265358979)*.72,a[3])
        for part in authored["parts"]:
            name,parent=part["id"],part.get("parent")
            if name not in target and parent in bones:
                bones[name]=applied(local(source[name],source[parent]),bones[parent])
        if adjust_pose is not None:
            bones=adjust_pose(frame,bones)
        if steps:
            bones,shortfall=quadruped_motion(bones,toes,ratio,steps,direction)
            quad_shortfall=max(quad_shortfall,shortfall)
            for part in authored["parts"]:
                name,parent=part["id"],part.get("parent")
                if name not in target and parent in bones:
                    bones[name]=applied(local(source[name],source[parent]),bones[parent])
        center=(round(bones["body"][0]),round(bones["body"][1]))
        canvas=Image.new("RGBA",(edge,edge))
        current={p["id"]:p for p in authored["parts"] if p.get("asset")}
        authored_parts={p["id"]:p for p in authored["parts"]}
        for child in authored["parts"]:
            parent=authored_parts.get(child.get("parent"))
            logical=child.get("outfitBase")
            if (logical and parent is not None and not parent.get("asset") and
                    child["id"]==parent["id"]+"-ink" and child.get("keys")==[dict(at=0,scale=50)] and
                    all(parent.get(field,default)==child.get(field,default)
                        for field,default in (("pivotX",50),("pivotY",50),("z",0)))):
                current.pop(child["id"],None)
                current[parent["id"]]=dict(parent,asset=logical)
        order=sorted(current.keys()|standard.keys(),key=lambda k:(standard.get(k,current.get(k)).get("z",0),k))
        change=ease((ratio-.52)/.48)
        # Preserve the original draw order until the new standing pose takes over.
        if ratio<.6:
            order.sort(key=lambda k:current.get(k,standard.get(k)).get("z",0))
        for name in order:
            old,guard=current.get(name),standard.get(name)
            part_pose=bones.get(name,target.get(name))
            if old:
                img=texture(old["asset"])
                pivot=(img.width*old.get("pivotX",50)/100,img.height*old.get("pivotY",50)/100)
                identical=guard and old["asset"]==guard["asset"] and pivot==tuple(guard["pivot"])
                if steps and guard and not identical:
                    closing=transformed(canvas,img,pivot,part_pose,center,visible[name])
                    standing=transformed(canvas,texture(guard["asset"]),guard["pivot"],part_pose,center)
                    # Where both drawings cover the same pixel, keep that surface opaque.
                    mixed=Image.blend(closing.convert("RGBa"),standing.convert("RGBa"),change)
                    canvas.alpha_composite(mixed.convert("RGBA"))
                    continue
                if not identical or visible[name]<1:
                    painted(canvas,img,pivot,part_pose,center,visible[name]*(1-change))
                if identical and visible[name]>=1:
                    painted(canvas,img,pivot,part_pose,center,1)
                    continue
            if guard:
                img=texture(guard["asset"])
                painted(canvas,img,guard["pivot"],part_pose,center,change)
        lens=camera(scene["tracks"],frame)
        zoom=lens["scale"]/100
        shake=lens["strength"]*.07
        x=lens["x"]+(center[0]-600-sin(frame*1.5)*shake)/zoom
        y=lens["y"]+(center[1]+edge/2-400-sin(frame*1.12)*shake*.45)/zoom
        keys.append(dict(at=frame-start,x=round(x),y=round(y),scale=round(edge/250/zoom*100)))
        blob=encode(canvas)
        overlays.append(blob)
        if frame in {start,(start+end)//2,end-1}:
            captures[frame]=canvas
        stop_pose=bones
    check=QUADRUPED_KEYS if quadruped else CHECK
    drift=max(hypot(stop_pose[k][0]-target[k][0],stop_pose[k][1]-target[k][1]) for k in check)
    report=dict(distance=round(distance,2),steps=cycles,finalPoseGap=round(drift,3))
    if steps:
        report.update(steps=steps["hoofSteps"],maxShortfall=round(quad_shortfall,2))
    return keys,overlays,captures,report,target


def field_motion(motion,fig):
    origin=motion["rig2d"]
    rig=deepcopy(origin)
    idle=geometry(origin,"idle",0)
    attack=geometry(origin,"attack",0)
    moved=(*UPPER,"near-thigh","far-thigh")
    for action in ("idle","run"):
        changed_action=rig["actions"][action]
        unpack(changed_action)
        offsets=changed_action.setdefault("groupPoseOffsets",{})
        length=changed_action["duration"]
        source=origin["actions"][action]
        for tick in range(length):
            if action=="idle" and tick==0:
                continue
            at=str(tick)
            if any(at in source.get("canvasKeys",{}).get(k,{}) for k in moved):
                raise ValueError("待机或迈步存在锁定的单帧，请先在动作页确认握枪姿势")
            t=ease(tick/(length-1))
            base={k:(x,y,a,1.) for k,(x,y,a) in geometry(origin,action,tick).items()}
            revised=dict(base)
            for part in rig["parts"]:
                k=part["id"]
                if k not in moved:
                    continue
                if k in UPPER:
                    if action=="idle":
                        # The global idle clock may resume at any frame. Retain breathing around the common grip.
                        revised[k]=tween(base[k],(*idle[k],1),.88)
                    else:
                        strength=fig["ready"]/100+(1-fig["ready"]/100)*abs(2*t-1)
                        revised[k]=tween(base[k],tween((*idle[k],1),(*attack[k],1),t),strength)
                p=local(revised[k],revised.get(part["parent"],(0.,0.,0.,1.)))
                old=offsets.get(k,{}).get(at,(0,0,0))
                r,x,y=local_pose(source,k,tick,source["keys"].get(k,()))
                change=(p["angle"]-r,p["x"]-part["x"]-x,p["y"]-part["y"]-y)
                offsets.setdefault(k,{})[at]=[round(u+v,7) for u,v in zip(old,change)]
            current=geometry(rig,action,tick)
            if any(abs(u-v)>.000001 for k in FEET for u,v in zip(base[k],current[k])):
                raise ValueError("接续模板会改动已锁定的脚掌")
        pack(changed_action)
    return rig


def plan(studio,document,motion,scene,body):
    rig=motion.get("rig2d",{})
    adjust_only=body.get("op")=="field-pullback"
    quadruped=rig.get("family")=="quadruped"
    if not isinstance(body.get("template"),dict) or (rig.get("family")!="biped" and not (quadruped and adjust_only)):
        raise ValueError("请选择双足分件模板，四足分件可使用提前回拉")
    validate_rig(rig,document["assets"])
    defaults=QUADRUPED_FIELD if quadruped else DEFAULTS
    fig={k:integer(body["template"].get(k,v),*BOUNDS[k],k) for k,v in defaults.items()}
    steps=None
    if quadruped and "hoofSteps" in body["template"]:
        steps={key:integer(body["template"].get(key,default),*QUADRUPED_LIMITS[key],key)
               for key,default in QUADRUPED_STEP.items()}
    existing=next((t for t in scene["tracks"] if t["id"]==TRACK),None)
    if existing and not adjust_only:
        raise ValueError("此稿已有回场接续，请从应用前的历史修改参数")
    tracks=scene["tracks"]
    caster=next((t for t in tracks if t["id"]==body["track"] and t.get("binding",{}).get("role")=="caster"),None)
    if caster is None or any(c.get("flipX") for c in caster["clips"]):
        raise ValueError("请选择面朝敌人、同方向绘制的施放者轨")
    cinema=scene.get("cinema")
    if not cinema:
        raise ValueError("请先设置此 UB 的收尾和回场帧")
    end=min(cinema["returnAt"],cinema.get("fieldAt",cinema["returnAt"]))
    hits=[e["frame"] for e in events_at_frames(scene)
          if e["kind"] in ("damage","native") and (not adjust_only or e["frame"]<end)]
    span=integer(body["template"].get("pullbackSpan",PULLBACK_SPAN),10,90,"回拉帧数") if adjust_only else fig["span"]
    start=max(end-span,cinema["closingStart"]+1,max(hits,default=0)+1)
    if adjust_only:
        last_shot=active(caster,end-1)
        if last_shot:
            start=max(start,last_shot["start"]+1)
        if existing and start>=existing["clips"][0]["start"]:
            raise ValueError("当前调整用于提前回拉，请增加回拉帧数或从应用前制作稿开始")
    if end-start<8:
        raise ValueError("请在锁定帧后留至少八帧连接战场")
    shot=active(caster,start)
    if shot is None or shot["end"]<end:
        raise ValueError("回场桥接需要同一段收招分件覆盖到切回战场")
    slot=motion["slots"]["idle"]
    field=rig if adjust_only else field_motion(motion,fig)
    cache={}
    def texture(asset):
        if asset not in cache:
            with Image.open(studio.draft.parent/"blobs"/document["assets"][asset]["file"]) as im:
                cache[asset]=im.convert("RGBA")
        return cache[asset]
    if quadruped and adjust_only and not shot.get("parts"):
        from studio_quad_field_bridge import plan as plan_layered_quad
        return plan_layered_quad(studio,document,motion,scene,body,fig,steps,caster,shot,start,end,texture)
    idle=idle_bones(rig,fig,0)
    edge=PULLBACK_EDGE if adjust_only else EDGE
    adjust=pullback_profile(scene,caster,start,end,idle[1],rig,texture) if adjust_only else None
    keys,frames,examples,report,target=project_clip(scene,caster,start,end,idle,texture,adjust_pose=adjust,
                                                     edge=edge,quadruped=quadruped,steps=steps)
    if adjust_only:
        margins=[]
        for blob in frames:
            with Image.open(BytesIO(blob)) as img:
                bounds=img.getchannel("A").getbbox()
            if not bounds:
                raise ValueError("回拉中出现空白分件画面，请检查收招透明度")
            left,top,right,bottom=bounds
            margins.append(min(left,top,edge-right,edge-bottom))
        if not min(margins):
            raise ValueError("回拉画面裁到了原画，请缩短回拉区间或确认角色相机倍率")
        report["imageMargin"]=min(margins)
        report["previousWindow"]=[existing["clips"][0]["start"],end] if existing else None
    selected={**fig,**(steps or {})}
    report.update(window=[start,end],template=selected,contact=motion.get("cinemaContact",rig["contact"]),
                  token=revision(dict(template=selected,scene=scene,ready={a:field["actions"][a] for a in ("idle","run")},
                                      images=[sha256(blob).hexdigest() for blob in frames])))
    _,old,_=shot_layers(caster,tracks,end-1)
    body_keys=QUADRUPED_KEYS if quadruped else ("body","near-hand","far-hand","weapon")
    report["oldGaps"]={k:round(hypot(old[k][0]-target[k][0],old[k][1]-target[k][1]),2) for k in body_keys}
    # Quantization affects the closing overlay uniformly. Audit the actual runtime projection.
    lens=camera(tracks,end-1)
    zoom=lens["scale"]/100
    k=keys[-1]
    center_h=250*k["scale"]/100*zoom
    shake=lens["strength"]*.07
    cy=400+(k["y"]-lens["y"])*zoom+sin((end-1)*1.12)*shake*.45-center_h/2
    cx=600+(k["x"]-lens["x"])*zoom+sin((end-1)*1.5)*shake
    expected=(round(target["body"][0]),round(target["body"][1]))
    report["newProjectionError"]=round(hypot(cx-expected[0],cy-expected[1])+abs(center_h-edge)*.5,3)
    poses=[geometry(field,"idle",tick) for tick in range(field["actions"]["idle"]["duration"])]
    report["idlePhaseGap"]=round(fig["height"]/SIZE*max(hypot(p[b][0]-poses[0][b][0],p[b][1]-poses[0][b][1])
                                                        for p in poses for b in body_keys),3)
    if not body.get("confirm"):
        report["frames"]=[dict(frame=f,after=b64encode(encode(im)).decode()) for f,im in examples.items()]
        guard=motion["clips"][slot]["frames"][0]
        sprite=texture(guard["asset"])
        alpha=sprite.getchannel("A")
        left,top,right,bottom=alpha.point(lambda value: 255 if value>=64 else 0).getbbox() or alpha.getbbox() or (0,0,0,0)
        # Unity projects its 1200×800 logical stage into the 960×600 review capture.
        field_scale=fig["height"]/sprite.height
        report["fieldSilhouette"]={
            "asset":guard["asset"],
            "sourceHeight":sprite.height,
            "visibleHeight":bottom-top,
            "reviewWidth":round((right-left)*field_scale*.8),
            "reviewHeight":round((bottom-top)*field_scale*.75),
        }
        reference=Image.new("RGBA",(edge,edge))
        center=tuple(round(x) for x in target["body"][:2])
        painted(reference,sprite,(guard.get("pivotX",FOOT[0]),guard.get("pivotY",FOOT[1])),
                (fig["footX"],fig["footY"],0,fig["height"]/sprite.height),center,1)
        report["field"]=b64encode(encode(reference)).decode()
        return report
    if body.get("token")!=report["token"]:
        raise ValueError("请重新核对当前制作稿的回场预览")
    updated=deepcopy(scene)
    original=next(t for t in updated["tracks"] if t["id"]==body["track"])
    ending=active(original,start)
    for point in ending.get("keys",()):
        if ending["start"]+point["at"]>=start and "opacity" in point:
            point.pop("opacity")
    knots={p["at"]:p for p in ending.get("keys",())}
    before=max(0,start-ending["start"]-1)
    old_alpha=round(channel(shot,"opacity",ending["start"]+before,100))
    knots.setdefault(before,dict(at=before))["opacity"]=old_alpha
    at=start-ending["start"]
    knots.setdefault(at,dict(at=at))["opacity"]=0
    ending["keys"]=[knots[t] for t in sorted(knots)]
    images=[]
    for i,blob in enumerate(frames):
        asset=put(studio,document,f"回场接续 F{start+i}.png",blob,(edge,edge))
        images.append(dict(at=i,asset=asset))
    track=dict(id=TRACK,kind="actor",label="落蹄回到场内站姿" if quadruped else "同一战场持枪姿势",binding=deepcopy(caster["binding"]),
               clips=[dict(id=TRACK,start=start,end=end,images=images,keys=keys)])
    if existing:
        updated["tracks"][next(i for i,t in enumerate(updated["tracks"]) if t["id"]==TRACK)]=track
    else:
        updated["tracks"].insert(next(i for i,t in enumerate(updated["tracks"]) if t["id"]==caster["id"])+1,track)
    validate(updated,document["assets"],native=body["slot"]=="native")
    if effect_signature(scene)!=effect_signature(updated):
        raise ValueError("回场接续影响了命中或音效")
    motion["ub_sequences"][body["slot"]]=updated
    if adjust_only:
        return report
    only=deepcopy(field)
    only["actions"]={a:field["actions"][a] for a in ("idle","run")}
    panes=bake(studio,document,only)
    idle_frames=frames_by_tick(panes["rig2d-idle"])
    idle_frames[0]=frames_by_tick(motion["clips"][slot])[0]
    panes["rig2d-idle"]["frames"]=[dict(row,ticks=1) for row in idle_frames]
    for action in ("idle","run"):
        motion["clips"][motion["slots"][action]]=panes["rig2d-"+action]
    motion["rig2d"]=field
    return report

