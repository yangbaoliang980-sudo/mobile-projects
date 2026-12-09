"""Manager-only editable UB takes. Applying a take stages content, never publishes it."""
import shutil

from content_runtime import ROOT, atomic_json, read, validate
from studio_history import import_blobs
from studio_reliable import revision


SEED = ROOT / "studio-ub-samples"
EXAMPLES = {
    "kokkoro": ("可可萝", "characters/MOCK_P04_CHAR_002", "native"),
    "hiyori": ("日和", "characters/MOCK_P04_CHAR_004", "native"),
    "illustrator": ("澄岬绘图师", "characters/actor-301743daa0", "workflow-ub"),
    "overseer": ("钟雾监守", "bosses/actor-4669593108", "workflow-ub"),
}


def library(parent):
    from content_studio import Studio

    if not hasattr(parent, "_ub_examples"):
        folder = parent.directory / "ub-examples"
        draft = folder / "draft/document.json"
        if not draft.exists():
            base = read(SEED / "document.json")
            import_blobs(base, SEED, draft.parent)
            atomic_json(draft, base)
        recipe = folder / "actor-workflows.json"
        if not recipe.exists():
            shutil.copyfile(SEED / recipe.name, recipe)
        child = Studio(folder, parent.manifest)
        child.reliable = parent.reliable
        child.ub_player = parent.ub_player
        child.ready = parent.ready
        child.example_library = True
        parent._ub_examples = child
    return parent._ub_examples


def original(owner, slot):
    for key, (_, address, take) in EXAMPLES.items():
        if (address, take) == (owner, slot):
            return read(SEED / f"{key}-before.json")
    raise ValueError("找不到这套 UB 示例")


def listing(parent):
    studio = library(parent)
    return {"items": [{"id": key, "name": name, "owner": owner, "slot": slot}
                      for key, (name, owner, slot) in EXAMPLES.items()],
            "draft": studio.draft_doc()}


def apply(parent, body):
    _, owner, slot = EXAMPLES[body["id"]]
    studio = library(parent)
    source = studio.draft_doc()
    incoming = source["motion"][owner]["ub_sequences"][slot]
    draft = parent.draft_doc()
    own = draft.get("motion", {}).get(owner, dict(clips={}, skills=[]))
    prior = own.get("ub_sequences", {}).get(slot)
    table, identifier = owner.split("/", 1)
    add_entry = slot != "native" and not any(row["id"] == identifier for row in draft[table])
    token = revision([incoming, prior, add_entry, draft])
    if body.get("confirm") is None:
        return {"confirmation": token, "owner": owner, "addEntry": add_entry,
                "current": prior and prior["title"], "take": incoming["title"]}
    if body["confirm"] != token:
        raise ValueError("示例或待发布草稿已变化，请重新检查套用范围")
    from studio_reliable import asset_ids
    copy = {"assets": {key: source["assets"][key] for key in asset_ids(incoming, source["assets"])}}
    if add_entry:
        row = next(row for row in source[table] if row["id"] == identifier)
        draft[table].append(row)
        own = source["motion"][owner]
        for key in asset_ids({"actor": row, "motion": own}, source["assets"]):
            copy["assets"][key] = source["assets"][key]
    elif slot != "native" and not any(row["id"] == slot for row in own.get("skills", [])):
        raise ValueError("目标条目已有同名角色，但缺少对应的 UB 技能")
    for key, item in copy["assets"].items():
        if key in draft["assets"] and draft["assets"][key] != item:
            raise ValueError("素材 ID 已由现有草稿占用，套用已取消")
    validate(source, studio.draft.parent, hashes=True)
    target = parent.draft.parent / "blobs"
    target.mkdir(exist_ok=True)
    for item in copy["assets"].values():
        blob = item["file"]
        if not (target / blob).exists():
            shutil.copyfile(studio.draft.parent / "blobs" / blob, target / blob)
    draft["assets"].update(copy["assets"])
    draft.setdefault("motion", {})[owner] = own
    own.setdefault("ub_sequences", {})[slot] = incoming
    parent.remember_ub(owner, slot, prior, "套用 UB 示例前")
    return {"document": parent.save(draft)}
