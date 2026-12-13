"""Read only the controlled copy used in continue_tower.py after closing the client."""
from pathlib import Path
from contextlib import closing
import sys,os,sqlite3,json
g=Path(sys.argv[1]).resolve(strict=True)
assert __debug__ and (g/'isolated-tower-only').read_text()=='tower-old-forward'
root=g/'Save'
def rows(name,sql):
    f=(root/name).resolve(strict=True)
    assert f.is_relative_to(g)
    with closing(sqlite3.connect(f.as_uri()+'?mode=ro',uri=True)) as db:
        return db.execute(sql).fetchall()
s=json.loads(rows('study-adventure/session.sqlite',"select v from items where k='active'")[0][0])
assert s['source']['demo'] and s['admission']['stage_id']=='MOCK_P07_STAGE_005'
print('round | kind | actor | reviews | HP before -> after')
for a in s['action_log']:
    before=a['before']
    after=a['after']
    slot=next(u['slot']+1 for u in before['units'] if u['unit_id']==a['action']['actor'])
    print(before['turn'],a['action']['kind'],slot,len(a['action']['ratings']),before['units'][-1]['hp'],'->',after['units'][-1]['hp'])
n=len(s['log'])
e=rows('study-adventure/demo/collection.anki2','SELECT ease,count(*) FROM revlog WHERE ease > 0 GROUP BY ease')
print('native reviews',e)
assert e==[(3,n+69)]
assert len({c['request'] for c in s['log']})==n
ub=sum(a['action']['kind']=='ub' for a in s['action_log'])
assert len(s['action_log'])==n+ub
print('stage',s['admission']['stage_id'],'status',s['frame']['outcome'],'turn',s['frame']['turn'],'normal',n,'UB',ub,'reviews',n,'hand',len(s['hand']))
print('hint',s.get('draw_issue'))
print('reward receipts',rows('navigation.sqlite3','select count(*) from player_exp_receipts')[0][0])
