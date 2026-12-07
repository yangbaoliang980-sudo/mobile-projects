"""Opt-in playback for features proved on matching isolated and staged players."""
from pathlib import Path

from content_runtime import read
from studio_template_runtime import describe_player

RECEIPT = "verified-actor-runtime.json"
RIG_RECEIPT = "verified-rig2d-runtime.json"
ROLE_RECEIPT = "verified-role-effects-runtime.json"
SUMMON = "summon-overrides-v1"
RIG2D = "part-rigs-v1"
ROLE_EFFECTS = "role-effects-v1"


def capabilities(player):
    return frozenset(read(Path(player).parent/"Backend/backend-manifest.json").get("actor_capabilities", []))


def required(document):
    needed=set()
    if any("units" in rule for row in document.get("bosses", []) for rule in row.get("rules", [])):
        needed.add(SUMMON)
    if any("rig2d" in row for row in document.get("motion",{}).values()):
        needed.add(RIG2D)
    from ub_sequence import ROLE_EFFECTS as roles
    if any(entry.get("form") or any(event["kind"] in roles
                                    for seq in entry.get("ub_sequences",{}).values() for event in seq["events"])
           or any(event["kind"] in roles for skill in entry.get("skills",()) for event in skill["events"])
           for entry in document.get("motion",{}).values()):
        needed.add(ROLE_EFFECTS)
    return needed


def verified(directory, needed):
    try:
        receipt = read(directory/(ROLE_RECEIPT if ROLE_EFFECTS in needed else RIG_RECEIPT if RIG2D in needed else RECEIPT))
        evidence = read(Path(receipt["evidence"]))
        demands = needed if ROLE_EFFECTS in needed else {RIG2D} if RIG2D in needed else needed
        if receipt.get("schema") != 1 or not demands <= set(evidence["verified"]):
            return None
        if demands != needed and not verified(directory, needed-demands):
            return None
        for role, isolation in (("preview",True),("formal",False)):
            row = receipt[role]
            if describe_player(row["player"],isolation)!=row or not needed <= capabilities(row["player"]):
                return None
        preview,formal=receipt["preview"],receipt["formal"]
        if (preview["assembly"]!=formal["assembly"] or preview["backend"]!=formal["backend"]
                or preview["identity"]==formal["identity"]):
            return None
        return receipt
    except (OSError, ValueError, KeyError, TypeError):
        return None


def select(directory,player,document,role):
    needed=required(document)
    if not needed or player and needed <= capabilities(player):
        return player
    pair=verified(directory,needed)
    if not pair:
        raise ValueError("当前运行器尚未验收本次内容所需的能力："+"、".join(sorted(needed)))
    return pair[role]["player"]
