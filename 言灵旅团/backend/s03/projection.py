"""Translate committed P14 facts to P29 commands. No battle-command capability."""
from p29.battle_animation_player import BattleAnimationPlayer, ConsumeStatus


def project(history, request):
    start, end = request["revision"], request["through"]
    epoch, mode = request["epoch"], request["mode"]
    if (any(type(n) is not int for n in (start, end, epoch)) or epoch < 0
            or not 1 <= start <= end <= len(history) or end - start > 7
            or mode not in ("normal", "fast")):
        raise ValueError("invalid presentation window")
    batches = [batch.value for batch in history[start - 1:end]]
    first, last = batches[0], batches[-1]
    if (first["command_id"] != request["command_id"] or first["battle_id"] != request["battle_id"]
            or last["snapshot"]["last_event_seq"] != request["last_seq"]):
        raise ValueError("commit binding mismatch")
    anchors = request["anchors"]
    cards = {r["id"]: r for r in anchors["cards"]}
    units = {r["id"]: r for r in anchors["units"]}
    player = BattleAnimationPlayer()
    player.recover_from_snapshot({"battle_id": first["battle_id"]}, first["events"][0]["seq"], epoch)
    player.set_mode(mode)
    effects = []
    for revision, batch in enumerate(batches, start):
        if batch["snapshot"]["revision"] != revision:
            raise ValueError("noncontiguous revision")
        events = batch["events"]
        target = next((e["data"]["target_unit_ids"][0] for e in events
                       if e["event_type"] == "EFFECT_STARTED" and e["data"].get("target_unit_ids")), None)
        for event in events:
            kind, data = event["event_type"], dict(event["data"])
            if kind == "CARD_MOVED" and data["from_zone"] == "hand" and target:
                kind = "CARD_PLAYED"
                data.update(source_rect=cards.get(data["instance_id"]), target_id=target)
            else:
                data["target_id"] = data.get("target_unit_id")
            data["target_rect"] = units.get(data.get("target_id"))
            if "absorbed" in data:
                data["shield_absorbed"] = data["absorbed"]
            seq = event["seq"]
            normalized = dict(seq=seq, event_id=f"{batch['battle_id']}/{seq}", event_type=kind,
                              battle_id=batch["battle_id"], epoch=epoch, payload=data)
            if player.consume(normalized) != ConsumeStatus.QUEUED:
                raise ValueError("P29 rejected event sequence")
        for command in player.drain():
            kind = command.data.get("effect") if command.kind == "DECORATION_TERMINAL" else command.kind
            if kind in ("card_travel", "card_arrive_without_travel", "impact", "heal"):
                effects.append(dict(kind=kind, seq=command.seq, data=command.data))
    return dict(epoch=epoch, revision=end, last_seq=player.last_seq, effects=effects)
