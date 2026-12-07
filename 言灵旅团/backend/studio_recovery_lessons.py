"""Versioned animation exercises installed beside a workbench's private drafts."""
import re

from content_runtime import atomic_json, read, validate
from studio_creature_lessons import serve_file
from studio_history import import_blobs


def library(studio):
    return studio.directory / "recovery-lessons"


def metadata(studio, case):
    if not isinstance(case, str) or not re.fullmatch(r"[a-z][a-z0-9-]{1,47}", case):
        raise ValueError("未找到这套动作练习")
    root = library(studio).resolve()
    folder = (root / case).resolve(strict=True)
    if folder.parent != root:
        raise ValueError("动作练习路径无效")
    return folder, read(folder / "lesson.json")


def resource(folder, filename):
    if not isinstance(filename, str) or not re.fullmatch(r"[a-z0-9-]+\.(mp4|zip|json|png)", filename):
        raise ValueError("动作练习素材名称无效")
    file = (folder / filename).resolve(strict=True)
    if file.parent != folder or not file.is_file():
        raise ValueError("未找到这项练习素材")
    return file


def public(studio, project):
    index = library(studio) / "index.json"
    if not index.is_file():
        return None
    case = project.get("recoveryLesson") or read(index).get(project["id"])
    if not case:
        return None
    _, data = metadata(studio, case)
    if data["owner"] != project["owner"]:
        return None
    return {**data, "id": case, "isPractice": bool(project.get("recoveryLesson"))}


def media(studio, handler, route):
    case, filename = route.split("/", 1)
    folder, data = metadata(studio, case)
    allowed = {entry["file"] for entry in data["attachments"]}
    if filename not in allowed:
        raise ValueError("没有这项练习素材")
    serve_file(handler, resource(folder, filename))


def review_status(local, lesson, base):
    file = local.directory / "recovery-review.json"
    if not file.is_file():
        return False
    saved = read(file)
    return saved.get("lesson") == lesson["id"] and saved.get("revision") == base


def review(workshop, body):
    local, meta, _, base = workshop.context(body, check=True)
    lesson = public(workshop.studio, meta)
    if not lesson or lesson["isPractice"] or "workflowVerified" not in lesson:
        raise ValueError("这份制作稿没有待审看样板")
    if type(body.get("accepted")) is not bool:
        raise ValueError("请选择是否认可这一版")
    file = local.directory / "recovery-review.json"
    if body["accepted"]:
        atomic_json(file, {"lesson": lesson["id"], "revision": base})
    else:
        file.unlink(missing_ok=True)
    return {"userReviewed": review_status(local, lesson, base)}


def practice(workshop, body):
    _, meta, _, _ = workshop.context({"project": body.get("project")})
    lesson = public(workshop.studio, meta)
    if not lesson:
        raise ValueError("这个制作稿没有已安装的练习起点")
    folder, _ = metadata(workshop.studio, lesson["id"])
    owner = lesson["owner"]
    table, actor = owner.split("/", 1)
    source = (folder / "practice-source").resolve(strict=True)
    if source.parent != folder:
        raise ValueError("练习起点路径无效")
    doc = read(resource(source, "document.json"))
    if [row["id"] for row in doc[table]] != [actor] or set(doc.get("motion", {})) != {owner}:
        raise ValueError("练习包的角色或 Boss 与课程不一致")
    validate(doc, source, complete=False, hashes=True)
    imported = workshop.create({"example": meta["example"], "actor": actor,
                                "name": lesson["name"] + " · 独立练习"})
    local, manifest, _, _ = workshop.context({"project": imported["project"]["id"]})
    doc[table][0]["name"] = manifest["name"]
    import_blobs(doc, source, local.draft.parent)
    state = source / "turn-authoring.json"
    if state.is_file():
        atomic_json(local.directory / state.name, read(state))
    manifest["recoveryLesson"] = lesson["id"]
    local.save(doc)
    atomic_json(local.directory / "work.json", manifest)
    return workshop.finish(local, manifest)
