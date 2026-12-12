"""Run beside test_growth_recovery.py with two paths: Backend03 and either Backend04 or a directory containing both changed modules."""
from contextlib import closing
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from unittest.mock import patch
import sqlite3, sys
from test_growth_recovery import Recovery, ag, eq, OTHER
if len(sys.argv)!=3:
    raise SystemExit(__doc__)

def read(name):
    spec=spec_from_file_location('old_'+name, Path(sys.argv[1])/(name+'.py'))
    lib=module_from_spec(spec)
    spec.loader.exec_module(lib)
    return lib

old=read("auto_growth")
old.eq=read("equipment_system")
print(sys.platform, sys.version.split()[0])
for paid in [False,True]:
    fixture=Recovery("test_01_unpaid_stale_releases_preview")
    fixture.setUp()
    try:
        app=fixture.app
        with closing(sqlite3.connect(app.ui_db)) as db,db:
            db.executemany("INSERT INTO study_streak VALUES(?,1,1,4,3)",
                           [(f"2026-01-{d:02d}",) for d in range(1,6)])
        original=old.preview(app,fixture.choice)
        assert fixture.plan==original
        run=old.eq.mutate
        def stop(*args):
            if paid:
                run(*args)
            raise OSError('interrupted')
        with patch.object(old.eq,'mutate',side_effect=stop),fixture.assertRaises(OSError):
            old.execute(app,fixture.cmd)
        previous=old.eq.view(fixture.path,fixture.chars)
        old.eq.mutate(fixture.path,dict(op="equipmentForge",item_id="guard_mail",
            request_id="old.user.forge",revision=previous["revision"]),fixture.chars)
        before=old.eq.view(fixture.path,fixture.chars)
        with patch.object(old.eq, "mutate", side_effect=RuntimeError("cannot use v03 during recovery")):
            new=ag.preview(app,dict(fixture.choice,character_id=OTHER))
            assert bool(new.get("pending_request"))==paid
            assert before==fixture.state()
            if paid:
                assert new["pending_request"]==fixture.cmd["request_id"]
                assert ag.execute(app, fixture.cmd)["complete"]
            else:
                assert new["character_id"]==OTHER
                with fixture.assertRaisesRegex(ValueError,"变化"):
                    ag.execute(app,fixture.cmd)
        assert before==fixture.state()
        assert before["activities"]["streak"]["badge"]==5
        ledger=[x["amount"] for x in before["ledger"] if x["op"]=="equipmentAuto"]
        assert ledger==([5] if paid else [])
        print("paid",paid,"pending",bool(new.get("pending_request")),"ledger",ledger,"badge",5,"state preserved")
    finally:
        fixture.doCleanups()
