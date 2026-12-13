"""Copy only the previous synthetic demo and prepare a resource-boundary test.
Run in an unused clone of this Windows build (no Save). Never pass a real save.
"""
import shutil,sqlite3,sys
from contextlib import closing
from pathlib import Path
src=Path(sys.argv[1]);dest=Path(sys.argv[2])/'Save'
assert src.name=='Save' and (src/'synthetic-p12-journal.sqlite3').is_file()
assert 'YL_CANDIDATE_DEMO_ONLY=1' in (dest.parent/'Start-Yanling.cmd').read_text('utf8')
assert not dest.exists()
shutil.copytree(src,dest)
with closing(sqlite3.connect(dest/'navigation.sqlite3')) as db,db:
 assert dict(db.execute('select * from equipment_inventory'))==dict(wind_boots=1,healing_ring=2,guard_mail=1)
 assert db.execute('select * from equipment_loadout').fetchall()==[('MOCK_P04_CHAR_002','accessory','healing_ring')]
 db.executemany('update equipment_materials set amount=? where name=?',[(30,'装备合成碎片'),(20,'角色记忆碎片')])
 assert db.total_changes==2
 db.execute('update equipment_version set revision=revision+1')
