"""Point only a private copy of the sample made with manual04 at its own Anki demo.
Run inside a disposable workspace. Never use player data or an original fixture.
"""
import sqlite3,json
from pathlib import Path
from contextlib import closing
root=Path('W16-fixture').resolve(strict=True)
assert (root/'sample-only.marker').read_text()=='manual04-full'
f=root/'study-adventure/demo/collection.anki2'
assert f.is_file() and not f.is_symlink()
with closing(sqlite3.connect(root/'study-adventure/session.sqlite')) as db:
    raw=db.execute("select v from items where k='active'").fetchone()[0]
    s=json.loads(raw)
    assert s['source']['demo'] is True and s['admission']['stage_id']=='CONTENT_STAGE_KILNWORK-DUEL.TARGET'
    assert len(s['log'])==93 and not s['hand'] and len(s['action_log'])==24
    old=s['source']['file']
    assert old.endswith(r'\W16-fixture\study-adventure\demo\collection.anki2')
    new=str(f) if f.drive else 'Z:'+str(f).replace('/','\\')
    assert old!=new
    s['source']['file']=new
    updated=raw.replace(json.dumps(old),json.dumps(new))
    assert json.loads(updated)==s
    with db:db.execute("update items set v=? where k='active'",(updated,))
print('Only source.file redirected to the local copy. No change to the original fixture, deck, schedule or progress.')
