"""Run with python -B -X utf8 test_growth_recovery.py /path/to/Backend [patch_dir]."""
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import patch
import sqlite3, sys, tempfile, unittest
sys.dont_write_bytecode = True
if not __debug__:
    raise RuntimeError("run without -O")
roots = [str(Path(s).resolve()) for s in sys.argv[1:][::-1]]
sys.path[:0] = roots
import auto_growth as ag
import equipment_system as eq
assert Path(ag.__file__).parent.resolve() == Path(roots[0])
CID = "MOCK_P04_CHAR_001"
OTHER = "MOCK_P04_CHAR_002"

class Recovery(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="growth-restart-")
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "nav.sqlite"
        self.chars = {CID, OTHER}
        self.trains = []
        members = [dict(character_id=x, level=1, xp_total=0,
                        stats=dict(max_hp=100, attack=20, defense=10)) for x in sorted(self.chars)]
        meta = NS(value=dict(characters=members))
        self.app = NS(ui_db=self.path, eco=NS(
            roster=lambda: members, status=lambda: dict(balance=0),
            train=lambda *args: self.trains.append(args),
            meta_wallet=NS(catalog=NS(character=lambda cid: dict(max_level=100))),
            store=NS(snapshot=lambda: NS(records={"meta": meta}))))
        self.choice = dict(character_id=CID, selection=["fills", "upgrades"])
        with closing(sqlite3.connect(self.path)) as db, db:
            eq.schema(db)
            db.execute("INSERT INTO equipment_inventory VALUES ('travel_blade',2)")
            db.execute("INSERT INTO equipment_materials VALUES ('远征强化晶石',10)")
            db.execute("INSERT INTO equipment_materials VALUES ('装备合成碎片',10)")
        self.plan = ag.preview(self.app, self.choice)
        assert self.plan["can_execute"] and self.plan["equipment"]["cost"] == 5
        self.cmd = dict(self.choice, request_id="demo.original", fingerprint=self.plan["fingerprint"])

    def state(self):
        return eq.view(self.path, self.chars)

    def interrupt(self, paid=False):
        real = eq.mutate
        def crash(*args):
            if paid:
                real(*args)
            raise OSError("injected restart")
        with patch.object(eq, "mutate", side_effect=crash), self.assertRaises(OSError):
            ag.execute(self.app, self.cmd)

    def earn_or_forge(self):
        eq.mutate(self.path, dict(op="equipmentForge", item_id="guard_mail", request_id="demo.forge",
                                 revision=self.state()["revision"]), self.chars)

    def test_01_unpaid_stale_releases_preview(self):
        self.interrupt()
        self.earn_or_forge()
        previous = self.state()
        with self.assertRaisesRegex(ValueError, "变化"):
            ag.execute(self.app, self.cmd)
        fresh = ag.preview(self.app, dict(self.choice, character_id=OTHER))
        print("requested", OTHER, "returned", fresh["character_id"],
              "preview revision", fresh["revision"], "actual", previous["revision"], flush=True)
        self.assertNotIn("pending_request", fresh, "an unpayable old plan still blocks new previews")
        self.assertEqual(fresh["character_id"], OTHER)
        self.assertEqual(fresh["revision"], previous["revision"])
        self.assertEqual(previous, self.state())
        self.assertFalse(self.trains)
        self.assertEqual(fresh["equipment"]["cost"], 10)
        with self.assertRaisesRegex(ValueError, "变化"):
            ag.execute(self.app, self.cmd)
        new = dict(self.choice, character_id=OTHER, request_id="demo.new", fingerprint=fresh["fingerprint"])
        self.assertTrue(ag.execute(self.app, new)["complete"])
        self.assertTrue(ag.execute(self.app, new)["replayed"])
        after = self.state()
        self.assertEqual(len(after["loadouts"]), 3)
        self.assertEqual([x["amount"] for x in after["ledger"] if x["op"] == "equipmentAuto"], [10])
        self.assertEqual({x["character_id"] for x in after["loadouts"]}, {OTHER})
        self.assertFalse(self.trains)

    def test_02_unchanged_unpaid_can_retry(self):
        self.interrupt()
        old = ag.preview(self.app, self.choice)
        self.assertEqual(old["pending_request"], self.cmd["request_id"])
        self.assertTrue(ag.execute(self.app, self.cmd)["complete"])
        self.assertEqual(len(self.state()["loadouts"]), 2)

    def test_03_paid_without_checkpoint_still_recovers(self):
        self.interrupt(paid=True)
        self.earn_or_forge()
        before = self.state()
        restore = ag.preview(self.app, dict(self.choice, character_id=OTHER))
        self.assertEqual(restore["pending_request"], self.cmd["request_id"])
        self.assertTrue(ag.execute(self.app, self.cmd)["complete"])
        self.assertTrue(ag.execute(self.app, self.cmd)["replayed"])
        self.assertEqual(before, self.state())
        self.assertEqual([x["amount"] for x in before["ledger"] if x["op"] == "equipmentAuto"], [5])

    def test_04_committed_level_pending_not_dropped(self):
        real = ag.current_plan
        def with_level(*args):
            plan = real(*args)
            del plan["fingerprint"]
            plan["level"] = dict(before=1, after=2, cost=3)
            plan["fingerprint"] = ag.digest(plan)
            return plan
        with patch.object(ag,"current_plan",side_effect=with_level):
            cmd = dict(self.cmd, fingerprint=ag.preview(self.app,self.choice)["fingerprint"])
            with patch.object(self.app.eco,"train",side_effect=OSError()), self.assertRaises(OSError):
                ag.execute(self.app, cmd)
        self.earn_or_forge()
        before = self.state()
        restore = ag.preview(self.app, self.choice)
        self.assertEqual(restore["completed_stage"], 1)
        self.assertTrue(ag.execute(self.app,cmd)["complete"])
        self.assertEqual(len(self.trains),1)
        self.assertEqual(before, self.state())

if __name__ == "__main__":
    print(sys.platform, sys.version.split()[0], flush=True)
    unittest.main(argv=[sys.argv[0]],verbosity=2)
