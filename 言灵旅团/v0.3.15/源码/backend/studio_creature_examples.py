"""Read packaged original examples into a private workshop document."""
from pathlib import Path

from content_runtime import ROOT, read
from studio_history import import_blobs


LIBRARY = ROOT / "studio-content" / "creature-workshop"
EXAMPLE_IDS = ("lingzhi", "kilnbeast")


def build_example(studio, identifier, variant=False, *, library=LIBRARY):
    if identifier not in EXAMPLE_IDS:
        raise ValueError("请选择铃枝或窑火驮兽")
    folder = library / identifier / ("variant-pack" if variant else "pack")
    document = read(folder / "document.json")
    import_blobs(document, folder, Path(studio.draft).parent)
    return document
