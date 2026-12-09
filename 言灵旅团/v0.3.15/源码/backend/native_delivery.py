"""Drain the paired lab observer's ordered, durable outbox using P21 receipts."""
import json
import sqlite3
import uuid
from pathlib import Path
from economy.service import Economy

from interop.native import exchange, observation

def collect(save_dir, *, drop_after_commit=False):
    journal=Path(save_dir)/"paired.sqlite"
    if not journal.is_file():return []
    economy=Economy(save_dir)
    with sqlite3.connect(journal.resolve().as_uri()+"?mode=rw",uri=True) as db:
        db.execute("CREATE TABLE IF NOT EXISTS delivery(seq INTEGER PRIMARY KEY,tx TEXT, balance INTEGER)")
        if db.execute("SELECT held FROM source").fetchone()[0]:return []
        sid=db.execute("SELECT id FROM source").fetchone()[0]
        rows=db.execute("SELECT seq,kind,event_id,rating,record FROM outbox ORDER BY seq").fetchall()
        batch=uuid.uuid4().hex
        db.execute("CREATE TABLE IF NOT EXISTS sync_batches(seq INTEGER PRIMARY KEY,batch TEXT NOT NULL)")
        result=[]
        for seq,kind,event_id,ease,record in rows:
            db.execute("BEGIN IMMEDIATE")
            if db.execute("SELECT held FROM source").fetchone()[0]:
                db.rollback()
                break
            if db.execute("SELECT 1 FROM delivery WHERE seq=?",(seq,)).fetchone():
                db.rollback()
                continue
            rating=("Again","Hard","Good","Easy")[ease-1]
            if kind not in ("ANSWER","UNDO"):
                raise ValueError("unknown observation")
            event,legacy=observation(economy,kind,event_id,rating,sid,record)
            if kind == "UNDO" and not economy._query_raw(observation(economy,"ANSWER",event_id,rating,sid,record)[0])["receipt"]:
                db.rollback()
                continue
            value=exchange(economy,event,legacy,drop_after_commit=drop_after_commit)
            if not value.get("receipt"):raise ValueError("missing durable receipt")
            db.execute("INSERT INTO delivery VALUES(?,?,?)",(seq,value["transaction_id"],value["balance"]))
            db.execute("INSERT INTO sync_batches VALUES(?,?)",(seq,batch))
            db.commit()
            result.append((seq,kind,event_id,value["transaction_id"],value["balance"]))
        return result


def history(save_dir):
    """Read paired test observations and durable receipts without delivering events."""
    journal = Path(save_dir) / "paired.sqlite"
    result = {"paired": journal.is_file(), "held": None, "rows": [], "incidents": [], "quarantined": [],
              "formal_awards": False, "scope": "PAIRED_TEST_PROFILE_ONLY", "balance": None}
    if not journal.is_file():
        return result
    economy = Economy(save_dir) if (Path(save_dir)/"save"/"store_marker.json").is_file() else None
    with sqlite3.connect(journal.resolve().as_uri()+"?mode=ro", uri=True) as db:
        db.execute("BEGIN")
        result["held"] = db.execute("SELECT held FROM source").fetchone()[0]
        result["incidents"] = [dict(seq=s, reason=r) for s,r in db.execute("SELECT seq,reason FROM incidents ORDER BY seq")]
        if db.execute("SELECT 1 FROM sqlite_master WHERE name='quarantine'").fetchone():
            result["quarantined"] = [dict(event_id=i,kind=k,reason=r,status="QUARANTINED",receipt=None)
                                      for i,k,r in db.execute("SELECT id,kind,reason FROM quarantine ORDER BY rowid")]
        batches=dict(db.execute("SELECT seq,batch FROM sync_batches")) if db.execute("SELECT 1 FROM sqlite_master WHERE name='sync_batches'").fetchone() else {}
        deliveries = {}
        if db.execute("SELECT 1 FROM sqlite_master WHERE name='delivery'").fetchone():
            deliveries = {s:(t,b) for s,t,b in db.execute("SELECT seq,tx,balance FROM delivery")}
        sid = db.execute("SELECT id FROM source").fetchone()[0]
        result["source_id"] = sid
        mapping = dict(db.execute("SELECT cid,word FROM project_cards")) if db.execute("SELECT 1 FROM sqlite_master WHERE name='project_cards'").fetchone() else {}
        for seq,kind,identity,ease,record in db.execute("SELECT seq,kind,event_id,rating,record FROM outbox ORDER BY seq"):
            rating = ("Again","Hard","Good","Easy")[ease-1]
            tx, at_balance = deliveries.get(seq,(None,None))
            query = economy._query_raw(observation(economy, kind,identity,rating,sid,record)[0]) if economy else {}
            if tx and tx != query.get("transaction_id"):
                raise ValueError("ACK_RECEIPT_IDENTITY_MISMATCH")
            receipt = query.get("receipt")
            status = query["state"] if receipt else ("QUARANTINED" if result["held"] else "PENDING")
            result["rows"].append(dict(seq=seq,batch=batches.get(seq),kind=kind,event_id=identity,rating=rating,status=status,
                                       acknowledged=bool(tx),transaction_id=query.get("transaction_id") if receipt else None,
                                       balance=at_balance,receipt=receipt,word_id=mapping.get(json.loads(record)[1])))
    if economy:
        result["balance"] = economy.status()["balance"]
    return result






