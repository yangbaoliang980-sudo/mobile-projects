from launch import App
from pathlib import Path
import tempfile,json
from urllib.request import Request,urlopen
from uuid import uuid4
def run():
 d=Path(tempfile.mkdtemp());a=App(d)
 try:
  print("empty",a.state()["economy"]["balance"])
  first=a.act("deliver",{});again=a.act("deliver",{});restart=App(d).state()["learning"]
  assert first["transaction_id"]==again["transaction_id"]==restart["transaction_id"] and first["balance"]==again["balance"]==restart["balance"]==4
  print("same transaction after duplicate and restart",first["transaction_id"],4)
  print("native quarantine",a.act("probe",{})["new"])
  who=a.eco.party()["members"][0]["character_id"];a.eco.train(who,"route.train");assert a.eco.status()["balance"]==0
  url=a.act("enter",{})["url"]
  def get(p):return json.load(urlopen(url+p))
  token=get("/api/bootstrap")["token"]
  for n in range(90):
   f=get("/api/frame");s=f["snapshot"]
   if s["outcome"]!="ONGOING":break
   card=next((c for c in f["context"]["cards"] if c["enabled"] and c["category"]=="ATTACK"),None)
   payload={"actor_id":card["actor_id"],"card_instance_id":card["instance_id"],"target_ids":card["allowed_target_sets"][0]} if card else {}
   cmd=dict(contract_version=s["contract_version"],dto_type="BattleCommand",battle_id=s["battle_id"],command_id="qa."+uuid4().hex,expected_revision=s["revision"],kind="PLAY_CARD" if card else "END_TURN",payload=payload)
   resp=json.load(urlopen(Request(url+"/api/command",data=json.dumps(cmd).encode(),headers={"Content-Type":"application/json","X-P19-Fixture-Token":token})));assert resp["result"]=="COMMITTED",resp
  assert s["outcome"]=="WIN";print("P14 WIN",s["revision"])
  one=a.act("settle",{});two=a.act("settle",{});assert two["duplicate"] and one["transaction_id"]==two["transaction_id"]
  print("P18 settlement",one["decision"],"repeated once",two["duplicate"],"wallet after reopen",App(d).eco.status()["balance"])
 finally:a.battle.close()
if __name__=="__main__":run()
