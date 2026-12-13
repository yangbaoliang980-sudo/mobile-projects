"""只读核对刚完成的示例战，不修改存档。"""
import sys,json,sqlite3
from pathlib import Path
from contextlib import closing
folder=Path(sys.argv[1])
with closing(sqlite3.connect((folder/'Save/study-adventure/session.sqlite').resolve().as_uri()+'?mode=ro',uri=True)) as db:
 s=json.loads(db.execute("select v from items where k='active'").fetchone()[0])
assert s['source']['demo'] and s['frame']['outcome']=='WIN'
sys.path.insert(0,str((folder/'Player/Backend').resolve()))
import study_adventure
print(s['admission']['stage_id'])
print('first',s['log'][0]['card']['summary'],s['log'][0]['rating'])
print(study_adventure.journey_line(s))
