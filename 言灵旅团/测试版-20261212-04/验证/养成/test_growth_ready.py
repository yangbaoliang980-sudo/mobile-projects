"""Run with python -B -X utf8 test_growth_ready.py /path/to/Backend [patch_dir]."""
import sys, sqlite3, tempfile
from contextlib import closing
from pathlib import Path
if not __debug__:
    raise RuntimeError("run without -O")
roots = [str(Path(s).resolve()) for s in sys.argv[1:][::-1]]
sys.path[:0] = roots
import equipment_system as eq
from character_skills import ex_skill
assert Path(eq.__file__).parent.resolve() == Path(roots[0])
hero = "CONTENT_CHAR_LINGZHI"
party = [hero]+["MOCK_P04_CHAR_%03d"%i for i in range(1,8)]
crystal = "远征强化晶石"
print(sys.platform, sys.version.split()[0])
with tempfile.TemporaryDirectory(prefix="synthetic-hero-") as td:
    dbfile = Path(td)/"inventory.sqlite"
    def ready(amount):
        with closing(sqlite3.connect(dbfile)) as db,db:
            db.execute("INSERT OR REPLACE INTO equipment_materials VALUES(?,?)",(crystal,amount))
        state = eq.player_snapshot(dbfile)
        assert next(x["amount"] for x in state["materials"] if x["name"]==crystal)==amount
        return state["growth_ready"]
    with closing(sqlite3.connect(dbfile)) as db,db:
        eq.schema(db)
        eq.ensure_character_meta(db, party)
        db.executemany("INSERT INTO equipment_skills(character_id,skill,level) VALUES(?,?,2)",
                       [(cid,sk) for cid in party for sk in ("ub","skill1","skill2","ex")
                        if sk!="ex" or ex_skill(cid,1)])
    assert not ex_skill(hero,1)
    actual = [ready(n) for n in (0,4,5,9,10,15,20,80)]
    print("crystals 0 4 5 9 10 15 20 80")
    print("ready", *actual)
    ready(5)
    def train(slot):
        eq.mutate(dbfile, dict(op="equipmentSkillUp",slot=slot,character_id=hero,
                               revision=0,request_id="skill-demo-"+slot),set(party))
    for sk in ("ub","skill1","skill2","ex"):
        try:
            train(sk)
        except ValueError as e:
            print(sk,str(e))
            assert ("尚未配置" if sk=="ex" else "不足") in str(e)
        else:
            raise AssertionError("accepted unavailable upgrade")
    with closing(sqlite3.connect(dbfile)) as db,db:
        assert eq._material_amount(db,crystal)==5
        db.execute("UPDATE equipment_skills SET level=1 WHERE character_id=? AND skill='ex'",(party[1],))
    print("available EX at 5",ready(5))
    assert ready(5)==1 and ready(4)==0
    assert actual==[0,0,0,0,1,1,2,8], "growth counter counted an EX that cannot be upgraded"
