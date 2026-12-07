"""Additional joint poses and independently anchored artwork for batch imports."""
from math import cos, degrees, sin

from content_runtime import integer, key
from rig2d_rules import geometry, interpolate
from studio_asset_guide import MIB
from studio_follow_through import CHANNELS, frame


def read_curve(data, rig, action, label):
    if action not in rig['actions'] or not isinstance(data, list) or not 2 <= len(data) <= 24:
        raise ValueError(label + ' 需要现有动作及 2～24 个关键帧')
    end = rig['actions'][action]['duration'] - 1
    rows = []
    previous = -1
    for row in data:
        if not isinstance(row, dict) or set(row) != {'at', *CHANNELS}:
            raise ValueError(label + ' 每个关键帧需要 at、r、dx、dy')
        previous = integer(row['at'], previous+1, end, label + ' 帧号')
        rows.append(frame(previous, (integer(row[field], -limit, limit, label + ' ' + field)
                                     for field, limit in zip(CHANNELS, (75, 60, 60)))))
    anchors = {0, end, rig['contact']} if action == 'attack' else {0, end}
    locked = {row['at'] for row in rows if all(row[field] == 0 for field in CHANNELS)}
    if not anchors <= locked:
        raise ValueError(label + ' 须保留首帧、尾帧及攻击接触帧的零位移和零旋转')
    return rows


def blend(rig, action, corrections):
    row = rig['actions'][action]
    times = range(row['duration'])
    # Counter the torso motion at the proximal anchor and keep the original
    # legs and foot timing. Explicitly authored legs can have their own poses.
    leg_roots = {'biped': ('far-thigh', 'near-thigh'),
                 'quadruped': ('far-thigh', 'near-thigh', 'far-arm', 'near-arm')}
    roots = [part for part in rig['parts']
             if part['id'] in leg_roots.get(rig['family'], ()) and part['id'] not in corrections]
    support = [{part['id']: geometry(rig, action, at)[part['id']] for part in roots}
               for at in times] if 'body' in corrections else []
    for slot, curve in corrections.items():
        base = row['keys'][slot]
        row['keys'][slot] = [frame(at, (value+offset for value, offset
                                       in zip(interpolate(base, at), interpolate(curve, at))))
                              for at in times]
    if not support:
        return
    chest = [geometry(rig, action, at)['body'] for at in times]
    for part in roots:
        slot = part['id']
        poses = []
        for at, (x, y, angle) in enumerate(chest):
            old_x, old_y, old_angle = support[at][slot]
            dx, dy = old_x-x, old_y-y
            poses.append(frame(at, (degrees(old_angle-angle), dx*cos(angle)+dy*sin(angle)-part['x'],
                                    dy*cos(angle)-dx*sin(angle)-part['y'])))
        row['keys'][slot] = poses


def bind_joint_motion(rig, source):
    parts = {part['id'] for part in rig['parts']}
    if not isinstance(source, dict) or not source or set(source) - rig['actions'].keys():
        raise ValueError('jointMotion 须按 idle、run、attack、hurt 指定现有动作')
    clean = {}
    for action, curves in source.items():
        if not isinstance(curves, dict) or not curves or set(curves) - parts:
            raise ValueError('jointMotion 只能调整现有的分件轴心 · ' + action)
        clean[action] = {slot: read_curve(rows, rig, action, 'jointMotion ' + action + '/' + slot)
                         for slot, rows in curves.items()}
        blend(rig, action, clean[action])
    rig['jointMotion'] = clean


def bind_accessories(materials, rig, source):
    if not isinstance(source, list) or not 1 <= len(source) <= 8:
        raise ValueError('accessories 须包含 1～8 个分件')
    base = {part['id'] for part in rig['parts']}
    used = base.copy()
    pieces = []
    for data in source:
        if not isinstance(data, dict) or set(data) != {'id','parent','x','y','pivot','z','motion'}:
            raise ValueError('附属分件需要 id、parent、x、y、pivot、z、motion')
        slot = key(data['id'], '附属分件 ID')
        if slot in used:
            raise ValueError('附属分件 ID 重复 · ' + slot)
        if data['parent'] not in base:
            raise ValueError('附属分件需要现有的父关节 · ' + slot)
        used.add(slot)
        asset = materials.put('parts/accessories/' + slot + '.png', transparent=True, limit=4*MIB)
        info = materials.document['assets'][asset]
        if max(info['width'], info['height']) > 320:
            raise ValueError('附属分件请提供最长边不超过 320px 的裁切透明 PNG · ' + slot)
        pivot = data['pivot']
        if not isinstance(pivot, list) or len(pivot) != 2:
            raise ValueError('附属分件 pivot 要填图内 x、y · ' + slot)
        pivot = [integer(value, 0, info[axis]-1, '附属分件轴心 · ' + slot)
                 for value, axis in zip(pivot, ('width', 'height'))]
        timing = data['motion']
        if not isinstance(timing, dict) or set(timing) - rig['actions'].keys():
            raise ValueError('附属分件 motion 只支持现有动作 · ' + slot)
        pieces.append(dict(id=slot, parent=data['parent'], asset=asset, pivot=pivot,
                           x=integer(data['x'], -640, 640, '附属分件 x'),
                           y=integer(data['y'], -640, 640, '附属分件 y'),
                           z=integer(data['z'], -640, 640, '附属分件图层'),
                           motion={action: read_curve(rows, rig, action, '附属分件 ' + slot + '/' + action)
                                   for action, rows in timing.items()}))
    rig['accessoryLayers'] = pieces
