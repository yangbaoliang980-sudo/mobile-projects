"""只检索完全退出后独立示例档中，本次第 16 笔起的新评分词与音调，不读取账户或同步资料。"""
from pathlib import Path
import sqlite3,contextlib,sys
f=(Path(sys.argv[1])/'Save/study-adventure/demo/collection.anki2').resolve()
with contextlib.closing(sqlite3.connect(f.as_uri()+'?mode=ro',uri=True)) as db:
 for index,row in enumerate(db.execute('select n.flds from revlog r join cards c on c.id=r.cid join notes n on c.nid=n.id where r.ease>0 order by r.id asc limit -1 offset 15'),16):
  fields=row[0].split('\x1f')
  print(index,fields[0],fields[5],'+'.join(f'U+{ord(c):04X}' for c in fields[5]))
