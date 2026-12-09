"""Replace the art on an existing actor's head layers without retiming its poses."""
from base64 import b64decode, b64encode
from copy import deepcopy
from functools import lru_cache
from hashlib import sha256
from io import BytesIO

from PIL import Image

from rig2d_rules import SIZE
from studio_cinema_gizmo import update_derived
from studio_field_link import DEFAULTS, TRACK, idle_bones, project_clip, pullback_profile
from studio_field_proportions import project, remap
from studio_ready_turn import frames_by_tick
from studio_reliable import revision
from studio_rig2d import draw_pose_layer, encode, pose_layers, put
from ub_sequence import events_at_frames

LABELS = {"ready": "侧身", "blink": "眨眼", "camera": "转脸", "effort": "发力"}
VIEWS = {"head-base": "ready", "look-steady": "ready", "look-middle": "ready", "look-camera": "camera",
         "look-return": "camera", "look-effort": "effort"}
ACTIONS = ("idle", "run", "attack", "hurt")


def footprint(image):
    box = image.getchannel("A").point(lambda value: 255 if value >= 64 else 0).getbbox()
    if not box:
        raise ValueError("四格表情的每格都应有完整的透明头部分件")
    return box


def decode_atlas(raw):
    with Image.open(BytesIO(raw), formats=("PNG",)) as original:
        if not (200 <= original.width <= 4096 and 200 <= original.height <= 4096):
            raise ValueError("四格表情 PNG 的宽和高须在 200 至 4096 像素之间")
        image = original.convert("RGBA")
    cells = {}
    for index, label in enumerate(LABELS):
        x, y = index % 2, index // 2
        cell = image.crop((x * image.width // 2, y * image.height // 2,
                           (x + 1) * image.width // 2, (y + 1) * image.height // 2))
        left, top, right, bottom = footprint(cell)
        if min(left, top, cell.width - right, cell.height - bottom) < 4:
            raise ValueError(f"{LABELS[label]}跨过格线，请在四格周围各留 4 像素透明边")
        cells[label] = cell.crop((left, top, right, bottom))
    return cells


def fit(source, current):
    left, top, right, bottom = footprint(current)
    result = Image.new("RGBA", current.size)
    result.paste(source.resize((right - left, bottom - top), Image.Resampling.LANCZOS), (left, top))
    return result


def composite(rig, action, at, load, replacements):
    layers = pose_layers(rig, action, at)
    if rig.get("fieldProportions"):
        layers = project(layers, {key: value / 100 for key, value in rig["fieldProportions"].items()})
    plate = Image.new("RGBA", (SIZE, SIZE))
    for part in layers:
        asset = part["asset"]
        if asset:
            texture = replacements.get(asset)
            plate.alpha_composite(draw_pose_layer(texture if texture is not None else load(asset), part))
    return plate


def action_sources(rig, action, clip, load):
    end = rig["actions"][action]["duration"]
    locked = set(rig.get("strideConnection", {}).get("locked", [])) if action == "run" else set()
    fallback = lru_cache(maxsize=None)(lambda at: composite(rig, action, at, load, {}).tobytes())
    at = 0
    for row in clip["frames"]:
        reference = load(row["asset"]).tobytes()
        pose = next((t for t in [at, *sorted(locked - {at})] if at <= t < end and fallback(t) == reference), None)
        if pose is None:
            raise ValueError(f"{action} F{at} 的原画与骨架不同。请先将这一帧重新关联到可编辑的分件")
        yield row, at, pose
        at += row["ticks"]
    if at != end:
        raise ValueError(f"{action} 的素材时长与骨架不同")


def update_action_assets(state, mapping):
    skins = state.get("skins", {})
    if skins.get("head") in mapping:
        skins["head"] = mapping[skins["head"]]
    samples = (*state.get("ranges", {}).get("head", ()), *state.get("canvasLayers", {}).get("head", {}).values())
    for row in samples:
        if row["asset"] in mapping:
            row["asset"] = mapping[row["asset"]]


def apply(local, document, motion, request, *, owner):
    rig = motion.get("rig2d", {})
    slots, clips = motion.get("slots", {}), motion.get("clips", {})
    head = next((part for part in rig.get("parts", ()) if part["id"] == "head"), None)
    if rig.get("family") != "biped" or not head or any(
        slots.get(action) not in clips or action not in rig["actions"] for action in ACTIONS
    ):
        raise ValueError("请先绑定双足角色的头部、待机、移动、普攻和受击")

    raw = b64decode(request["image"], validate=True)
    if len(raw) > 20 * 1024 * 1024:
        raise ValueError("四格表情 PNG 最大 20 MiB")
    cells = decode_atlas(raw)
    roles = {head["asset"]: "ready"}
    for action, state in rig["actions"].items():
        if state.get("skins", {}).get("head"):
            roles.setdefault(state["skins"]["head"], "ready")
        for row in state.get("ranges", {}).get("head", ()):
            roles[row["asset"]] = "blink" if row.get("faceRole") == "blink" else "effort" if action == "hurt" else "ready"
        for row in state.get("canvasLayers", {}).get("head", {}).values():
            roles.setdefault(row["asset"], "effort" if action == "hurt" else "ready")
    scenes = []
    for slot, scene in motion.get("ub_sequences", {}).items():
        caster = next((track for track in scene["tracks"] if track.get("binding", {}).get("role") == "caster"), None)
        parts = [part for clip in (caster["clips"] if caster else ()) for part in clip.get("parts", ())
                 if part.get("asset") and (part["id"] == "head" or part["id"] in VIEWS)]
        for part in parts:
            roles.setdefault(part["asset"], VIEWS.get(part["id"], "ready"))
        if parts:
            scenes.append((slot, scene, caster, parts))

    @lru_cache(maxsize=128)
    def load(asset):
        with Image.open(local.draft.parent / "blobs" / document["assets"][asset]["file"]) as source:
            return source.convert("RGBA")

    replacements = {asset: fit(cells[role], load(asset)) for asset, role in roles.items()}
    token = revision(dict(input=sha256(raw).hexdigest(), rig=rig, clips={a: clips[slots[a]] for a in ACTIONS},
                          retreat=motion.get("footworkReturn"), scenes=motion.get("ub_sequences", {})))
    result = dict(token=token, actions={a: len(clips[slots[a]]["frames"]) for a in ACTIONS},
                  scenes=[slot for slot, *_ in scenes])
    retreat = motion.get("footworkReturn")
    retreat_id = rig.get("footwork", {}).get("retreatClip")
    if retreat_id in clips and not retreat:
        raise ValueError("后撤片段还没有分件记录。请先在「撤步接续」绑定它的关节后再更换表情")
    if retreat:
        if retreat_id not in clips:
            raise ValueError("已保存的撤步缺少实际播放片段")
        result["actions"]["retreat"] = len(clips[retreat_id]["frames"])
    if not request.get("confirm"):
        samples = []
        for action, at in (("idle", 0), ("run", 0), ("attack", rig["contact"]), ("hurt", 0)):
            old = load(frames_by_tick(clips[slots[action]])[at]["asset"])
            new = composite(rig, action, at, load, replacements)
            samples.append(dict(action=action, frame=at, before=b64encode(encode(old)).decode("ascii"),
                                after=b64encode(encode(new)).decode("ascii")))
        return dict(result, samples=samples)
    if request.get("token") != token:
        raise ValueError("表情候选或动作已更新，请先重新预览")

    def store(image, label):
        return put(local, document, label + ".png", encode(image), image.size)

    mapping = {asset: store(img, "头部表情 · " + LABELS[roles[asset]]) for asset, img in replacements.items()}
    pending = {}
    for action in ACTIONS:
        clip = clips[slots[action]]
        pending[slots[action]] = [
            dict(row, asset=store(composite(rig, action, pose, load, replacements), f"头部分件 · {action} F{at:03d}"))
            for row, at, pose in action_sources(rig, action, clip, load)
        ]

    if retreat:
        linked = deepcopy(rig)
        linked["actions"]["run"] = retreat["action"]
        rows = frames_by_tick(clips[retreat_id])
        ends = {0: (slots["attack"], -1), len(rows) - 1: (slots["idle"], 0)}
        linked_rows = []
        for at, row in enumerate(rows):
            if at in ends:
                slot, frame = ends[at]
                if row["asset"] != clips[slot]["frames"][frame]["asset"]:
                    raise ValueError("后撤首尾与已绑定的普攻、待机不一致")
                asset = pending[slot][frame]["asset"]
            else:
                if composite(linked, "run", at, load, {}).tobytes() != load(row["asset"]).tobytes():
                    raise ValueError(f"收枪后撤 F{at} 的原画与分件不同")
                asset = store(composite(linked, "run", at, load, replacements), f"头部分件 · 后撤 F{at:03d}")
            linked_rows.append(dict(row, asset=asset))
        pending[retreat_id] = linked_rows
        update_action_assets(retreat["action"], mapping)

    head["asset"] = mapping[head["asset"]]
    for state in rig["actions"].values():
        update_action_assets(state, mapping)
    attack = slots["attack"]
    update_derived(motion, clips[attack]["frames"], pending[attack], document["assets"], preserve_event_art=False)
    for clip, rows in pending.items():
        clips[clip]["frames"] = rows
    for slot, scene, caster, parts in scenes:
        locked = events_at_frames(scene)
        for part in parts:
            part["asset"] = mapping[part["asset"]]
        for track in scene["tracks"]:
            if track["id"] != TRACK:
                continue
            layers, neutral = idle_bones(rig, DEFAULTS, 0)
            if rig.get("fieldProportions"):
                neutral = remap(neutral, {row["id"]: row["parent"] for row in layers},
                                **{key: value / 100 for key, value in rig["fieldProportions"].items()})
            for clip in track["clips"]:
                if clip.get("parts"):
                    for part in clip["parts"]:
                        asset = part.get("asset")
                        if (part["id"] == "head" or part["id"] in VIEWS) and asset in mapping:
                            part["asset"] = mapping[asset]
                    continue
                start, end = clip["start"], clip["end"]
                easing = pullback_profile(scene, caster, start, end, neutral, rig, load)
                edge = load(clip["images"][0]["asset"]).width
                keys, images, _, report, _ = project_clip(scene, caster, start, end, (layers, neutral), load,
                                                           adjust_pose=easing, edge=edge)
                if keys != clip["keys"] or report["finalPoseGap"] != 0:
                    raise ValueError(f"{slot} 的回场当前使用不同的移动模板，需先在工作台对齐回场")
                clip["images"] = [dict(at=i, asset=put(local, document, f"头部分件 · 回场 F{start+i:03d}.png", blob, (edge, edge)))
                                  for i, blob in enumerate(images)]
        assert events_at_frames(scene) == locked
    actor = next(row for row in document["characters"] if row["id"] == owner.split("/")[-1])
    actor["idle"] = clips[slots["idle"]]["frames"][0]["asset"]
    actor["attack"] = frames_by_tick(clips[slots["attack"]])[rig["contact"]]["asset"]
    return result
