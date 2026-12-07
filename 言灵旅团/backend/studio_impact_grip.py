"""Preview and apply grip-only arm changes around an existing contact frame."""
from base64 import b64encode
from copy import deepcopy
from math import dist

from PIL import Image

from content_runtime import integer
from rig2d_precision import pack_document, unpack
from rig2d_rules import validate
from studio_cinema_gizmo import bake_scope, frame_locks, record_comparison, update_derived
from studio_group_grip import anchor, apply_limb, limb_curve, limb_options, origin, rows, set_world
from studio_pose_patterns import saved_contact, slots_for
from studio_reliable import clean_doc, revision
from studio_rig2d import encode, render_pose
from ub_sequence import events_at_frames


def positions(scene, grip):
    return {
        side: (anchor(scene[side+'-hand'], grip[side+'Palm']), anchor(scene['weapon'], grip[side+'Grip']))
        for side in ('near', 'far')
    }


def check_marks(local, document, scene, grip, at, cache):
    for field, part in slots_for('biped', None).items():
        filename = document['assets'][scene[part]['asset']]['file']
        if filename not in cache:
            with Image.open(local.draft.parent/'blobs'/filename) as image:
                cache[filename] = image.convert('RGBA').getchannel('A')
        alpha = cache[filename]
        x,y = grip[field]
        if not 0<=x<alpha.width or not 0<=y<alpha.height or alpha.getpixel((x,y))<128:
            raise ValueError(f'F{at} 的 {field} 在可见像素之外。请先在联动里校准当前分件的握点。')


def handle(workshop, body):
    op = body.get('op')
    if op not in ('preview', 'apply'):
        raise ValueError('请选择预览或应用命中握杆')
    local, meta, doc, base = workshop.context(body, check=True)
    original = deepcopy(doc)
    owner = meta['owner']
    motion = doc.get('motion',{}).get(owner,{})
    rig = motion.get('rig2d',{})
    action = 'attack'
    if (rig.get('family')!='biped' or motion.get('slots',{}).get(action)!='rig2d-attack'
        or action in motion.get('cinemaActionOverrides',())):
        raise ValueError('需要已经组装的双足骨架普攻')
    grip = saved_contact(doc,owner,action)
    if grip.get('type')!='shaft':
        raise ValueError('请先在多分件联动保存双手的掌心和槊杆握点')
    contact = rig['contact']
    track = rig['actions'][action]
    last = track['duration']-1
    if contact<2 or contact>last-2:
        raise ValueError('命中帧两侧需要留出进出区间')
    start = integer(body.get('start', max(0,contact-9)), max(0,contact-24), contact-2, '进场边界')
    end = integer(body.get('end', min(last,contact+12)), contact+2, min(last,contact+24), '出场边界')
    protected = frame_locks(motion,action)
    if (protected-{contact}).intersection(range(start+1,end)):
        raise ValueError('请缩短区间以保留其他已经锁定的姿势')
    arms = ('near-arm','far-arm','near-hand','far-hand')
    if any(any(start<int(k)<end for k in track.get('canvasKeys',{}).get(part,{})) for part in arms):
        raise ValueError('区间里存在单独定稿的手部姿势，请把它作为区间边界')
    unpack(track)
    frames = list(range(start,end+1))
    samples = []
    alpha = {}
    focus = {start,contact-2,contact,contact+2,end}
    for frame in frames:
        scene = rows(rig,action,frame)
        check_marks(local,doc,scene,grip,frame,alpha)
        pair = positions(scene,grip)
        t = (frame-start)/(contact-start) if frame<=contact else (end-frame)/(end-contact)
        w = t*t*(3-2*t)
        options = {side:limb_options(scene,frame,side,grip[side+'Palm'],pair[side][1],frame==contact)
                   for side in ('near','far')}
        samples.append(dict(scene=scene,weight=w,**options))
    for side in ('near','far'):
        turns = limb_curve(samples,side)
        for frame,sample,turn in zip(frames,samples,turns):
            if sample['weight']:
                apply_limb(rig,action,frame,sample['scene'],side,turn)
    for frame,sample in zip(frames,samples):
        if sample['weight']:
            weapon=sample['scene']['weapon']
            set_world(rig,action,frame,'weapon',origin(weapon),weapon['angleRadians'])
    validate(rig,doc['assets'])
    error = {}
    for frame in frames:
        after=rows(rig,action,frame)
        before=samples[frame-start]['scene']
        for part,row in before.items():
            if part not in arms and (dist(origin(row),origin(after[part]))>0.01
                                     or abs(row['angleRadians']-after[part]['angleRadians'])>0.0001):
                raise ValueError(f'F{frame} 的 {part} 随双臂改变，无法保留当前武器和其他分件的位置')
        if frame in focus:
            before = positions(before,grip)
            new = positions(after,grip)
            error[frame] = {side:[round(dist(*before[side]),2),round(dist(*new[side]),2)] for side in ('near','far')}
    if max(v[1] for v in error[contact].values())>1:
        raise ValueError('当前握点超出自然肢长，请重新选择槊杆上的握点')
    options = dict(start=start,end=end,contact=contact,grip=grip)
    token = revision(dict(base=base,owner=owner,**options))
    report = dict(token=token,frame=contact,window=[start,end],gap=error)
    if op=='preview':
        original_rig=original['motion'][owner]['rig2d']
        report['frames']=[dict(frame=at,images=[
            b64encode(encode(render_pose(local,document,r,action,at)[0])).decode()
            for document,r in ((original,original_rig),(doc,rig))
        ]) for at in sorted(focus)]
        return report
    if token!=body.get('token'):
        raise ValueError('动作或区间已变更，请按新版本重新预览')
    previous = motion['clips']['rig2d-attack']['frames']
    revised = bake_scope(local,doc,rig,action,previous,set(frames[1:-1]))
    protected_events={k:events_at_frames(s) for k,s in motion.get('ub_sequences',{}).items()}
    motion['clips']['rig2d-attack']['frames']=revised
    derived=update_derived(motion,previous,revised,doc['assets'],preserve_event_art=False)
    if any(events_at_frames(motion['ub_sequences'][k])!=v for k,v in protected_events.items()):
        raise ValueError('UB 命中或音效事件发生变动，未保存')
    pack_document(doc)
    workshop.checkpoint(local,original,'修补命中握杆前')
    local.save(doc)
    record_comparison(workshop,local,original,clean_doc(local.draft_doc()),action,[start,end])
    return dict(report,derivedSlots=derived,work=workshop.finish(local,meta))

