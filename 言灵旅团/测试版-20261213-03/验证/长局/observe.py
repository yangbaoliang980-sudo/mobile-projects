"""只读观察内部示例中已提交的战斗状态，不打印玩家或卡片信息。参数为隔离的程序副本路径。"""
import json,sqlite3,time,datetime,contextlib,sys
from pathlib import Path
def observe():
 p=Path(sys.argv[1])/"Save/study-adventure/session.sqlite"
 with contextlib.closing(sqlite3.connect(p.resolve().as_uri()+"?mode=ro",uri=True,timeout=.25)) as db:
  v=json.loads(db.execute("SELECT v FROM items WHERE k='active'").fetchone()[0])
  assert v["source"]["demo"]
  f=v["frame"]
  units=f["units"]
  slot={u["unit_id"]:str(u["slot"]+1) for u in units}
  q="|".join(slot[a["actor"]]+" "+a["state"] for a in v.get("ub_requests",[]))
  energy="|".join(str(v["charge"][u["unit_id"]]) for u in units if u["side"]=="PLAYER")
  a=v.get("action") or {}
  waiting="resume" if v.get("overlay_exit") else "enemy" if v.get("pending_end") else "attack" if v.get("pending_action") else "-"
  return f["turn"],len(v["log"]),len(v["action_log"]),units[-1]["hp"],f["outcome"],a.get("kind","-"),slot.get(a.get("actor"),"-"),waiting,q,energy
if __name__=="__main__":
 before=None
 print('UTC,round,reviews,actions,boss,outcome,kind,slot,pending,UB,charge',flush=True)
 for _ in range(5400):
  try:
   s=observe()
   if s!=before:
    print(datetime.datetime.now(datetime.timezone.utc).strftime('%T.%f'),*s,sep=',',flush=True);before=s
   if s[4]!="ONGOING":break
  except sqlite3.Error:pass
  time.sleep(.25)
