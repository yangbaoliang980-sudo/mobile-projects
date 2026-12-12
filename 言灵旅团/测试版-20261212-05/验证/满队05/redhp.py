"""仅复核回廊守卫与前排的战斗内生命。"""
from pathlib import Path
import sys,json,sqlite3
from contextlib import closing
with closing(sqlite3.connect((Path(sys.argv[1])/'Save/study-adventure/session.sqlite').resolve().as_uri()+'?mode=ro',uri=True))as db:
 s=json.loads(db.execute("select v from items where k='active'").fetchone()[0]);assert s['source']['demo']
 for a in s["action_log"]:
  print(a['before']['turn'],[u["hp"]for u in a["before"]["units"]],"->",[u["hp"]for u in a["after"]["units"]])
