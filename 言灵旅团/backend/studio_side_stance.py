"""Full-body side combat template for human and quadruped workbench drafts."""

from rig2d_rules import ACTIONS, FOOT, default

LOCOMOTION = (
    "错脚待机", "肩胯微移，支撑足不动", "回到待机",
    "迈第一步", "前足着地", "后足跟进", "换承重足", "迈第二步",
    "收步回防", "对敌受击", "支撑足稳住", "回到待机",
)
EXPOSURES = {
    "idle": ((0, 0), (24, 1), (56, 2)),
    "run": ((0, 3), (5, 4), (10, 5), (16, 6), (22, 7), (29, 8)),
    "hurt": ((0, 9), (5, 10), (10, 11)),
}

# Local joint offsets relative to the existing parent hierarchy.
STANCE = {
    "biped": {
        "body": (-3, 0), "far-arm": (6, -2), "near-arm": (7, 0),
        "far-thigh": (-8, 1), "near-thigh": (9, 0),
        "far-shin": (-9, 0), "near-shin": (9, 0),
        "near-hand": (7, -5), "weapon": (6, -10),
    },
    "quadruped": {
        "body": (-2, 0), "head": (12, -4), "tail": (-12, -2),
        "far-arm": (3, 0), "near-arm": (9, 0),
        "far-thigh": (-11, 0), "near-thigh": (-6, 1),
        "far-shin": (-5, 0), "near-shin": (-4, 0),
        "near-hand": (6, 0), "far-hand": (4, 0),
    },
}
ATTACK = {
    "biped": {
        "body": ((-10, -10, 3), (14, 15, -7)),
        "head": ((5, -2, 0), (-10, 2, 0)),
        "far-thigh": ((-10, -6, 2), (28, -8, 0)),
        "near-thigh": ((8, 4, 2), (-32, 9, 1)),
        "near-arm": ((-39, -6, -4), (-55, 11, -9)),
        "near-hand": ((24, -5, 0), (20, 8, -5)),
        "far-arm": ((-18, -8, 0), (-45, 10, -5)),
        "weapon": ((12, -2, 0), (7, 8, 0)),
    },
    "quadruped": {
        "body": ((-7, -13, 5), (7, 15, -2)),
        "head": ((-18, -4, -6), (-6, 18, -5)),
        "near-arm": ((-14, -1, 0), (-18, 9, 6)),
        "near-hand": ((8, 0, 0), (16, 1, 0)),
        "near-thigh": ((-10, -7, 0), (19, -6, 2)),
        "far-thigh": ((12, -2, 0), (17, -1, 0)),
        "tail": ((-9, -5, 1), (13, -5, 0)),
    },
}


def side_rig(family):
    rig = default(family)
    rig["returnToGuard"] = True
    for part in rig["parts"]:
        dx, dy = STANCE[family].get(part["id"], (0, 0))
        part["x"] += dx
        part["y"] += dy
    for slot, (load, hit) in ATTACK[family].items():
        for frame in rig["actions"]["attack"]["keys"][slot]:
            at = frame["at"]
            values = load if at == 12 else hit if at == 25 else tuple(round(n * .65) for n in hit) if at == 31 else (0, 0, 0)
            frame.update(zip(("r", "dx", "dy"), values))
    return rig


def put_locomotion(motion, cards):
    if len(cards) != len(LOCOMOTION) or any(not row.get("approved") or row.get("touchesCell") for row in cards):
        raise ValueError("请逐格确认 12 张侧身全身图，贴边的图先单项替换")
    for action, shots in EXPOSURES.items():
        boundaries = [frame for frame, _ in shots] + [ACTIONS[action]]
        frames = [
            dict(asset=cards[slot]["asset"], ticks=boundaries[i + 1] - at, pivotX=FOOT[0], pivotY=FOOT[1])
            for i, (at, slot) in enumerate(shots)
        ]
        clip_id = "side-" + action
        motion["clips"][clip_id] = dict(frames=frames)
        motion.setdefault("slots", {})[action] = clip_id
    overrides = motion.setdefault("cinemaActionOverrides", [])
    overrides.extend(action for action in EXPOSURES if action not in overrides)
