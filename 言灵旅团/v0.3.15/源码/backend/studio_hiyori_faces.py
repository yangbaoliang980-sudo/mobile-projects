"""Build per-project head exposures from the user's head part without editing other joints."""
from base64 import b64encode
from io import BytesIO
from threading import Lock

from PIL import Image

import studio_creature_images as generator
from content_runtime import ROOT, atomic_json, read
from studio_rig2d import encode, put


LIBRARY = ROOT / "studio-content/hiyori-style"
NAMES = {"guard": "警戒", "blink": "眨眼", "turn": "前探转面", "hurt": "受击"}
SUBMIT = Lock()


def split_sheet(sheet, original):
    """Fit the four exposures to the current cropped part; keep its neck pivot and aspect ratio."""
    w, h = sheet.size
    if min(w, h) < 96 or "A" not in sheet.getbands():
        raise ValueError("需要透明 PNG 四格表情图，每格至少 48 像素。")
    base = original.convert("RGBA")
    base_box = base.getchannel("A").point(lambda v: 255 if v >= 20 else 0).getbbox()
    if not base_box:
        raise ValueError("本稿的头部图没有可见像素。")
    x0, y0, x1, y1 = base_box
    boxes = ((0, 0, w//2, h//2), (w//2, 0, w, h//2),
             (0, h//2, w//2, h), (w//2, h//2, w, h))
    pieces = {}
    for (key, label), cell_box in zip(NAMES.items(), boxes):
        cell = sheet.crop(cell_box)
        alpha = cell.getchannel("A")
        mask = alpha.point(lambda v: 255 if v >= 20 else 0)
        bounds = mask.getbbox()
        if not bounds or mask.histogram()[0] < cell.width * cell.height * .04:
            raise ValueError(f"「{label}」格缺少透明边缘或头部原图，请重新补画。")
        # Reject crossed grid lines instead of silently chopping a bell or hair curl in half.
        if bounds[0] <= 0 or bounds[1] <= 0 or bounds[2] >= cell.width or bounds[3] >= cell.height:
            raise ValueError(f"「{label}」的轮廓触到格边，请为四张头各留透明边距。")
        art = cell.crop((bounds[0]-1, bounds[1]-1, bounds[2]+1, bounds[3]+1))
        scale = min((x1-x0)/art.width, (y1-y0)/art.height)
        size = (max(1, round(art.width*scale)), max(1, round(art.height*scale)))
        frame = Image.new("RGBA", base.size)
        frame.alpha_composite(art.resize(size, Image.Resampling.LANCZOS),
                              (round((x0+x1-size[0])/2), y1-size[1]))
        pieces[key] = frame
    return pieces


def head_part(rig):
    return next(part for part in rig["parts"] if part["id"] == "head")


def attach(local, doc, rig, pieces, origin):
    part = head_part(rig)
    style = rig.setdefault("hiyoriStyle", {})
    old = style.get("faces", {})
    ids = {key: put(local, doc, "头部·"+NAMES[key]+".png", encode(image), image.size)
           for key, image in pieces.items()}
    # Retain the user's original head as an individually replaceable strike exposure.
    ids["strike"] = old.get("strike", part["asset"]) if old.get("guard") == part["asset"] else part["asset"]
    for action in rig["actions"].values():
        for row in action.get("ranges", {}).get("head", []):
            if row.get("faceRole") in ids and row.get("asset") == old.get(row["faceRole"]):
                row["asset"] = ids[row["faceRole"]]
    style["faces"] = dict(ids, origin=origin)
    part["asset"] = ids["guard"]


def attach_example_faces(local, doc, rig):
    folder = LIBRARY / "lingzhi/faces"
    pieces = {}
    for key in NAMES:
        with Image.open(folder / (key+".png")) as part:
            pieces[key] = part.convert("RGBA")
    attach(local, doc, rig, pieces, "example")


def install_example_ranges(rig):
    style = rig.get("hiyoriStyle", {})
    faces = style.get("faces")
    if not faces or style.get("faceRangesInstalled"):
        return
    head = head_part(rig)
    pivot = [head["px"], head["py"]]
    hit = rig["contact"]
    idle = rig["actions"]["idle"]["duration"]
    hurt = rig["actions"]["hurt"]["duration"]
    length = rig["actions"]["attack"]["duration"]
    plan = {"idle": [(int(idle*.76), int(idle*.76)+4, "blink")],
            "attack": [(max(0, hit-13), hit, "turn"), (hit, hit+5, "strike"),
                       (hit+5, min(length,hit+12), "turn")],
            "hurt": [(0, max(1,round(hurt*.54)), "hurt"),
                     (max(1,round(hurt*.54)), max(2,round(hurt*.78)), "blink")]}
    for action_name, exposure in plan.items():
        target = rig["actions"][action_name].setdefault("ranges", {}).setdefault("head", [])
        for start_at, end_at, role in exposure:
            if start_at >= end_at or any(start_at < row["end"] and row["start"] < end_at for row in target):
                continue
            target.append(dict(start=start_at, end=end_at, asset=faces[role], pivot=list(pivot), faceRole=role))
        target.sort(key=lambda row: row["start"])
    style["faceRangesInstalled"] = True


def start(local, doc, rig, direction=""):
    head = head_part(rig)
    source = local.draft.parent / "blobs" / doc["assets"][head["asset"]]["file"]
    if not isinstance(direction, str) or len(direction) > 320:
        raise ValueError("补画说明最长 320 字。")
    direction = direction.strip()
    prompt = (LIBRARY/"head-turn-prompt.txt").read_text(encoding="utf8")
    if direction:
        prompt += "\nVisual direction from the artist: "+direction
    identity = {"asset": head["asset"], "pivot": [head["px"], head["py"]]}
    with SUBMIT:
        receipts = list((local.directory/"image-jobs").glob("*/face-source.json"))
        for receipt in sorted(receipts, key=lambda p:p.stat().st_mtime_ns, reverse=True):
            entry = read(receipt)
            if (all(entry.get(k) == v for k,v in identity.items()) and entry.get("direction","") == direction
                    and not (receipt.parent/"face-split-error.json").is_file()):
                job = receipt.parent.name
                state = generator.poll(local.directory, job)["status"]
                if state in ("running", "ready"):
                    return {"job":job, "status":state}
        policy_file = local.directory / "cloud-policy.json"
        if policy_file.is_file():
            policy = read(policy_file)
            if policy["mode"] == "local":
                raise ValueError("本稿已设为仅本地。可以在下方按帧导入自己的头部 PNG。")
            if policy["mode"] == "project" and "guards" not in policy["scopes"]:
                raise ValueError("本稿允许提交的范围中没有备战姿势。请在本稿云端设置里选择该范围，或导入本地 PNG。")
            batches = local.directory / "turn-batches.json"
            prior = sum(not row.get("inheritedFrom") for row in read(batches)["batches"].values()) if batches.is_file() else 0
            if len(receipts) + prior >= policy["jobLimit"]:
                raise ValueError("本稿云端补画额度已用完。可保留原稿或导入本地 PNG。")
        job = generator.start(local.directory, prompt, "动作骨架／头部转面与表情", source.read_bytes())
        atomic_json(local.directory/"image-jobs"/job["job"]/"face-source.json", dict(identity,direction=direction))
        return job


def _job(local, job):
    if not isinstance(job, str) or len(job) != 32 or any(ch not in "0123456789abcdef" for ch in job):
        raise ValueError("无效的表情任务编号。")
    folder = local.directory / "image-jobs" / job
    if not (folder/"face-source.json").is_file():
        raise ValueError("找不到本制作稿的头部补画任务。")
    status = generator.poll(local.directory, job)
    # Generator also serves full PNG data to its other clients. Return only this panel's four tiles.
    status.pop("data", None)
    return folder, status


def _pieces(folder):
    with Image.open(folder/"result.png") as sheet, Image.open(folder/"source.png") as source:
        return split_sheet(sheet, source)


def poll(local, job):
    folder, status = _job(local, job)
    if status["status"] == "ready":
        try:
            pieces = _pieces(folder)
        except (OSError, ValueError) as error:
            status.update(status="error",error=str(error))
            atomic_json(folder/"face-split-error.json", {"reason":str(error)})
        else:
            status["samples"] = [{"role": role, "label": NAMES[role],
                                  "image": "data:image/png;base64,"+b64encode(encode(img)).decode("ascii")}
                                 for role, img in pieces.items()]
    return status


def accept(local, doc, rig, job):
    folder, state = _job(local, job)
    if state["status"] != "ready":
        raise ValueError(state.get("error") or "四张头部差分仍在生成。")
    if rig.get("hiyoriStyle", {}).get("faces", {}).get("origin") == job:
        return
    head = head_part(rig)
    source = read(folder/"face-source.json")
    if source.get("asset") != head["asset"] or source.get("pivot") != [head["px"], head["py"]]:
        raise ValueError("生成期间已换头或移动头部轴心。旧候选保留，请按当前头部重新生成。")
    attach(local, doc, rig, _pieces(folder), job)
    install_example_ranges(rig)
