"""Previewed, resumable composite growth. Each paid subsystem keeps its receipts."""
import hashlib,json,sqlite3
from contextlib import closing
import equipment_system as eq

OPERATIONS=('fills','upgrades','skills','level')

def checked_selection(value):
 if value is None:return None
 if not isinstance(value,list) or any(not isinstance(key,str) or key not in OPERATIONS for key in value) or len(value)!=len(set(value)):
  raise ValueError('无效强化范围')
 return [key for key in OPERATIONS if key in value]

def digest(value):
 return hashlib.sha256(json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()

def equipment_plan(state,g,cid,only,selection=None):
 enabled=selection if selection is not None else ('skills','level') if only else OPERATIONS
 items={x['item_id']:x for x in state['items']}
 worn={x['slot']:x['item_id'] for x in state['loadouts'] if x['character_id']==cid}
 free={k:x['available'] for k,x in items.items()};fills=[];upgrades=[];skills=[]
 if 'fills' in enabled:
  for slot in eq.SLOTS:
   if slot in worn:continue
   choices=[x for x in items.values() if x['slot']==slot.rstrip('2') and free[x['item_id']]>0]
   if not choices:continue
   x=max(choices,key=lambda x:(x['rank'],sum(x['bonuses'].values()),x['item_id']))
   fills.append(dict(slot=slot,item_id=x['item_id'],name=x['name']));worn[slot]=x['item_id'];free[x['item_id']]-=1
 if 'upgrades' in enabled:
  # Upgrade levels are catalog-wide in this project: charge each distinct item once.
  for key in sorted(set(worn.values())):
   x=items[key]
   if x['level']<eq.EQUIP_UPGRADE_MAX_LEVEL:
    upgrades.append(dict(item_id=key,name=x['name'],before=x['level'],after=x['level']+1,cost=eq.equip_upgrade_cost(x['level'])['远征强化晶石']))
 if 'skills' in enabled:
  for key in ('ub','skill1','skill2','ex'):
   lv=g['skills'][key]
   if lv<g['rank']*5 and (key!='ex' or g.get('ex_skill')):skills.append(dict(slot=key,before=lv,after=lv+1,cost=lv*5))
 return dict(fills=fills,upgrades=upgrades,skills=skills,cost=sum(x['cost'] for x in upgrades+skills))

def apply_equipment(db,state,cid,only,expected,selection=None):
 plan=equipment_plan(state,eq.growth(db,cid),cid,only,selection)
 if digest(plan)!=expected:raise ValueError('综合强化预览已变化，请重新预览')
 if not(plan['fills'] or plan['upgrades'] or plan['skills']):raise ValueError('没有可执行的装备或技能强化')
 if plan['cost']:eq.spend(db,'远征强化晶石',plan['cost'])
 for x in plan['fills']:db.execute('INSERT INTO equipment_loadout VALUES(?,?,?)',(cid,x['slot'],x['item_id']))
 for x in plan['upgrades']:db.execute('INSERT INTO equipment_upgrade(item_id,level) VALUES(?,?) ON CONFLICT(item_id) DO UPDATE SET level=excluded.level',(x['item_id'],x['after']))
 for x in plan['skills']:db.execute('INSERT INTO equipment_skills(character_id,skill,level) VALUES(?,?,?) ON CONFLICT(character_id,skill) DO UPDATE SET level=excluded.level',(cid,x['slot'],x['after']))
 eq._ledger(db,'equipmentAuto','远征强化晶石',plan['cost'],'综合强化 '+cid+'：装备 '+str(len(plan['fills']))+' 槽，装备强化 '+str(len(plan['upgrades']))+' 项，技能 '+str(len(plan['skills']))+' 项')

def current_plan(app,cid,only,selection=None):
 from flow_service import upgrade_view
 roster=app.eco.roster();member=next((x for x in roster if x['character_id']==cid),None)
 if member is None:raise ValueError('角色不存在')
 state=eq.view(app.ui_db,{x['character_id'] for x in roster},{x['character_id']:x['stats'] for x in roster})
 g=state['growth'][cid];ep=equipment_plan(state,g,cid,only,selection)
 wallet=app.eco.store.snapshot().records['meta'].value
 up=upgrade_view(wallet,app.eco.meta_wallet.catalog,app.ui_db)[cid];balance=app.eco.status()['balance']
 level=None;reason=up.get('note') or ''
 if up['eligible'] and balance>=(up['amount'] or 0):level=dict(before=member['level'],after=member['level']+1,cost=up['amount'])
 elif up['eligible']:reason='训练代币不足，等级不提升'
 if selection is not None and 'level' not in selection:level=None;reason='未选择'
 have=next((x['amount'] for x in state['materials'] if x['name']=='远征强化晶石'),0)
 p=dict(character_id=cid,only_training=only,revision=state['revision'],equipment=ep,level=level,level_note=reason,token_have=balance,crystal_have=have)
 p['can_execute']=have>=ep['cost'] and bool(level or ep['fills'] or ep['upgrades'] or ep['skills'])
 p['note']='每项提升一级；填充空槽。装备强化等级由同名装备共享。' if not only else '仅角色等级与技能各提升一级。'
 if selection is not None:
  p['selection']=selection
  p['note']=('强化晶石还差 '+str(ep['cost']-have)+'，可以取消部分强化项目。' if have<ep['cost']
             else '仅执行勾选且可用的项目。装备强化等级由同名装备共享。')
 p['fingerprint']=digest(p)
 return p

def journal(db):
 db.execute('CREATE TABLE IF NOT EXISTS auto_growth_jobs(request TEXT PRIMARY KEY,payload TEXT NOT NULL,plan TEXT NOT NULL,stage INTEGER NOT NULL,done INTEGER NOT NULL)')

def level_id_ok(request):
 # The level subsystem validates the final ID including the suffix.
 from economy.service import checked_id
 try:checked_id(request+'.level')
 except ValueError:return False
 return True

def equipment_command(request,p):
 scope='training' if p['only_training'] else 'all'
 if p.get('selection') is not None:scope='selected:'+','.join(p['selection'])
 return dict(op='equipmentAuto',character_id=p['character_id'],item_id=digest(p['equipment']),
             slot=scope,revision=p['revision'],request_id=request+'.equipment')

def equipment_paid(db,request,p,stage):
 # Match the same durable payload used by equipment_system.mutate. Never
 # treat another member's receipt or the mere presence of an ID as payment.
 ep=p['equipment']
 if not (ep['fills'] or ep['upgrades'] or ep['skills']):return stage==1
 cmd=equipment_command(request,p)
 row=db.execute('SELECT payload FROM equipment_commands WHERE request=?',(cmd['request_id'],)).fetchone()
 if not row:
  if stage==1:raise ValueError('装备操作凭据缺失，请核对原操作')
  return False
 expected=json.dumps([cmd[k] for k in ('op','character_id','item_id','slot','revision')],ensure_ascii=False)
 if row[0]!=expected:raise ValueError('装备操作凭据冲突，请核对原操作')
 return True

def pending_job(db):
 # A restart before the equipment commit can leave a plan whose revision
 # can never pass eq.mutate again. Only forget an unstarted, unpaid plan.
 # The version and receipt checks share the DELETE write transaction.
 while True:
  row=db.execute('SELECT request,plan,stage FROM auto_growth_jobs WHERE done=0 ORDER BY rowid LIMIT 1').fetchone()
  if not row or row[2]!=0:return row
  plan=json.loads(row[1]);ep=plan['equipment']
  invalid=bool(plan.get('level')) and not level_id_ok(row[0])
  if not invalid and not (ep['fills'] or ep['upgrades'] or ep['skills']):return row
  removed=db.execute('DELETE FROM auto_growth_jobs WHERE request=? AND done=0 AND stage=0 '
                     'AND (? OR EXISTS(SELECT 1 FROM equipment_version WHERE id=1 AND revision>?)) '
                     'AND NOT EXISTS(SELECT 1 FROM equipment_commands WHERE request=?)',
                     (row[0],invalid,plan['revision'],row[0]+'.equipment')).rowcount
  if not removed:return row

def level_reached(app,plan):
 # A separate level-up can fulfil a pending +1 while the client is recovering.
 # Only compare the intended member and the exact shape of a one-level plan.
 step=plan.get('level')
 if not step or type(step.get('before')) is not int or type(step.get('after')) is not int:return False
 if step['before']<1 or step['after']!=step['before']+1:return False
 member=next((m for m in app.eco.roster() if m['character_id']==plan['character_id']),None)
 return member is not None and type(member.get('level')) is int and member['level']>=step['after']

def preview(app,body):
 cid=body.get('character_id');only=body.get('only_training',False)
 if type(only) is not bool:raise ValueError('无效强化选项')
 selection=checked_selection(body.get('selection'))
 with closing(sqlite3.connect(app.ui_db)) as db,db:
  journal(db)
  row=pending_job(db)
  if row:
   p=json.loads(row[1]);p.update(pending_request=row[0],completed_stage=row[2])
   # A payment may exist before the checkpoint. Do not advance the stored
   # stage here. The explicit retry must still verify the subsystem receipt.
   if equipment_paid(db,row[0],p,row[2]):
    p['equipment']=dict(fills=[],upgrades=[],skills=[],cost=0)
    p['crystal_have']=eq._material_amount(db,'远征强化晶石')
    p['note']='已完成的强化不会再扣费。请重试原操作，完成剩余步骤。'
 if row:
  if 'token_have' in p:p['token_have']=app.eco.status()['balance']
  if level_reached(app,p):
   p['level_note']='已达到 Lv.'+str(p['level']['after'])+'，本次不再扣费'
   p['level']=None
   if not any(p['equipment'][key] for key in ('fills','upgrades','skills')):
    p['note']='目标已达成，请重试原操作以确认完成。'
  elif p.get('level'):
   if not level_id_ok(row[0]):
    p['note']='旧训练凭据无效，请单独升级这名角色后重试。'
   elif p.get('token_have',p['level']['cost'])<p['level']['cost']:
    p['note']='训练代币还差 '+str(p['level']['cost']-p['token_have'])+'，补足后请重试原操作。'
  return p
 return current_plan(app,cid,only,selection)

def execute(app,body):
 request=body.get('request_id');cid=body.get('character_id');only=body.get('only_training',False)
 if not isinstance(request,str) or not 8<=len(request)<=100 or type(only) is not bool:raise ValueError('无效操作凭据')
 selection=checked_selection(body.get('selection'))
 signature=[cid,only,body.get('fingerprint')]
 if selection is not None:signature.append(selection)
 payload=json.dumps(signature,ensure_ascii=False)
 with closing(sqlite3.connect(app.ui_db)) as db,db:
  journal(db);row=db.execute('SELECT payload,plan,stage,done FROM auto_growth_jobs WHERE request=?',(request,)).fetchone()
  if row:
   if row[0]!=payload:raise ValueError('综合强化凭据冲突')
   p=json.loads(row[1]);stage=row[2]
   if row[3]:return dict(complete=True,plan=p,replayed=True)
   # Legacy jobs can have an ID rejected by training after the first
   # payment. Keep their original ID. Never initiate a substitute charge.
   paid=equipment_paid(db,request,p,stage)
   if p['level'] and not level_id_ok(request):
    if not paid:
     raise ValueError('旧训练凭据无效，请重新预览')
    if not level_reached(app,p):
     raise ValueError('旧训练凭据无效，请单独升级这名角色后重试。')
  else:
   if db.execute('SELECT 1 FROM auto_growth_jobs WHERE done=0').fetchone():raise ValueError('请先恢复未完成的综合强化')
   p=current_plan(app,cid,only,selection)
   if p['fingerprint']!=body.get('fingerprint'):raise ValueError('成长状态已变化，请重新预览')
   if not p['can_execute']:raise ValueError('材料不足或没有可强化项目')
   if p['level'] and not level_id_ok(request):raise ValueError('无效训练凭据，请重新预览')
   stage=0;db.execute('INSERT INTO auto_growth_jobs VALUES(?,?,?,0,0)',(request,payload,json.dumps(p,ensure_ascii=False)))
 ep=p['equipment'];chars={x['character_id'] for x in app.eco.roster()}
 # A crash between a subsystem commit and this checkpoint is recovered using the
 # same subsystem receipt. Never generate replacement request IDs on retry.
 if stage<1:
  if ep['fills'] or ep['upgrades'] or ep['skills']:
   eq.mutate(app.ui_db,equipment_command(request,p),chars)
  with closing(sqlite3.connect(app.ui_db)) as db,db:db.execute('UPDATE auto_growth_jobs SET stage=1 WHERE request=?',(request,))
 if p['level'] and level_id_ok(request):
  try:
   app.eco.train(cid,request+'.level',p['level']['before'])
  except ValueError as error:
   # A valid existing payment replays through train above. Only acknowledge a
   # superseded level when its actual goal is met, after the equipment commit.
   # Missing resources or a different member's upgrade remain pending.
   if str(error)=='E_WALLET_INSUFFICIENT':
    raise ValueError('训练代币不足，补足后请重试原操作。') from error
   if str(error)!='队员等级已变化，请刷新后重试。' or not level_reached(app,p):raise
 with closing(sqlite3.connect(app.ui_db)) as db,db:db.execute('UPDATE auto_growth_jobs SET stage=2,done=1 WHERE request=?',(request,))
 return dict(complete=True,plan=p,replayed=False)
