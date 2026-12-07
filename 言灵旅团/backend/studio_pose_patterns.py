"""Private, portable attack phrases authored on the layered workbench."""
from base64 import b64encode
from bisect import bisect_right
from copy import deepcopy
from math import hypot
import re

from PIL import Image

from content_runtime import atomic_json, integer, name, read
from rig2d_precision import exact, pack_document
from studio_cinema_gizmo import (CHANNELS, apply_edit, bake_scope, exposure_starts, frame_locks,
                                 layer_at, record_comparison, update_derived)
from studio_reliable import clean_doc, revision
from studio_rig2d import encode, pose_layers, render_pose

SHAFT = {"nearPalm":"near-hand","farPalm":"far-hand","nearGrip":"weapon","farGrip":"weapon"}


def table(meta, action):
    return meta['owner']+'/'+action


def phases_in(doc,owner,action):
    return doc.get('workshop_notes',{}).get('posePatternPhases',{}).get(owner+'/'+action)


def saved_group(rig,action):
    track=rig['actions'][action]
    return exact(track.get('canvasGroup'),track.get('canvasSubpixels',{}).get('canvasGroup'))


def phase_from(owner,rig,action,edit,label,predecessor=''):
    """Store changes relative to the source pose. A template has no ownership of target art."""
    members=[]
    for row in edit['members']:
        if 'delta' in row:
            delta={key:row['delta'].get(key,0) for key in CHANNELS}
        else:
            posture=layer_at(rig,action,row.get('sourceFrame',row['frame']),row['part'])
            delta={key:round(row[key]-posture[key]) if key in row else 0 for key in CHANNELS}
        member=dict(part=row['part'],range=row.get('range',edit['range']),frame=row['frame'],delta=delta)
        if 'sourceFrame' in row:
            member['sourceFrame']=row['sourceFrame']
        members.append(member)
    recipe=dict(range=edit['range'],members=members)
    if edit.get('grip'):
        recipe['grip']=deepcopy(edit['grip'])
    key=revision([owner,action,predecessor,recipe])
    if label:
        label=name(label,'阶段名称').strip()
    else:
        lo,hi=edit['range']
        hit=rig['contact']
        label='命中前接续' if hi<=hit else '收招回位' if lo>=hit else '蓄势至回位'
    return dict(key=key,label=label,**recipe)


def recorded(doc,owner,action,local=None):
    phases=phases_in(doc,owner,action)
    if phases is not None:
        return phases
    rig=doc['motion'][owner]['rig2d']
    saved=saved_group(rig,action)
    if not saved:
        return []
    reference=rig
    if not all('delta' in row for row in saved['members']):
        # A legacy absolute pose needs the actual preceding snapshot to recover its delta.
        if local is None:return []
        from studio_cinema_gizmo import comparison_book,snapshot
        pair=comparison_book(local).get(action,{})
        if not pair.get('beforeRevision') or pair.get('group')!=saved:return []
        reference=snapshot(local,doc,pair['beforeRevision'])['motion'][owner]['rig2d']
    phase=phase_from(owner,reference,action,saved,None)
    if 'grip' in phase:
        phase['anchorAssets']=grip_assets(doc,rig,action,phase['grip'])
    return [phase]


def remember_group(original,doc,owner,action,raw,label,local):
    existing=deepcopy(recorded(original,owner,action,local))
    if len(existing)>=128:
        raise ValueError('动作的可复用阶段已达 128 项')
    rig=original['motion'][owner]['rig2d']
    phase=phase_from(owner,rig,action,raw,label,existing[-1]['key'] if existing else '')
    if 'grip' in phase:
        phase['anchorAssets']=grip_assets(doc,rig,action,phase['grip'])
    existing.append(phase)
    doc.setdefault('workshop_notes',{}).setdefault('posePatternPhases',{})[owner+'/'+action]=existing


def slots_for(family,side):
    return SHAFT if family=='biped' else {'sole':side+'-hand'}


def saved_contact(doc,owner,action,side=None):
    rig=doc['motion'][owner]['rig2d']
    phases=phases_in(doc,owner,action)
    if phases is None:phases=[saved_group(rig,action) or {}]
    for phase in reversed(phases):
        grip=phase.get('grip')
        if grip and (side is None or grip.get('side','near')==side):
            if phase.get('anchorAssets') and phase['anchorAssets']!=grip_assets(doc,rig,action,grip):
                return {}
            return grip
    return {}


