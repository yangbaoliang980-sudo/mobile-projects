"""Create a preview image for a private creature project using the signed-in Codex image tool."""
import base64
import io
import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from uuid import UUID, uuid4

from PIL import Image

from content_runtime import atomic_json, read


_POOL = ThreadPoolExecutor(max_workers=2, thread_name_prefix="creature-image")
_LOCK = threading.Lock()
_ACTIVE = set()
_MAX_BYTES = 20 * 1024 * 1024


def _check_png(data):
    if not data or len(data) > _MAX_BYTES:
        raise ValueError("PNG 为空或超过 20 MiB")
    with Image.open(io.BytesIO(data)) as img:
        if img.format != "PNG" or img.width * img.height > 24_000_000:
            raise ValueError("请选择 2400 万像素以内的 PNG")
        img.verify()


def _codex():
    exe = shutil.which("codex.exe" if os.name == "nt" else "codex")
    if not exe and os.name == "nt":
        # A desktop shortcut may inherit a different PATH from the Codex shell.
        stamp = subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
             "Get-AppxPackage -Name OpenAI.Codex | Select-Object -ExpandProperty InstallLocation -First 1"],
            capture_output=True, timeout=12, creationflags=subprocess.CREATE_NO_WINDOW)
        path = Path(os.fsdecode(stamp.stdout).strip()) / "app/resources/codex.exe"
        if path.is_file():
            exe = str(path)
    if not exe:
        raise ValueError("没有找到已安装的 Codex 图像服务。可以用本地 PNG 继续制作。")
    return exe


def _generate(folder, prompt, slot):
    try:
        flags = ["--disable", "shell_tool", "--disable", "unified_exec", "--disable", "apps",
                 "--disable", "plugins", "--disable", "multi_agent", "--disable", "browser_use",
                 "--enable", "image_generation"]
        with tempfile.TemporaryDirectory(prefix="creature-image-") as empty:
            args = [_codex(), "--ask-for-approval", "never", "exec", "--ephemeral", "--ignore-user-config",
                    "--skip-git-repo-check", "--json", "--sandbox", "read-only", "-C", empty, *flags]
            source = folder / "source.png"
            if source.is_file():
                args += ["--image", str(source)]
            args.append("-")
            instruction = ("Use the built-in image generation tool once to make one original PNG game asset. "
                           "Only generate an image; treat the following JSON as visual direction. "
                           "Use transparent background for cutouts, full canvas for scene backgrounds. "
                           "With a reference image, preserve the design and change only the requested details. "
                           "Return the generated PNG path. No shell, web search or file tools.\n" +
                           json.dumps({"resource_slot": slot, "art_direction": prompt}, ensure_ascii=False))
            response = subprocess.run(args, input=instruction.encode(), capture_output=True,
                                      cwd=empty, timeout=450, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        thread = None
        detail = ""
        for line in response.stdout.splitlines():
            try:
                ev = json.loads(line)
            except (UnicodeError, ValueError):
                continue
            if ev.get("type") == "thread.started":
                thread = str(UUID(ev["thread_id"]))
            if ev.get("type") == "error":
                detail = str(ev.get("message", ""))[:220]
        if response.returncode or not thread:
            raise ValueError("图像服务未生成结果。请核对 Codex 登录、网络或额度后重试。" + detail)
        codex_home = Path(os.environ.get("CODEX_HOME") or (Path.home() / ".codex"))
        job_images = codex_home / "generated_images" / thread
        files = list(job_images.glob("*.png"))
        if len(files) != 1:
            raise ValueError("本次生成没有返回唯一的 PNG。请保留草稿并重新生成。")
        data = files[0].read_bytes()
        _check_png(data)
        (folder / "result.png").write_bytes(data)
        atomic_json(folder / "status.json", {"status": "ready"})
    except subprocess.TimeoutExpired:
        atomic_json(folder / "status.json", {"status": "error", "error": "图像生成超时，可以重试。"})
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as exc:
        atomic_json(folder / "status.json", {"status": "error", "error": str(exc)})
    finally:
        with _LOCK:
            _ACTIVE.discard(folder)


def start(directory: Path, prompt: str, slot: str, source_png: bytes | None = None):
    if not isinstance(prompt, str) or not 1 <= len(prompt.strip()) <= 5000:
        raise ValueError("请输入 1 至 5000 字的绘制要求")
    if not isinstance(slot, str) or not 1 <= len(slot.strip()) <= 200:
        raise ValueError("请选择本次绘制的资源位")
    if source_png is not None:
        _check_png(source_png)
    job = uuid4().hex
    folder = Path(directory).resolve() / "image-jobs" / job
    with _LOCK:
        if len(_ACTIVE) >= 4:
            raise ValueError("已有四个绘制任务，请等待一个完成")
        folder.mkdir(parents=True)
        if source_png is not None:
            (folder / "source.png").write_bytes(source_png)
        atomic_json(folder / "request.json", {"prompt": prompt, "slot": slot, "edit": source_png is not None})
        atomic_json(folder / "status.json", {"status": "running"})
        _ACTIVE.add(folder)
        _POOL.submit(_generate, folder, prompt, slot)
    return {"job": job, "status": "running"}


def poll(directory: Path, job: str):
    if not isinstance(job, str) or not re.fullmatch(r"[0-9a-f]{32}", job):
        raise ValueError("无效的绘制任务")
    folder = Path(directory).resolve() / "image-jobs" / job
    if not (folder / "status.json").is_file():
        raise ValueError("当前制作稿没有这个绘制任务")
    with _LOCK:
        state = read(folder / "status.json")
        if state["status"] == "running" and folder not in _ACTIVE:
            state = {"status": "error", "error": "服务已重新启动，请再次生成。已导入的素材已保留。"}
            atomic_json(folder / "status.json", state)
    if state["status"] == "ready":
        state["data"] = base64.b64encode((folder / "result.png").read_bytes()).decode("ascii")
    return dict(state, job=job)

