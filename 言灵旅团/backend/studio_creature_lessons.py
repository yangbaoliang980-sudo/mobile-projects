"""Serve only the installed workshop lessons, without exposing project or user files."""
from pathlib import Path
import re
import mimetypes

from content_runtime import ROOT


LESSONS = ROOT / "studio-content" / "creature-workshop" / "lessons"


def resolve(relative):
    if relative not in ("kit.zip", "return-to-frame.mp4", "quality-check.mp4") and not re.fullmatch(
        r"(?:lingzhi|kilnbeast)/(?:[1-7]\.mp4|step-[1-7]\.webp|effects\.mp4|from-empty\.mp4|close-up\.mp4|(?:base|variant)-(?:attack|ub)\.mp4|notes\.html|source-kit\.zip)", relative
    ):
        raise ValueError("没有这项课程")
    battle = re.fullmatch(r"(lingzhi|kilnbeast)/((?:base|variant)-(?:attack|ub)\.mp4)", relative)
    base = (LESSONS.parent / battle[1] / "evidence") if battle else LESSONS
    if relative.endswith("/source-kit.zip"):
        base = LESSONS.parent
    file = (base / (battle[2] if battle else relative)).resolve(strict=True)
    if not file.is_relative_to(base.resolve()) or not file.is_file():
        raise ValueError("课程文件路径无效")
    return file


def serve(handler, relative):
    file = resolve(relative)
    serve_file(handler,file)


def serve_file(handler,file):
    with file.open("rb") as stream:
        size = file.stat().st_size
        start, end = 0, size - 1
        spec = handler.headers.get("Range")
        if spec:
            part = re.fullmatch(r"bytes=([0-9]{0,18})-([0-9]{0,18})", spec.strip())
            if part and (part[1] or part[2]):
                if part[1]:
                    start = int(part[1])
                    if part[2]:
                        end = min(end, int(part[2]))
                else:
                    start = max(0, size - int(part[2]))
            else:
                start = size
            if start > end:
                handler.send_response(416)
                handler.send_header("Content-Range", f"bytes */{size}")
                handler.send_header("Content-Length", "0")
                handler.end_headers()
                return
        handler.send_response(206 if spec else 200)
        handler.send_header("Content-Type", mimetypes.guess_type(file.name)[0] or "application/octet-stream")
        handler.send_header("Accept-Ranges", "bytes")
        handler.send_header("X-Content-Type-Options", "nosniff")
        handler.send_header("Cache-Control", "no-cache")
        if spec:
            handler.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        handler.send_header("Content-Length", str(end-start+1))
        handler.end_headers()
        stream.seek(start)
        remaining = end-start+1
        try:
            while remaining > 0:
                block = stream.read(min(131072,remaining))
                if not block:
                    break
                handler.wfile.write(block)
                remaining -= len(block)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass  # Browsers cancel the previous range while seeking.

