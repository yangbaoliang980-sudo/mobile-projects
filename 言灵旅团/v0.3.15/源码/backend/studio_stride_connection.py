"""Shape only the unlocked run poses into a readable push, flight and landing."""
from base64 import b64encode
from copy import deepcopy
from math import acos, atan2, cos, dist, radians, sin

from PIL import ImageChops

from content_runtime import integer
from rig2d_precision import pack, unpack
from rig2d_rules import geometry, local_pose, validate
from studio_cinema_gizmo import frame_locks
from studio_group_grip import anchor, origin, rows, wrap
from studio_hurt_template import REST, rotate
from studio_ready_turn import frames_by_tick
from studio_reliable import revision
from studio_rig2d import encode, image_from, put, render_pose
from studio_ub_turn_body import local


DEFAULTS = dict(lean=14, lower=8, lift=10, plant=11)
BOUNDS = dict(lean=(0, 22), lower=(0, 14), lift=(0, 18), plant=(0, 22))
FEET = ('near-shin', 'far-shin')


def art(studio, doc, asset):
    source = studio.draft.parent/'blobs'/doc['assets'][asset]['file']
    return image_from(source.read_bytes())


def profile(t, keys):
    for (begin, left), (finish, right) in zip(keys, keys[1:]):
        if t <= finish:
            v = max(0., (t-begin)/(finish-begin))
            return left+(right-left)*v*v*(3-2*v)
    return keys[-1][1]


def xyz(layer):
    return (*origin(layer), layer['angleRadians'], 1.)


def style_sole(studio, doc, boot):
    alpha = art(studio, doc, boot['asset']).getchannel('A')
    mask = alpha.point(lambda value: int(value >= 140) * 255)
    bounds = mask.getbbox()
    if bounds is None:
        raise ValueError('靴底图层需要有可识别的不透明像素')
    line = bounds[3]-1
    line = max(bounds[1], line-1)
    xs = [x for x in range(bounds[0], bounds[2]) if mask.getpixel((x,line))]
    if not xs:
        xs = range(bounds[0],bounds[2])
    return min(xs) + (max(xs)-min(xs))/2, line


def fit_leg(hip, upper, lower, end, target):
    """Keep the original thigh and shin lengths and choose the existing bend."""
    a, b = dist(upper[:2], lower[:2]), dist(lower[:2], end)
    reach = dist(hip[:2], target)
    if min(a, b, reach) < 1:
        raise ValueError('大腿、胫骨或鞋底的轴心重合，请先在分件骨架里校准')
    used = min(a+b-.001, max(abs(a-b)+.001, reach))
    heading = atan2(target[1]-hip[1], target[0]-hip[0])
    corner = acos((a*a+used*used-b*b)/(2*a*used))
    at = (hip[0]+used*cos(heading), hip[1]+used*sin(heading))
    base_a, base_b = atan2(lower[1]-upper[1], lower[0]-upper[0]), atan2(end[1]-lower[1],end[0]-lower[0])
    options = []
    for angle in (heading-corner, heading+corner):
        knee = (hip[0]+a*cos(angle), hip[1]+a*sin(angle))
        lower_angle = atan2(at[1]-knee[1],at[0]-knee[0])
        turn_a, turn_b = wrap(angle-base_a), wrap(lower_angle-base_b)
        options.append((turn_a*turn_a+turn_b*turn_b,
                        (*hip[:2],upper[2]+turn_a,1.),
                        (*knee,lower[2]+turn_b,1.)))
    _, thigh, shin = min(options, key=lambda row:row[0])
    return thigh, shin, abs(used-reach)


def shaped(scene, start, soles, settings, t):
    push = profile(t, ((0,0),(2,.08),(6,1),(10,.65),(17,0),(30,0)))
    airtime = profile(t, ((0,0),(5,0),(13,1),(20,.9),(26,.2),(30,0)))
    land = profile(t, ((0,0),(19,0),(27,1),(30,0)))
    lead = profile(t, ((0,0),(2,.2),(3,1),(6,0),(30,0)))
    body = xyz(scene['body'])
    hip = (body[0],body[1]+5,body[2],1.)
    turn = radians(settings['lean']*(push*.35+airtime*.85-land*.12))
    move = (6*push+8*airtime-3*land,
            settings['lower']*(.72*push+.53*land)-settings['lift']*.29*airtime)
    stance = {name: rotate(hip, xyz(part), turn, move) for name,part in scene.items()}
    if t<6:
        blend=profile(t,((0,0),(6,1)))
        for name,(x,y,angle,size) in stance.items():
            sx,sy,start_angle,_=xyz(start[name])
            stance[name]=(sx+(x-sx)*blend,sy+(y-sy)*blend,
                          start_angle+wrap(angle-start_angle)*blend,size)
    head = stance['head']
    stance['head'] = (head[0],head[1],head[2]-turn*.53,1.)
    overshoot = {}
    for side, boot in (('near','near-shin'),('far','far-shin')):
        thigh=side+'-thigh'
        end=anchor(scene[boot],soles[boot])
        if side=='near':
            start_support=anchor(start[boot],soles[boot])
            correction=(start_support[0]-settings['plant'],start_support[1]+settings['plant']*.22)
            target=(end[0]+(correction[0]-end[0])*lead-5*airtime,
                    end[1]+(correction[1]-end[1])*lead-settings['lift']*.52*airtime-1.5*land)
        else:
            lift = profile(t, ((0,0),(4,.48),(13,1),(22,.65),(27,0),(30,0)))
            target=(end[0]+10*airtime+4*land,end[1]-settings['lift']*lift)
        stance[thigh], stance[boot], overshoot[boot] = fit_leg(
            stance[thigh],xyz(scene[thigh]),xyz(scene[boot]),end,target)
    return stance, overshoot


