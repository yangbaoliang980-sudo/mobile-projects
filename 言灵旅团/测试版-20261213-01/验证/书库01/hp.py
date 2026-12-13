"""只读核对队员与封印看守的生命和护盾，不输出标识。"""
from pathlib import Path
import sys,json,sqlite3
from contextlib import closing
with closing(sqlite3.connect((Path(sys.argv[1])/'Save/study-adventure/session.sqlite').resolve().as_uri()+'?mode=ro',uri=True))as db:
 s=json.loads(db.execute("select v from items where k='active'").fetchone()[0]);assert s['source']['demo']
 def hp(f): return '|'.join(str(u['hp'])+'+'+str(u.get('shield',0)) for u in f['units'])
 print('round,kind,slot,before_hp+shield,after_hp+shield')
 for a in sorted(s["action_log"]+s.get("turn_log",[]),key=lambda a:a["before"]["revision"]):
  actor=a.get("action",{}).get("actor")
  unit=next((u for u in a["before"]["units"] if u["unit_id"]==actor),None)
  print(a['before']['turn'],a.get("action",{}).get('kind','enemy'),unit['slot']+1 if unit else '-',hp(a["before"]),hp(a["after"]),sep=',')
