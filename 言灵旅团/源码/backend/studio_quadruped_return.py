"""Animate the four support legs as the camera rejoins the field."""
from math import floor, hypot, pi, radians, sin

from studio_hurt_template import rotate
from studio_stride_connection import fit_leg


LIMBS = (("near-arm","near-hand",0.),("far-thigh","far-shin",.07),
         ("far-arm","far-hand",.50),("near-thigh","near-shin",.57))


def pulse(phase,enter,exit):
    return sin(pi*(phase-enter)/(exit-enter))**2 if enter<phase<exit else 0.


def blend(phase):
    phase=min(1,max(0,phase))
    return phase*phase*(3-2*phase)


def along(pose, x=0, y=0, angle=0):
    return pose[0]+x,pose[1]+y,pose[2]+angle,pose[3]


def toe_anchor(slot, texture, layer):
    sprite=texture(layer["asset"])
    mask=sprite.getchannel("A").point(lambda a:255 if a>=128 else 0)
    bounds=mask.getbbox()
    if bounds is None:
        raise ValueError(f"四足骨架的 {slot} 缺少可见蹄尖")
    top=max(bounds[3]-3,bounds[1])
    sole=mask.crop((0,top,sprite.width,bounds[3])).getbbox()
    return (sole[0]+sole[2]-1)*.5-layer["pivot"][0],bounds[3]-1-layer["pivot"][1]


def sole_point(boot, pivot):
    moved=rotate((0.,0.,0.,1.),(*pivot,0.,1.),boot[2],(0.,0.))
    return boot[0]+moved[0]*boot[3],boot[1]+moved[1]*boot[3]


def pinned_sole(path, slot, pivot, phase, stagger, count, stride, direction):
    """Hold a fixed tread point between one landing and the next liftoff."""
    rhythm=phase*count+stagger
    lap=floor(rhythm)
    air=rhythm-lap

    def older_foot(cycle):
        middle=(cycle+.81-stagger)/count
        center=min(1.,max(0.,middle))
        x,y=sole_point(path(center)[slot],pivot)
        return x+direction*stride*blend(center/.13)*blend((1-center)/.13)*.12,y

    if air<=.12:
        return older_foot(lap-1),True
    if air>=.51:
        return older_foot(lap),True
    ease=blend((air-.12)/.39)
    a,b=older_foot(lap-1),older_foot(lap)
    return (a[0]+(b[0]-a[0])*ease,a[1]+(b[1]-a[1])*ease),False


def counterweight(pose, limbs, active):
    dx=dy=0.
    for _ in range(4):
        x_pull=y_pull=0.
        for upper_name,_,upper,boot,end,target,supported in limbs:
            x,y=pose[upper_name][:2]
            rx,ry=target[0]-x-dx,target[1]-y-dy
            distance=hypot(rx,ry)
            available=hypot(upper[0]-boot[0],upper[1]-boot[1])+hypot(boot[0]-end[0],boot[1]-end[1])
            pull=max(0.,distance-available)
            if pull:
                weight=1 if supported else .6
                x_pull+=rx/distance*pull*weight
                y_pull+=ry/distance*pull*weight
        dx=max(-8*active,min(8*active,dx+x_pull*.48))
        dy=max(-4*active,min(9*active,dy+y_pull*.48))
    return dx,dy


def motion(bones, toe_map, phase, settings, direction, *, route=None, planted=None):
    if phase<=0 or phase>=1:
        return bones,0.
    steps=settings["hoofSteps"]
    active=blend(phase/.14)*blend((1-phase)/.17)
    compressed=pulse(phase,.11,.42)*settings["shoulderDip"]
    unload=pulse(phase,.58,.91)*settings["shoulderDip"]*.55
    angle=radians((compressed-unload)*direction*.7)
    pivot=bones["body"]
    delta=(direction*.4*compressed,compressed*.55-unload*.36)
    result={slot:rotate(pivot,pose,angle,delta) for slot,pose in bones.items()}
    head=result["head"]
    result["head"]=along(head,y=compressed*.12,angle=-angle*.48)
    tail=result["tail"]
    swing=sin((phase*steps-.18)*pi)*active*settings["tailSwing"]
    result["tail"]=along(tail,angle=radians(swing*direction))
    limbs=[]
    for upper_name,boot_name,stagger in LIMBS:
        gait=(phase*steps+stagger)%1
        airborne=pulse(gait,.12,.51)
        support_time=gait+1 if gait<.12 else gait
        if .12<=gait<.51:
            travel=blend((gait-.12)/.39)-.5
        else:
            travel=.5-(support_time-.51)/.61
        upper,boot=bones[upper_name],bones[boot_name]
        end=sole_point(boot,toe_map[boot_name])
        supported=False
        if route:
            (x,y),supported=pinned_sole(route,boot_name,toe_map[boot_name],phase,stagger,steps,settings["toeTravel"],direction)
            target=(x,y-airborne*settings["hoofLift"]*active)
        else:
            target=(end[0]+travel*direction*settings["toeTravel"]*active,
                    end[1]-airborne*settings["hoofLift"]*active)
        limbs.append((upper_name,boot_name,upper,boot,end,target,supported))
    if route:
        dx,dy=counterweight(result,limbs,active)
        result={k:along(p,dx,dy) for k,p in result.items()}
    reach_error=0.
    for upper_name,boot_name,upper,boot,end,target,supported in limbs:
        thigh,shin,gap=fit_leg(result[upper_name],upper,boot,end,target)
        result[upper_name]=(*thigh[:3],upper[3])
        result[boot_name]=(*shin[:3],boot[3])
        reach_error=max(reach_error,gap)
        if planted is not None and supported:
            x,y=sole_point(result[boot_name],toe_map[boot_name])
            planted[boot_name]=(x,y,target,hypot(x-target[0],y-target[1]))
    return result,reach_error
