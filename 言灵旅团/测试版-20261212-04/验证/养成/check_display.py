"""Read-only on the disposable synthetic inventory installation ONLY."""
from pathlib import Path
from contextlib import closing
import sqlite3,sys
path=Path(sys.argv[1]).resolve()/'Save'/'navigation.sqlite3'
with closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True)) as db:
    assert db.execute("SELECT count(*) FROM equipment_commands WHERE request IN ('test.seed.0','test.seed.1','test.seed.2')").fetchone()==(3,)
    for title,sql in [
        ('revision','SELECT revision FROM equipment_version'),
        ('slots',"SELECT slot,item_id FROM equipment_loadout WHERE character_id='MOCK_P04_CHAR_001' ORDER BY slot"),
        ('crystals',"SELECT amount FROM equipment_materials WHERE name='远征强化晶石'"),
        ('levels',"SELECT item_id,level FROM equipment_upgrade"),
        ('ledger',"SELECT op,name,amount FROM equipment_ledger ORDER BY seq")]:
        print(title,db.execute(sql).fetchall())