def contact_pixels(grip):
    if not grip:return {}
    if grip['type']=='shaft':return {k:grip[k] for k in SHAFT}
    return dict(sole=grip['sole'],side=grip['side'])


def art_layers(doc,rig,action,side='near',frame=0):
    layers={p['id']:p for p in pose_layers(rig,action,frame)}
    result={}
    for field,slot in slots_for(rig['family'],side).items():
        row=layers.get(slot)
        if not row:
            continue
        identifier=row['asset']
        spec=doc['assets'][identifier]
        result[field]=dict(part=slot,asset=identifier,width=spec['width'],height=spec['height'])
    return result


def grip_assets(doc,rig,action,grip):
    parts=art_layers(doc,rig,action,grip.get('side','near'),grip['hold'][0])
    return {k:doc['assets'][row['asset']]['file'] for k,row in parts.items()}


def visible_contacts(local,doc,rig,action,grip):
    """A palm/shaft or hoof contact must land on painted material throughout the hold."""
    checked=set()
    for frame in range(grip['hold'][0],grip['hold'][1]+1):
        layers=art_layers(doc,rig,action,grip.get('side','near'),frame)
        for field,slot in slots_for(rig['family'],grip.get('side','near')).items():
            if field not in layers:
                raise ValueError(f'F{frame} 找不到接点 {field} 的目标分件 {slot}')
            asset=doc['assets'][layers[field]['asset']]
            point=tuple(grip[field])
            key=asset['file'],point
            if key in checked:
                continue
            with Image.open(local.draft.parent/'blobs'/asset['file']) as image:
                if not (0<=point[0]<image.width and 0<=point[1]<image.height):
                    raise ValueError(f'F{frame} 的 {field} 超出 {slot} 原图，请重新选择目标接点')
                if image.convert('RGBA').getpixel(point)[3]<=8:
                    raise ValueError(f'F{frame} 的 {field} 落在 {slot} 原图的透明区，请点中可见的原图像素')
            checked.add(key)


def measure(local,doc,rig,action,grip):
    # Ignore transparent margins. Measure the shaft along the axis actually selected by its two grips.
    at=(grip or {}).get('hold',[rig['contact']])[0]
    parts={p['id']:p for p in pose_layers(rig,action,at)}
    metrics={}
    for slot in ('body','weapon') if rig['family']=='biped' else ('body',):
        asset=doc['assets'][parts[slot]['asset']]
        with Image.open(local.draft.parent/'blobs'/asset['file']) as img:
            mask=img.convert('RGBA').getchannel('A').point(lambda a:255 if a>96 else 0)
            bounds=mask.getbbox()
            if not bounds:
                raise ValueError(f'{slot} 在 F{at} 没有可见轮廓')
            width,height=bounds[2]-bounds[0],bounds[3]-bounds[1]
            metrics[slot]=[width,height]
            if slot=='weapon':
                if grip and 'farGrip' in grip and 'nearGrip' in grip:
                    dx,dy=[a-b for a,b in zip(grip['farGrip'],grip['nearGrip'])]
                else:
                    dx,dy=(1,0) if width>=height else (0,1)
                length=hypot(dx,dy)
                if length<.01:
                    raise ValueError('请在枪杆上选择两个分开的握点')
                # Row extrema suffice for the min/max projection of the whole alpha silhouette.
                extent=[]
                for y in range(bounds[1],bounds[3]):
                    row=mask.crop((bounds[0],y,bounds[2],y+1)).getbbox()
                    if row:
                        extent.extend((((row[0]+bounds[0])*dx+y*dy)/length,((row[2]-1+bounds[0])*dx+y*dy)/length))
                metrics['shaft']=round(max(extent)-min(extent)+1,4)
    return metrics


def summary(item):
    return dict(**{k:item[k] for k in ('id','name','family','action','sourceName')},
                phases=len(item['phases']),requiresAnchors=any('grip' in p for p in item['phases']))


def catalog(workshop):
    return [summary(read(file)) for file in sorted((workshop.root/'pose-patterns').glob('*.json'))]


def phase_list(phases):
    return [dict(key=p['key'],label=p['label'],range=p['range']) for p in phases]


def list_state(workshop,local,doc,owner,action,side):
    rig=doc['motion'][owner]['rig2d']
    saved=saved_contact(doc,owner,action,side)
    hand=side or saved.get('side','near')
    if hand not in ('near','far'):
        raise ValueError('请选择近侧或远侧前蹄')
    return dict(templates=catalog(workshop),savedPhases=phase_list(recorded(doc,owner,action,local)),
                targetAnchors=contact_pixels(saved),
                anchorParts=art_layers(doc,rig,action,hand,saved.get('hold',[0])[0]))


