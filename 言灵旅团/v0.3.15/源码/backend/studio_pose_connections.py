"""Check whether the visible parts of a saved battle rig meet, using the pose baker's transforms."""
import numpy as np
from PIL import Image, ImageFilter

from rig2d_rules import ACTIONS, SIZE
from studio_cinema_gizmo import frame_locks, source_animation
from studio_group_grip import anchor
from studio_pose_patterns import phases_in, saved_group
from studio_rig2d import draw_pose_layer, pose_layers


def edge_points(ink):
    # Only boundary pixels can be the nearest point of two disjoint shapes.
    solid=np.asarray(ink)>0
    inside=np.asarray(ink.filter(ImageFilter.MinFilter(3)))>0
    boundary=solid & ~inside
    boundary[0]=solid[0]
    boundary[-1]=solid[-1]
    boundary[:,0]=solid[:,0]
    boundary[:,-1]=solid[:,-1]
    y,x=np.nonzero(boundary)
    return np.column_stack((x,y)).astype(np.int32)


def separation(a,b,origin=None):
    if not a.getbbox() or not b.getbbox():
        return None
    if origin is not None:
        x,y=map(round,origin)
        if 0<=x<SIZE and 0<=y<SIZE and b.getpixel((x,y)):
            return 0.
        delta=edge_points(b)-np.asarray(origin)
        return float(np.sqrt((delta*delta).sum(axis=1).min()))
    if np.any(np.asarray(a) & np.asarray(b)):
        return 0.
    left,right=edge_points(a),edge_points(b)
    # Chunking bounds temporary memory even for heavily textured transparent images.
    best=2*SIZE*SIZE
    for start in range(0,len(left),24):
        chunk=left[start:start+24]
        dx=chunk[:,None,0]-right[:,0]
        dy=chunk[:,None,1]-right[:,1]
        best=min(best,int((dx*dx+dy*dy).min()))
        if best<=1:return float(best)
    return best**.5


def issue(check,frame,gap,required,locked):
    # A directly adjacent pair of diagonal solid pixels still looks connected.
    if gap is not None and gap<=1.5:return
    role='required' if required else 'observe'
    absent=gap is None
    protected=frame in locked
    ranges=check['ranges']
    if (not ranges or ranges[-1]['end']!=frame-1 or ranges[-1]['role']!=role
        or ranges[-1]['outOfFrame']!=absent or protected or ranges[-1]['lockedFrames']):
        ranges.append(dict(start=frame,end=frame,frame=frame,gap=gap,role=role,outOfFrame=absent,
                           lockedFrames=[frame] if protected else []))
    else:
        row=ranges[-1]
        row['end']=frame
        if gap is not None and gap>row['gap']:
            row.update(frame=frame,gap=gap)


def inspect(local,doc,owner,action='attack'):
    if action not in ACTIONS:raise ValueError('请选择已有的战斗动作')
    motion=doc.get('motion',{}).get(owner,{})
    rig=motion.get('rig2d') or {}
    family=rig.get('family')
    result=dict(owner=owner,action=action,family=family,unit='320px画布',checks=[])
    if family not in ('biped','quadruped'):
        return dict(result,status='unavailable',reason='此稿尚无双足或四足分件骨架')
    if (action not in rig.get('actions',{}) or motion.get('slots',{}).get(action)!='rig2d-'+action
        or action in motion.get('cinemaActionOverrides',())):
        return dict(result,status='unavailable',reason='此动作绑定的是独立原画或尚未绑定骨架动作')
    duration=rig['actions'][action]['duration']
    if not 1<=duration<=240:raise ValueError('动作时长超出可编辑范围')
    try:
        rows,start_frames,clip_end=source_animation(doc,owner,action)
    except ValueError as exc:
        return dict(result,status='unavailable',reason=str(exc))
    if clip_end!=duration:
        return dict(result,status='unavailable',reason='实战动作时长与骨架时长不一致，请重新烘焙动作')
    result.update(status='checked',duration=duration,images=[dict(frame=f,asset=r['asset']) for r,f in zip(rows,start_frames)])
    pairs=[('near-hand','weapon'),('far-hand','weapon')] if family=='biped' else [('head','body'),('tail','body')]
    result['checks']=[dict(part=part,peer=peer,ranges=[]) for part,peer in pairs]
    phases=phases_in(doc,owner,action) or [saved_group(rig,action) or {}]
    grips=[p for p in phases if p.get('grip',{}).get('type')=='shaft']
    locked=frame_locks(motion,action)
    raw={}
    for frame in range(duration):
        scene={p['id']:p for p in pose_layers(rig,action,frame)}
        masks={}
        for slot in {slot for pair in pairs for slot in pair}:
            layer=scene.get(slot,{})
            art=doc.get('assets',{}).get(layer.get('asset'),{})
            file=art.get('file')
            if not file or not (local.draft.parent/'blobs'/file).is_file():
                return dict(result,status='unavailable',checks=[],reason=f'F{frame} {slot} 缺少绑定的分件图片')
            if file not in raw:
                with Image.open(local.draft.parent/'blobs'/file) as image:
                    raw[file]=image.convert('RGBA').getchannel('A')
            masks[slot]=draw_pose_layer(raw[file],layer).point(lambda n:255 if n>=128 else 0)
        for check in result['checks']:
            part,peer=check['part'],check['peer']
            palm=None
            required=family=='quadruped'
            if family=='biped':
                side='near' if part.startswith('near') else 'far'
                # Outside a planted grip a raised free hand is an artistic choice.
                # Its palm is meaningful only while it still uses the marked texture.
                for phase in reversed(grips):
                    grip=phase['grip']
                    art=phase.get('anchorAssets',{})
                    field=side+'Palm'
                    if art and art.get(field)!=doc['assets'][scene[part]['asset']]['file']:continue
                    # Imported templates may keep an old point after a frame changes skin.
                    xy=grip.get(field)
                    if not xy:continue
                    im=raw[doc['assets'][scene[part]['asset']]['file']]
                    if not (0<=xy[0]<im.width and 0<=xy[1]<im.height and im.getpixel(tuple(xy))>=128):continue
                    in_hold=grip['hold'][0]<=frame<=grip['hold'][1]
                    if palm is None or in_hold:
                        palm=anchor(scene[part],xy)
                    if in_hold:
                        required=True
                        break
            gap=separation(masks[part],masks[peer],palm)
            issue(check,frame,None if gap is None else round(gap,2),required,locked)
    result['locks']=sorted(locked)
    return result


def handle(workshop,body):
    local,meta,doc,base=workshop.context(body,check=bool(body.get('base')))
    report=inspect(local,doc,meta['owner'],body.get('action','attack'))
    return dict(report,project=meta['id'],name=meta['name'],base=base)

