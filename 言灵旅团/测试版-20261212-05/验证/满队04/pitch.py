"""只读核对本局示例音调，不输出路径、标识或学习正文。传入关闭后的测试示例副本目录。"""
from pathlib import Path
from contextlib import closing
from collections import Counter
import sqlite3, json,sys
r=Path(sys.argv[1]).resolve()/'Save/study-adventure'
with closing(sqlite3.connect((r/'session.sqlite').as_uri()+'?mode=ro',uri=True)) as db:
 s=json.loads(db.execute("select v from items where k='active'").fetchone()[0])
assert s['source']['demo']
with closing(sqlite3.connect((r/'demo/collection.anki2').as_uri()+'?mode=ro',uri=True)) as db:
 pitch=dict()
 for nid,row in db.execute("select id,flds from notes"):
  f=row.split('\x1f')
  pitch[nid]=f[5]
print(len(pitch),'examples',Counter(pitch.values()))
for i,event in enumerate(s['log'],1):
 word=event['card']['summary']; v=pitch[int(event["card"]["note_id"])]
 print(i,word,v,' '.join(f'U+{ord(c):04X}' for c in v))
