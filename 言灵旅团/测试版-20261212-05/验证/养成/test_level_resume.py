"""Real temporary Economy + equipment service. No player data or Anki session."""
import gc, sqlite3, sys, tempfile
from importlib.util import module_from_spec, spec_from_file_location
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import patch
if not __debug__:
    raise RuntimeError("Run without -O")
sys.path[:0]=[str(Path(s).resolve()) for s in sys.argv[1:][::-1]]
from economy.service import Economy
import auto_growth as ag
import equipment_system as eq
assert Path(ag.__file__).resolve().parent==Path(sys.argv[-1]).resolve()
spec=spec_from_file_location("source_growth",Path(sys.argv[1])/"auto_growth.py")
source=module_from_spec(spec)
spec.loader.exec_module(source)

def run(mode):
    with tempfile.TemporaryDirectory(prefix="demo-level-") as td:
        eco=Economy(Path(td))
        app=NS(eco=eco,ui_db=eco.progression_path)
        with closing(sqlite3.connect(app.ui_db)) as db,db:
            eq.schema(db)
            eq.grant_battle_exp(db,"demo.init",100)
            db.execute("INSERT INTO equipment_materials VALUES (?,?)",("远征强化晶石",50))
        cid,other=[m["character_id"] for m in eco.roster()[:2]]
        eco.deliver("demo.train.initial")
        eco.deliver("demo.train.spare")
        choice=dict(character_id=cid,selection=["skills","level"])
        plan=source.preview(app,choice)
        assert plan["level"]==dict(before=1,after=2,cost=4) and plan["equipment"]["cost"]==20 and plan["token_have"]==8
        cmd=dict(choice,request_id="auto.demo.01",fingerprint=plan["fingerprint"])
        actual=eco.train
        def stop(*args):
            if mode=="after_debit":
                actual(*args)
            raise OSError("injected restart")
        try:
            with patch.object(eco,"train",side_effect=stop):
                source.execute(app,cmd)
        except OSError as error:
            assert str(error)=="injected restart"
        else:
            raise AssertionError("failed to reach injection")
        def snapshot():
            with closing(sqlite3.connect(app.ui_db)) as db:
                gems=eq._material_amount(db,"远征强化晶石")
                ledger=db.execute("SELECT COUNT(*) FROM equipment_ledger WHERE op='equipmentAuto'").fetchone()[0]
                row=db.execute("SELECT stage,done FROM auto_growth_jobs WHERE request=?",(cmd["request_id"],)).fetchone()
            level=next(m["level"] for m in eco.roster() if m["character_id"]==cid)
            return gems,ledger,level,eco.status()["balance"],row
        assert snapshot()[:2]==(30,1)
        if mode=="external":
            actual(cid,"demo.manual.train",1)
        prior=snapshot()
        print(mode, "prior", prior, flush=True)
        if mode=="before_debit":
            assert prior==(30,1,1,8,(1,0))
        else:
            assert prior==(30,1,2,4,(1,0))
        another=dict(choice,character_id=other)
        old=ag.preview(app,another)
        print("preview requested",other,"returned",old["character_id"],flush=True)
        print("retry cost: crystals",old["equipment"]["cost"],"tokens",(old["level"] or {}).get("cost",0),"held",old["crystal_have"],old["token_have"],flush=True)
        assert old["pending_request"]==cmd["request_id"]
        assert old["fingerprint"]==cmd["fingerprint"] and old["selection"]==choice["selection"]
        assert snapshot()==prior
        try:
            result=ag.execute(app,cmd)
        except ValueError as error:
            print("retry failed",str(error),flush=True)
            assert snapshot()==prior
            assert ag.preview(app,another)["character_id"]==other,"stale level request blocked the second character"
            raise
        assert old["equipment"]["cost"]==0 and old["crystal_have"]==30 and old["token_have"]==prior[3]
        assert old["level"]==(plan["level"] if mode=="before_debit" else None)
        assert result["complete"] and ag.execute(app,cmd)["replayed"]
        assert snapshot()==(30,1,2,4,(2,1)),snapshot()
        new=ag.preview(app,another)
        assert new["character_id"]==other and "pending_request" not in new
        print(mode,"final",snapshot(),"next character",new["character_id"],flush=True)
        check_collision(app,cmd)
        gc.collect()
def check_collision(app,cmd):
    try:
        ag.execute(app,dict(cmd,fingerprint="another"))
    except ValueError as error:
        assert "冲突" in str(error)
        return
    raise AssertionError("accepted changed fingerprint")
if __name__=="__main__":
    print(sys.platform,sys.version.split()[0],"Tuple: crystals, ledger count, level, tokens, (stage,done)",flush=True)
    for mode in ("external","before_debit","after_debit"):
        run(mode)
    print("PASS")
