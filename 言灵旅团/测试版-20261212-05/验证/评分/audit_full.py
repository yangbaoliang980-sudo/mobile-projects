"""Read-only verification of a manual04 sample. Never point this script at a player save."""
import sqlite3,json
from pathlib import Path
from contextlib import closing
d=Path('W16-fixture').resolve()
assert (d/'sample-only.marker').read_text()=='manual04-full'
base=d/'study-adventure'
def sql(path,statement):
    with closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True)) as conn:
        return conn.execute(statement).fetchall()
s=json.loads(sql(base/'session.sqlite',"select v from items where k='active'")[0][0])
assert s['source']['demo'] and s['admission']['stage_id']=='CONTENT_STAGE_KILNWORK-DUEL.TARGET'
reviews=sql(base/'demo/collection.anki2','select id,cid,ease from revlog where ease>0 order by id')
receipts=[]
for entry in s['log']:
    file=base/s['id']/(entry['request']+'.json')
    assert file.resolve().is_relative_to(base) and file.with_suffix('.intent').is_file()
    row=json.loads(file.read_bytes())['review']
    assert row==json.loads(file.with_suffix('.intent').read_bytes())==entry['review']['review']
    assert row[1:]==[entry['card']['id'],entry['rating']]
    receipts.append(tuple(row))
assert sorted(receipts)==reviews and len(reviews)==len(set(reviews))==93
print('valid ratings, receipts, matching plans, distinct native rows:',len(reviews))
print('actions',len(s['action_log']),'last card count',len(s['action_log'][-1]['action']['ratings']))
print('turn',s['frame']['turn'],'outcome',s['frame']['outcome'],'enemy hp',[u['hp'] for u in s['frame']['units'] if u['side']=='ENEMY'])
print('hand',len(s['hand']),'pending',bool(s['pending']),'pending action',bool(s.get('pending_action')))
