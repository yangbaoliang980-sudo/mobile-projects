"""Add delayed head and tail motion without changing a grounded actor's contact pose."""
from content_runtime import integer
from rig2d_rules import interpolate


# Each offset rotates and displaces a non-contact part in the parent coordinate
# system. Fractions are relative to the recovery window, including the last key.
SOFT = {
    'biped': {
        'attack': {'head': ((.24, 10, 2, 1), (.57, -7, -1, -2), (.81, 2, 0, 0))},
        'hurt': {'head': ((.23, -8, -2, 1), (.58, 6, 1, -1), (.81, -2, 0, 0))},
    },
    'quadruped': {
        'attack': {'head': ((.24, 8, 1, 3), (.57, -5, 0, -2), (.81, 2, 0, 0)),
                   'tail': ((.36, 22, 0, 1), (.65, -13, 0, -2), (.86, 4, 0, 0))},
        'hurt': {'head': ((.25, -7, -2, 1), (.59, 5, 0, -2), (.82, -2, 0, 0)),
                 'tail': ((.38, -19, 0, 2), (.67, 11, 1, -2), (.87, -3, 0, 0))},
    },
}
CHANNELS = ('r', 'dx', 'dy')


def frame(at, offsets):
    return dict(at=at, **{field: round(value) for field, value in zip(CHANNELS, offsets)})


def recovery_keys(base, curve, start, end, strength):
    # Generated contact and hurt F4 are already canonical rig keys. Preserving
    # that prefix ensures exact contact pose and anticipation on the shipped rig.
    if not any(key['at'] == start for key in base):
        raise ValueError('收势跟随需要原动作的命中或受击关键帧')
    deltas = [frame(start, (0, 0, 0))]
    for ratio, *values in curve:
        tick = start+round((end-start)*ratio)
        if deltas[-1]['at'] < tick < end:
            deltas.append(frame(tick, (value*strength for value in values)))
    deltas.append(frame(end, (0, 0, 0)))
    times = {key['at'] for key in [*base, *deltas] if key['at'] > start}
    return [key for key in base if key['at'] <= start] + [
        frame(tick, (value+offset for value, offset in zip(interpolate(base,tick),interpolate(deltas,tick))))
        for tick in sorted(times)
    ]


def apply_follow_through(rig, source):
    options = {'preset':source} if isinstance(source, str) else source
    if not isinstance(options,dict) or set(options)-{'preset','amount'} or options.get('preset')!='soft':
        raise ValueError('followThrough 可填 soft，或填写 preset 为 soft 和 amount 强度的对象')
    curves = SOFT.get(rig['family'])
    if curves is None:
        raise ValueError('soft 收势跟随适用于双足与四足分件')
    amount = integer(options.get('amount',100),25,150,'收势跟随强度百分比')
    starts = {'attack':rig['contact'], 'hurt':4}
    for action, tracks in curves.items():
        row = rig['actions'][action]
        for part, curve in tracks.items():
            row['keys'][part] = recovery_keys(row['keys'][part],curve,starts[action],row['duration']-1,amount/100)
    attack_end = rig['actions']['attack']['duration']-1
    preview_frame = 2 * round((starts['attack'] + (attack_end-starts['attack'])*.4)/2)
    rig['followThrough'] = dict(preset='soft',amount=amount,parts=list(curves['attack']),starts=starts,
                                previewFrame=preview_frame)
