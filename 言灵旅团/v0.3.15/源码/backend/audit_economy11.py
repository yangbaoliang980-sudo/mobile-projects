"""Economic audit through actual domain commands; isolated saves only."""
import json, tempfile
from pathlib import Path
from datetime import datetime
from launch import App
from battle_worker import Encounter
OUT=Path(__file__).parent/'qa/economy11'
OUT.mkdir(parents=True,exist_ok=True)
log={'time':datetime.now().isoformat(),'method':'real domain commands and battle engine; no UI or native Anki automation','boundaries':[],'route':[]}
def snap(a,label):
 s=a.eco.store.snapshot().records['meta'].value
 log['route'].append(dict(step=label,balance=a.eco.status()['balance'],characters=[{k:c[k] for k in ('character_id','level','xp_total')} for c in s['characters']]))
with tempfile.TemporaryDirectory(prefix='economy11-') as td:
 a=App(Path(td)); cid=a.eco.party()['members'][0]['character_id']
 log['catalog']=a.eco.meta_wallet.catalog.value
 log['stages']=a.campaign.catalog.value
 snap(a,'new save')
 for amount in (0,4):
  if amount:a.eco.deliver('audit.review.1');snap(a,'one effective review +4')
  before=a.eco.status()
  try:r=a.eco.train(cid,'audit.train',expected_level=1); error=None
  except ValueError as ex:r=None;error=str(ex)
  after=a.eco.status()
  assert (after['balance']==0 and (error is not None if amount==0 else r is not None))
  log['boundaries'].append(dict(case='insufficient' if amount==0 else 'exact',before=before['balance'],after=after['balance'],error=error,unchanged=before['state_sha256']==after['state_sha256']))
 snap(a,'train A level 1 to 2 -4')
 before=a.eco.status();r=a.eco.train(cid,'audit.train',expected_level=1)
 assert r['duplicate'] and before==a.eco.status()
 log['boundaries'].append(dict(case='same request repeated',duplicate=True,before=0,after=0))
 for sid in [s['stage_id'] for s in a.campaign.status()['stages']]+['MOCK_P07_STAGE_001']:
  admission=a.campaign.admit(sid);fx=Encounter(admission,Path(td))
  commands=[]
  for i in range(250):
   f=fx.read();s=f['snapshot']
   if s['outcome']!='ONGOING':break
   c=next((c for c in f['context']['cards'] if c['enabled'] and c['category']=='ATTACK'),None)
   payload=dict(actor_id=c['actor_id'],card_instance_id=c['instance_id'],target_ids=c['allowed_target_sets'][0]) if c else {}
   cmd=dict(contract_version=s['contract_version'],dto_type='BattleCommand',battle_id=s['battle_id'],command_id=f'audit.{i}',expected_revision=s['revision'],kind='PLAY_CARD' if c else 'END_TURN',payload=payload)
   reply=fx.submit(cmd);assert reply['result']=='COMMITTED';commands.append(cmd)
  result=fx.core.result().value
  before=a.eco.status()['balance'];paid=a.campaign.settle(admission['battle_id'],s,result)
  assert a.campaign.settle(admission['battle_id'],s,result)['duplicate']
  log.setdefault('battles',[]).append(dict(stage=sid,outcome=s['outcome'],commands=commands,result=result,decision=paid['decision'],before=before,after=a.eco.status()['balance']))
  snap(a,sid+' '+paid['decision']);fx.journal.close()
 # continuous distinct requests: enough currency, XP gates remain authoritative
 for i in range(8):a.eco.deliver('audit.more.'+str(i))
 snap(a,'eight additional reviews +32')
 for i in range(8):
  before=a.eco.status();level=next(c['level'] for c in a.eco.store.snapshot().records['meta'].value['characters'] if c['character_id']==cid)
  try:a.eco.train(cid,'audit.continuous.'+str(i),expected_level=level);err=None
  except ValueError as ex:err=str(ex)
  after=a.eco.status()
  log['boundaries'].append(dict(case='continuous distinct request',level=level,before=before['balance'],after=after['balance'],error=err))
 snap(a,'continuous training finished')
(OUT/'trace.json').write_text(json.dumps(log,ensure_ascii=False,indent=2),encoding='utf8')
print(json.dumps({'route':log['route'],'boundaries':log['boundaries']},ensure_ascii=False,indent=2))
