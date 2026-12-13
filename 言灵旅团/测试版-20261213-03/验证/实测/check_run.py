"""Read-only check after the first UB. Pass the clean adventure test installation path."""
from contextlib import closing
from pathlib import Path
import json,sqlite3,sys
def read(path,sql):
 with closing(sqlite3.connect(path.resolve(strict=True).as_uri()+'?mode=ro',uri=True,timeout=3)) as db:
  return db.execute(sql).fetchall()
d=Path(sys.argv[1])/'Save'/'study-adventure'
s=json.loads(read(d/'session.sqlite','SELECT v FROM items WHERE k="active"')[0][0])
a=[v['action'] for v in s['action_log']]
assert s['admission']['stage_id']=='MOCK_P07_STAGE_002' and s['single_strike']
assert len(a)==8 and len(s['log'])==7
assert all(i['kind']=='normal' and i['required']==1 and i['ratings']==[3] and i['power']==4 for i in a[:-1])
energies={}
for i in a[:-1]:
 unit=i['actor']
 energies[unit]=energies.get(unit,0)+4
 assert i['charge']==energies[unit]
assert sorted(energies.values())==[8,8,12]
assert a[-1]['kind']=='ub' and a[-1]['required']==0 and not a[-1]['ratings']
assert a[-1]['actor']==a[0]['actor'] and a[-1]['charge']==2
energies[a[-1]['actor']]-=10
assert s['charge']==energies
assert len(s['hand'])==1 and s['action']['kind']=='normal'
q=read(d/'demo/collection.anki2','SELECT ease,count(*) FROM revlog WHERE ease>0 GROUP BY ease ORDER BY ease')
assert q==[(1,1),(3,7)],q
print(s['admission']['stage_id'],s['frame']['outcome'],'HP',[i['hp'] for i in s['frame']['units']])
print('orders',[i['kind'] for i in a],'ratings',len(s['log']),'energy',list(s['charge'].values()),'hand',len(s['hand']))
print('revlog (ease, count) incl. plaza',q)
print('PASS')
