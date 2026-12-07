"""Turn a ZIP of named original art into the workbench's existing motion documents."""
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import re
import stat
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import wave
from zipfile import ZipFile

from content_runtime import initial, integer, key, name, validate
from motion_rules import validate_footwork
from rig2d_rules import ACTIONS, FOOT, SIZE, TEMPLATES, default, retime_contact
from studio_actor_assembly import articulation, design
from studio_actor_workflow import UB, compile_ub
from studio_asset_guide import MIB, clean_member, load_image
from studio_rig2d import bake, materialize
from studio_strike_articulation import bind_accessories, bind_joint_motion


TABLES = ('characters', 'bosses')
MAX_MEMBERS = 8000
MAX_UNPACKED = 256 * MIB


def source_rows(bundle):
    entries = bundle.infolist()
    if len(entries) > MAX_MEMBERS or sum(row.file_size for row in entries) > MAX_UNPACKED:
        raise ValueError('批量素材包最多 8000 项，解压总量不超过 256 MiB')
    rows, seen = {}, set()
    for entry in entries:
        if entry.is_dir():
            continue
        member = clean_member(entry.filename)
        table, _, relative = member.partition('/')
        if table not in TABLES:
            continue
        if member.casefold() in seen:
            raise ValueError('素材包内有同名文件 · ' + member)
        seen.add(member.casefold())
        identifier, _, path = relative.partition('/')
        key(identifier, '角色或 Boss 文件夹 ID')
        if not path or stat.S_ISLNK(entry.external_attr >> 16):
            raise ValueError('请在每个条目文件夹内放置实际文件 · ' + member)
        rows.setdefault((table, identifier), {})[path] = entry
    if len(rows) > 25:
        raise ValueError('每个素材包最多 25 个角色或 Boss')
    return rows


class Materials:
    def __init__(self, bundle, entries, document, directory):
        self.bundle = bundle
        self.entries = entries
        self.document = document
        self.directory = directory

    def read(self, path, limit=20 * MIB):
        if path not in self.entries:
            raise ValueError('缺少 ' + path)
        entry = self.entries[path]
        if not 0 < entry.file_size <= limit:
            raise ValueError('文件为空或大于导入限制 · ' + path)
        return self.bundle.read(entry)

    def put(self, path, *, transparent=False, square=False, limit=20*MIB):
        raw = self.read(path,limit)
        meta = {}
        extension = Path(path).suffix
        if extension == '.wav':
            try:
                with wave.open(BytesIO(raw), 'rb') as sound:
                    if (sound.getsampwidth() != 2 or sound.getnchannels() not in (1, 2) or
                            not 8000 <= sound.getframerate() <= 96000 or not 0 < sound.getnframes() <= 12 * sound.getframerate()):
                        raise ValueError('需要最长 12 秒的 16 位 PCM WAV · ' + path)
                    frames = sound.getnframes()
                    if len(sound.readframes(frames)) != frames * sound.getnchannels() * sound.getsampwidth():
                        raise ValueError('音频文件不完整 · ' + path)
            except (wave.Error, EOFError) as error:
                raise ValueError('无法读取 PCM WAV · ' + path) from error
        else:
            image, image_format = load_image(raw)
            alpha = image.getchannel('A')
            if image_format != 'PNG' or alpha.getbbox() is None or transparent and alpha.getextrema()[0] != 0:
                raise ValueError('需要有绘制内容的透明 PNG · ' + path if transparent else '需要非空 PNG · ' + path)
            if square and image.width != image.height:
                raise ValueError('此图要单独准备方形 PNG · ' + path)
            meta = dict(width=image.width, height=image.height)
        digest = sha256(raw).hexdigest()
        asset = 'material-' + digest[:32]
        file = digest + extension
        self.document['assets'].setdefault(asset, dict(name=Path(path).name, file=file, **meta))
        destination = self.directory / 'blobs' / file
        if not destination.is_file():
            destination.write_bytes(raw)
        return asset

    def sequence(self, prefix):
        paths = sorted(path for path in self.entries if path.startswith(prefix + '/') and path.endswith('.png'))
        if not paths:
            raise ValueError('缺少 ' + prefix + '/0001.png 等逐帧图')
        names = [path[len(prefix)+1:] for path in paths]
        if (len(paths) > 180 or not all(re.fullmatch(r'[0-9]{4}\.png', filename) for filename in names)
                or [int(filename[:4]) for filename in names] != list(range(1, len(names) + 1))):
            raise ValueError('帧图请从 0001.png 顺序编号，最多 180 张 · ' + prefix)
        ids = [self.put(path, transparent=True) for path in paths]
        sizes = {(self.document['assets'][asset]['width'], self.document['assets'][asset]['height']) for asset in ids}
        if len(sizes) != 1:
            raise ValueError('同一动作所有帧须使用相同画布 · ' + prefix)
        return ids, sizes.pop()


