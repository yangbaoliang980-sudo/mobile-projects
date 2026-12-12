"""只检索自己新建的、完全退出后的示例档中最后四笔出牌的词与音调，不读取账户或同步资料。"""
from pathlib import Path
import sqlite3,contextlib,sys
f=(Path(sys.argv[1])/'Save/study-adventure/demo/collection.anki2').resolve()
with contextlib.closing(sqlite3.connect(f.as_uri()+'?mode=ro',uri=True)) as db:
 for row in db.execute('select n.flds from revlog r join cards c on c.id=r.cid join notes n on c.nid=n.id where r.ease>0 order by r.id desc limit 4'):
  fields=row[0].split('\x1f')
  print(fields[0],fields[5],'+'.join(f'U+{ord(c):04X}' for c in fields[5]))
