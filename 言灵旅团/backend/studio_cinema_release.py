"""Decide which verified Windows player can load the motion data in a content pack."""
from pathlib import Path

from content_runtime import read
from studio_actor_runtime import required as actor_capabilities
from studio_template_runtime import describe_player, fingerprint

PAIR = "verified-creature-cinema-v2-pair.json"
PREVIEW = "verified-creature-cinema-v2-runtime.json"
V3_PREVIEW = "verified-creature-cinema-v3-runtime.json"
V3_PAIR = "verified-creature-cinema-v3-pair.json"
FOOTWORK_PREVIEW = "verified-creature-footwork-runtime.json"
FOOTWORK_PAIR = "verified-creature-footwork-pair.json"
FOOTWORK_CAPABILITY = "creature-footwork-v1"
REVIEW_PAIR = "verified-creature-review-release-pair.json"
REVIEW_CAPABILITY = "creature-contact-cutouts-v1"
UNITY_IDENTITY_FILES = {"Brigade_Data/app.info", "Brigade_Data/boot.config",
                        "Brigade_Data/globalgamemanagers"}
EDITION = "2026.11.26-creature-cinema-v2.1"
INSTANCE = "creature-cinema-v2.1-"


def needs(document):
    owners = {}
    for owner, entry in document.get("motion", {}).items():
        features = []
        rig = entry.get("rig2d", {})
        if rig.get("footwork"):
            features.append("逐帧支撑脚与侧身换重")
        if rig.get("contactClock")=="receipt-v3":
            features.append("普攻接触姿势与实际回执同步")
        scenes = entry.get("ub_sequences", {}).values()
        if any(stage_cues(s) for s in scenes):
            features.append("随实战阵营入镜与指定帧恢复现场")
        if entry.get("cinemaActionOverrides") or "cinemaContact" in entry:
            features.append("独立动作与命中时刻")
        if "strikePin" in rig or "hurtPin" in rig:
            features.append("普攻接触点与承击点")
        if rig.get("clock") == "authored60" or any(
                (scene.get("cinema") or {}).get("clock") == "authored60" for scene in scenes):
            features.append("60 Hz 动作与分镜")
        if any(clip.get("anchor") for scene in scenes for track in scene["tracks"] for clip in track["clips"]):
            features.append("角色或骨点特效锚定")
        if cutout_clips(entry):
            features.append("按原画画布绘制命中分件")
        if features:
            owners[owner] = features
    return owners


def stage_cues(scene):
    cinema=scene.get("cinema") or {}
    return cinema.get("facing")=="caster-side" or "fieldAt" in cinema


def cutout_clips(entry):
    return any("sourceCanvas" in clip for scene in entry.get("ub_sequences",{}).values()
               for track in scene["tracks"] for clip in track["clips"])


def verified_preview(directory,receipt_name=PREVIEW):
    receipt = read(directory / receipt_name)
    record = describe_player(receipt["player"], True)
    if record["assembly"] != receipt.get("playerAssemblySha256"):
        raise ValueError("隔离程序集已发生变化")
    return record, receipt


