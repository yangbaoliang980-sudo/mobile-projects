"""Compare two isolated manual04-full snapshots. Run after App.close(), with Python -B.
Read only the dedicated fixture and its prior, private backup. Never target real study data."""
from contextlib import closing
from pathlib import Path
from datetime import datetime,timezone
import json,sys,sqlite3
def load(p):
    d=Path(p).resolve(strict=True)
    assert (d/'sample-only.marker').read_text()=='manual04-full'
    root=d/'study-adventure'
    def rows(f,sql):
        file=(root/f).resolve(strict=True)
        assert file.is_relative_to(root)
        with closing(sqlite3.connect(file.as_uri()+'?mode=ro&immutable=1',uri=True)) as db:
            assert not (file.parent/(file.name+'-wal')).exists() or not (file.parent/(file.name+'-wal')).stat().st_size
            return db.execute(sql).fetchall()
    s=json.loads(rows('session.sqlite',"select v from items where k='active'")[0][0])
    assert s['source']['demo'] is True and s['admission']['stage_id']=='CONTENT_STAGE_KILNWORK-DUEL.TARGET'
    assert len(s['log'])==93 and len(s['action_log'])==24 and len(s['action_log'][-1]['action']['ratings'])==1
    f='demo/collection.anki2'
    cards=rows(f,'select * from cards order by id')
    review=rows(f,'select * from revlog order by id')
    crt=rows(f,'select crt from col')[0][0]
    print('created UTC',datetime.fromtimestamp(crt,timezone.utc).isoformat())
    print('review distribution (queue, due day, interval, cards)', rows(f,'select queue,due,ivl,count(*) from cards group by queue,due,ivl order by due'))
    print('ratings, actions, turn, remaining hp',len(s['log']),len(s['action_log']),s['frame']['turn'],[u['hp'] for u in s['frame']['units'] if u['side']=='ENEMY'])
    print('stored prompt',s.pop('draw_issue',None))
    return s,cards,review
original=load(sys.argv[1])
latest=load(sys.argv[2])
assert original==latest
print('PASS active session excluding hint, all card rows and entire revlog unchanged')
