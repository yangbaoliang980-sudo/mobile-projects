"""Bake two-hand and planted-foot contacts into editable local pose offsets."""
from math import acos, atan2, cos, degrees, dist, hypot, sin, sqrt, tau

from content_runtime import integer
from studio_rig2d import pose_layers


def point_pair(data, field, maximum):
    value = data.get(field)
    if not isinstance(value,list) or len(value)!=2:
        raise ValueError(f"{field} 需要两个坐标")
    return [integer(n,0,maximum,field) for n in value]


def vector(point, angle):
    x,y=point
    return x*cos(angle)-y*sin(angle), x*sin(angle)+y*cos(angle)


def minus(a,b):
    return a[0]-b[0], a[1]-b[1]


def plus(a,b):
    return a[0]+b[0], a[1]+b[1]


def origin(layer):
    return layer['x'],layer['y']


def anchor(layer, pixel):
    return plus(origin(layer),vector(minus(pixel,layer['pivot']),layer['angleRadians']))


def mix(a,b,weight):
    return tuple(old+(new-old)*weight for old,new in zip(a,b))


def common_reach(scene, near, far, grip_delta, frame):
    """Nearest pole position which both articulated arms can hold without stretching."""
    circles=[]
    for side,pixel in [('near',near),('far',far)]:
        shoulder=origin(scene[side+'-arm'])
        elbow=origin(scene[side+'-hand'])
        palm=anchor(scene[side+'-hand'],pixel)
        centre=minus(shoulder,grip_delta) if side=='far' else shoulder
        circles.append((centre,dist(shoulder,elbow)+dist(elbow,palm)-.02))
    desired=anchor(scene['near-hand'],near)
    options=[desired]
    for centre,radius in circles:
        d=dist(centre,desired)
        if d>.0001:
            options.append(mix(centre,desired,radius/d))
    (a,ra),(b,rb)=circles
    gap=dist(a,b)
    if abs(ra-rb)<=gap<=ra+rb and gap>.0001:
        axis=tuple(n/gap for n in minus(b,a))
        run=(ra*ra-rb*rb+gap*gap)/(2*gap)
        height=sqrt(max(0,ra*ra-run*run))
        base=plus(a,tuple(v*run for v in axis))
        options.extend(plus(base,(-axis[1]*h,axis[0]*h)) for h in (height,-height))
    feasible=[p for p in options if all(dist(p,c)<=r+.001 for c,r in circles)]
    if not feasible:
        raise ValueError(f"F{frame} 双手无法同时握到标记处，请缩短握距或调整双肩姿势")
    return min(feasible,key=lambda p: dist(p,desired))


def rows(rig,action,frame):
    return {part['id']:part for part in pose_layers(rig,action,frame)}


def set_world(rig, action, frame, slot, world_xy, world_angle):
    scene=rows(rig,action,frame)
    part=scene[slot]
    parent=scene[part['parent']]
    bind=next(node for node in rig['parts'] if node['id']==slot)
    angle=(degrees(world_angle-parent['angleRadians'])-part['r']+180)%360-180
    local_xy=vector(minus(world_xy,origin(parent)),-parent['angleRadians'])
    dx=local_xy[0]-bind['x']-part['dx']
    dy=local_xy[1]-bind['y']-part['dy']
    table=rig['actions'][action].setdefault('canvasContacts',{}).setdefault(slot,{})
    prior=table.get(str(frame),(0,0,0))
    table[str(frame)]=[round(x+y,7) for x,y in zip(prior,(angle,dx,dy))]


