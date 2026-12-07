"""One immutable equipment receipt per verified campaign victory, atomic inventory updates."""
import hashlib,json,sqlite3
from contextlib import closing
ITEMS=(('travel_blade','旅途短剑','剑'),('oak_staff','橡木法杖','杖'),('guard_mail','守护轻甲','甲'),('wind_boots','疾风短靴','靴'),('star_charm','星辉护符','符'),('healing_ring','治愈指环','戒'))
MIN_DROP,MAX_DROP=1,2

def possible_drops():
 from equipment_system import CATALOG
 return [dict(item_id=key,name=name,glyph=glyph,slot=CATALOG[key]['slot'],
              bonuses5=CATALOG[key]['bonuses5'],min_amount=MIN_DROP,max_amount=MAX_DROP)
         for key,name,glyph in ITEMS]

def award(db_path,session):
 if not session.get('settlement') or session['frame']['outcome']!='WIN' or session['admission']['party'].get('character_skills')!='learning-skills-v1':return []
 battle=session['id'];stage=session['admission'].get('stage_id','')
 seed=hashlib.sha256(('equipment-v1:'+battle+':'+stage).encode()).digest()
 chosen=[ITEMS[seed[0]%len(ITEMS)],ITEMS[(seed[0]+1+seed[1]%(len(ITEMS)-1))%len(ITEMS)]]
 drops=[dict(item_id=k,name=n,glyph=g,amount=MAX_DROP if seed[2+i]%4==0 else MIN_DROP)
        for i,(k,n,g) in enumerate(chosen)]
 drops += [dict(item_id='material:'+name,name=name,glyph='晶',amount=3+seed[8+i]%4,kind='material')
           for i,name in enumerate(('装备合成碎片','属性原石','远征强化晶石'))]
 # 才能开花碎片：与其余材料同一确定性掉落链，胜利一次 3~6 个，可直接核对 receipts。
 drops.append(dict(item_id='material:冒险扭蛋券',name='冒险扭蛋券',glyph='券',amount=1,kind='material'))
 drops.append(dict(item_id='material:角色记忆碎片',name='角色记忆碎片',glyph='晶',
                   amount=3+seed[11]%4,kind='material'))
 with closing(sqlite3.connect(db_path,timeout=10)) as db,db:
  # PRAGMA synchronous is rejected once a transaction is open, so it must run
  # before the schema helpers issue any write.
  db.execute('PRAGMA synchronous=FULL')
  from equipment_system import schema
  schema(db)
  db.execute('CREATE TABLE IF NOT EXISTS equipment_receipts(battle TEXT PRIMARY KEY, payload TEXT NOT NULL)')
  db.execute('CREATE TABLE IF NOT EXISTS equipment_inventory(item_id TEXT PRIMARY KEY, amount INTEGER NOT NULL CHECK(amount>=0))')
  inserted=db.execute('INSERT OR IGNORE INTO equipment_receipts VALUES(?,?)',(battle,json.dumps(drops,ensure_ascii=False))).rowcount
  if inserted:
   for d in drops:
    if d.get('kind')=='material':db.execute('INSERT INTO equipment_materials VALUES(?,?) ON CONFLICT(name) DO UPDATE SET amount=amount+excluded.amount',(d['name'],d['amount']))
    else:db.execute('INSERT INTO equipment_inventory VALUES(?,?) ON CONFLICT(item_id) DO UPDATE SET amount=amount+excluded.amount',(d['item_id'],d['amount']))
   db.execute('UPDATE equipment_version SET revision=revision+1 WHERE id=1')
   # 玩家经验：与掉落同一「首次结算」幂等边界，同一战斗重复结算不会重复给经验。
   from equipment_system import grant_battle_exp,record_study_day
   grant_battle_exp(db,battle,20+seed[13]%11)
   # 每日任务 / 招募正确率的真实埋点：胜利场次、通关数、评分卡数、正确卡数。
   record_study_day(db,session)
  else:
   from equipment_system import record_study_day
   record_study_day(db,session,previously_awarded=True)
  receipt=json.loads(db.execute('SELECT payload FROM equipment_receipts WHERE battle=?',(battle,)).fetchone()[0])
  return [dict(d,owned=db.execute('SELECT amount FROM equipment_materials WHERE name=?' if d.get('kind')=='material' else 'SELECT amount FROM equipment_inventory WHERE item_id=?',(d['name'] if d.get('kind')=='material' else d['item_id'],)).fetchone()[0]) for d in receipt]
def inventory(db_path):
 with closing(sqlite3.connect(db_path,timeout=10)) as db:
  exists=db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='equipment_inventory'").fetchone()
  counts=dict(db.execute('SELECT item_id,amount FROM equipment_inventory')) if exists else {}
 return [dict(item_id=k,name=n,glyph=g,amount=counts.get(k,0),owned=counts.get(k,0)) for k,n,g in ITEMS]

def player_experience_receipt(db_path,battle):
 with closing(sqlite3.connect(db_path,timeout=10)) as db:
  if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='player_exp_receipts'").fetchone():
   return None
  row=db.execute('SELECT amount FROM player_exp_receipts WHERE battle=?',(battle,)).fetchone()
  return row[0] if row else None
