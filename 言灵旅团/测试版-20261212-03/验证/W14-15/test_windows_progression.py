"""Offline Windows progression regression. Usage: python -B -X utf8 test_windows_progression.py PATH_TO_Player/Backend [patched_module_dir]
Only synthetic receipts in a TemporaryDirectory. Does not launch the game or any Anki client.
"""
import datetime as dt
import itertools
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import traceback
from contextlib import closing
from unittest.mock import patch

sys.dont_write_bytecode = True
if not __debug__:
    raise RuntimeError("Run without -O")
if len(sys.argv) not in (2, 3):
    raise SystemExit(__doc__)
imports = [str(Path(x).resolve()) for x in reversed(sys.argv[1:])]
sys.path[:0] = imports
import equipment_system as eq
import equipment_drops as drops
import auto_growth as auto
assert Path(eq.__file__).parent.resolve() == Path(imports[0])

CID = "MOCK_P04_CHAR_001"
BASE = dict(max_hp=100, attack=20, defense=10)
M = "远征强化晶石"
F = "装备合成碎片"
S = "角色记忆碎片"
O = "属性原石"
T = "冒险扭蛋券"
B = "travel_blade"
BATCH = "equipmentBatchUpgrade"
counter = itertools.count()
observed = {}


class Fixture:
    def __init__(self, root, key):
        self.path = str(root / (key + ".sqlite3"))
        self.read()

    def read(self):
        return eq.view(self.path, {CID}, {CID: BASE})

    def seed(self, items=None, materials=None):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.executemany("INSERT OR REPLACE INTO equipment_inventory VALUES(?,?)", (items or {}).items())
            db.executemany("INSERT OR REPLACE INTO equipment_materials VALUES(?,?)", (materials or {}).items())

    def body(self, op, **params):
        return dict(op=op, character_id=CID, revision=self.read()["revision"],
                    request_id="synthetic-%04d" % next(counter), **params)

    def run(self, command):
        return eq.mutate(self.path, command, {CID})

    def do(self, op, **params):
        return self.run(self.body(op, **params))

    def reject(self, command, text):
        old = self.read()
        try:
            self.run(command)
        except ValueError as exc:
            assert text in str(exc), str(exc)
        else:
            raise AssertionError("Command unexpectedly accepted")
        assert self.read() == old, "Rejected command changed state"

    def new_process(self, command):
        # Reopen the same disposable DB in an independent Python process and retry.
        old = self.read()
        code = """
import json,sys
paths,path,cmd,who,stats=json.load(sys.stdin)
sys.path[:0]=paths
import equipment_system as eq
eq.mutate(path,cmd,{who})
print(json.dumps(eq.view(path,{who},{who:stats})))
"""
        result = subprocess.run([sys.executable, "-I", "-B", "-X", "utf8", "-c", code],
                                input=json.dumps([imports, self.path, command, CID, BASE]),
                                capture_output=True, text=True, encoding="utf-8", timeout=60)
        assert result.returncode == 0, "Independent process failed"
        assert json.loads(result.stdout) == json.loads(json.dumps(old)), "State changed on restart"


def mats(state):
    return {r["name"]: r["amount"] for r in state["materials"]}


def items(state):
    return {r["item_id"]: r for r in state["items"]}


def projection(state):
    stats = eq.character_projection(state, dict(character_id=CID, stats=BASE))["combat_stats"]
    return {k: stats[k] for k in BASE}


def duplicate(root):
    f = Fixture(root, "duplicates")
    f.seed({B: 2}, {M: 10})
    f.do("equipmentFillEmpty")
    old = f.read()
    p = old["previews"][CID][BATCH]
    automatic = auto.equipment_plan(old, old["growth"][CID], CID, False, ["upgrades"])
    assert len(old["loadouts"]) == 2 and f.read() == old
    command = f.body(BATCH)
    f.run(command)
    after = f.read()
    f.run(command)
    assert f.read() == after
    f.reject(dict(command, op="equipmentFillEmpty"), "冲突")
    f.reject(dict(command, request_id="stale-synthetic"), "已变化")
    f.new_process(command)
    price = mats(old)[M] - mats(after)[M]
    observed["W14"] = dict(preview=p["cost"][M], auto=automatic["cost"], charged=price,
                            ledger=len(after["ledger"]), level=items(after)[B]["level"],
                            hp_delta=projection(after)["max_hp"] - projection(old)["max_hp"],
                            attack_delta=projection(after)["attack"] - projection(old)["attack"],
                            replay_after_process_restart=True)
    assert projection(old) == p["before"] and projection(after) == p["after"]
    assert projection(after)["max_hp"] - projection(old)["max_hp"] == 8
    assert projection(after)["attack"] - projection(old)["attack"] == 2
    assert items(after)[B]["level"] == 2
    assert p["cost"][M] == price == automatic["cost"] == 5, "Duplicate slot overcharge"
    assert len(after["ledger"]) == 1 and after["ledger"][0]["amount"] == 5


