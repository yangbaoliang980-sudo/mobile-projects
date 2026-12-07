"""Push the camera through an existing performance while retaining its artwork."""
from content_runtime import key
from studio_cinema_closeup import plan
from studio_reliable import revision
from ub_sequence import events_at_frames

TRACK = 'workbench-art-continuity'
LABEL = '同材质近景接续'


def clips_in(scene, track, kind):
    return {clip['id']: clip for row in scene['tracks'] if row['id'] == track and row['kind'] == kind
            for clip in row['clips']}


def actor_art(scene, actor, start, end):
    clips = [clip for clip in clips_in(scene, actor, 'actor').values()
             if clip['start'] <= end and clip['end'] > start and not clip.get('muted')]
    if not clips or clips[0]['start'] > start or clips[-1]['end'] <= end or any(
            left['end'] != right['start'] for left, right in zip(clips, clips[1:])):
        raise ValueError('从推近到回场须由同一演员轨连续覆盖。请先在演员原画补齐空档')
    if all(clip.get('parts') for clip in clips):
        def skeleton(clip):
            return [(part['id'], part.get('parent'), part.get('z'), part.get('pivotX'), part.get('pivotY'))
                    for part in clip['parts']]
        if any(skeleton(clip) != skeleton(clips[0]) for clip in clips[1:]):
            raise ValueError('此区间内切换了骨架或关节轴心，请在演员原画对齐后再接续')
        return 'parts', [clip['id'] for clip in clips]
    if len(clips) == 1 and clips[0].get('images'):
        return 'images', [clips[0]['id']]
    raise ValueError('请选择连续的分件演出或同一段逐帧原画')


def old_visual(scene, field, value, start, end):
    if not value:
        return None
    identifier = key(value, '待收起的旧画面片段')
    category = 'portrait' if field == 'portrait' else 'background'
    for track in scene['tracks']:
        for clip in clips_in(scene, track['id'], category).values():
            if clip['id'] == identifier and clip['start'] <= end and clip['end'] > start:
                if field == 'backdrop' and clip.get('program') != 'native-dark':
                    raise ValueError('只能收起独立暗场，保留当前战场背景')
                return clip
    raise ValueError('旧切入画面不在当前接续区间，请重新选择')


def plan_art_match(scene, body):
    """Use the active actor art across close-up and return, with exact visual rollback."""
    before = events_at_frames(scene)
    report, adjusted = plan(scene, body, track_id=TRACK, track_label=LABEL)
    original = clips_in(scene, TRACK, 'camera')
    if body.get('remove'):
        for item in original[body['remove']].get('shelved', ()):
            restored = next((clip for track in adjusted['tracks'] for clip in track['clips'] if clip['id'] == item['id']), None)
            if restored is None:
                continue
            if item['muted'] is None:
                restored.pop('muted', None)
            else:
                restored['muted'] = item['muted']
    else:
        start, _, end = report['window']
        actor = key(body.get('actor'), '取景对象轨道')
        mode, source = actor_art(scene, actor, start, end)
        identifier = f'{TRACK}-{start}-{end}'
        if identifier in original:
            raise ValueError('这段同材质接续已应用，请先撤回再调整')
        camera = clips_in(adjusted, TRACK, 'camera')[identifier]
        used = {item['id'] for prior in original.values() for item in prior.get('shelved', ())}
        shelved = []
        for field in ('portrait', 'backdrop'):
            clip = old_visual(adjusted, field, body.get(field), start, end)
            if clip:
                if clip['id'] in used:
                    raise ValueError('这段旧画面已由另一个接续模板管理')
                shelved.append(dict(id=clip['id'], muted=clip.get('muted')))
                clip['muted'] = True
        camera['shelved'] = shelved
        report.update(artMode=mode, actorClips=source, shelved=[item['id'] for item in shelved])
    if events_at_frames(adjusted) != before:
        raise ValueError('接续改动触碰了已绑定的实战事件')
    report['token'] = revision(adjusted)
    return report, adjusted
