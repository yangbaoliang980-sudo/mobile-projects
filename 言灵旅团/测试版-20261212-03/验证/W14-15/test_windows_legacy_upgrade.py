"""Usage: python -B -X utf8 test_windows_legacy_upgrade.py OLD_Player/Backend NEW_Player/Backend
Build a tiny synthetic pre-patch DB. Never opens a packaged or personal DB.
"""
import importlib.util
import json
import sqlite3
import sys
import tempfile
from contextlib import closing
from pathlib import Path

if len(sys.argv) != 3 or not __debug__:
    raise SystemExit(__doc__)
sys.dont_write_bytecode = True
old_dir, new_dir = [Path(p).resolve() for p in sys.argv[1:]]
sys.path[:0] = [str(new_dir), str(old_dir)]
import equipment_system as eq
assert Path(eq.__file__).parent.resolve() == new_dir
spec = importlib.util.spec_from_file_location("legacy_eq", old_dir / "equipment_system.py")
old = importlib.util.module_from_spec(spec)
spec.loader.exec_module(old)

C = "MOCK_P04_CHAR_001"
BASE = dict(max_hp=100, attack=20, defense=10)
CRYSTAL = "远征强化晶石"
OP = "equipmentBatchUpgrade"


def admission(path):
    who = dict(character_id=C, stats=dict(BASE))
    party = dict(members=[who], character_skills="learning-skills-v1")
    eq.pin(path, party)
    eq.apply(party)
    st = who["stats"]
    assert st["attack"] == st["atk_phys"] + st["atk_magic"]
    assert st["defense"] == st["def_phys"] + st["def_magic"]
    return {k: st[k] for k in BASE}


with tempfile.TemporaryDirectory(prefix="yl-legacy-") as td:
    path = str(Path(td) / "sample.sqlite3")
    old.view(path, {C})
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("INSERT INTO equipment_materials VALUES(?,?)", (CRYSTAL, 20))
        db.execute("INSERT INTO equipment_inventory VALUES('travel_blade',2)")
        db.executemany("INSERT INTO study_streak VALUES(?,1,1,4,3)",
                       [("2026-01-%02d" % i,) for i in range(1, 6)])
    old.mutate(path, dict(request_id="legacy-fill", op="equipmentFillEmpty", character_id=C, revision=0), {C})
    paid = dict(request_id="legacy-upgrade", op=OP, character_id=C, revision=1)
    original = old.mutate(path, paid, {C})
    before = eq.mutate(path, paid, {C})
    for k in ("items", "loadouts", "materials", "ledger", "growth", "revision"):
        assert before[k] == original[k]
    assert original["activities"]["streak"]["badge"] == 2
    assert before["activities"]["streak"]["badge"] == 5
    pre = eq.view(path, {C}, {C: BASE})["previews"][C][OP]
    assert pre["cost"][CRYSTAL] == 10 and len(original["ledger"]) == 2
    assert admission(path) == pre["before"]
    command = dict(paid, request_id="current-upgrade", revision=2)
    updated = eq.mutate(path, command, {C})
    assert updated == eq.mutate(path, command, {C})
    assert len(updated["ledger"]) == 3 and updated["ledger"][0]["amount"] == 10
    assert next(x["amount"] for x in updated["materials"] if x["name"] == CRYSTAL) == 0
    assert admission(path) == pre["after"]
    data = dict(platform=sys.platform, python=sys.version.split()[0], evidence="synthetic 02-to-03 database",
                legacy_receipt_preserved=True, historical_ledger_unchanged=True, old_badge=2, new_badge=5,
                active_days=5, new_price_level2_to_3=10, new_ledger_entries=1,
                battle_pin_apply_matches_preview=True, before=pre["before"], after=pre["after"])
    print(json.dumps(data, indent=2))
