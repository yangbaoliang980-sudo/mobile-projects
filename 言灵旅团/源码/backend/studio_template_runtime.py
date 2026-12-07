"""Bind template publication capabilities to a tested Unity build pair."""
from functools import lru_cache
import hashlib
from pathlib import Path

from content_runtime import read


RECEIPT_FILE = "verified-template-runtime.json"
TEMPLATE_IDS = frozenset(("dawn.shop", "dawn.buy", "battle.study"))


@lru_cache(maxsize=16)
def digest(path, stamp, size):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def fingerprint(path):
    stat = path.stat()
    return digest(path, stat.st_mtime_ns, stat.st_size)


def describe_player(player, isolated):
    player = Path(player).resolve(strict=True)
    folder = player.parent
    manifest = folder / "Backend/backend-manifest.json"
    data = read(manifest)
    client = folder / "Brigade_Data"
    assembly = client / "Managed/Assembly-CSharp.dll"
    identity = (client / "app.info").read_text(encoding="utf-8-sig").splitlines()
    if (player.name != "Brigade.exe" or data.get("content_runtime") != 6
            or data.get("isolated_candidate") is not isolated or len(identity) < 2):
        raise ValueError("运行器缺少与隔离模式匹配的模板能力")
    return {"player": str(player), "assembly": fingerprint(assembly),
            "manifest": fingerprint(manifest), "backend": data["backend_version"],
            "identity": identity[:2]}


def verify(path):
    """Keep stale or mismatched build receipts from enabling publication."""
    receipt = read(path)
    if (receipt.get("schema") != 1 or set(receipt.get("templates", [])) != TEMPLATE_IDS
            or not isinstance(receipt.get("evidence"), str) or not receipt["evidence"]):
        raise ValueError("模板运行器验收回执无效")
    for role, isolated in (("preview", True), ("formal", False)):
        record = receipt[role]
        if describe_player(record["player"], isolated) != record:
            raise ValueError("模板运行器已变化，需重新验证")
    preview, formal = receipt["preview"], receipt["formal"]
    if (preview["assembly"] != formal["assembly"] or preview["backend"] != formal["backend"]
            or preview["identity"] == formal["identity"]):
        raise ValueError("待发布运行器与隔离验收构建不匹配")
    return receipt


def installed(directory):
    try:
        return verify(directory / RECEIPT_FILE)
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None
