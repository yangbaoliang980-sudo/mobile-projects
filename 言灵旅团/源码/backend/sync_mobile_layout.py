"""Export shared Unity layouts and their card assets from desktop to Android."""
import argparse
import hashlib
import json
from pathlib import Path


DESKTOP = Path(__file__).resolve().parent
FILES = (
    "UnityProject/Assets/BrigadeCardDuelBattle.cs",
    "UnityProject/Assets/BrigadeDuelCardFaces.cs",
    "UnityProject/Assets/BrigadeDuelCardFaces.cs.meta",
    "UnityProject/Assets/BrigadeDuelControls.cs",
    "UnityProject/Assets/BrigadeDuelMarket.cs",
    "assets/card_duel_cards.json",
    "assets/card_duel_expansion.json",
    "assets/card_duel_additional_packs.json",
)
CARD_ART = "UnityProject/Assets/Resources/CardDuel"
TEMPLATES = "UnityProject/Assets/Resources/StudioTemplates"


def atomic_write(file, data):
    candidate = file.with_suffix(file.suffix + ".sync")
    candidate.write_bytes(data)
    candidate.replace(file)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mobile", type=Path, default=DESKTOP.parent / "言灵旅团-iOS工作区")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    mobile = args.mobile.resolve()
    if not (mobile / "UnityProject/Assets/Editor/BrigadeAndroidBuild.cs").is_file():
        parser.error("指定目录不是言灵旅团的 Android 工作区")
    files = {}
    different = []
    art = tuple(
        file.relative_to(DESKTOP).as_posix()
        for file in sorted((DESKTOP / CARD_ART).rglob("*"))
        if file.is_file() and file.name.endswith((".png", ".meta"))
    )
    templates = tuple(
        file.relative_to(DESKTOP).as_posix()
        for file in sorted((DESKTOP / TEMPLATES).glob("*"))
        if file.is_file() and file.name.endswith((".json", ".json.meta"))
    )
    for name in (*FILES, *templates, *art):
        source = (DESKTOP / name).read_bytes()
        target = mobile / name
        files[name] = hashlib.sha256(source).hexdigest()
        if not target.is_file() or target.read_bytes() != source:
            different.append(name)
            if not args.check:
                target.parent.mkdir(parents=True, exist_ok=True)
                atomic_write(target, source)
    manifest = {
        "source": str(DESKTOP),
        "scope": "Unity page templates and card duel battlefield, controls, market and artwork",
        "files": files,
    }
    encoded = (json.dumps(manifest, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    inventory = mobile / "android/shared-layout.json"
    if args.check:
        manifest_mismatch = not inventory.is_file() or inventory.read_bytes() != encoded
        if different or manifest_mismatch:
            print("页面源码尚未对齐", *different, sep="\n")
            raise SystemExit(1)
    else:
        atomic_write(inventory, encoded)
    print(f"已核对 {len(files)} 个共享布局文件，当前操作更新 {0 if args.check else len(different)} 个。")


if __name__ == "__main__":
    main()