def limb_options(scene,frame,side,palm,wanted,required):
    upper, lower=side+'-arm',side+'-hand'
    shoulder, elbow, end = origin(scene[upper]),origin(scene[lower]),anchor(scene[lower],palm)
    shoulder_elbow, elbow_end=minus(elbow,shoulder),minus(end,elbow)
    a,b=dist(shoulder,elbow),dist(elbow,end)
    if min(a,b)<.05:
        raise ValueError(f"F{frame} 接点与关节重合，请在手掌或蹄底重新选择接点")
    ray=minus(wanted,shoulder)
    length=max(.00001,hypot(*ray))
    reachable=max(abs(a-b)+.001,min(a+b-.001,length))
    if required and abs(length-reachable)>1:
        raise ValueError(f"F{frame} 接点超出肢长 {abs(length-reachable):.1f}px，请调整握点或肩的位置")
    aim=atan2(ray[1],ray[0])
    spread=acos(max(-1,min(1,(a*a+reachable*reachable-b*b)/(2*a*reachable))))
    bearing=atan2(shoulder_elbow[1],shoulder_elbow[0])
    tip=plus(shoulder,(cos(aim)*reachable,sin(aim)*reachable))
    base_low=atan2(elbow_end[1],elbow_end[0])
    options=[]
    for up in (aim+spread,aim-spread):
        joint=plus(shoulder,(cos(up)*a,sin(up)*a))
        low=atan2(tip[1]-joint[1],tip[0]-joint[0])
        options.append((wrap(up-bearing),wrap(low-base_low)))
    return options


def wrap(angle):
    return atan2(sin(angle),cos(angle))


def apply_limb(rig,action,frame,scene,side,turn):
    upper,lower=side+'-arm',side+'-hand'
    shoulder,elbow=origin(scene[upper]),origin(scene[lower])
    joint=plus(shoulder,vector(minus(elbow,shoulder),turn[0]))
    set_world(rig,action,frame,upper,shoulder,scene[upper]['angleRadians']+turn[0])
    set_world(rig,action,frame,lower,joint,scene[lower]['angleRadians']+turn[1])


def limb_curve(shots,side):
    # Score both anatomical elbow bends across the whole shot. Choosing by nearest
    # elbow on each frame can flip the arm by almost half a turn between two stills.
    possibilities=[]
    for branch in range(2):
        previous=None
        deltas=[]
        for shot in shots:
            raw=shot[side][branch]
            step=raw if previous is None else tuple(last+wrap(value-last) for value,last in zip(raw,previous))
            deltas.append(step)
            previous=step
        for upper_wrap in (-1,0,1):
            for lower_wrap in (-1,0,1):
                turns=[((u+upper_wrap*tau)*shot['weight'],
                        (v+lower_wrap*tau)*shot['weight']) for (u,v),shot in zip(deltas,shots)]
                positions=[tuple(shot['scene'][side+suffix]['angleRadians']+t for suffix,t in zip(('-arm','-hand'),turn))
                           for shot,turn in zip(shots,turns)]
                velocity=[abs(wrap(y-x)) for a,b in zip(positions,positions[1:]) for x,y in zip(a,b)]
                cost=15*max(velocity)**2+sum(v*v for v in velocity)+.01*sum(x*x+y*y for x,y in turns)
                possibilities.append((cost,turns))
    return min(possibilities,key=lambda item:item[0])[1]


def bake_shaft(rig,action,frames,weights,near,far,driver,follower):
    shots=[]
    for frame,weight in zip(frames,weights):
        scene=rows(rig,action,frame)
        weapon=scene['weapon']
        separation=vector(minus(follower,driver),weapon['angleRadians'])
        goal=common_reach(scene,near,far,separation,frame)
        shots.append(dict(scene=scene,weight=weight,near=limb_options(scene,frame,'near',near,goal,False),
                          far=limb_options(scene,frame,'far',far,plus(goal,separation),False)))
    near_turn=limb_curve(shots,'near')
    far_turn=limb_curve(shots,'far')
    for frame,shot,driver_turn,follower_turn in zip(frames,shots,near_turn,far_turn):
        if not shot['weight']:
            continue
        scene=shot['scene']
        apply_limb(rig,action,frame,scene,'near',driver_turn)
        apply_limb(rig,action,frame,scene,'far',follower_turn)
        weapon=scene['weapon']
        near_position=anchor(rows(rig,action,frame)['near-hand'],near)
        shift=minus(near_position,anchor(weapon,driver))
        set_world(rig,action,frame,'weapon',plus(origin(weapon),tuple(shot['weight']*v for v in shift)),weapon['angleRadians'])


