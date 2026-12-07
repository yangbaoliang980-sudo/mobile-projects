"""Create a standing loop with fixed boots, breathing and continuous two-hand grip."""

from copy import deepcopy
from math import cos, hypot, pi, radians

from content_runtime import integer
from rig2d_precision import pack
from rig2d_rules import FOOT, SIZE, geometry, validate
from studio_hurt_template import BOOTS, HANDS, LIMBS, REST, fit, rotate
from studio_retreat_match import battle_preview
from studio_reliable import revision
from studio_rig2d import encode, put, render_pose
from studio_ub_turn_body import local


DEFAULTS = {"breath": 4, "weight": 2, "shoulder": 2}
BOUNDS = {"breath": (1, 6), "weight": (0, 4), "shoulder": (0, 4)}


def distance(a, b):
    return hypot(a[0] - b[0], a[1] - b[1])


def design(origin, settings):
    rig = deepcopy(origin)
    idle = rig["actions"]["idle"]
    duration = idle["duration"]
    if duration < 24:
        raise ValueError("待机循环至少需要 24 帧")
    if any(idle.get(key) for key in ("canvasKeys", "canvasVacated", "canvasSpans", "canvasContacts")):
        raise ValueError("当前待机含有已编辑的姿势关键帧。请从原版另存一个待机制作稿再试")
    guard = {k: (*value, 1.) for k, value in geometry(origin, "idle", 0).items()}
    body = guard["body"]
    grip = guard["near-hand"]
    shift = idle["groupPoseOffsets"] = {}
    idle.pop("canvasSubpixels", None)
    idle["keys"] = {}
    strain = 0.
    for tick in range(duration):
        phase = tick / (duration - 1)
        inhale = (1 - cos(2 * pi * phase)) / 2
        load = (1 - cos(4 * pi * phase)) / 2
        tilt = radians(-settings["shoulder"] * inhale)
        delta = (settings["weight"] * load, -settings["breath"] * inhale)
        pose = dict(guard, body=rotate(body, body, tilt, delta))
        pose["head"] = rotate(body, guard["head"], .25 * tilt, (.45 * delta[0], .72 * delta[1]))
        for name in HANDS:
            pose[name] = rotate(grip, guard[name], .45 * tilt, (.55 * delta[0], .63 * delta[1]))
        for upper, distal in LIMBS:
            desired = rotate(body, guard[upper], tilt, delta)
            pose[upper], error = fit(guard[upper], guard[distal], desired, pose[distal])
            strain = max(strain, error)
        for part in rig["parts"]:
            name = part["id"]
            point = local(pose[name], pose.get(part["parent"], REST))
            shift.setdefault(name, {})[str(tick)] = [
                round(point["angle"], 7), round(point["x"] - part["x"], 7),
                round(point["y"] - part["y"], 7),
            ]
    pack(idle)
    if strain > 9:
        raise ValueError("呼吸或换重的幅度让手肘或膝盖拉得过远。请调低幅度")
    return rig, guard, strain


def build(studio, document, motion, request):
    original = motion.get("rig2d", {})
    if original.get("family") != "biped" or not motion.get("slots", {}).get("idle"):
        raise ValueError("需要已有的双足分件骨架和待机图")
    if not isinstance(request.get("template"), dict):
        raise ValueError("请选择待机模板参数")
    validate(original, document["assets"])
    settings = {k: integer(request["template"].get(k, DEFAULTS[k]), *limits, k)
                for k, limits in BOUNDS.items()}
    rig, guard, strain = design(original, settings)
    validate(rig, document["assets"])
    duration = rig["actions"]["idle"]["duration"]
    foot_drift = 0.
    previous_drift = 0.
    grip_drift = 0.
    for at in range(duration):
        before, after = (geometry(r, "idle", at) for r in (original, rig))
        for boot in BOOTS:
            previous_drift = max(previous_drift, distance(before[boot], guard[boot]))
            foot_drift = max(foot_drift, distance(after[boot], guard[boot]))
            if abs(after[boot][2] - guard[boot][2]) > .00001:
                raise ValueError("脚掌偏离原本着地的转角")
        for hand in HANDS[:2]:
            grip_drift = max(grip_drift, abs(distance(after[hand], after["weapon"]) -
                                            distance(guard[hand], guard["weapon"])))
    if max(foot_drift, grip_drift) > .00001:
        raise ValueError("待机草稿使脚掌或武器握点移动，请检查分件绑定")
    props = dict(template=settings, count=duration, footDrift=round(foot_drift, 5),
                 oldFootDrift=round(previous_drift, 3), gripDrift=round(grip_drift, 5),
                 strain=round(strain, 3))
    slot = motion["slots"]["idle"]
    former = motion["clips"][slot]
    approved = former["frames"][0]
    image = document["assets"][approved["asset"]]
    if (image["width"], image["height"], approved.get("pivotX"), approved.get("pivotY")) != (SIZE, SIZE, *FOOT):
        raise ValueError("请先把已确认的待机姿势校准到分件骨架的同尺寸画布和脚底轴心")
    token = revision(dict(rig=original, current=former, template=settings))
    if not request.get("confirm"):
        frames = []
        for at in (0, duration // 4, duration // 2, (duration - 1) * 3 // 4, duration - 1):
            versions = [battle_preview(render_pose(studio, document, r, "idle", at)[0], FOOT)
                        for r in (original, rig)]
            frames.append(dict(frame=at, before=versions[0], after=versions[1]))
        return dict(props, token=token, frames=frames)
    if request.get("token") != token:
        raise ValueError("请先核对当前制作稿的待机前后对照")
    approved = dict(approved, ticks=1)
    frames = [approved]
    for at in range(1, duration - 1):
        sprite = render_pose(studio, document, rig, "idle", at)[0]
        asset = put(studio, document, f"双脚着地待机 F{at}.png", encode(sprite), sprite.size)
        frames.append(dict(asset=asset, ticks=1, pivotX=FOOT[0], pivotY=FOOT[1]))
    frames.append(approved.copy())
    motion["clips"][slot] = dict(former, frames=frames)
    motion["rig2d"] = rig
    return props
