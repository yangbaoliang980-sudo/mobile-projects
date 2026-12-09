"""External journal for one explicitly paired, initially empty, synthetic profile."""
import hashlib
import json
from pathlib import Path
import sqlite3
from uuid import uuid4

def canonical(rows):
    return json.dumps(rows, separators=(",",":"))

def marker(base):
    return hashlib.sha256((base/"yl-s04-test.json").read_bytes()).hexdigest()

def pair(database,base):
    base=Path(base).resolve()
    if Path(database).exists(): raise FileExistsError(database)
    with sqlite3.connect(database) as db:
        db.executescript("""
        CREATE TABLE source(id TEXT PRIMARY KEY, base TEXT, inode TEXT, marker TEXT, history TEXT, held TEXT);
        CREATE TABLE outbox(seq INTEGER PRIMARY KEY, kind TEXT, event_id TEXT, rating INTEGER, record TEXT,
                            UNIQUE(kind,event_id));
        CREATE TABLE incidents(seq INTEGER PRIMARY KEY, reason TEXT, base TEXT);
        """)
        db.execute("CREATE TABLE project_cards(cid INTEGER PRIMARY KEY, word TEXT NOT NULL)")
        mapping=json.loads((base/"yl-s04-test.json").read_text(encoding="utf-8")).get("project_cards", {})
        db.executemany("INSERT INTO project_cards VALUES(?,?)", ((int(cid),word) for cid,word in mapping.items() if word=="word.ja.mamoru"))
        db.execute("INSERT INTO source VALUES(?,?,?,?,?,NULL)",(uuid4().hex,str(base),str(base.stat().st_ino),marker(base),"[]"))

def observe(database,base,kind,rows,known_id=None):
    base=Path(base).resolve()
    with sqlite3.connect(Path(database).resolve().as_uri()+"?mode=rw",uri=True) as db:
        db.execute("BEGIN IMMEDIATE")
        sid,path,inode,mark,prior,held=db.execute("SELECT * FROM source").fetchone()
        def quarantine(reason):
            db.execute("CREATE TABLE IF NOT EXISTS quarantine(id TEXT PRIMARY KEY, kind TEXT, reason TEXT, record TEXT)")
            if kind == "ANSWER" and known_id is not None:
                matches=[r for r in rows if r[0]==known_id]
            elif kind == "OPEN":
                previous={r[0]:r for r in json.loads(prior)}
                matches=[r for r in rows if list(r)!=previous.get(r[0])]
            else:
                matches=[]
            for row in matches:
                identity=hashlib.sha256(canonical([sid,str(base),kind,row]).encode()).hexdigest()
                db.execute("INSERT OR IGNORE INTO quarantine VALUES(?,?,?,?)",(identity,kind,reason,canonical(row)))
        if (str(base),str(base.stat().st_ino),marker(base))!=(path,inode,mark):
            quarantine("UNPAIRED_BRANCH")
            db.execute("INSERT INTO incidents(reason,base) VALUES('UNPAIRED_BRANCH',?)",(str(base),))
            return
        if held:
            quarantine(held)
            return
        current=canonical(rows)
        if prior==current:return
        old={r[0]:r for r in json.loads(prior)}
        new={r[0]:list(r) for r in rows}
        added=new.keys()-old.keys();removed=old.keys()-new.keys()
        intact=all(old[k]==new[k] for k in old.keys() & new.keys())
        if intact and kind=="ANSWER" and added=={known_id} and not removed:
            row=new[known_id]
        elif intact and kind=="UNDO" and removed=={known_id} and not added:
            row=old[known_id]
        else:
            quarantine("UNEXPLAINED_HISTORY_CHANGE")
            db.execute("UPDATE source SET held='UNEXPLAINED_HISTORY_CHANGE'")
            db.execute("INSERT INTO incidents(reason,base) VALUES('UNEXPLAINED_HISTORY_CHANGE',?)",(path,))
            return
        identity=hashlib.sha256(canonical([sid,row]).encode()).hexdigest()
        if db.execute("SELECT 1 FROM outbox WHERE kind=? AND event_id=?",(kind,identity)).fetchone():
            db.execute("UPDATE source SET held='REUSED_HISTORY_IDENTITY'")
            return
        db.execute("INSERT INTO outbox(kind,event_id,rating,record) VALUES(?,?,?,?)",(kind,identity,row[2],canonical(row)))
        db.execute("UPDATE source SET history=?",(current,))

