"""Prepare and start a portable, demo-only Lingzhi review."""
from argparse import ArgumentParser
from hashlib import file_digest
import json
import os
from pathlib import Path
import runpy
import shutil
import sqlite3
import sys
from uuid import uuid4
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
MEMBER = "CONTENT_CHAR_LINGZHI"


def read(path):
    return json.loads(path.read_text("utf-8-sig"))


def sha(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def link(source, target):
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.link(source, target)
    except OSError:
        shutil.copyfile(source, target)


def prepare(root):
    manifest = read(HERE / "manifest.json")
    overlays = {}
    for name, digest in manifest["archives"].items():
        path = HERE / name
        if sha(path) != digest:
            raise ValueError(f"下载文件的 SHA-256 不匹配：{name}")
        with ZipFile(path) as archive:
            for entry in archive.infolist():
                relative = Path(entry.filename)
                if (relative.is_absolute() or ".." in relative.parts
                        or relative.parts[0] not in ("Player", "ReviewData")):
                    raise ValueError(f"未知文件位置：{entry.filename}")
                if relative.parts[0] == "Player":
                    overlays[Path(*relative.parts[1:])] = name
                else:
                    archive.extract(entry, root)
    base_build = read(root / "unity-build.json")
    assert base_build["content_revision"] == manifest["formalContentRevision"]
    live = root / "ReviewPlayer"
    live.mkdir(parents=True)
    for item in (root / "Player").rglob("*"):
        rel = item.relative_to(root / "Player")
        if item.is_file() and rel not in overlays:
            link(item, live / rel)
    for name in set(overlays.values()):
        with ZipFile(HERE / name) as archive:
            for rel, owner in overlays.items():
                if owner == name:
                    target = live / rel
                    target.parent.mkdir(parents=True, exist_ok=True)
                    with archive.open("Player/" + rel.as_posix()) as stream, target.open("wb") as out:
                        shutil.copyfileobj(stream, out)
    formal = root / f"content-studio/releases/{manifest['formalContentRevision']}/blobs"
    data = root / "ReviewData"
    for filename in manifest["assetsFromBase"]:
        link(formal / filename, data / "blobs" / filename)
    for doc in data.glob("*.json"):
        for asset in read(doc)["assets"].values():
            name = asset["file"]
            if sha(data / "blobs" / name) != name.split(".")[0]:
                raise ValueError(f"审看素材校验失败：{name}")
    from zlib import crc32
    for path, (size, checksum) in manifest["unityFiles"].items():
        item = live / Path(*Path(path).parts[1:])
        current = 0
        with item.open("rb") as file:
            for chunk in iter(lambda: file.read(1024 * 1024), b""):
                current = crc32(chunk, current)
        assert (item.stat().st_size, current) == (size, checksum), path
    assembly = live / "Brigade_Data/Managed/Assembly-CSharp.dll"
    if sha(assembly) != manifest["playerAssemblySha256"]:
        raise ValueError("审看播放器程序集校验失败")
    sys.path.insert(0, str(live / "Backend"))
    from backend_snapshot import validate_backend
    validate_backend(live / "Brigade.exe")
    from content_runtime import validate
    for document in data.glob("*.json"):
        validate(read(document), data, complete=False, hashes=True)
    shutil.copyfile(HERE / "review_game.pyw", root / "review_game.pyw")
    shutil.copyfile(__file__, root / "Review.py")
    (root / "ReviewBuild.json").write_text(json.dumps({"version":manifest["version"]}), "utf-8")
    for name, option in (("Start-Review", "full"), ("Start-Review-F3", "f3"), ("Start-Review-F22", "f22")):
        (root / f"{name}.cmd").write_text(
            '@echo off\nsetlocal\nchcp 65001 >nul\ncd /d "%~dp0"\n'
            'call "%~dp0runtime.local.cmd"\n'
            f'"%YL_GAME_PYTHON%" -B -X utf8 "%~dp0Review.py" {option}\n'
            'if errorlevel 1 pause\n', "ascii")
    print(root)


def configure(root, arena, pack):
    seed = {"team": [MEMBER], "stage": arena, "level": 10}
    os.environ.update(YL_CONTENT_PACK=str(pack), YL_CONTENT_TEST=json.dumps(seed),
                      YL_CANDIDATE_DEMO_ONLY="1", YL_GAME_PYTHON=sys.executable,
                      YL_ANKI_PYTHON=sys.executable, YL_ANKI_PACKAGES=str(root / "Runtime/AnkiPackages"))
    return seed


def start_encounter(root, pack, save, phase):
    import builtin_content
    import frontier
    from launch import App

    stage = "MOCK_P07_STAGE_001"
    seed = configure(root, stage, pack)
    seed.pop("level")
    os.environ["YL_CONTENT_TEST"] = json.dumps(seed)
    encounter = builtin_content.campaign_encounter

    def with_sentry(profile, selected_stage):
        result = encounter(profile, selected_stage)
        if selected_stage == stage:
            result.update(hp=640, sentry={"trigger": 1, "damage": 54, "charge": 6, "reviewFrame": phase})
        return result

    builtin_content.campaign_encounter = with_sentry
    frontier.STAGES[stage] = frontier.STAGES["MOCK_P07_STAGE_003"]
    app = App(save)
    try:
        app.act("studyAdventure", {"op": "info"})
        current = app.act("studyAdventure", {"op": "start", "stage": stage, "unity_view": True,
                                             "request": uuid4().hex})["session"]
        assert current["admission"]["stage_id"] == stage
        assert [r["character_id"] for r in current["admission"]["party"]["members"]] == [MEMBER]
        assert not current["action"]["ratings"]
    finally:
        app.close()
    with sqlite3.connect(save / "study-adventure/session.sqlite") as db:
        stored = db.execute("select v from items where k='active'").fetchone()
        state = json.loads(stored[0])
        assert state["source"]["demo"] and not state["log"]
        actor = state["action"]["actor"]
        state["charge"][actor] = 6
        state["action"].update(charge=6, can_ub=False)
        db.execute("update items set v=? where k='active'", (json.dumps(state),))
    return seed


def play(case, initialize_only):
    root = HERE
    manifest = read(root / "ReviewBuild.json")
    player = root / "ReviewPlayer" / "Brigade.exe"
    sys.path.insert(0, str(player.parent / "Backend"))
    from backend_snapshot import validate_backend
    validate_backend(player)
    folder = root / "ReviewSessions" / f"{case}-{uuid4().hex[:10]}"
    folder.mkdir(parents=True)
    save = folder / "save"
    pack = root / "ReviewData" / ("document.json" if case == "full" else f"{case}.json")
    if case == "full":
        seed = configure(root, "CONTENT_STAGE_WORKFLOW-TRIAL.TARGET", pack)
    else:
        seed = start_encounter(root, pack, save, int(case[1:]))
    preview = dict(mode="custom", frame=str(folder / "screen.png"), save=str(save), seed=seed,
                   workshop=dict(owner="characters/lingzhi", action="attack", track="actor"))
    if initialize_only:
        print(folder)
        return
    game = runpy.run_path(str(root / "review_game.pyw"))
    with game["single_save_session"](save):
        game["run"](player, ["--save-dir", str(save)], isolated=True, content=pack, preview=preview)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("case", choices=("prepare", "full", "f3", "f22"))
    parser.add_argument("target", type=Path, nargs="?")
    parser.add_argument("--initialize-only", action="store_true")
    args = parser.parse_args()
    if args.case == "prepare":
        if args.target is None:
            parser.error("prepare requires the extracted Windows baseline")
        prepare(args.target.resolve(strict=True))
    else:
        play(args.case, args.initialize_only)
