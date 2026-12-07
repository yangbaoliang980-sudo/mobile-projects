"""Verify the pinned P26 archive. Usage: python verify_art.py <P26.zip>."""
import hashlib
import io
import json
import re
import sys
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

from PIL import Image


def sha(data):
    return hashlib.sha256(data).hexdigest()


archive = Path(sys.argv[1])
verified_package = "ced39ec428a74983969092a447f6a100fff4b9e770b095136d1d4842c9b98f9d"
if sha(archive.read_bytes()) != verified_package:
    raise ValueError("Unexpected P26 archive")
with zipfile.ZipFile(archive) as z:
    assert z.testzip() is None
    manifest = json.loads(z.read("delivery_manifest.json"))
    for entry in manifest["files"]:
        raw = z.read(entry["relative_path"])
        assert sha(raw) == entry["sha256"] and len(raw) == entry["size_bytes"]
    source = z.read("source/candidate_a_master_layers.svg")
    svg = ET.fromstring(source)
    groups = [g.get("id") for g in svg if g.tag.endswith("}g")]
    assert len(groups) == len(set(groups)) == 10
    for e in svg.iter():
        local = e.tag.rsplit("}", 1)[-1]
        assert local not in {"image", "script", "style", "foreignObject", "text"}
        for k, v in e.attrib.items():
            assert not k.lower().startswith("on")
            if k.rsplit("}", 1)[-1] == "href":
                assert v.startswith("#")
            for ref in re.findall(r"url\((.*?)\)", v):
                assert ref.strip("'\x22 ").startswith("#")
    ora_raw = z.read("source/candidate_a_layers_interchange.ora")
    with zipfile.ZipFile(io.BytesIO(ora_raw)) as layers:
        assert layers.testzip() is None
        layer_names = [e.get("src") for e in ET.fromstring(layers.read("stack.xml")).iter("layer")]
        assert len(layer_names) == 10 and all(name in layers.namelist() for name in layer_names)
    basename = "candidate_a_avatar_512.png"
    avatar = z.read("exports/" + basename)
    assert avatar == Path(__file__).with_name(basename).read_bytes()
    with Image.open(io.BytesIO(avatar)) as png:
        png.load()
        assert png.mode == "RGBA" and png.size == (512, 512)
        assert png.getchannel("A").getextrema() == (0, 255)
    print(json.dumps({
        "archive_sha256": verified_package,
        "package_members_verified": len(manifest["files"]),
        "source_sha256": sha(source),
        "source_groups": groups,
        "ora_sha256": sha(ora_raw),
        "ora_layers_decodable_index": len(layer_names),
        "external_image_or_url_found": False,
        "avatar_sha256": sha(avatar),
        "avatar_size": [512, 512],
        "avatar_mode": "RGBA",
        "avatar_alpha_extrema": [0, 255],
    }, indent=2))