def store(workshop,local,doc,meta,action,body):
    owner=meta['owner']
    rig=doc['motion'][owner]['rig2d']
    phases=recorded(doc,owner,action,local)
    if 'phaseKeys' in body:
        keys=body['phaseKeys']
        if not isinstance(keys,list) or not all(isinstance(k,str) for k in keys) or not set(keys)<=set(p['key'] for p in phases):
            raise ValueError('已选阶段与当前制作稿不符')
        phases=[p for p in phases if p['key'] in keys]
    if not phases:
        raise ValueError('先在多个分件联调里保存至少一个动作阶段')
    cue=next((p['grip'] for p in phases if 'grip' in p),None)
    item=dict(version=1,name=name(body.get('name'),'模板名').strip(),sourceName=meta['name'],family=rig['family'],
              action=action,last=rig['actions'][action]['duration']-1,hit=rig['contact'],
              measures=measure(local,doc,rig,action,cue),phases=deepcopy(phases))
    # Retain timing and kind of each grip; source pixels are not defaults for another body.
    for phase in item['phases']:
        phase.pop('anchorAssets',None)
        if 'grip' in phase:
            phase['grip']={k:v for k,v in phase['grip'].items() if k in ('type','range','hold','side')}
    item['id']=revision(item)[:32]
    path=workshop.root/'pose-patterns'/(item['id']+'.json')
    if not path.exists():
        atomic_json(path,item)
    return dict(template=summary(item),templates=catalog(workshop))


def retime(frame,source_hit,source_last,target_hit,target_last):
    if frame<=source_hit:
        return round(frame*target_hit/source_hit)
    return target_hit+round((frame-source_hit)*(target_last-target_hit)/(source_last-source_hit))


def map_group(phase,template,rig,action,anchors,scale,locked):
    sh,sl=template['hit'],template['last']
    th,tl=rig['contact'],rig['actions'][action]['duration']-1
    def at(frame): return retime(frame,sh,sl,th,tl)
    def window(bounds): return list(map(at,bounds))
    members=[]
    for row in phase['members']:
        slot=row['part']
        lo,hi=window(row['range'])
        peak=at(row['frame'])
        protected=locked|set(map(int,rig['actions'][action].get('canvasKeys',{}).get(slot,{})))
        if not lo<peak<hi or peak in protected:
            options=[f for f in range(lo+1,hi) if f not in protected and
                     (row['frame']==sh or (f<th)==(row['frame']<sh))]
            if not options:
                raise ValueError(f"{phase['label']}的 {slot} 在 F{lo}–{hi} 没有可用的未锁帧，请调整目标区间或单独保存其他阶段")
            peak=min(options,key=lambda f:(abs(f-peak),f))
        dx,dy=scale['bodyX'],scale['bodyY']
        if slot=='weapon':
            dx=dy=scale['weapon']
        member=dict(part=slot,frame=peak,range=[lo,hi],delta=dict(r=row['delta']['r'],dx=round(dx*row['delta']['dx']),dy=round(dy*row['delta']['dy'])))
        if 'sourceFrame' in row:
            member['sourceFrame']=at(row['sourceFrame'])
        members.append(member)
    edited=dict(scope='group',range=window(phase['range']),members=members)
    if 'grip' in phase:
        g=phase['grip']
        dest=dict(type=g['type'],range=window(g['range']),hold=window(g['hold']))
        if g['type']=='plant':
            dest['side']=anchors.get('side',g['side'])
            required=('sole',)
        else:
            required=SHAFT
        for key in required:
            if key not in anchors:
                raise ValueError('请从目标自己的分件原图选取接点：'+key)
            dest[key]=anchors[key]
        if not dest['range'][0]<dest['hold'][0]<=dest['hold'][1]<dest['range'][1]:
            raise ValueError(f"{phase['label']} 在目标时长内无法保留接触和渐入渐出，请调整阶段")
        slots=('weapon','far-arm','far-hand','near-arm','near-hand') if g['type']=='shaft' else (dest['side']+'-arm',dest['side']+'-hand')
        protected=set(locked)
        for slot in slots:
            protected.update(map(int,rig['actions'][action].get('canvasKeys',{}).get(slot,{})))
        engage,release=dest['hold']
        conflict=next((f for f in sorted(protected) if engage<=f<=release),None)
        if conflict is not None:
            raise ValueError(f"{phase['label']} 的完全接触段 F{engage}–{release} 遇到已锁定 F{conflict}，请在目标上另选接触段")
        dest['range']=[max(dest['range'][0],max(f for f in protected if f<engage)),
                       min(dest['range'][1],min(f for f in protected if f>release))]
        edited['grip']=dest
    return edited


