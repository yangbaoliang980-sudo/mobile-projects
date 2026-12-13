"""Validate the configured native reviewer without opening any Anki collection."""
import os
from functools import lru_cache
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parent

def native_runtime(collection_only=True):
    python = Path(os.environ.get("YL_ANKI_PYTHON") or ROOT/"runtime/anki-python/python.exe").resolve()
    packages = Path(os.environ.get("YL_ANKI_PACKAGES") or ROOT/"runtime/anki-packages").resolve()
    if not python.is_file() or not packages.is_dir():
        return python, packages, "缺少 Anki 运行环境。请按 WINDOWS-SETUP.txt 配置 YL_ANKI_PYTHON 和 YL_ANKI_PACKAGES，再重启营地。"
    try:
        _verify_imports(python, packages, collection_only)
    except subprocess.TimeoutExpired:
        return python, packages, "词卡组件启动超时。请等片刻，再点一次出发。本次检查未打开牌组。"
    except (OSError, subprocess.SubprocessError):
        return python, packages, "Anki 组件未能加载。请检查便携包是否完整，再点一次出发重试。"
    return python, packages, ""


# Only a successful import can be cached. A timeout in a busy first launch
# must not disable all subsequent attempts for the lifetime of the game.
@lru_cache(maxsize=2)
def _verify_imports(python, packages, collection_only):
    probe = (
        "import sys,site;from pathlib import Path;"
        "p=Path(sys.argv[1]).resolve();site.addsitedir(str(p));sys.path.insert(0,str(p));"
        "from anki.collection import Collection;import anki.collection;"
        "assert Path(anki.collection.__file__).resolve().is_relative_to(p);"
    )
    if not collection_only:
        probe += "import aqt;from aqt.qt import QTimer;assert Path(aqt.__file__).resolve().is_relative_to(p)"
    subprocess.run([str(python), "-I", "-B", "-c", probe, str(packages)],
                   stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                   timeout=45 if os.environ.get("YL_CANDIDATE_DEMO_ONLY") == "1" else 25, check=True)
