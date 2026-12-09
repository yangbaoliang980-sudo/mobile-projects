"""Replay copied native observations in fresh test wallets with lost ACK and reordered delivery."""
import json,shutil,sqlite3,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from native_delivery import collect,history
from economy.service import Economy,p17
src,out=Path(sys.argv[1]),Path(sys.argv[2]);out.mkdir(parents=True,exist_ok=False)
dbpath=out/"paired.sqlite"
shutil.copy2(src,dbpath)
with sqlite3.connect(dbpath) as db:
    db.execute("DELETE FROM delivery")
    origin,undo=db.execute("SELECT seq,kind,event_id,rating,record FROM outbox WHERE seq IN (4,5) ORDER BY seq").fetchall()
    db.execute("DELETE FROM outbox")
    db.execute("INSERT INTO outbox VALUES(?,?,?,?,?)",undo)
assert collect(out)==[] and history(out)["balance"]==0
with sqlite3.connect(dbpath) as db:
    db.execute("INSERT INTO outbox VALUES(?,?,?,?,?)",(6,*origin[1:]))
try:
    collect(out,drop_after_commit=True)
except OSError as exc:
    loss=repr(exc)
else:raise AssertionError("lost ACK not reproduced")
assert history(out)["balance"]==4
# Simulate restarted game querying the original commit before its producer ACK.
econ=Economy(out)
trained=econ.train(p17.CHARS[0],"fault-spend",expected_level=1)
recovery=collect(out)
assert len(recovery)==2 and collect(out)==[]
h=history(out); assert h["balance"]==0 and h["rows"][0]["receipt"]
family=next(iter(econ.store.snapshot().records["ledger"].value["families"].values()))
lots=econ.store.snapshot().records["meta"].value["wallet"]["lots"]
assert any(x["spent"]>0 for x in lots)
(out/"result.json").write_text(json.dumps(dict(loss=loss,spend_balance=trained["balance"],family=family,
    wallet_lots=lots,history=h,recovery=recovery),indent=2),encoding="utf8")
