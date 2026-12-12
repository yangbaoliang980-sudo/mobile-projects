"""Run beside test_windows_progression.py with the same argument(s).
Only synthetic post-battle outcomes, equipment and inventory. No campaign first-clear claim.
"""
from concurrent.futures import ThreadPoolExecutor
from collections import Counter
from pathlib import Path
import json
import sys
import tempfile
from unittest.mock import patch
from test_windows_progression import Fixture, eq, drops, items, mats, CID, S, F, T, B


def settle(f, key, outcome):
    sample = dict(id=key, settlement=dict(decision="COMMIT"), frame=dict(outcome=outcome),
                  log=[], admission=dict(stage_id="same-stage", party=dict(character_skills="learning-skills-v1")))
    original = f.read()
    with ThreadPoolExecutor(max_workers=2) as pool:
        a, b = pool.map(lambda _: drops.award(f.path, sample), (0, 1))
    assert a == b and drops.award(f.path, sample) == a
    now = f.read()
    if outcome != "WIN":
        assert now == original and not a
        assert drops.player_experience_receipt(f.path, key) is None
        return []
    before, after = items(original), items(now)
    inventory = Counter({i: r["owned"] for i, r in before.items()})
    balances = Counter(mats(original))
    award_ids = []
    for entry in a:
        if entry.get("kind") == "material":
            balances[entry["name"]] += entry["amount"]
            assert entry["owned"] == balances[entry["name"]]
        else:
            inventory[entry["item_id"]] += entry["amount"]
            assert entry["owned"] == inventory[entry["item_id"]]
            award_ids.append(entry["item_id"])
    assert len(award_ids) == 2 and len(set(award_ids)) == 2
    assert dict(inventory) == {i: r["owned"] for i, r in after.items()}
    assert dict(balances) == mats(now)
    assert now["player"]["total_battles"] == original["player"]["total_battles"] + 1
    assert now["revision"] == original["revision"] + 1
    assert 20 <= drops.player_experience_receipt(f.path, key) <= 30
    return award_ids


with tempfile.TemporaryDirectory(prefix="yl-collection-") as td:
    f = Fixture(Path(td), "collection")
    settle(f, "novice-loss", "LOSS")
    found = Counter()
    for index in range(6):
        found.update(settle(f, "success-%d" % index, "WIN"))
    settle(f, "post-victory-draw", "DRAW")
    settle(f, "post-victory-loss", "LOSS")
    assert sum(found.values()) == 12 and max(found.values()) >= 2
    roster = f.read()
    assert all(r["available"] == r["owned"] for r in roster["items"])
    owned = [r for r in roster["items"] if r["owned"]]
    assert {r["item_id"] for r in owned} == set(found)
    assert mats(roster)[T] == 6
    request = f.body("singlePull")
    with ThreadPoolExecutor(max_workers=2) as pool:
        one, two = pool.map(f.run, [request, request])
    assert one["recruit_result"] == two["recruit_result"]
    assert mats(f.read())[T] == 5
    f.new_process(request)
    assert f.read()["last_recruit_result"] == one["recruit_result"]
    pre = mats(f.read())[F]
    imported = {"inventory": {F: 10}}
    assert eq.pending_sync(f.path, imported) == {F: 10}
    eq.sync_expedition(f.path, imported)
    assert mats(f.read())[F] == pre + 10
    paid = f.body("equipmentForge", item_id=B)
    f.run(paid)
    after_forge = f.read()
    eq.sync_expedition(f.path, imported)
    assert f.read() == after_forge and mats(after_forge)[F] == pre
    f.new_process(paid)
    eq.sync_expedition(f.path, {"inventory": {F: 12}})
    assert mats(f.read())[F] == pre + 2
    late = Fixture(Path(td), "late-return")
    with patch.object(eq, "jst_day", return_value="2026-01-15"):
        late.seed(materials={S: 300})
        for _ in range(5):
            late.do("blossom")
        old = late.read()
        assert old["growth"][CID]["star"] == 6
        settle(late, "late-day-one", "WIN")
        late.do("claimMission", item_id="all")
        closed = late.read()
    with patch.object(eq, "jst_day", return_value="2026-01-16"):
        reopened = late.read()
        for key in ("items", "materials", "growth", "ledger", "player"):
            assert reopened[key] == closed[key]
        assert not reopened["activities"]["missions"]["claimable"]
        settle(late, "late-day-two", "WIN")
        assert late.read()["activities"]["missions"]["claimable"] == 2
        assert late.read()["growth"][CID]["star"] == 6
    print(json.dumps(dict(platform=sys.platform, python=sys.version.split()[0],
                          evidence="synthetic equipment drop and inventory APIs",
                          same_stage_wins=6, losses=2, draws=1, simultaneous_settles_per_outcome=2,
                          extra_replay_per_outcome=1, dropped_equipment_rows=sum(found.values()),
                          distinct_equipment=len(found), duplicate_rows=sum(found.values())-len(found),
                          inventory_and_materials_match=True, tickets_after_double_single_pull=5,
                          two_process_replays=True, expedition_incremental_import=[10, 0, 2],
                          star6_next_day_return=True), indent=2))