def plant_curve(rig,action,frames,weights,side,sole,target):
    """Resolve the knee bend over the complete landing, including entry and release poses."""
    upper,lower=side+'-arm',side+'-hand'
    history=[]
    prior=[(0.,0.,(0.,0.),[])]
    for frame,weight in zip(frames,weights):
        scene=rows(rig,action,frame)
        history.append(scene)
        actual=anchor(scene[lower],sole)
        wanted=mix(actual,target,weight)
        turns=limb_options(scene,frame,side,sole,wanted,weight>=.999) if weight else [(0.,0.)]
        next_paths=[]
        for turn in turns:
            angles=scene[upper]['angleRadians']+turn[0],scene[lower]['angleRadians']+turn[1]
            candidates=[]
            for high,total,old_angles,path in prior:
                jump=[abs(wrap(a-b)) for a,b in zip(angles,old_angles)] if path else [0.,0.]
                new_high=max(high,*jump)
                new_total=total+sum(v*v for v in jump)+.0005*sum(v*v for v in turn)
                candidates.append((new_high,new_total,angles,[*path,turn]))
            next_paths.append(min(candidates,key=lambda p:12*p[0]*p[0]+p[1]))
        prior=next_paths
    turns=min(prior,key=lambda p:12*p[0]*p[0]+p[1])[3]
    for frame,weight,scene,turn in zip(frames,weights,history,turns):
        if weight:
            apply_limb(rig,action,frame,scene,side,turn)


def store_grip(rig,action,config,locked,affected,base_rig):
    """Create ordinary pose samples. Later single-frame keys take priority over the baked offset."""
    if not isinstance(config,dict) or config.get('type') not in ('plant','shaft'):
        raise ValueError("请选择握杆或落蹄接点")
    plant=config['type']=='plant'
    if rig['family']!=('quadruped' if plant else 'biped'):
        raise ValueError("握杆需要双足武器骨架，钉蹄需要四足骨架")
    move=rig['actions'][action]
    start,end=point_pair(config,'range',move['duration']-1)
    engage,release=point_pair(config,'hold',move['duration']-1)
    if not start<engage<=release<end or locked.intersection(range(start+1,end)):
        raise ValueError("完全接触段应在过渡区间内部，区间不能跨过已锁定的帧")
    if plant:
        side=config.get('side')
        if side not in ('near','far'):
            raise ValueError('请选择近侧或远侧前蹄')
        sole=point_pair(config,'sole',1023)
        limb=side+'-hand'
        target=anchor(rows(base_rig,action,engage)[limb],sole)
        slots=(side+'-arm',limb)
    else:
        near,far,driver,follower=(point_pair(config,k,1023) for k in ('nearPalm','farPalm','nearGrip','farGrip'))
        if dist(driver,follower)<2:
            raise ValueError("请在槊杆上分别标出两只手的握点")
        slots=('weapon','far-arm','far-hand','near-arm','near-hand')
    contacts=move.get('canvasContacts',{})
    for slot in slots:
        if any(start<int(key)<end for key in move.get('canvasKeys',{}).get(slot,{})):
            raise ValueError(f"{slot} 在区间内有已确认的单帧姿势，请缩短接点范围")
        for at in range(start+1,end):
            contacts.get(slot,{}).pop(str(at),None)
    frames=range(start,end+1)
    ramps=[min(1,(f-start)/(engage-start),(end-f)/(end-release)) for f in frames]
    weights=[t*t*(3-2*t) for t in ramps]
    if plant:
        plant_curve(rig,action,frames,weights,side,sole,target)
    else:
        bake_shaft(rig,action,frames,weights,near,far,driver,follower)
    return set(range(start+1,end))

