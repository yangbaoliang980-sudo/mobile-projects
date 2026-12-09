"""Preview grounded biped proportions from their actual battle art and joints."""
from base64 import b64encode
from math import atan2, cos, hypot, pi, sin

from PIL import Image, ImageChops

from content_runtime import integer
from rig2d_rules import FIELD_PROPORTION_LIMITS, SIZE
from studio_rig2d import draw_pose_layer, encode, pose_layers

BODY, HEAD, RISE = 1.23, 1.11, .38
ARMS = ('near-arm', 'far-arm')
LEGS = ('near-thigh', 'far-thigh')
FAMILY = ('idle', 'run', 'attack', 'hurt')
PINNED = ('near-shin', 'far-shin', 'near-hand', 'far-hand', 'weapon')
DEFAULTS = {'body':123,'head':111,'rise':38}


def angle_wrap(angle):
    return (angle + pi) % (2*pi) - pi


def fit_segment(old, end, start, minimum, maximum):
    x, y = old[0]-end[0], old[1]-end[1]
    vx, vy = start[0]-end[0], start[1]-end[1]
    prior = hypot(x,y)
    if prior < 3 or hypot(vx,vy) < 3:
        return old
    bend = angle_wrap(atan2(vy,vx)-atan2(y,x))
    theta = atan2(y,x)+max(-pi/7,min(pi/7,bend))
    reach = max(minimum,min(maximum,hypot(vx,vy)/prior))
    return (end[0]+cos(theta)*prior*reach,end[1]+sin(theta)*prior*reach,
            old[2]+angle_wrap(theta-atan2(y,x)),old[3]*reach)


def remap(source, parents, body=BODY, head=HEAD, rise=RISE):
    """Fit the shoulders and waist while keeping both feet, hands and weapon fixed."""
    anchor = source['body']
    shin_y = (source['near-shin'][1]+source['far-shin'][1])/2
    lift = min(17*anchor[3], max(0,shin_y-anchor[1])*rise)
    result = {'body':(anchor[0],anchor[1]-lift,anchor[2],anchor[3]*body)}

    def raised(part, ratio=body):
        return (anchor[0]+(part[0]-anchor[0])*ratio,
                anchor[1]+(part[1]-anchor[1])*ratio-lift)

    neck = source['head']
    next_neck = raised(neck)
    result['head'] = (*next_neck,neck[2],neck[3]*head)
    for name in ('coat-hem','waist-tail'):
        if name in source:
            x,y,angle,size = source[name]
            result[name] = (x,y-lift,angle,size)
    for name,part in source.items():
        node = parents.get(name)
        while node and node!='head':
            node = parents.get(node)
        if node=='head':
            result[name] = (next_neck[0]+(part[0]-neck[0])*head,next_neck[1]+(part[1]-neck[1])*head,
                            part[2],part[3]*head)
    for name in ARMS:
        limb = source[name]
        end = source[name.replace('-arm','-hand')]
        result[name] = fit_segment(limb,end,raised(limb),.77,1.38)
    for name in LEGS:
        limb = source[name]
        end = source[name.replace('-thigh','-shin')]
        result[name] = fit_segment(limb,end,raised(limb,1.),.8,1.45)
    return {**source,**result}


def art_bounds(image):
    return image.getchannel('A').point(lambda a:255 if a>=128 else 0).getbbox()


def project(layers, proportions):
    matrix = {p['id']:(p['x'],p['y'],p['angleRadians'],1.) for p in layers}
    matrix = remap(matrix,{p['id']:p['parent'] for p in layers},**proportions)
    placed=[]
    for layer in layers:
        x,y,angle,scale=matrix[layer['id']]
        placed.append(dict(layer,x=x,y=y,angleRadians=angle,displayScale=scale))
    return placed


def composite(layers, texture, proportions=None):
    if proportions is not None:
        layers=project(layers,proportions)
    art=Image.new('RGBA',(SIZE,SIZE))
    for layer in layers:
        art.alpha_composite(draw_pose_layer(texture(layer['asset']),layer))
    return art


def preview(local,doc,motion,settings):
    rig=motion.get('rig2d',{})
    if rig.get('family')!='biped':
        raise ValueError("战斗体态预览适用于拥有分件骨架的双足角色")
    phase=settings.get('action','idle')
    if phase not in FAMILY or phase not in motion.get('slots',{}) or phase not in rig.get('actions',{}):
        raise ValueError("先绑定这一项普通动作")
    times=rig['actions'][phase]['duration']
    at=integer(settings.get('frame',0),0,times-1,'动作帧')
    current={k:v/100 for k,v in rig.get('fieldProportions',{}).items()} or None
    shape={name:integer(settings.get(name,DEFAULTS[name]),*span,label)/100
           for name,(span,label) in FIELD_PROPORTION_LIMITS.items()}
    clip=motion['clips'][motion['slots'][phase]]

    def texture(identifier):
        item=doc['assets'][identifier]
        with Image.open(local.draft.parent/'blobs'/item['file'],formats=('PNG',)) as image:
            return image.convert('RGBA')

    cursor=0
    for exposure in clip['frames']:
        if cursor + exposure['ticks'] > at:
            break
        cursor+=exposure['ticks']
    else:
        raise ValueError("所选时间还没有绑定实际战斗素材")
    actual=texture(exposure['asset'])
    parts=pose_layers(rig,phase,cursor)
    if any(not p.get('asset') for p in parts):
        raise ValueError("该动作缺少透明分件，请补齐后预览")
    reference=composite(parts,texture,current)
    if actual.size!=reference.size or any(channel.getbbox() for channel in ImageChops.difference(actual,reference).split()):
        raise ValueError(f"{phase} F{cursor} 使用独立画张。请切到有分件绑定的帧，或先在动作原画中绑定这一帧的分件。")
    proposed=composite(parts,texture,shape)
    original,boxed=art_bounds(actual),art_bounds(proposed)
    if not original or not boxed or min(boxed[0],boxed[1],SIZE-boxed[2],SIZE-boxed[3])<1:
        raise ValueError("新轮廓抵达画布边缘，请缩小肩胸或腰胯幅度")
    old_height,new_height=original[3]-original[1],boxed[3]-boxed[1]
    projected={p['id']:[round(p['x'],2),round(p['y'],2)] for p in parts if p['id'] in PINNED}
    return dict(frame=cursor,duration=times,height=[old_height,new_height],pins=projected,
                source=exposure['asset'],before=b64encode(encode(actual)).decode(),
                after=b64encode(encode(proposed)).decode())