def authored_motion(materials, setup, table, identifier):
    owner = table + '/' + identifier
    bank = materials.document.setdefault('motion', {})
    motion = bank[owner] = dict(clips={}, slots={}, skills=[])
    if any(path.startswith('parts/') for path in materials.entries):
        family = setup.get('family', 'quadruped' if table == 'bosses' else 'biped')
        if family not in TEMPLATES:
            raise ValueError('timing.json 的 family 可选 biped、quadruped、flight')
        rig = default(family)
        style = setup.get('attackStyle', 'default')
        if style == 'thrust' and family == 'biped':
            # Counter-rotate the wrist's inherited angle so a long weapon leads the thrust.
            for row, angle in zip(rig['actions']['attack']['keys']['weapon'], (0, 55, -105, -84, 0)):
                row['r'] = angle
        elif style != 'default':
            raise ValueError('attackStyle 可填 default；双足分件还可用 thrust 持长兵器直刺')
        pieces = {slot: materials.read('parts/' + slot + '.png', 4 * MIB) for slot, *_ in TEMPLATES[family]}
        studio = SimpleNamespace(draft=materials.directory / 'document.json')
        materialize(studio, materials.document, rig, setup.get('partLayout', 'canvas'), pieces)
        calibrate_parts(materials, rig)
        if 'attackContact' in setup:
            rig = retime_contact(rig, setup['attackContact'])
        if 'followThrough' in setup:
            from studio_follow_through import apply_follow_through
            apply_follow_through(rig, setup['followThrough'])
        if 'partRanges' in setup:
            bind_part_ranges(materials, rig, setup['partRanges'])
        if 'jointMotion' in setup:
            bind_joint_motion(rig, setup['jointMotion'])
        if 'accessories' in setup:
            bind_accessories(materials, rig, setup['accessories'])
        rig.update(clock='authored60', contactClock='receipt-v3', returnToGuard=True)
        for pin in ('strikePin', 'hurtPin'):
            if pin in setup:
                point = setup[pin]
                if (not isinstance(point, dict) or set(point) != {'x', 'y'} or
                        any(type(value) not in (int, float) or not 0 <= value <= 1 for value in point.values())):
                    raise ValueError(pin + ' 须填写原图上范围 0～1 的 x 和 y')
                rig[pin] = point
        motion.update(rig2d=rig, clips=bake(studio, materials.document, rig), slots={kind:'rig2d-' + kind for kind in ACTIONS})
        if 'footwork' in setup:
            bind_grounded_footwork(materials, motion, setup['footwork'])
        return motion
    if 'footwork' in setup:
        raise ValueError('footwork 需要双足或四足分件素材。请准备 parts/，可另配 actions/retreat/ 撤步图')
    if 'followThrough' in setup:
        raise ValueError('followThrough 需要双足或四足分件素材。逐帧素材请直接提供收势图')
    if 'partRanges' in setup:
        raise ValueError('partRanges 需要 parts 分件素材。逐帧方式请把表情画入对应帧图')
    if {'jointMotion', 'accessories'} & setup.keys():
        raise ValueError('jointMotion、accessories 需要 parts 骨架分件及父关节')
    timing = setup.get('frameTicks', {})
    if not isinstance(timing, dict) or set(timing) - set(ACTIONS):
        raise ValueError('frameTicks 只能设置 idle、run、attack、hurt')
    canvas = None
    for action in ACTIONS:
        ids, size = materials.sequence('actions/' + action)
        if canvas is not None and canvas != size:
            raise ValueError('待机、移动、普攻和受击应使用同一画布 · actions/' + action)
        canvas = size
        width, height = canvas
        y = integer(setup.get('soleY', round(height * .87)), 0, height, '脚底基准纵坐标')
        ticks = integer(timing.get(action, 4), 1, 60, '每张显示帧数')
        motion['clips'][action] = dict(frames=[dict(asset=asset, ticks=ticks, pivotX=width//2, pivotY=y) for asset in ids])
        motion['slots'][action] = action
    if 'attackContact' in setup:
        raise ValueError('逐帧模式使用 attackPose 选择普攻接触图。需联动实际结算帧时，请用 parts 分件方式的 attackContact。')
    return motion


def calibrate_parts(materials, rig):
    calibration = 'parts/anchors.json'
    if calibration not in materials.entries:
        return

    def unique(pairs):
        parsed = {}
        for field, value in pairs:
            if field in parsed:
                raise ValueError('parts/anchors.json 含重复字段或分件')
            parsed[field] = value
        return parsed

    coordinates = json.loads(materials.read(calibration, 16384).decode('utf-8-sig'), object_pairs_hook=unique)
    if not isinstance(coordinates, dict) or not coordinates:
        raise ValueError('parts/anchors.json 应按分件 ID 提供校准坐标')
    parts = {part['id']: part for part in rig['parts']}
    fields = {'x', 'y', 'px', 'py', 'z'}
    for slot, values in coordinates.items():
        if slot not in parts:
            raise ValueError('parts/anchors.json 引用了不属于当前体型的分件 · ' + slot)
        if not isinstance(values, dict) or not values or set(values) - fields:
            raise ValueError('分件校准仅接受 x、y、px、py、z · ' + slot)
        for field, value in values.items():
            parts[slot][field] = integer(value, -640, 640, '分件 ' + slot + ' 的 ' + field)


def bind_part_ranges(materials, rig, source):
    """Bind timed art to existing joints after calibration and attack retiming."""
    if not isinstance(source, list) or not 1 <= len(source) <= 40:
        raise ValueError('partRanges 须提供 1–40 个分件换图区间')
    parts = {part['id']: part for part in rig['parts']}
    required = {'part', 'action', 'start', 'end', 'image'}
    tracks = {}
    for row in source:
        if not isinstance(row,dict) or not required <= set(row) or set(row) - required - {'pivot'}:
            raise ValueError('分件换图须填写 action、part、start、end、image，可选 pivot')
        action, slot = row['action'], row['part']
        if not isinstance(action,str) or not isinstance(slot,str) or action not in rig['actions'] or slot not in parts:
            raise ValueError('分件换图必须引用当前体型的分件和有效动作')
        motion = rig['actions'][action]
        start = integer(row['start'],0,motion['duration']-1,'换图起始帧')
        end = integer(row['end'],start+1,motion['duration'],'恢复原图的帧')
        part = parts[slot]
        image = key(row['image'],'换图素材名')
        asset = materials.put(f'parts/variants/{image}.png',transparent=True,limit=4*MIB)
        dimensions = materials.document['assets']
        current, original = dimensions[asset], dimensions[part['asset']]
        if 'pivot' in row:
            pivot = row['pivot']
            if not isinstance(pivot,list) or len(pivot)!=2:
                raise ValueError('分件换图 pivot 请填写 PNG 内的两个像素坐标')
            pivot = [integer(value,-1024,1024,'换图轴心') for value in pivot]
        else:
            if any(current[axis]!=original[axis] for axis in ('width','height')):
                raise ValueError('换图尺寸与基础分件不同，请提供 pivot 校准轴心 · '+image)
            pivot = [part['px'],part['py']]
        tracks.setdefault((action,slot),[]).append(dict(start=start,end=end,asset=asset,pivot=pivot))
    for (action,slot), windows in tracks.items():
        windows.sort(key=lambda row:row['start'])
        if any(left['end']>right['start'] for left,right in zip(windows,windows[1:])):
            raise ValueError('同一动作内同一分件的换图区间不能重叠 · '+action+' / '+slot)
        rig['actions'][action].setdefault('ranges',{})[slot] = windows


def authored_ub_times(frames, contact, hit, duration):
    """Stretch authored frame times onto the UB with an exact contact boundary."""
    starts = []
    total = 0
    for frame in frames:
        starts.append(total)
        total += frame['ticks']

    def fit_segment(values, source_start, source_end, target_start, target_end):
        if len(values)>target_end-target_start:
            raise ValueError('UB 时长不足以逐一显示分件时间点，请延长对应段落')
        placed = []
        for index, tick in enumerate(values):
            projected = target_start + (tick-source_start)*(target_end-target_start)//(source_end-source_start)
            earliest = placed[-1]+1 if placed else target_start
            latest = target_end - (len(values)-index)
            placed.append(min(max(projected, earliest), latest))
        return placed

    before = [tick for tick in starts if tick<contact]
    after = [tick for tick in starts if tick>=contact]
    return [*fit_segment(before,0,contact,0,hit), *fit_segment(after,contact,total,hit,duration)]


def bind_grounded_footwork(materials, motion, source):
    from studio_footwork import BEATS

    rig = motion['rig2d']
    if rig['family'] == 'flight':
        raise ValueError('footwork 地面步法仅适用于双足或四足分件，飞行体型请保留自身悬停动作')
    options = {'preset': source} if isinstance(source, str) else source
    fields = {'preset', 'advance', 'retreat', 'retreatFrameTicks'}
    if not isinstance(options, dict) or set(options) - fields or options.get('preset') != 'grounded':
        raise ValueError('footwork 可填 grounded，或填写带 preset: grounded、advance、retreat、retreatFrameTicks 的配置')

    path = {direction: options.get(direction, [dict(at=at, travel=travel) for at, travel in points])
            for direction, points in BEATS.items()}
    retreat = 'footwork-retreat'
    path['retreatClip'] = retreat
    clips = motion['clips']
    slots = motion['slots']
    custom = any(path.startswith('actions/retreat/') for path in materials.entries)
    if custom:
        frames, size = materials.sequence('actions/retreat')
        if size != (SIZE, SIZE):
            raise ValueError('撤步原画需使用 320×320 透明画布，并沿用分件模板的脚底基准')
        ticks = integer(options.get('retreatFrameTicks', 4), 1, 60, '撤步每张显示的帧数')
        clips[retreat] = dict(frames=[dict(asset=asset, ticks=ticks, pivotX=FOOT[0], pivotY=FOOT[1]) for asset in frames])
    else:
        if 'retreatFrameTicks' in options:
            raise ValueError('设置 retreatFrameTicks 时请提供 actions/retreat/ 的撤步原画')
        # Reuse the approach poses in reverse while the sprite keeps facing the target.
        clips[retreat] = dict(frames=[dict(frame) for frame in reversed(clips[slots['run']]['frames'])])
    validate_footwork(path, clips, slots)
    rig['footwork'] = path


def stage_part_ub(scene, cast, rig, setup, hit):
    opening = setup.get('ubOpening', 'portrait')
    if opening not in {'portrait', 'puppet'}:
        raise ValueError('ubOpening 可填 portrait（立绘）或 puppet（战斗小人近景）')
    tracks = {track['id']: track for track in scene['tracks']}
    camera = tracks['camera']['clips'][0]
    if opening == 'puppet':
        scene['tracks'].remove(tracks['portrait'])
        camera['keys'][:1] = [dict(at=0, x=600, y=208, scale=100),
                             dict(at=12, x=470, y=210, scale=143, ease='smooth'),
                             dict(at=24, x=515, y=217, scale=114, ease='smooth')]
    target = setup.get('ubTarget')
    if target is None:
        return
    if not isinstance(target, dict) or set(target) != {'x', 'y'}:
        raise ValueError('ubTarget 请填写演出内接触点 x 和 y')
    x = integer(target['x'], 400, 1100, 'UB 接触点横坐标')
    y = integer(target['y'], 100, 440, 'UB 接触点纵坐标')
    impact = tracks['impact']['clips'][0]['keys'][0]
    impact.update(x=x, y=y, scale=55)
    if rig['family'] == 'flight':
        # An aerial ranged move gets a separate editable travelling cue, ending at the actual strike.
        flight_start = hit - 18
        scene['tracks'].insert(scene['tracks'].index(tracks['impact']), dict(
            id='flight-travel', kind='effect', label='飞行弹道', clips=[dict(
                id='flight-bolt', start=flight_start, end=hit+1, program='trail', keys=[
                    dict(at=0, x=576, y=240, scale=34, strength=100, angle=-7),
                    dict(at=18, x=x, y=y, scale=45, strength=100, angle=-7, ease='linear')])]))
        return
    contact = rig.get('strikePin')
    if contact is None:
        raise ValueError('分件近战设置 ubTarget 时须提供接触图上的 strikePin')
    strike = next(row for row in cast['keys'] if row['at'] == hit)
    size = 250 * strike['scale'] / 100
    strike.update(x=round(x-(contact['x']-.5)*size), y=round(y+(1-contact['y'])*size))
    gap = min(8, (scene['duration']-hit)//3)
    cast['keys'].insert(2, dict(strike, at=hit+gap, ease='hold'))


def actor_bundle(materials, table, identifier):
    doc = materials.document
    setup = (json.loads(materials.read('timing.json', 192*1024).decode('utf-8-sig'))
             if 'timing.json' in materials.entries else {})
    if not isinstance(setup, dict):
        raise ValueError('timing.json 应是一个配置对象')
    title = (materials.read('name.txt', 512).decode('utf-8-sig').strip()
             if 'name.txt' in materials.entries else identifier)
    actor, recipe = articulation(table, dict(design(table, ''), name=name(title, '名称')), identifier)
    motion = authored_motion(materials, setup, table, identifier)
    for field in ('portrait', 'icon', *(('skill_icon',) if table == 'characters' else ())):
        actor[field] = materials.put(f'art/{field}.png', transparent=field=='portrait', square=field!='portrait')
    frames = motion['clips'][motion['slots']['attack']]['frames']
    attack_pose = None
    if 'rig2d' in motion:
        contact = motion['rig2d']['contact']
        cursor = 0
        for attack_pose, attack in enumerate(frames, 1):
            cursor += attack['ticks']
            if cursor > contact:
                break
    else:
        attack = frames[integer(setup.get('attackPose', len(frames)//2+1), 1, len(frames), '普攻接触图编号')-1]
    idle = motion['clips'][motion['slots']['idle']]['frames'][0]['asset']
    if table == 'characters':
        actor.update(idle=idle, attack=attack['asset'])
    else:
        actor['art'] = materials.put('art/art.png', transparent=True) if 'art/art.png' in materials.entries else idle
        actor['rules'] = []
    doc[table].append(actor)

    from_parts = setup.get('ubFromParts', False)
    if type(from_parts) is not bool:
        raise ValueError('ubFromParts 应填写 true 或 false')
    if from_parts:
        if attack_pose is None:
            raise ValueError('使用分件动作建立 UB 时，需要提供 parts 中的骨架分件')
        if 'ubHitPose' in setup or any(path.startswith('ub/caster/') for path in materials.entries):
            raise ValueError('请在分件生成 UB 和专用 UB 原画中选择一种。分件方式沿用骨架接触图')
        caster = [frame['asset'] for frame in frames]
        hit_pose = attack_pose
    else:
        caster, _ = materials.sequence('ub/caster')
        hit_pose = setup.get('ubHitPose')
    kit = dict(caster=caster, sound=materials.put('ub/hit.wav'))
    for field, path in (('portrait','ub/portrait.png'), ('background','ub/background.png'), ('effect','ub/hit-effect.png')):
        if path in materials.entries:
            kit[field] = materials.put(path, transparent=field!='background')
    duration = integer(setup.get('ubDuration', 144), 48, 600, 'UB 总帧数')
    hit = integer(setup.get('ubHitFrame', duration//2), 25, duration-12, 'UB 命中帧')
    fired = recipe['ub']
    fired.update(title=setup.get('ubTitle', '专属奥义'), duration=duration, kitAssets=kit,
                 events=[dict(frame=hit, kind='damage', target='front', value=150, linked=True)])
    if table == 'bosses':
        fired.update(trigger='hp', at=50)
    compile_ub(doc, table, actor, fired, None)
    scene = motion['ub_sequences'][UB]
    scene['cinema'] = dict(clock='authored60', openingEnd=24, closingStart=hit+8, returnAt=duration-1,
                           facing='caster-side', showHits=True, hideStudy=True, summary='total')
    if hit_pose is not None:
        # Keep the nominated painted contact pose on the same logical beat as the receipt.
        index = integer(hit_pose, 2, len(caster), 'UB 接触图编号') - 1
        if from_parts and (motion['rig2d']['actions']['attack'].get('ranges') or
                           motion['rig2d'].get('jointMotion', {}).get('attack') or
                           any('attack' in layer['motion'] for layer in motion['rig2d'].get('accessoryLayers', []))):
            times = authored_ub_times(frames,motion['rig2d']['contact'],hit,duration)
        else:
            times = [i * hit // index for i in range(index)] + [
                hit + (i - index) * (duration - hit) // (len(caster) - index) for i in range(index, len(caster))]
        if len(set(times)) != len(times):
            raise ValueError('UB 接触点前后放不下这些帧，请减少图片或增加时长')
        cast = next(clip for track in scene['tracks']
                    for clip in track['clips'] if clip['id'] == 'cast-action')
        cast['images'] = [dict(at=at, asset=asset) for at, asset in zip(times, caster)]
        motion['clips'][UB]['frames'] = [dict(asset=asset, ticks=end-at)
                                       for asset, at, end in zip(caster, times, times[1:] + [duration])]
        if from_parts:
            stage_part_ub(scene, cast, motion['rig2d'], setup, hit)


def compile_bundle(bundle, destination):
    """Produce a standard draft ZIP and per-actor errors for its import preflight."""
    rows = source_rows(bundle)
    if not rows:
        raise ValueError('素材 ZIP 顶层应有 characters/ 或 bosses/，其下每个文件夹对应一个条目')
    errors, normalized = [], initial()
    with TemporaryDirectory(dir=Path(destination).parent, prefix='materials-') as temp:
        directory = Path(temp)
        (directory / 'blobs').mkdir()
        for (table, identifier), entries in rows.items():
            doc = initial()
            try:
                actor_bundle(Materials(bundle, entries, doc, directory), table, identifier)
                validate(doc, directory, hashes=True)
            except (ValueError, OSError, RuntimeError, KeyError, TypeError) as error:
                owner = table + '/' + identifier
                errors.append(dict(id='draft:' + owner, owner=owner, name=identifier, message=str(error)))
                continue
            normalized[table].extend(doc[table])
            normalized.setdefault('motion', {}).update(doc['motion'])
            normalized['assets'].update(doc['assets'])
        used = {asset['file'] for asset in normalized['assets'].values()}
        with ZipFile(destination, 'w') as output:
            output.writestr('document.json', json.dumps(normalized, ensure_ascii=False))
            for filename in sorted(used):
                output.write(directory / 'blobs' / filename, 'blobs/' + filename)
    return errors