def map_and_solve(local,original,doc,meta,action,template,raw_anchors):
    owner=meta['owner']
    motion=doc['motion'][owner]
    rig=motion['rig2d']
    if rig['family']!=template['family'] or action!=template['action']:
        raise ValueError('模板的体型或动作与当前制作稿不匹配')
    if raw_anchors is not None and not isinstance(raw_anchors,dict):
        raise ValueError('目标接点格式无效')
    inherited=contact_pixels(saved_contact(doc,owner,action,(raw_anchors or {}).get('side')))
    anchors=raw_anchors or inherited
    side=anchors.get('side','near')
    if side not in ('near','far'):
        raise ValueError('前蹄需要指定近侧或远侧')
    allowed=set(slots_for(rig['family'],side))|({'side'} if rig['family']=='quadruped' else set())
    if set(anchors)-allowed:
        raise ValueError('所选接点不属于当前目标体型')
    for key in set(anchors)-{'side'}:
        if not isinstance(anchors[key],list) or len(anchors[key])!=2:
            raise ValueError(f'请在目标原图核对 {key}')
        for n in anchors[key]:
            integer(n,0,1023,'目标接点')
    rig_before=original['motion'][owner]['rig2d']
    marks=frame_locks(motion,action)
    existing=deepcopy(recorded(original,owner,action,local))
    known={key:p for p in existing for key in (p['key'],p.get('originKey')) if key}
    needs=next((p.get('grip') for p in template['phases'] if p.get('grip')),None)
    measures=measure(local,doc,rig,action,dict(anchors,hold=[retime(needs['hold'][0],template['hit'],template['last'],
                            rig['contact'],rig['actions'][action]['duration']-1)]) if needs else None)
    src=template['measures']
    scale=dict(bodyX=measures['body'][0]/src['body'][0],bodyY=measures['body'][1]/src['body'][1])
    if rig['family']=='biped':
        scale['weapon']=measures['shaft']/src['shaft']
    detail=[]
    changed=set()
    for phase in template['phases']:
        origin=phase.get('originKey',phase['key'])
        prior=known.get(phase['key']) or known.get(origin)
        old_grip=(prior or {}).get('grip')
        old_art=(prior or {}).get('anchorAssets')
        art_changed=bool(old_grip and old_art and old_art!=grip_assets(doc,rig,action,old_grip))
        if art_changed and not raw_anchors:
            raise ValueError(f"{phase['label']} 的目标分件已换图，请重新选择原图上的接点")
        recalibrate=bool(old_grip and raw_anchors and (art_changed or contact_pixels(old_grip)!=raw_anchors))
        skip=bool(prior) and not recalibrate
        if skip:
            # The old phase is already baked into this target. New single-frame locks or small
            # adjustments in it must not block the addition of a separate recovery phase.
            edit={key:deepcopy(prior[key]) for key in ('range','members','grip') if key in prior}
        else:
            edit=map_group(phase,template,rig,action,anchors,scale,marks)
        grip=edit.get('grip')
        if grip and not skip:
            visible_contacts(local,doc,rig,action,grip)
        if not skip:
            operation=edit
            if recalibrate:
                # Re-solve contact only. Reapplying translation/rotation would double the motion.
                operation=dict(edit,members=[dict(part=m['part'],frame=m['frame'],range=m['range'],delta={'r':0})
                                             for m in edit['members']])
            frames,_,info=apply_edit(local,doc,action,rig,operation['members'][0]['frame'],operation['members'][0]['part'],dict(edit=operation),marks,save=False)
            changed.update(frames)
            if recalibrate:
                prior.update(grip=grip,anchorAssets=grip_assets(doc,rig,action,grip))
            else:
                if len(existing)>=128:
                    raise ValueError('目标动作的可复用阶段已达 128 项')
                remapped=phase_from(owner,rig_before,action,edit,phase['label'],existing[-1]['key'] if existing else '')
                if grip:
                    remapped['anchorAssets']=grip_assets(doc,rig,action,grip)
                remapped['originKey']=origin
                existing.append(remapped)
                known[origin]=remapped
                known[phase['key']]=remapped
        detail.append(dict(label=phase['label'],key=phase['key'],sourceRange=phase['range'],range=edit['range'],
                           members=[dict(m,sourceFrame=src_row['frame']) for m,src_row in zip(edit['members'],phase['members'])],
                           grip=grip,applied=not skip,recalibrated=recalibrate))
    report=dict(sourceName=template['sourceName'],targetName=meta['name'],family=rig['family'],phases=detail,lockedFrames=sorted(marks),
                anchors=anchors,anchorSource='目标原图选点' if raw_anchors else '目标制作稿已保存接点' if inherited else '本阶段无接点',
                scale=scale,sourceMeasures=src,targetMeasures=measures,sourceHit=template['hit'],targetHit=rig['contact'],
                applied=bool(changed),alreadyApplied=all(not p['applied'] for p in detail))
    if not report['alreadyApplied']:
        doc.setdefault('workshop_notes',{}).setdefault('posePatternPhases',{})[table(meta,action)]=existing
    return changed,report