def design(studio, doc, motion, settings, independent):
    original = motion['rig2d']
    track = original['actions']['run']
    length = track['duration']
    locked = frame_locks(motion, 'run') | independent
    locked.update(at for rows_ in track.get('canvasKeys',{}).values() for at in map(int,rows_))
    first,last = 0,round((length-1)*30/35)
    rig = deepcopy(original)
    affected = rig['actions']['run']
    unpack(affected)
    soles = {k:style_sole(studio,doc,rows(original,'run',first)[k]) for k in FEET}
    base = rows(original,'run',first)
    mapping = {part['id']:part for part in rig['parts']}
    last_locks = sorted(locked | set(range(last,length)))
    changed, reach = [], {}
    for frame in range(first+1,last):
        if frame in locked:
            continue
        scene = {name:part for name,part in rows(original,'run',frame).items() if name in mapping}
        phase = frame*35/(length-1)
        pose, gaps = shaped(scene,base,soles,settings,phase)
        if last_locks:
            nearest = min(abs(mark-frame) for mark in last_locks)
            taper = min(1,nearest/3)
            if taper < 1 and frame>3:
                pose={name:tuple(x+(y-x)*taper for x,y in zip(xyz(scene[name]),values))
                      for name,values in pose.items()}
        for name, part in mapping.items():
            target=local(pose[name],pose.get(part['parent'],REST))
            prior=local_pose(track,name,frame,track['keys'].get(name,()))
            change=(target['angle']-prior[0],target['x']-part['x']-prior[1],target['y']-part['y']-prior[2])
            table=affected.setdefault('groupPoseOffsets',{}).setdefault(name,{})
            old=table.get(str(frame),(0.,0.,0.))
            table[str(frame)]=[round(a+b,7) for a,b in zip(old,change)]
        changed.append(frame)
        reach[frame]=round(max(gaps.values()),2)
    pack(affected)
    if not changed:
        raise ValueError('上步没有可调的过渡帧')
    assert all(geometry(rig,'run',t)==geometry(original,'run',t) for t in last_locks)
    return rig, changed, last_locks, reach, soles


def plan(studio, doc, motion, request):
    rig = motion.get('rig2d',{})
    clip = motion.get('slots',{}).get('run')
    if rig.get('family') != 'biped' or not clip:
        raise ValueError('先保存双足分件骨架驱动的上步动作')
    if not rig.get('footwork'):
        raise ValueError('此上步预览需要已确认的战场步法与接触锚点')
    if rig.get('strideConnection'):
        raise ValueError('此草稿已应用上步调整，可在分件编辑器逐帧调整或从历史恢复后重做')
    controls=request.get('template')
    if not isinstance(controls,dict):
        raise ValueError('请选择上步重心、抬脚与支撑脚参数')
    settings={k:integer(controls.get(k,DEFAULTS[k]),*limits,k) for k,limits in BOUNDS.items()}
    source=[dict(row,ticks=1) for row in frames_by_tick(motion['clips'][clip])]
    if len(source)!=rig['actions']['run']['duration']:
        raise ValueError('上步的普通动作与骨架长度不同，请先核对它们的绑定')
    independent=set()
    if 'run' in motion.get('cinemaActionOverrides',[]):
        for at, row in enumerate(source):
            original=art(studio,doc,row['asset'])
            drawn=render_pose(studio,doc,rig,'run',at)[0]
            if original.size!=drawn.size or any(band.getbbox() for band in ImageChops.difference(original,drawn).split()):
                independent.add(at)
    cand, changed, locked, reach, soles=design(studio,doc,motion,settings,independent)
    token=revision(dict(clip=source,rig=rig,settings=settings,recipe=2))
    summary=dict(clip=clip, settings=settings, changed=changed, locked=locked, token=token,
                 maxShortfall=max(reach.values()), markedSoles={k:list(v) for k,v in soles.items()},
                 contact=rig['contact'],independent=sorted(independent))
    if not request.get('confirm'):
        frames=[]
        selected=range(len(source)) if request.get('full') is True else sorted(
            {0,changed[min(2,len(changed)-1)],changed[len(changed)//2],changed[-1],len(source)-1})
        for at in selected:
            original=art(studio,doc,source[at]['asset'])
            revised=render_pose(studio,doc,cand,'run',at)[0] if at in changed else original
            frames.append(dict(at=at,before=b64encode(encode(original)).decode(),
                               after=b64encode(encode(revised)).decode()))
        return dict(summary,frames=frames)
    if request.get('token') != token:
        raise ValueError('上步或素材版本已有更新，请重新查看前后对照')
    cand['strideConnection'] = {'locked': locked}
    validate(cand,doc['assets'])
    for at in changed:
        image = render_pose(studio,doc,cand,'run',at)[0]
        if image.getchannel('A').getbbox() is None:
            raise ValueError(f'上步 F{at} 输出透明，请核对当前分件')
        asset=put(studio,doc,f'上步换重 F{at:03}.png',encode(image),image.size)
        source[at]=dict(source[at],asset=asset)
    motion['rig2d']=cand
    motion['clips'][clip]={'frames':source}
    return summary