def limits(root):
    f = Fixture(root, "price")
    f.seed({B: 2}, {M: 4})
    f.do("equipmentFillEmpty")
    command = f.body(BATCH)
    f.reject(command, "不足")
    f.seed(materials={M: 5})
    f.run(command)
    f.run(command)
    assert mats(f.read())[M] == 0
    f.seed({"guard_mail": 2, "healing_ring": 1, "star_charm": 1}, {M: 24})
    f.do("equipmentFillEmpty")
    command = f.body(BATCH)
    before = f.read()
    assert len(before["loadouts"]) == 6
    assert before["previews"][CID][BATCH]["cost"][M] == 25  # 10 + 5 + 5 + 5
    f.reject(command, "不足")
    f.seed(materials={M: 25})
    f.run(command)
    after = f.read()
    assert projection(after) == before["previews"][CID][BATCH]["after"]
    assert mats(after)[M] == 0
    assert [items(after)[i]["level"] for i in [B, "guard_mail", "healing_ring", "star_charm"]] == [3, 2, 2, 2]
    f.seed(materials={M: 900})
    for _ in range(8):
        f.do(BATCH)
    assert all(items(f.read())[row["item_id"]]["level"] == 10 for row in after["loadouts"])
    assert BATCH not in f.read()["previews"][CID]
    f.reject(f.body(BATCH), "没有可强化")
    observed["price"] = dict(two_slots=[4, 5], six_slots=[24, 25], max_level=10)


def early(root):
    f = Fixture(root, "early")
    f.seed(materials={F: 9})
    command = f.body("equipmentForge", item_id=B)
    f.reject(command, "不足")
    f.seed(materials={F: 10})
    f.run(command)
    f.run(command)
    assert mats(f.read())[F] == 0 and items(f.read())[B]["owned"] == 1
    before = f.read()
    assert before["fill_previews"][CID] and f.read() == before  # abandon an unapplied preview
    f.do("equipmentFillEmpty")
    f.seed(materials={F: 30})
    for _ in range(2):
        f.do("equipmentForge", item_id=B)
    f.reject(f.body("equipmentCraft", item_id=B+"_r2"), "不足")
    f.do("equipmentForge", item_id=B)
    command = f.body("equipmentCraft", item_id=B+"_r2")
    f.run(command)
    f.run(command)
    state = f.read()
    assert items(state)[B]["owned"] == 1 and items(state)[B]["available"] == 0
    assert items(state)[B+"_r2"]["owned"] == 1 and mats(state)[F] == 0
    observed["early"] = dict(forge=[9, 10], craft_free=[2, 3], equipped_retained=True,
                             abandoned_preview_unchanged=True)


def growth(root):
    f = Fixture(root, "progress")
    f.seed({B: 6, "guard_mail": 6, "healing_ring": 6}, {M: 225, S: 300+50+90+100, O: 29})
    f.reject(f.body("equipmentRankUp"), "空槽")
    for rank in range(2, 5):
        f.do("equipmentFillEmpty")
        before = f.read()
        f.do("equipmentRankUp")
        after = f.read()
        assert after["growth"][CID]["rank"] == rank and not after["loadouts"]
        assert projection(after) == before["previews"][CID]["equipmentRankUp"]["after"]
        assert sum(x["owned"] for x in after["items"]) == 6*(4-rank)
    f.reject(f.body("equipmentRankUp"), "最高")
    for star in range(2, 7):
        f.do("blossom")
        assert f.read()["growth"][CID]["star"] == star
    f.reject(f.body("blossom"), "满星")
    command = f.body("unlockUnique")
    f.reject(command, "不足")  # verify rollback of first resource
    f.seed(materials={O: 30})
    f.run(command)
    f.reject(f.body("unlockUnique"), "已解锁")
    for lv in range(2, 11):
        f.do("upgradeUnique")
        assert f.read()["growth"][CID]["unique"]["level"] == lv
    f.reject(f.body("upgradeUnique"), "上限")
    f.seed(materials={M: 50, S: 99})
    command = f.body("upgradeUniqueSP")
    f.reject(command, "不足")
    f.seed(materials={S: 100})
    preview = f.read()["previews"][CID]["upgradeUniqueSP"]
    f.run(command)
    f.new_process(command)
    after = f.read()
    assert projection(after) == preview["after"]
    assert all(mats(after)[x] == 0 for x in [M, S, O])
    assert after["growth"][CID]["unique"]["sp_level"] == 1
    f.reject(f.body("upgradeUniqueSP"), "已完成")
    observed["growth"] = dict(rank=4, star=6, unique=10, SP=1, dual_resource_rollback=True,
                              replay_after_process_restart=True)


