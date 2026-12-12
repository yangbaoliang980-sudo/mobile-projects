from pathlib import Path
from contextlib import closing
import sqlite3,json
for fname,query in [('navigation.sqlite3','select count(*) from player_exp_receipts'),('study-adventure/session.sqlite','select v from items where k="active"'),('study-adventure/demo/collection.anki2','select ease,count(*) from revlog group by ease')]:
 p=Path("Save")/fname
 with closing(sqlite3.connect(p.absolute().as_uri()+'?mode=ro',uri=True,timeout=.1)) as con:
  try:rows=con.execute(query).fetchall()
  except sqlite3.OperationalError as e:print(fname,e); continue
  if 'session' in fname:
   s=json.loads(rows[0][0])
   print('state',s.get('closed'),s.get('settlement') is not None,s['frame']['outcome'],len(s['log']))
  else:print(fname,rows)
