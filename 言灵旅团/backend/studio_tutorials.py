"""Local tutorials and independently writable practice copies."""
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit
from uuid import uuid4
import re
import shutil
import subprocess
import sys
import time

from content_runtime import atomic_json, read

ROOT = Path(__file__).resolve().parent
MATERIAL = ROOT / "studio-tutorials"
KEY = re.compile(r"[a-z0-9][a-z0-9-]{0,55}")
RUN = re.compile(r"[0-9a-f]{32}")


def download_path(identifier, kind):
    if not isinstance(identifier, str) or not KEY.fullmatch(identifier):
        raise ValueError("教程编号无效")
    suffix = {"video": "mp4", "sample": "zip"}[kind]
    path = MATERIAL / "media" / (identifier + "." + suffix)
    if not path.is_file() or path.stat().st_size == 0:
        return None
    return path


def catalog():
    entries = read(MATERIAL / "catalog.json")
    for entry in entries:
        identifier = entry["id"]
        entry["video"] = bool(download_path(identifier, "video"))
        entry["sample"] = bool(download_path(entry.get("sampleId", identifier), "sample"))
        entry["practice"] = (MATERIAL / "practice" / identifier / "position.json").is_file()
    return entries


def practice_directory(studio_root, identifier):
    if not RUN.fullmatch(identifier):
        raise ValueError("练习编号无效")
    return studio_root / "tutorial-exercises" / identifier


def start_exercise(studio, identifier, running_studio):
    if not isinstance(identifier, str) or not KEY.fullmatch(identifier):
        raise ValueError("教程编号无效")
    if not any(row["id"] == identifier and row["practice"] and row["video"] for row in catalog()):
        raise ValueError("该教程的同款练习尚未准备好")
    start = MATERIAL / "practice" / identifier
    position = read(start / "position.json")
    target_id = uuid4().hex
    target = practice_directory(ROOT / "content-studio", target_id)
    target.mkdir(parents=True)
    snapshot = start / "initial-build.json"
    if snapshot.is_file():
        build = read(snapshot)
        shutil.copytree(start / "releases", target / "releases")
        for entry, field in [(build, "content_pack"), *((row, "pack") for row in build.get("content_history", []))]:
            if entry.get(field):
                pack = (target / entry[field]).resolve()
                if not pack.is_relative_to(target / "releases") or not pack.is_file():
                    raise ValueError("练习发布快照无效")
                entry[field] = str(pack)
    else:
        build = {"player": read(studio.manifest)["player"], "rollback": None}
    atomic_json(target / "build.json", build)
    for filename in ("runtimes.json", "verified-template-runtime.json", "verified-actor-runtime.json"):
        source = studio.directory / filename
        if source.is_file():
            shutil.copyfile(source, target / filename)
    for part in ("draft", "motion-imports", "workbench", "template-authoring", "tutorial-save"):
        if (start / part).is_dir():
            shutil.copytree(start / part, target / part)
    if (start / "actor-workflows.json").is_file():
        shutil.copyfile(start / "actor-workflows.json", target / "actor-workflows.json")
    atomic_json(target / "position.json", position)
    with (target / "manager.log").open("wb") as log:
        proc = subprocess.Popen([sys.executable, "-B", "-X", "utf8", str(ROOT / "content_studio.py"),
                                 "--no-browser", "--tutorial-practice", target_id], cwd=ROOT,
                                stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
                                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    instance = target / "actor-assembly-instance.json"
    expiry = time.monotonic() + 10
    while time.monotonic() < expiry and proc.poll() is None:
        address = running_studio(instance)
        if address:
            parsed = urlsplit(address)
            return {"url": urlunsplit((parsed.scheme, parsed.netloc, "/", "practice=1", parsed.fragment))}
        time.sleep(0.1)
    raise ValueError("同款隔离练习未启动。请查看练习目录下的 manager.log。")


def stream(handler, path, content_type, *, download=False):
    total = path.stat().st_size
    first, last = 0, total - 1
    request = handler.headers.get("Range")
    if request:
        match = re.fullmatch(r"bytes=(\d{0,20})-(\d{0,20})", request)
        if match and any(match.groups()):
            start, end = match.groups()
            if start:
                first = int(start)
                last = min(last, int(end)) if end else last
            else:
                first = max(0, total - int(end))
        if not match or not any(match.groups()) or first > last:
            handler.send_response(416)
            handler.send_header("Content-Range", f"bytes */{total}")
            handler.send_header("Content-Length", "0")
            handler.end_headers()
            return
    try:
        handler.send_response(206 if request else 200)
        handler.send_header("Content-Type", content_type)
        handler.send_header("Accept-Ranges", "bytes")
        handler.send_header("Content-Length", str(last - first + 1))
        handler.send_header("X-Content-Type-Options", "nosniff")
        handler.send_header("Referrer-Policy", "no-referrer")
        if request:
            handler.send_header("Content-Range", f"bytes {first}-{last}/{total}")
        if download:
            handler.send_header("Content-Disposition", f'attachment; filename="{path.name}"')
        handler.end_headers()
        with path.open("rb") as source:
            source.seek(first)
            left = last - first + 1
            while left:
                block = source.read(min(65536, left))
                if not block:
                    return
                handler.wfile.write(block)
                left -= len(block)
    except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
        pass
