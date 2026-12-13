"""Read-only audit of the observed 02/03 drops, after returning to the map from three desk scores. New drops vary by battle ID."""
from pathlib import Path
from contextlib import closing
import sqlite3,sys,json
root=Path(sys.argv[1])/'Save'
def read(path,sql):
 with closing(sqlite3.connect(path.resolve(strict=True).as_uri()+'?mode=ro',uri=True,timeout=4)) as db:
  return db.execute(sql).fetchall()
gear=root/'navigation.sqlite3'
d=root/'study-adventure'
read_gear=lambda table:read(gear,'SELECT * FROM '+table)
m=dict(read_gear('equipment_materials'))
l=sorted(read_gear('equipment_loadout'))
version=sys.argv[2]
amount,items={'02':(6,[('armor','guard_mail'),('weapon','travel_blade')]),'03':(5,[('accessory','healing_ring'),('armor','guard_mail')])}[version]
assert m['装备合成碎片']==amount and m['角色记忆碎片']==amount
assert l==[('MOCK_P04_CHAR_001',slot,item) for slot,item in items]
print('snapshot',version)
assert len(read_gear('equipment_commands'))==1
print('worn',l,'one request','equipment and memory',m['装备合成碎片'],m['角色记忆碎片'])
desk=json.loads(read(d/'session.sqlite','SELECT v FROM items WHERE k="reviewDesk.active"')[0][0])
battle=json.loads(read(d/'session.sqlite','SELECT v FROM items WHERE k="active"')[0][0])
assert len(desk['log'])==3 and not desk['pending'] and desk['ended']
assert len(battle['log'])==7 and len(battle['action_log'])==8
assert len(battle['hand'])==1 and battle['frame']['outcome']=='ONGOING'
rev=read(d/'demo/collection.anki2','SELECT ease,count(*) FROM revlog WHERE ease>0 GROUP BY ease ORDER BY ease')
assert rev==[(1,2),(3,9)]
print('desk rated three, ended, tower remains at seven ratings, eight actions and one reserved card')
print('valid revlog totals',rev)
print('PASS')