def daily(root):
    f = Fixture(root, "calendar")
    real = dt.datetime

    class Clock(real):
        @classmethod
        def now(cls, tz=None):
            return instant.astimezone(tz) if tz else instant.replace(tzinfo=None)

    zero = real(2026, 1, 1, 3, tzinfo=dt.timezone.utc)
    instant = zero - dt.timedelta(seconds=1)
    badges = []
    f.seed(materials={S: 150})
    with patch.object(eq.datetime, "datetime", Clock):
        assert eq.jst_day() == "2025-12-31"
        assert f.read()["activities"]["streak"]["active_days"] == 0
        for day in range(1, 12):
            # One intentionally missed calendar day after the second victory.
            instant = zero + dt.timedelta(days=day-1+int(day >= 3))
            before = f.read()
            assert before["activities"]["streak"]["active_days"] == day-1
            assert not before["activities"]["missions"]["claimable"]
            assert before["activities"]["recruit"]["used"] == 0
            if day == 2:
                replayed = f.run(claim)
                assert replayed["mission_claim"] == receipt and f.read() == before
                drops.award(f.path, battle)
                assert f.read() == before
                f.run(pull)
                assert f.read() == before
            battle = dict(id="example-%02d" % day, settlement={"decision": "COMMIT"},
                          frame={"outcome": "WIN"},
                          admission={"stage_id": "example", "party": {"character_skills": "learning-skills-v1"}},
                          log=[dict(rating=r, review=dict(review=[int(instant.timestamp()*1000)+k, 100+k, r]))
                               for k, r in enumerate([3, 4, 3, 1])])
            drops.award(f.path, battle)
            after = f.read()
            drops.award(f.path, battle)
            assert f.read() == after and after["player"]["total_battles"] == day
            st = after["activities"]["streak"]
            assert (st["battles"], st["clears"], st["cards"], st["correct"]) == (1, 1, 4, 3)
            assert st["active_days"] == day
            badges.append(st["badge"])
            assert after["activities"]["missions"]["claimable"] == 3
            claim = f.body("claimMission", item_id="all")
            receipt = f.run(claim)["mission_claim"]
            assert receipt["rewards"] == dict(shards=15, stones=15, crystals=30)
            assert f.run(claim)["mission_claim"] == receipt
            balance = mats(f.read())
            assert balance[S] == mats(after)[S] + 15 and balance[M] == mats(after)[M] + 30
            assert f.do("claimMission", item_id="all")["mission_claim"]["names"] == []
            assert mats(f.read()) == balance
            if day == 1:
                for n in range(1, 4):
                    pull = f.body("tenPull")
                    old = f.read()
                    draw = f.run(pull)["recruit_result"]
                    assert draw["used"] == n and len(draw["results"]) == 10
                    shards = sum(x["amount"] for x in draw["results"] if x["kind"] == "shard")
                    assert mats(f.read())[S] == mats(old)[S] - 30 + shards
                    assert f.run(pull)["recruit_result"] == draw
                    assert f.read()["last_recruit_result"] == draw
                f.reject(f.body("tenPull"), "次数已用完")
                instant = zero + dt.timedelta(days=1, seconds=-1)
                assert eq.jst_day() == "2026-01-01"
                assert f.read()["activities"]["recruit"]["used"] == 3
            if day == 2:
                assert eq.jst_day() == "2026-01-02"
                assert f.do("tenPull")["recruit_result"]["used"] == 1
        assert f.read()["player"]["player_level"] >= 2
        observed["W15"] = dict(badges=badges, active_days=11, skipped_days=1,
                                reset="11:59:59 -> 12:00:00 JST", victory_receipts=11,
                                daily_claim_replay=True, ten_pull_daily_limit=3,
                                player_level=f.read()["player"]["player_level"])
        assert badges == [None, 2, 3, 3, 5, 5, 5, 5, 5, 10, 10], "Wrong highest unlocked badge"


def main():
    result = dict(platform=sys.platform, python=sys.version.split()[0], evidence="synthetic SQLite/backend",
                  passed=[], failed=[], observations=observed)
    with tempfile.TemporaryDirectory(prefix="yl-growth-") as td:
        for scenario in (duplicate, limits, early, growth, daily):
            try:
                scenario(Path(td))
            except Exception as exc:
                line = traceback.extract_tb(exc.__traceback__)[-1].lineno
                result["failed"].append(dict(case=scenario.__name__, error=type(exc).__name__, line=line))
            else:
                result["passed"].append(scenario.__name__)
    print(json.dumps(result, indent=2))
    return bool(result["failed"])


if __name__ == "__main__":
    sys.exit(main())