def verified_pair(directory, preview, local, *, v3=False):
    pair = read(directory / (V3_PAIR if v3 else PAIR))
    capability="creature-cinema-v3" if v3 else "creature-cinema-v2"
    if pair.get("schema") != 1 or capability not in pair.get("verified", []):
        raise ValueError("正式对应版本缺少分镜实战验收")
    formal = pair["formal"]
    if (preview != pair["preview"] or describe_player(formal["player"], False) != formal
            or formal["identity"] == preview["identity"] or formal["backend"] != preview["backend"]
            or formal["assembly"] != preview["assembly"]):
        raise ValueError("正式与隔离的程序集、后端或应用身份校验失败")
    evidence = Path(pair["evidence"])
    qualification = Path(pair["qualification"])
    if (evidence.resolve() != Path(local["evidence"]).resolve()
            or fingerprint(evidence) != pair["evidenceSha256"]
            or fingerprint(qualification) != pair["qualificationSha256"]):
        raise ValueError("正式对应版本的实战或等价性验收记录已变化")
    tested = read(qualification)
    if (Path(tested["tested"]).resolve() != Path(preview["player"]).resolve()
            or Path(tested["formal"]).resolve() != Path(formal["player"]).resolve()
            or tested["compiler"]["assembly"] != preview["assembly"]
            or tested["formalIdentity"] != formal["identity"] or tested["backendVersion"] != formal["backend"]
            or tested["evidenceSha256"] != pair["evidenceSha256"]):
        raise ValueError("对应正式版本、应用身份或资格记录与实战记录不一致")
    for filename in ("Brigade_Data/app.info","Brigade_Data/boot.config","Brigade_Data/globalgamemanagers"):
        if fingerprint(Path(formal["player"]).parent/filename) != tested["nativeFiles"][filename]:
            raise ValueError("正式应用的身份文件已变化，请重新核对对应版本")
    report = read(evidence)
    if (Path(report["player"]).resolve() != Path(preview["player"]).resolve()
            or report["playerAssemblySha256"] != preview["assembly"]
            or report["backendVersion"] != preview["backend"]):
        raise ValueError("实战记录与运行器版本不一致")
    for owner in ("characters/lingzhi", "bosses/kilnbeast"):
        runs = report["actors"][owner.split("/")[1]]
        for test in ("base-attack", "variant-attack", "base-ub", "variant-ub"):
            run = runs[test]
            if run["owner"] != owner or run["candidate"] != Path(preview["player"]).parent.name or not run["hits"]:
                raise ValueError("分镜实战记录缺少 "+owner+" · "+test)
            if v3 and (run.get("contactTripletVerified") is not True or (test.endswith("attack") and run.get("firstContactVerified") is not True)):
                raise ValueError("当前实战记录未验证动作首次接触、受击及实际回执 · "+owner+" · "+test)
    preview_backend = read(Path(preview["player"]).parent / "Backend/backend-manifest.json")
    formal_backend = read(Path(formal["player"]).parent / "Backend/backend-manifest.json")
    if preview_backend["files"] != formal_backend["files"]:
        raise ValueError("正式与隔离版本的后端文件清单不一致")
    return formal, formal_backend


def footwork_pair(directory, preview):
    pair=read(directory/FOOTWORK_PAIR)
    if pair.get("schema")!=1 or pair.get("capability")!=FOOTWORK_CAPABILITY:
        raise ValueError("逐帧步法的正式运行器配对记录无效")
    formal=pair["formal"]
    if (pair["preview"]!=preview or describe_player(formal["player"],False)!=formal
            or preview["identity"]==formal["identity"] or formal["identity"]!=["KotobaGarden","言灵旅团"]
            or preview["assembly"]!=formal["assembly"] or preview["backend"]!=formal["backend"]):
        raise ValueError("逐帧步法的正式与隔离运行器已变化，请重新验收")
    evidence=Path(pair["evidence"])
    if fingerprint(evidence)!=pair["evidenceSha256"]:
        raise ValueError("逐帧步法实战验收记录已变化")
    report=read(evidence)
    if (report.get("preview")!=preview or report.get("formal")!=formal or
            set(report.get("verified",()))!={"plant","weight","contact","paint","continuous"}):
        raise ValueError("逐帧步法缺少动作、着色或连续实战验收")
    root=Path(formal["player"]).parent
    if set(pair["identityFiles"])!=UNITY_IDENTITY_FILES:
        raise ValueError("正式运行器的身份文件清单不完整")
    for path,digest in pair["identityFiles"].items():
        if fingerprint(root/path)!=digest:
            raise ValueError("正式运行器身份文件已变化")
    backend=read(root/"Backend/backend-manifest.json")
    isolated=read(Path(preview["player"]).parent/"Backend/backend-manifest.json")
    if backend["files"]!=isolated["files"]:
        raise ValueError("逐帧步法的正式和隔离后端文件不一致")
    return formal,backend


