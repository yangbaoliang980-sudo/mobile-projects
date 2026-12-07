"""Import only local, self-contained H.264 MP4 clips and plan edits to their phase windows."""
import base64
from copy import deepcopy
import hashlib
from pathlib import Path
from struct import unpack_from
import tempfile

from content_runtime import integer, key
from ub_sequence import events_at_frames, validate


def boxes(raw, first, end):
    while first + 8 <= end:
        size, kind = unpack_from(">I4s", raw, first)
        head = 8
        if size == 1:
            if first + 16 > end:
                raise ValueError("MP4 容器头损坏")
            size, = unpack_from(">Q", raw, first+8)
            head = 16
        if not size:
            size = end - first
        if size < head or first + size > end:
            raise ValueError("MP4 容器边界损坏")
        yield kind, first + head, first + size
        first += size


def inspect_mp4(raw):
    markers = {kind: (start, end) for kind, start, end in boxes(raw, 0, len(raw))}
    if not {b"ftyp", b"moov", b"mdat"} <= markers.keys():
        raise ValueError("请选择带有本地媒体数据的 MP4")
    children = list(boxes(raw, *markers[b"moov"]))
    header = next(((start, end) for kind, start, end in children if kind == b"mvhd"), None)
    formats = []
    for kind, start, end in children:
        if kind != b"trak":
            continue
        for path in (b"mdia", b"minf", b"stbl", b"stsd"):
            entry = next(((left, right) for tag, left, right in boxes(raw, start, end) if tag == path), None)
            if entry is None:
                raise ValueError("MP4 轨道索引缺失")
            start, end = entry
        formats.extend(kind for kind, _, _ in boxes(raw, start+8, end))
    if not header or not any(kind in (b"avc1", b"avc3") for kind in formats) or set(formats)-{b"avc1", b"avc3", b"mp4a"}:
        raise ValueError("视频需要 H.264，原声轨需要 AAC")
    start, end = header
    version = raw[start]
    if version == 0 and end-start >= 20:
        scale, duration = unpack_from(">II", raw, start+12)
    elif version == 1 and end-start >= 32:
        scale, duration = unpack_from(">IQ", raw, start+20)
    else:
        raise ValueError("MP4 时长索引损坏")
    return integer(duration*60//max(scale, 1), 1, 18000, "视频时长（60 帧／秒）")


def ingest(studio, body):
    filename = Path(body["name"]).name
    if Path(filename).suffix.lower() != ".mp4":
        raise ValueError("请选择 MP4 视频")
    raw = base64.b64decode(body["data"], validate=True)
    if not 0 < len(raw) <= 20*1024*1024:
        raise ValueError("单支视频上限为 20 MiB")
    ticks = inspect_mp4(raw)
    digest = hashlib.sha256(raw).hexdigest()
    asset = dict(name=filename[:100], file=digest+".mp4", videoTicks=ticks)
    identifier = key("ub-video-"+digest[:30], "视频 ID")
    document = studio.draft_doc()
    if identifier not in document["assets"]:
        blobs = studio.draft.parent / "blobs"
        blobs.mkdir(exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=blobs, delete=False) as output:
            draft = Path(output.name)
            output.write(raw)
        try:
            draft.replace(blobs / asset["file"])
        finally:
            draft.unlink(missing_ok=True)
        document["assets"][identifier] = asset
        document = studio.save(document)
    return {"asset": identifier, "document": document, "ticks": ticks}


def replacement(sequence, assets, body):
    native = body["slot"] == "native"
    validate(sequence, assets, native=native)
    result = deepcopy(sequence)
    stage = result["cinema"]
    section = body["section"]
    if section not in ("opening", "closing"):
        raise ValueError("请选择前段或后段")
    start, end = (0, stage["openingEnd"]) if section == "opening" else (stage["closingStart"], stage["returnAt"])
    asset = assets.get(body["asset"], {})
    if not asset.get("file", "").endswith(".mp4"):
        raise ValueError("未找到已导入的 MP4")
    cut = integer(body.get("inFrame"), 0, asset["videoTicks"]-1, "视频起始帧")
    length = integer(body.get("length"), 1, asset["videoTicks"]-cut, "视频时长")
    track = next((row for row in result["tracks"] if row["kind"] == "video"), None)
    if track is None:
        track = dict(id="cinema-video", kind="video", label="前后段视频", clips=[])
        result["tracks"].append(track)
    track["clips"] = [clip for clip in track["clips"] if clip["section"] != section]
    before = {item["id"]: item["frame"] for item in events_at_frames(sequence)}
    clip_before = {clip["id"]: (clip["start"], clip["end"]) for row in result["tracks"] for clip in row["clips"]}
    if body.get("mode") == "ripple":
        delta = length - (end-start)

        def shift(frame):
            if frame < start:
                return frame
            if frame >= end:
                return frame + delta
            return start + (frame-start)*length//max(1, end-start)

        positions = {clip["id"]: clip["start"] for row in result["tracks"] for clip in row["clips"]}
        for row in result["tracks"]:
            for clip in row["clips"]:
                origin, tail = clip["start"], clip["end"]
                left, right = shift(origin), shift(tail)
                if left >= right:
                    raise ValueError(f"「{clip.get('label', row['label'])}」缩短后与相邻片段冲突")
                for layer in (clip, *clip.get("parts", [])):
                    for key_name in ("keys", "images"):
                        if key_name in layer:
                            values = {min(right-left-1, shift(origin+item["at"])-left): item for item in layer[key_name]}
                            layer[key_name] = [dict(item, at=at) for at, item in sorted(values.items())]
                clip.update(start=left, end=right)
        for event in result["events"]:
            offset = positions.get(event.get("clip"), 0)
            event["frame"] = shift(event["frame"]+offset)-(shift(offset) if event.get("clip") else 0)
        for name in ("openingEnd", "closingStart", "returnAt"):
            stage[name] = shift(stage[name])
        result["duration"] += delta
    elif body.get("mode") == "keep":
        length = min(end-start, length)
    else:
        raise ValueError("选择顺延或保留帧号")
    track["clips"].append(dict(id="cinema-"+section, section=section, asset=body["asset"],
                               label="前段视频" if section=="opening" else "后段视频",
                               start=start, end=start+length, inFrame=cut, videoAudio=body.get("audio") is True))
    track["clips"].sort(key=lambda clip: clip["start"])
    validate(result, assets, native=native)
    changes = [{"label": clip.get("label", row["label"]), "before": clip_before[clip["id"]],
                "after": [clip["start"], clip["end"]]}
               for row in result["tracks"] for clip in row["clips"]
               if clip["id"] in clip_before and clip_before[clip["id"]] != (clip["start"], clip["end"])]
    changes.extend({"label": row.get("label", row["kind"]), "before": [before[row["id"]]], "after": [row["frame"]]}
                   for row in events_at_frames(result) if before[row["id"]] != row["frame"])
    return {"sequence": result, "changes": changes, "length": length}
