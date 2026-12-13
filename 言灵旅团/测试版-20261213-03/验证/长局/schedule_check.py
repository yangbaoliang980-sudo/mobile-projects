"""Read-only for the original dedicated manual04-full fixture. Never open a personal collection."""
from contextlib import closing
from pathlib import Path,PureWindowsPath
from datetime import datetime,timezone,timedelta
import json,sqlite3,sys
d=Path(sys.argv[1]).resolve(strict=True)
assert __debug__ and d.name=='W16-fixture' and (d/'sample-only.marker').read_text()=='manual04-full'
def read(name,query):
    path=(d/'study-adventure'/name).resolve(strict=True)
    assert path.is_relative_to(d)
    assert not any(path.with_name(path.name+ext).exists() and path.with_name(path.name+ext).stat().st_size for ext in ('-wal','-journal'))
    with closing(sqlite3.connect(path.as_uri()+'?mode=ro&immutable=1',uri=True)) as db:
        return db.execute(query).fetchall()
s=json.loads(read('session.sqlite',"select v from items where k='active'")[0][0])
assert s['source']['demo'] and s['admission']['stage_id']=='CONTENT_STAGE_KILNWORK-DUEL.TARGET'
f='demo/collection.anki2'
assert PureWindowsPath(s['source']['file'])==PureWindowsPath('Z:'+str(d/'study-adventure'/f))
assert s['frame']['outcome']=='ONGOING' and not s['hand']
print(datetime.now(timezone.utc).isoformat(),'sample marker, exact demo path and stage ID verified')
print('reviews, actions, final action cards, hand',len(s['log']),len(s['action_log']),len(s['action_log'][-1]['action']['ratings']),len(s['hand']))
print('turn, enemy hp',s['frame']['turn'],[u['hp'] for u in s['frame']['units'] if u['side']=='ENEMY'])
print('stored prompt',s.get('draw_issue'))
anchor=datetime.fromtimestamp(read(f,'select crt from col')[0][0],timezone.utc)
for queue,day,count in read(f,"SELECT queue,due,count(*) FROM cards GROUP BY queue,due ORDER BY due"):
    assert queue==2
    print('queue',queue,'day',day,'cards',count,'UTC date based on collection day zero',(anchor+timedelta(days=day)).date())