def samples(local,original,doc,owner,action,changed,report):
    motion=original['motion'][owner]
    old=motion['clips'][motion['slots'][action]]['frames']
    starts,last=exposure_starts(old)
    chosen=[]
    for phase in report['phases']:
        if phase['applied']:
            f=phase['members'][len(phase['members'])//2]['frame']
            if f not in chosen:chosen.append(f)
    hit=report['targetHit']
    times=sorted({hit,*chosen[:5], min(last-1,hit+2)})
    answer=[]
    for at in times:
        old_asset=original['assets'][old[bisect_right(starts,at)-1]['asset']]
        before=b64encode((local.draft.parent/'blobs'/old_asset['file']).read_bytes()).decode()
        after=before
        if at in changed:
            pose,_=render_pose(local,doc,doc['motion'][owner]['rig2d'],action,at)
            after=b64encode(encode(pose)).decode()
        answer.append(dict(frame=at,before=before,after=after))
    return answer


def handle(workshop,body):
    op=body.get('op')
    if op not in ('list','save','preview','apply'):
        raise ValueError('未知的联动模板操作')
    local,meta,doc,base=workshop.context(body,check=op!='list')
    owner,action=meta['owner'],body.get('action','attack')
    motion=doc.get('motion',{}).get(owner,{})
    rig=motion.get('rig2d')
    if action!='attack' or not rig or rig['family'] not in ('biped','quadruped'):
        raise ValueError('此处适用于双足持械或四足骨架的普通攻击')
    if op=='list':
        return list_state(workshop,local,doc,owner,action,body.get('side'))
    if motion['slots'].get(action)!='rig2d-'+action or action in motion.get('cinemaActionOverrides',()):
        raise ValueError('此动作使用独立原画，请先选择分件骨架动作')
    if op=='save':
        return store(workshop,local,doc,meta,action,body)
    identifier=body.get('template')
    if not isinstance(identifier,str) or not re.fullmatch('[a-f0-9]{32}',identifier):
        raise ValueError('请选择已保存的联动模板')
    path=workshop.root/'pose-patterns'/(identifier+'.json')
    if not path.is_file():
        raise ValueError('此联动模板已移除，请重新打开模板列表')
    template=read(path)
    if template['id']!=identifier or revision({k:v for k,v in template.items() if k!='id'})[:32]!=identifier:
        raise ValueError('模板内容已变动，请重新打开')
    before=deepcopy(doc)
    affected,report=map_and_solve(local,before,doc,meta,action,template,body.get('anchors'))
    signature=revision([identifier,base,owner,report])
    if op=='preview':
        return dict(signature=signature,report=report,samples=samples(local,before,doc,owner,action,affected,report))
    if body.get('signature')!=signature:
        raise ValueError('当前选点、模板或目标制作稿与预览不同，请重新预览')
    if report['alreadyApplied']:
        return dict(work=workshop.open({'project':meta['id']}),report=report,editedFrames=[])
    if affected:
        clip=motion['clips'][motion['slots'][action]]
        old=clip['frames']
        new=bake_scope(local,doc,rig,action,old,affected)
        update_derived(motion,old,new,doc['assets'])
        clip['frames']=new
    pack_document(doc)
    workshop.checkpoint(local,before,'套用联动模板前')
    local.save(doc)
    after=clean_doc(local.draft_doc())
    if affected:
        record_comparison(workshop,local,before,after,action,[max(0,min(affected)-4),min(rig['actions'][action]['duration']-1,max(affected)+4)])
    return dict(work=workshop.finish(local,meta),report=report,editedFrames=sorted(affected))

