"""Keep ordinary retreat sprites on the same battle canvas as the standing pose."""

from base64 import b64encode
from io import BytesIO

from PIL import Image, ImageDraw

from content_runtime import integer
from studio_ready_turn import frames_by_tick
from studio_reliable import revision
from studio_rig2d import encode, put


def battle_preview(sprite, pivot):
    """Render both versions at the same engine height and on the same floor."""
    canvas = Image.new("RGBA", (320, 236), "#324860")
    ImageDraw.Draw(canvas).line((18, 199, 301, 199), fill="#8EACC5", width=1)
    ratio = 176 / sprite.height
    offset = (160 - round(pivot[0] * ratio), 199 - round(pivot[1] * ratio))
    scaled = sprite.resize((round(sprite.width * ratio), 176), Image.Resampling.LANCZOS)
    canvas.alpha_composite(scaled, offset)
    return b64encode(encode(canvas)).decode()


def match(studio, document, motion, request):
    footwork = motion.get("rig2d", {}).get("footwork", {})
    track = footwork.get("retreatClip")
    idle = motion.get("slots", {}).get("idle")
    clips = motion.get("clips", {})
    if track not in clips or idle not in clips or track == idle:
        raise ValueError("需要已绑定的待机姿势和独立的普攻撤步动作")
    source = clips[track]["frames"]
    guard = clips[idle]["frames"][0]
    images = {}

    def image(row):
        if not all(isinstance(row.get(axis), int) for axis in ("pivotX", "pivotY")):
            raise ValueError("请先给待机和撤步原画设置明确的脚底坐标")
        asset = row["asset"]
        if asset not in images:
            data = (studio.draft.parent / "blobs" / document["assets"][asset]["file"]).read_bytes()
            with Image.open(BytesIO(data), formats=("PNG",)) as png:
                images[asset] = png.convert("RGBA")
        pic = images[asset]
        return pic, (row["pivotX"], row["pivotY"])

    target, anchor = image(guard)
    home = footwork["retreat"]
    if home[-1]["travel"] != 0:
        raise ValueError("撤步轨迹未返回原站位，请先校正步法")
    arrival = 100
    for point in reversed(home):
        if point["travel"] != 0:
            break
        arrival = point["at"]
    count = sum(row["ticks"] for row in source)
    home_ticks = count - ((count - 1) * arrival + 99) // 100
    stop = integer(request["template"].get("settle", 1), 0, min(8, home_ticks), "原位待机帧数")
    fixed_rows = []
    revised = []
    sizes = set()
    for row in source:
        original, pivot = image(row)
        sizes.add(original.size)
        dest = dict(row, pivotX=anchor[0], pivotY=anchor[1])
        if original.size == target.size and pivot == anchor:
            fixed_rows.append(dest)
            revised.append(original)
            continue
        offset = (anchor[0] - pivot[0], anchor[1] - pivot[1])
        bounds = original.getchannel("A").getbbox()
        if bounds is None or any(
            bounds[axis] + offset[axis] < 0 or bounds[axis + 2] + offset[axis] > target.size[axis]
            for axis in (0, 1)
        ):
            raise ValueError("保持脚点时会裁掉撤步原画，请先检查画布和脚底坐标")
        frame = Image.new("RGBA", target.size)
        frame.paste(original, offset)
        fixed_rows.append(dest)
        revised.append(frame)

    props = dict(
        canvas=list(target.size), pivot=list(anchor), originalCanvases=sorted(sizes),
        normalized=sum(image(row)[0].size != target.size or image(row)[1] != anchor for row in source),
        count=count, homeTicks=home_ticks, template=dict(settle=stop),
        firstGuard=count - stop if stop else None,
    )
    token = revision(dict(source=source, guard=guard, footwork=footwork, settings=props))
    if not request.get("confirm"):
        original_frames = frames_by_tick(clips[track])
        changed_frames = [pic for row, pic in zip(fixed_rows, revised) for _ in range(row["ticks"])]
        if stop:
            changed_frames[-stop:] = [target] * stop
        snapshots = []
        for tick in sorted({0, (count - 1) // 2, max(0, count - stop - 1), count - 1}):
            before, pivot = image(original_frames[tick])
            snapshots.append(dict(frame=tick, before=battle_preview(before, pivot),
                                  after=battle_preview(changed_frames[tick], anchor)))
        return dict(props, token=token, frames=snapshots)
    if request.get("token") != token:
        raise ValueError("请重新核对当前制作稿的撤步预览")
    keep = count - stop
    output = []
    for i, (row, pic) in enumerate(zip(fixed_rows, revised)):
        if keep <= 0:
            break
        ticks = min(keep, row["ticks"])
        if pic is not image(source[i])[0]:
            name = f"普攻撤步 同尺寸 F{count - stop - keep}.png"
            row["asset"] = put(studio, document, name, encode(pic), pic.size)
        output.append(dict(row, ticks=ticks))
        keep -= ticks
    if stop:
        output.append(dict(guard, ticks=stop, pivotX=anchor[0], pivotY=anchor[1]))
    clips[track] = dict(clips[track], frames=output)
    return props