def review_pair(directory):
    pair = read(directory / REVIEW_PAIR)
    if pair.get("schema") != 1 or pair.get("capability") != REVIEW_CAPABILITY:
        raise ValueError("命中原画分件的正式运行器配对记录无效")
    preview, formal = pair["preview"], pair["formal"]
    if (describe_player(preview["player"], True) != preview
            or describe_player(formal["player"], False) != formal
            or formal["identity"] != ["KotobaGarden", "言灵旅团"]
            or preview["identity"] == formal["identity"]
            or preview["assembly"] != formal["assembly"]
            or preview["backend"] != formal["backend"]):
        raise ValueError("命中原画分件的运行器已经变化，请重新验收")
    evidence = Path(pair["evidence"])
    if fingerprint(evidence) != pair["evidenceSha256"]:
        raise ValueError("命中原画分件的实机验收记录已经变化")
    report = read(evidence)
    if report.get("preview") != preview or report.get("formal") != formal or report.get("verified") != REVIEW_CAPABILITY:
        raise ValueError("命中原画分件的实机记录与运行器不一致")
    root = Path(formal["player"]).parent
    if set(pair["identityFiles"]) != UNITY_IDENTITY_FILES or any(
            fingerprint(root / filename) != digest for filename, digest in pair["identityFiles"].items()):
        raise ValueError("命中原画分件的正式运行器身份文件已经变化")
    backend = read(root / "Backend/backend-manifest.json")
    isolated = read(Path(preview["player"]).parent / "Backend/backend-manifest.json")
    if backend["files"] != isolated["files"]:
        raise ValueError("命中原画分件的正式和隔离后端文件不一致")
    return preview, formal, backend


def scope(directory, document):
    owners = needs(document)
    if not owners:
        return None
    v3=any(row.get("rig2d",{}).get("contactClock")=="receipt-v3" or
           any(stage_cues(s) for s in row.get("ub_sequences",{}).values()) for row in document.get("motion",{}).values())
    result = dict(owners=owners, preview=None, formal=None, error=None)
    try:
        if (directory / REVIEW_PAIR).is_file():
            preview, formal, backend = review_pair(directory)
            result["preview"] = preview["player"]
        elif any(cutout_clips(row) for row in document.get("motion", {}).values()):
            from studio_creature_bridges import REVIEW_RECEIPT
            preview, _ = verified_preview(directory, REVIEW_RECEIPT)
            result["preview"] = preview["player"]
            raise ValueError("命中原画分件已通过隔离实战，发布需要支持分件画布的正式运行器配对。")
        elif any(row.get("rig2d",{}).get("footwork") for row in document.get("motion",{}).values()):
            preview, _ = verified_preview(directory,FOOTWORK_PREVIEW)
            result["preview"] = preview["player"]
            if not (directory/FOOTWORK_PAIR).is_file():
                raise ValueError("逐帧步法已经在隔离运行器验收，正式运行器尚未配对。")
            formal,backend=footwork_pair(directory,preview)
        else:
            preview, local = verified_preview(directory,V3_PREVIEW if v3 else PREVIEW)
            result["preview"] = preview["player"]
            if not (directory / (V3_PAIR if v3 else PAIR)).is_file():
                raise ValueError("尚无与隔离实战相符的正式运行器配对凭据")
            formal, backend = verified_pair(directory, preview, local,v3=v3)
        if not (backend.get("ub_phases") and backend.get("ub_cinema")
                and actor_capabilities(document) <= set(backend.get("actor_capabilities", []))):
            raise ValueError("对应正式运行器缺少本次内容的其他动作能力")
        result["formal"] = formal["player"]
    except (OSError, ValueError, TypeError, KeyError, RuntimeError) as exc:
        result["error"] = "本次分镜动作留在草稿。"+(
            str(exc) if isinstance(exc, ValueError) else "对应运行器或验收文件缺失，请重新核对安装。")
    return result


def target(directory, document, default):
    check = scope(directory, document)
    if check is None:
        return default
    if check["error"]:
        raise ValueError(check["error"])
    return check["formal"]
