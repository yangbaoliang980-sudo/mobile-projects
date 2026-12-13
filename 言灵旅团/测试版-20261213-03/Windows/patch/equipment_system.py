"""Equipment ownership, reversible loadouts and atomic idempotent crafting."""
import hashlib,json,sqlite3,time,datetime,random
from contextlib import closing
from pathlib import Path
from equipment_drops import ITEMS
BASE_BONUS=((0,4,0),(0,4,0),(24,0,2),(12,1,1),(8,3,0),(20,0,1))
SLOTS=('weapon','weapon2','armor','armor2','accessory','accessory2')
MATERIALS={'远征强化晶石':'技能强化 / 专属装备强化 / 装备强化等级','属性原石':'专属装备解锁',
           '装备合成碎片':'锻造装备','角色记忆碎片':'才能开花 / 专属装备 / 词卡招募','冒险扭蛋券':'每次冒险胜利获得一次单抽机会'}
# 5 维口径（养成层细分）。旧 3 维 bonuses 原样保留：apply() / battle_worker /
# equipment_version 乐观锁都依赖它，改键会触发 KeyError 或伪「请刷新」。
STATS5=('max_hp','atk_phys','atk_magic','def_phys','def_magic')
# --- 才能开花 / 专属装备（5.2、5.3）---------------------------------------
# 碎片是通用材料，由三条真实链路产出：战斗胜利掉落(equipment_drops.award)、
# 远征宝箱(labyrinth.finish_run)、永久商店(labyrinth.PERMANENT_SHOP)。
# character_blossom.shards 记录「该角色累计已投入」的真实消耗，不是持有数。
BLOSSOM_MAX_STAR=6
UNIQUE_MAX_LEVEL=10
# Original one-time endgame path; not the JP economy or Connect Rank formula.
SP_REQUIREMENTS=dict(star=5,rank=4,unique_level=10)
SP_COST={"远征强化晶石":50,"角色记忆碎片":100}
SP_ATTACK=10
STAR_BONUS=dict(max_hp=20,attack=3,defense=2)
RANK_UP_BONUS=dict(max_hp=12,attack=3,defense=1)
UNIQUE_UNLOCK=dict(star=3,shards=50,stones=30)
def blossom_cost(star):return star*20
def unique_cost(level):return dict(crystal=level*5,shards=level*2)
UNIQUE_NAMES=('誓约之剑','星辉法杖','守护之铠','疾风之靴','辉光护符','治愈之环','羁绊之证')
UNIQUE_IDENTITIES={
 'MOCK_P04_CHAR_001':('誓约之剑','phys','剑'),
 'MOCK_P04_CHAR_002':('守护之枪','phys','枪'),
 'MOCK_P04_CHAR_003':('星辉法杖','magic','杖'),
 'MOCK_P04_CHAR_004':('斗志拳套','phys','拳'),
 'MOCK_P04_CHAR_005':('治愈法杖','magic','杖'),
 'MOCK_P04_CHAR_006':('疾风之剑','phys','剑'),
 'MOCK_P04_CHAR_007':('祈愿法杖','magic','杖'),
}

def unique_definition(cid):
 """Local gear identities matching BrigadeIdentity's weapon roles, not official names.

 Paid levels, item IDs, costs and three-stat totals remain unchanged.
 Unknown legacy IDs retain their old definition until explicitly mapped.
 """
 from managed_gameplay import authored_characters
 authored=authored_characters().get(cid)
 if authored:
  kind='magic' if authored["affinity"]=="magic" else "phys"
  return dict(name=authored["name"]+"的专属装备",kind=kind,glyph='杖' if kind=='magic' else '剑')
 if cid in UNIQUE_IDENTITIES:
  name,kind,glyph=UNIQUE_IDENTITIES[cid]
  return dict(name=name,kind=kind,glyph=glyph)
 h=int(hashlib.sha256(('unique-eq:'+str(cid)).encode()).hexdigest(),16)
 kind='phys' if (h//len(UNIQUE_NAMES))%2==0 else 'magic'
 return dict(name=UNIQUE_NAMES[h%len(UNIQUE_NAMES)],kind=kind,glyph='剑' if kind=='phys' else '杖')
def _bonus5(hp=0,phys=0,magic=0,pdef=0,mdef=0):
 return dict(zip(STATS5,(hp,phys,magic,pdef,mdef)))
CATALOG={}
for (key,name,glyph),values in zip(ITEMS,BASE_BONUS):
 slot='weapon' if glyph in ('剑','杖') else 'armor' if glyph in ('甲','靴') else 'accessory'
 for rank in (1,2,3):
  ident=key if rank==1 else key+'_r'+str(rank)
  hp,atk,dfn=[n*(1,2,4)[rank-1] for n in values]
  # 细分只是给同一数值标注归属：ap+am==atk 且 dp+dm==dfn，总强度恒定。
  ap=am=dp=dm=0
  if slot=='weapon':
   if glyph=='杖':am=atk
   else:ap=atk
  elif slot=='armor':ap,dp=atk,dfn
  else:am,dm=atk,dfn
  CATALOG[ident]=dict(item_id=ident,name=name+('' if rank==1 else ' +'+str(rank-1)),glyph=glyph,slot=slot,rank=rank,
   bonuses=dict(zip(('max_hp','attack','defense'),(hp,atk,dfn))),
   bonuses5=dict(zip(STATS5,(hp,ap,am,dp,dm))),
   material=None if rank==1 else key+('' if rank==2 else '_r2'),cost=0 if rank==1 else 3)

# --- A1 真实波次（官方对应 #30）------------------------------------------------
# 波数只来自真实关卡配置：首领关读 P06 首领阶段图的阶段数（真实 3 阶段：
# 校勘 / 散页 / 终句）；普通关在真实配置里没有波次字段，返回 None，
# 前端据此不显示 wave，仍只显示「回合 N」。绝不写死 wave 1/1。
def stage_wave_total(stage_id):
    """关卡真实波数；没有真实配置时返回 None。"""
    from frontier import wave_total
    return wave_total(stage_id)
def sync_stage_waves(db,rows):
    """把真实关卡配置里的波数登记进 stage_waves（幂等：只增不改）。"""
    for stage_id,total in rows:
        if not stage_id or not total:continue
        db.execute('INSERT OR IGNORE INTO stage_waves(stage_id,wave_total) VALUES(?,?)',(stage_id,int(total)))

# --- A2 装备强化等级（等级角标 + まとめて強化）--------------------------------
EQUIP_UPGRADE_MAX_LEVEL=10
EQUIP_UPGRADE_STEP=dict(max_hp=4,attack=1,defense=1)
def equip_upgrade_cost(level):
    """强化到 Lv.(level+1) 的真实消耗：远征强化晶石。level 为当前等级。"""
    return {'远征强化晶石':max(0,int(level))*5}
def _upgrade_bonus5(base5,level):
    """每级加成沿用该装备原本的物/魔归属，保证 ap+am==attack、dp+dm==defense。"""
    out={k:0 for k in STATS5}
    if level<=0:return out
    out['max_hp']=EQUIP_UPGRADE_STEP['max_hp']*level
    atk='atk_phys' if base5.get('atk_phys') else ('atk_magic' if base5.get('atk_magic') else None)
    if atk:out[atk]=EQUIP_UPGRADE_STEP['attack']*level
    dfn='def_phys' if base5.get('def_phys') else ('def_magic' if base5.get('def_magic') else None)
    if dfn:out[dfn]=EQUIP_UPGRADE_STEP['defense']*level
    return out
def _upgrade_bonus3(base5,level):
    """与 _upgrade_bonus5 完全同源的 3 维加成（战力与战斗口径一致）。"""
    five=_upgrade_bonus5(base5,level)
    return dict(max_hp=five['max_hp'],attack=five['atk_phys']+five['atk_magic'],
                defense=five['def_phys']+five['def_magic'])
def _item_effective(item,level):
    """装备在指定强化等级下的真实加成（3 维 + 5 维）。level=1 表示未强化。"""
    base5=item.get('bonuses5') or {k:0 for k in STATS5}
    base3=item.get('bonuses') or {}
    up5=_upgrade_bonus5(base5,level-1);up3=_upgrade_bonus3(base5,level-1)
    bonus3=dict(max_hp=base3.get('max_hp',0)+up3['max_hp'],
                attack=base3.get('attack',0)+up3['attack'],
                defense=base3.get('defense',0)+up3['defense'])
    bonus5={k:base5.get(k,0)+up5[k] for k in STATS5}
    return bonus3,bonus5
def upgrade_levels(db):
    """已强化的装备等级（未强化为 1）。"""
    return {r[0]:max(1,int(r[1])) for r in db.execute('SELECT item_id,level FROM equipment_upgrade')}

# --- B1 属性克制数据通路（原创设计 D01，开关关闭时不注入任何字段）-------------
def stage_affinity_of(stage_id):
    """关卡敌方属性：与角色属性同一套原创派生规则，按关卡 id 稳定派生。"""
    return affinity_of('stage:'+str(stage_id))
def sync_stage_affinity(db,rows):
    """登记关卡敌方属性（幂等：只增不改）。"""
    for stage_id,affinity in rows:
        if not stage_id or not affinity:continue
        db.execute('INSERT OR IGNORE INTO stage_affinity(stage_id,affinity,source) VALUES(?,?,?)',
                   (stage_id,affinity,'derived-from-stage-id'))

# 加性、幂等、可回滚的版本化迁移契约。
# 依据 ITER/backups-养成迁移演练-20261110-004307/迁移演练报告.md（离线副本验证通过）。
# 铁律：只建表 / 只加列 / 不删列 / 不重写既有记录 / 旧版 SQL 保持可读；
#       不改 equipment_version.revision（业务乐观锁），避免用户无谓刷新；
#       P21 game.p21-save.sqlite3 带 documents.sha256 与 transactions 哈希链，严禁直改 payload。
GROWTH_NEW_TABLES=(
 ('growth-001-blossom','CREATE TABLE IF NOT EXISTS character_blossom('
  'character_id TEXT PRIMARY KEY,star INTEGER NOT NULL DEFAULT 1,shards INTEGER NOT NULL DEFAULT 0)'),
 ('growth-002-unique','CREATE TABLE IF NOT EXISTS unique_equipment('
  'character_id TEXT PRIMARY KEY,item_id TEXT NOT NULL,level INTEGER NOT NULL DEFAULT 1,skill_level INTEGER NOT NULL DEFAULT 0)'),
 ('growth-005-player-profile','CREATE TABLE IF NOT EXISTS player_profile('
  'id INTEGER PRIMARY KEY CHECK(id=1),player_level INTEGER NOT NULL DEFAULT 1,'
  'exp INTEGER NOT NULL DEFAULT 0,exp_to_next INTEGER NOT NULL DEFAULT 100,'
  'stamina INTEGER NOT NULL DEFAULT 20,stamina_max INTEGER NOT NULL DEFAULT 20,'
  'stamina_updated TEXT NOT NULL,total_battles INTEGER NOT NULL DEFAULT 0)'),
 ('growth-006-affinity','CREATE TABLE IF NOT EXISTS character_affinity('
  'character_id TEXT PRIMARY KEY,affinity TEXT NOT NULL,source TEXT NOT NULL)'),
 ('growth-007-profile','CREATE TABLE IF NOT EXISTS character_profile('
  'character_id TEXT PRIMARY KEY,title TEXT,line TEXT,tip TEXT,original INTEGER NOT NULL DEFAULT 1)'),
 ('growth-008-mission','CREATE TABLE IF NOT EXISTS daily_mission('
  'day TEXT NOT NULL,mission_id TEXT NOT NULL,claimed INTEGER NOT NULL DEFAULT 0,'
  'PRIMARY KEY(day,mission_id))'),
 ('growth-009-recruit-daily','CREATE TABLE IF NOT EXISTS recruit_daily('
  'day TEXT PRIMARY KEY,used INTEGER NOT NULL DEFAULT 0)'),
 ('growth-010-recruit-log','CREATE TABLE IF NOT EXISTS recruit_receipts('
  'request TEXT PRIMARY KEY,day TEXT NOT NULL,seq INTEGER NOT NULL,accuracy REAL NOT NULL,'
  'seed TEXT NOT NULL,payload TEXT NOT NULL,applied_at TEXT NOT NULL)'),
 ('growth-011-study-streak','CREATE TABLE IF NOT EXISTS study_streak('
  'day TEXT PRIMARY KEY,battles INTEGER NOT NULL DEFAULT 0,clears INTEGER NOT NULL DEFAULT 0,'
  'cards INTEGER NOT NULL DEFAULT 0,correct INTEGER NOT NULL DEFAULT 0)'),
 ('growth-012-flags','CREATE TABLE IF NOT EXISTS feature_flags('
  'key TEXT PRIMARY KEY,enabled INTEGER NOT NULL DEFAULT 0)'),
 ('growth-013-stage-waves','CREATE TABLE IF NOT EXISTS stage_waves('
  'stage_id TEXT PRIMARY KEY,wave_total INTEGER NOT NULL)'),
 ('growth-014-stage-affinity','CREATE TABLE IF NOT EXISTS stage_affinity('
  'stage_id TEXT PRIMARY KEY,affinity TEXT NOT NULL,source TEXT NOT NULL)'),
 ('growth-015-equipment-upgrade','CREATE TABLE IF NOT EXISTS equipment_upgrade('
  'item_id TEXT PRIMARY KEY,level INTEGER NOT NULL)'))
GROWTH_ADD_COLUMNS=(
 ('growth-003-growth5','equipment_growth',(('atk_phys','INTEGER NOT NULL DEFAULT 0'),
  ('atk_magic','INTEGER NOT NULL DEFAULT 0'),('def_phys','INTEGER NOT NULL DEFAULT 0'),
  ('def_magic','INTEGER NOT NULL DEFAULT 0'))),
 ('growth-004-skill-ex','equipment_skills',(('ex_level','INTEGER NOT NULL DEFAULT 0'),)),
 ('growth-016-flag-audit','feature_flags',(('source','TEXT'),('updated_at','TEXT'),)))

def migrate(db):
 """Additive schema upgrade. Safe to call on every schema() invocation.

 Each step is keyed by growth_migration_log.migration_id, so a second call is a
 no-op. Structure failures propagate instead of replacing player data, matching
 labyrinth.validate() and study_adventure.py:155-165.
 """
 db.execute('CREATE TABLE IF NOT EXISTS growth_migration_log('
            'migration_id TEXT PRIMARY KEY,applied_at TEXT NOT NULL,detail TEXT NOT NULL)')
 stamp=datetime.datetime.now().isoformat(timespec='seconds')
 for mid,sql in GROWTH_NEW_TABLES:
  if db.execute('SELECT 1 FROM growth_migration_log WHERE migration_id=?',(mid,)).fetchone():continue
  db.execute(sql)
  db.execute('INSERT INTO growth_migration_log VALUES(?,?,?)',(mid,stamp,sql))
 for mid,table,cols in GROWTH_ADD_COLUMNS:
  if db.execute('SELECT 1 FROM growth_migration_log WHERE migration_id=?',(mid,)).fetchone():continue
  have={r[1] for r in db.execute('PRAGMA table_info("%s")'%table)}
  for col,decl in cols:
   if col not in have:db.execute('ALTER TABLE "%s" ADD COLUMN %s %s'%(table,col,decl))
  db.execute('INSERT INTO growth_migration_log VALUES(?,?,?)',
             (mid,stamp,table+':'+','.join(c for c,_ in cols)))
 # 档案初值：只在首次插入，之后完全由真实事件驱动，不重置玩家进度。
 if not db.execute('SELECT 1 FROM player_profile WHERE id=1').fetchone():
  db.execute('INSERT INTO player_profile(id,player_level,exp,exp_to_next,stamina,stamina_max,stamina_updated) '
             'VALUES(1,1,0,100,20,20,?)',(stamp,))
 # 功能开关：审批通过后默认开启资源类；属性克制伤害开关保持 0，须先交伤害对照报告。
 for key,on in (('affinity_enabled',0),('stamina_enabled',1),('recruit_enabled',1),('mission_enabled',1)):
  db.execute('INSERT OR IGNORE INTO feature_flags(key,enabled,source) VALUES(?,?,?)',(key,on,'default'))

def approve_feature_flag(db,key,source):
 """用户审批后开启功能开关：写入来源与时间，可追溯、可回滚。

 回滚方式：UPDATE feature_flags SET enabled=0 WHERE key=?（表与数据保留不删）。
 """
 stamp=datetime.datetime.now().isoformat(timespec='seconds')
 row=db.execute('SELECT enabled FROM feature_flags WHERE key=?',(key,)).fetchone()
 if row is None:
  db.execute('INSERT INTO feature_flags(key,enabled,source,updated_at) VALUES(?,?,?,?)',(key,1,source,stamp))
 else:
  db.execute('UPDATE feature_flags SET enabled=1,source=?,updated_at=? WHERE key=?',(source,stamp,key))
 return stamp

def schema(db):
 db.execute('CREATE TABLE IF NOT EXISTS equipment_inventory(item_id TEXT PRIMARY KEY, amount INTEGER NOT NULL CHECK(amount>=0))')
 db.execute('CREATE TABLE IF NOT EXISTS equipment_loadout(character_id TEXT NOT NULL,slot TEXT NOT NULL,item_id TEXT NOT NULL,PRIMARY KEY(character_id,slot))')
 db.execute('CREATE TABLE IF NOT EXISTS equipment_commands(request TEXT PRIMARY KEY,payload TEXT NOT NULL)')
 db.execute('CREATE TABLE IF NOT EXISTS mission_claim_receipts(request TEXT PRIMARY KEY,payload TEXT NOT NULL)')
 db.execute('CREATE TABLE IF NOT EXISTS equipment_version(id INTEGER PRIMARY KEY CHECK(id=1),revision INTEGER NOT NULL)')
 db.execute('INSERT OR IGNORE INTO equipment_version VALUES(1,0)')
 db.execute('CREATE TABLE IF NOT EXISTS equipment_materials(name TEXT PRIMARY KEY,amount INTEGER NOT NULL CHECK(amount>=0))')
 db.execute('CREATE TABLE IF NOT EXISTS equipment_imports(name TEXT PRIMARY KEY,total INTEGER NOT NULL)')
 db.execute('CREATE TABLE IF NOT EXISTS equipment_growth(character_id TEXT PRIMARY KEY,rank INTEGER NOT NULL,hp INTEGER NOT NULL,attack INTEGER NOT NULL,defense INTEGER NOT NULL)')
 db.execute('CREATE TABLE IF NOT EXISTS equipment_skills(character_id TEXT NOT NULL,skill TEXT NOT NULL,level INTEGER NOT NULL,PRIMARY KEY(character_id,skill))')
 # 088: append-only ledger of every forge/craft/promotion/skill spend, so a
 # balance change always has a readable reason.
 db.execute('CREATE TABLE IF NOT EXISTS equipment_ledger(seq INTEGER PRIMARY KEY AUTOINCREMENT,op TEXT NOT NULL,name TEXT NOT NULL,amount INTEGER NOT NULL,detail TEXT NOT NULL,created INTEGER NOT NULL)')
 db.execute("CREATE TABLE IF NOT EXISTS unique_sp(character_id TEXT PRIMARY KEY,level INTEGER NOT NULL CHECK(level=1))")
 migrate(db)

def sync_expedition(path,state):
 """Import cumulative paid rewards using a durable watermark; crash/retry safe.

 The expedition save commits first. This projection can always be rebuilt on
 the next inventory read without duplicating already imported or spent items.
 """
 with closing(sqlite3.connect(path,timeout=10)) as db,db:
  schema(db);db.commit();db.execute('BEGIN IMMEDIATE');changed=False
  for name in MATERIALS:
   total=state.get('inventory',{}).get(name,0)
   old=db.execute('SELECT total FROM equipment_imports WHERE name=?',(name,)).fetchone()
   delta=max(0,total-(old[0] if old else 0))
   if delta:
    db.execute('INSERT INTO equipment_materials VALUES(?,?) ON CONFLICT(name) DO UPDATE SET amount=amount+excluded.amount',(name,delta))
    db.execute('INSERT INTO equipment_imports VALUES(?,?) ON CONFLICT(name) DO UPDATE SET total=excluded.total',(name,total));changed=True
  if changed:db.execute('UPDATE equipment_version SET revision=revision+1 WHERE id=1')

def pending_sync(path,state):
    """Material deltas not yet imported into the equipment warehouse.

    The expedition save commits first and this projection is rebuilt on every
    read, so a crash between the two commits is safe: the next read reports the
    missing delta and imports it. If the warehouse is unreadable we report the
    whole inventory as pending so the UI can say "待同步，可安全重试" instead of
    silently claiming success.
    """
    try:
        with closing(sqlite3.connect(path,timeout=10)) as db:
            schema(db)
            db.commit()  # 让加性迁移落盘；migrate() 幂等，不改变业务 revision
            pending={}
            for name in MATERIALS:
                total=state.get('inventory',{}).get(name,0)
                old=db.execute('SELECT total FROM equipment_imports WHERE name=?',(name,)).fetchone()
                delta=max(0,total-(old[0] if old else 0))
                if delta:pending[name]=delta
            return pending
    except Exception:
        return {name:state.get('inventory',{}).get(name,0) for name in MATERIALS if state.get('inventory',{}).get(name,0)}

def spend(db,name,amount):
 if db.execute('UPDATE equipment_materials SET amount=amount-? WHERE name=? AND amount>=?',(amount,name,amount)).rowcount!=1:
  raise ValueError(name+'不足；可通过普通关卡或远征结算获得')

def _ledger(db,op,name,amount,detail):
 db.execute('INSERT INTO equipment_ledger(op,name,amount,detail,created) VALUES(?,?,?,?,?)',(op,name,amount,detail,int(time.time())))

def growth(db,cid):
 row=db.execute('SELECT rank,hp,attack,defense,atk_phys,atk_magic,def_phys,def_magic '
                'FROM equipment_growth WHERE character_id=?',(cid,)).fetchone() or (1,0,0,0,0,0,0,0)
 levels=dict(db.execute('SELECT skill,level FROM equipment_skills WHERE character_id=?',(cid,)))
 # bonuses 为原 3 维（apply/battle_worker 依赖，零回归）；bonuses5 为真实存储的物魔细分，
 # 旧档缺该口径时保持 0，绝不把 attack 折算成假的 atk_phys。
 star_row=db.execute('SELECT star,shards FROM character_blossom WHERE character_id=?',(cid,)).fetchone() or (1,0)
 star,invested=star_row[0],star_row[1];n=star-1
 definition=unique_definition(cid)
 star_b={k:STAR_BONUS[k]*n for k in STAR_BONUS}
 star_b5=_bonus5(hp=STAR_BONUS['max_hp']*n,
   phys=STAR_BONUS['attack']*n if definition['kind']=='phys' else 0,
   magic=STAR_BONUS['attack']*n if definition['kind']=='magic' else 0,
   pdef=STAR_BONUS['defense']*n)
 urow=db.execute('SELECT item_id,level,skill_level FROM unique_equipment WHERE character_id=?',(cid,)).fetchone()
 from character_skills import ex_skill,unique_skill_for_character
 unique=None
 if urow:
  lv=urow[1]
  sp_row=db.execute("SELECT level FROM unique_sp WHERE character_id=?",(cid,)).fetchone()
  sp=sp_row[0] if sp_row else 0
  unique=dict(name=definition['name'],kind=definition['kind'],level=lv,skill_level=urow[2],sp_level=sp,
   bonuses=dict(max_hp=0,attack=2*lv+SP_ATTACK*sp,defense=0),
   bonuses5=_bonus5(phys=2*lv+SP_ATTACK*sp if definition['kind']=='phys' else 0,
                    magic=2*lv+SP_ATTACK*sp if definition['kind']=='magic' else 0),
   next_cost=unique_cost(lv))
  unique['skill_effect']=unique_skill_for_character(cid,unique)
 unlock_effect=unique_skill_for_character(cid,dict(skill_level=0))
 sp_effect=unique_skill_for_character(cid,dict(unique or {},sp_level=1))
 before_sp=unique_skill_for_character(cid,dict(unique or {},sp_level=0))
 sp_increment=sp_effect['bonus_percent']-before_sp['bonus_percent'] if sp_effect and before_sp else None
 ex=ex_skill(cid,levels.get('ex',1))
 # Star, unique and EX bonuses must not become permanent Rank equipment bonuses.
 return dict(rank=row[0],bonuses=dict(zip(('max_hp','attack','defense'),row[1:4])),
             bonuses5=dict(zip(STATS5,(row[1],row[4],row[5],row[6],row[7]))),
             skills={k:levels.get(k,1) for k in ('ub','skill1','skill2','ex')},
             ex_skill=ex,ex_skill_next=ex_skill(cid,levels.get('ex',1)+1) if levels.get('ex',1)<row[0]*5 else None,
             star=star,star_max=BLOSSOM_MAX_STAR,invested=invested,
             star_bonuses=star_b,star_bonuses5=star_b5,
             blossom_cost=blossom_cost(star) if star<BLOSSOM_MAX_STAR else 0,
             unique_definition=definition,unique=unique,unique_unlock=UNIQUE_UNLOCK,
             unique_unlock_effect=unlock_effect,sp_skill_increment=sp_increment,
             unique_max_level=UNIQUE_MAX_LEVEL,sp_requirements=SP_REQUIREMENTS,sp_cost=SP_COST,sp_attack=SP_ATTACK,sp_supported=cid in UNIQUE_IDENTITIES)

# --- 审批通过的原创设计（D01/D03/D04/D06/D07/D10）-----------------------------
AFFINITIES=('火','水','風','光','闇')
AFFINITY_BEATS={'火':'風','風':'水','水':'火'}
ORIGINAL_PROFILES=(
 ('字隙的守望者','今天也把新词带回来吧。','先把四张卡读一遍，再开始挑战。'),
 ('星辉的记录者','把不会的记下来，就是进步。','忘记的卡优先复习，别急着往前推。'),
 ('晨风的引路人','慢慢来，路线会自己清楚。','每次出战前确认阵位与装备。'),
 ('灯下的整理者','把笔记排整齐，心里也整齐。','材料账本能查到每一次消耗。'),
 ('涟漪的提问者','再多问自己一次为什么。','答错不是结束，是下一轮的线索。'),
 ('远路的同行者','走过的每一步都算数。','累计经验会在结算页体现。'),
 ('静夜的复盘者','收工前回头看一眼。','伤害报告能说明这场的取舍。'))
DAILY_MISSIONS=(('win','今日战斗胜利 1 场'),('cards','今日在战斗中评分 4 张'),('clear','今日通关 1 个关卡'))
MISSION_REWARD={'shards':5,'stones':5,'crystals':10}
RECRUIT_DAILY_LIMIT=3
RECRUIT_COST_SHARDS=30
RECRUIT_P_BASE=0.02
LEGACY_RECRUIT_P_SCALE=0.28

def jst_day():
 """日本时间 12:00 重置：UTC+9 减 12 小时得到『游戏日』。"""
 now=datetime.datetime.now(datetime.timezone.utc)+datetime.timedelta(hours=-3)
 return now.strftime('%Y-%m-%d')

def affinity_of(cid):
 h=int(hashlib.sha256(('affinity:'+str(cid)).encode()).hexdigest(),16)
 return AFFINITIES[h%len(AFFINITIES)]

def affinity_modifier(atk,dfn):
 """原创环型克制：(造成伤害倍率, 承受伤害倍率)。仅在 affinity_enabled=1 时应用。"""
 if AFFINITY_BEATS.get(atk)==dfn:return (1.15,0.90)
 if AFFINITY_BEATS.get(dfn)==atk:return (0.90,1.10)
 if atk in ('光','闇') and dfn in ('光','闇') and atk!=dfn:return (1.10,1.10)
 return (1.0,1.0)

def feature_flag(db,key):
 row=db.execute('SELECT enabled FROM feature_flags WHERE key=?',(key,)).fetchone()
 return bool(row[0]) if row else False

def ensure_character_meta(db,cids):
 """幂等填充真实派生属性与原创人设；只增不改，绝不覆盖已有记录。"""
 for cid in sorted(cids):
  db.execute('INSERT OR IGNORE INTO character_affinity VALUES(?,?,?)',
             (cid,affinity_of(cid),'derived-from-id'))
  h=int(hashlib.sha256(('profile:'+str(cid)).encode()).hexdigest(),16)
  title,line,tip=ORIGINAL_PROFILES[h%len(ORIGINAL_PROFILES)]
  db.execute('INSERT OR IGNORE INTO character_profile(character_id,title,line,tip,original) VALUES(?,?,?,?,1)',
             (cid,title,line,tip))

def sync_study_reviews(db,session):
 """Project committed, non-undone reviews into their actual JST-noon days.

 This changes learning counters only, never wins, clears, claims or rewards.
 A separate ledger permits in-progress updates and undo without consuming the
 existing once-per-battle settlement marker.
 """
 if not isinstance(session,dict) or not session.get('id') or not isinstance(session.get('log'),list):return
 desired={}
 for row in session['log']:
  try:
   rating=row['rating'];receipt=row['review']['review'];stamp=receipt[0]
   if rating not in (1,2,3,4) or receipt[2]!=rating or not isinstance(stamp,int):return
   instant=datetime.datetime.fromtimestamp(stamp/1000,datetime.timezone.utc)
   if not 2000<=instant.year<=2100:return
   day=(instant+datetime.timedelta(hours=-3)).strftime('%Y-%m-%d')
  except (KeyError,TypeError,IndexError,ValueError,OverflowError,OSError):return
  counts=desired.setdefault(day,[0,0]);counts[0]+=1;counts[1]+=int(rating>=3)
 db.execute('CREATE TABLE IF NOT EXISTS study_review_sync(battle TEXT PRIMARY KEY)')
 db.execute('CREATE TABLE IF NOT EXISTS study_review_days(battle TEXT NOT NULL,day TEXT NOT NULL,cards INTEGER NOT NULL,correct INTEGER NOT NULL,PRIMARY KEY(battle,day))')
 battle=session['id']
 known=db.execute('SELECT 1 FROM study_review_sync WHERE battle=?',(battle,)).fetchone()
 previous={day:[cards,correct] for day,cards,correct in db.execute('SELECT day,cards,correct FROM study_review_days WHERE battle=?',(battle,))}
 if not known:
  # A historical settlement already contributed these counts. Replace that
  # contribution, rather than adding it a second time, on first migration.
  if db.execute("SELECT 1 FROM sqlite_master WHERE name='study_day_counts'").fetchone():
   old=db.execute('SELECT day,cards,correct FROM study_day_counts WHERE battle=?',(battle,)).fetchone()
   if old:previous={old[0]:[old[1],old[2]]}
   elif session.get('settlement') and db.execute("SELECT 1 FROM sqlite_master WHERE name='player_exp_receipts'").fetchone():
    stamp=db.execute('SELECT applied_at FROM player_exp_receipts WHERE battle=?',(battle,)).fetchone()
    if stamp:
     try:
      old_day=(datetime.datetime.fromisoformat(stamp[0]).astimezone(datetime.timezone.utc)+datetime.timedelta(hours=-3)).strftime('%Y-%m-%d')
      action=session.get('action') or {};previous={old_day:[len(action.get('ratings') or []),int(action.get('correct') or 0)]}
     except (TypeError,ValueError):return
  db.execute('INSERT INTO study_review_sync VALUES(?)',(battle,))
 elif previous==desired:return
 for day in set(previous)|set(desired):
  old=previous.get(day,[0,0]);new=desired.get(day,[0,0]);delta=[new[i]-old[i] for i in (0,1)]
  if delta!=[0,0]:
   db.execute('INSERT INTO study_streak(day,battles,clears,cards,correct) VALUES(?,0,0,?,?) ON CONFLICT(day) DO UPDATE SET cards=cards+excluded.cards,correct=correct+excluded.correct',(day,*delta))
 db.execute('DELETE FROM study_review_days WHERE battle=?',(battle,))
 db.executemany('INSERT INTO study_review_days VALUES(?,?,?,?)',[(battle,day,*counts) for day,counts in desired.items()])

def sync_session_learning(db_path,session):
 with closing(sqlite3.connect(db_path,timeout=10)) as db,db:
  if db.execute("SELECT 1 FROM sqlite_master WHERE name='study_streak'").fetchone():sync_study_reviews(db,session)

def record_study_day(db,session,previously_awarded=False):
 """真实战斗结算埋点：胜利/通关/评分卡数/正确卡数，全部取自已提交 session。"""
 db.execute('CREATE TABLE IF NOT EXISTS study_day_counts(battle TEXT PRIMARY KEY,day TEXT NOT NULL,cards INTEGER NOT NULL,correct INTEGER NOT NULL)')
 battle=session['id']
 if db.execute('SELECT 1 FROM study_day_counts WHERE battle=?',(battle,)).fetchone():return None
 # Only committed reviews survive in log; undo removes its entry. A completed
 # volley clears action, and a multi-volley battle cannot be counted from it.
 reviews=session.get('log') or []
 if previously_awarded and (not isinstance(session.get('log'),list) or any(not isinstance(r,dict) or r.get('rating') not in (1,2,3,4) for r in reviews)):return None
 cards=len(reviews);correct=sum(row.get('rating')==3 for row in reviews)
 day=jst_day()
 if previously_awarded:
  stamp=db.execute('SELECT applied_at FROM player_exp_receipts WHERE battle=?',(battle,)).fetchone()
  if not stamp:return None  # No trustworthy original accounting day.
  try:instant=datetime.datetime.fromisoformat(stamp[0]).astimezone(datetime.timezone.utc)
  except (TypeError,ValueError):return None
  day=(instant+datetime.timedelta(hours=-3)).strftime('%Y-%m-%d')
  if db.execute("SELECT 1 FROM sqlite_master WHERE name='study_review_sync'").fetchone() and db.execute('SELECT 1 FROM study_review_sync WHERE battle=?',(battle,)).fetchone():
   db.execute('INSERT INTO study_day_counts VALUES(?,?,?,?)',(battle,day,cards,correct))
   return day
  old=session.get('action') or {}
  # Repair only the omitted learning counts; never replay drops/experience or
  # award another clear. Persist the per-battle repair in the same transaction.
  changed=db.execute('UPDATE study_streak SET cards=cards+?,correct=correct+? WHERE day=?',
             (cards-len(old.get('ratings') or []),correct-int(old.get('correct') or 0),day)).rowcount
  if not changed:return None
  db.execute('INSERT INTO study_day_counts VALUES(?,?,?,?)',(battle,day,cards,correct))
  return day
 sync_study_reviews(db,session)
 db.execute('INSERT INTO study_streak(day,battles,clears,cards,correct) VALUES(?,1,1,0,0) '
            'ON CONFLICT(day) DO UPDATE SET battles=battles+1,clears=clears+1',(day,))
 db.execute('INSERT INTO study_day_counts VALUES(?,?,?,?)',(battle,day,cards,correct))
 return day

def repair_archived_study_counts(db_path,session_db):
 """Repair only already-awarded, readable archives; never replay rewards."""
 with closing(sqlite3.connect(db_path,timeout=10)) as db,db:
  awarded=db.execute("SELECT 1 FROM sqlite_master WHERE name='equipment_receipts'").fetchone()
  db.execute('CREATE TABLE IF NOT EXISTS study_day_counts(battle TEXT PRIMARY KEY,day TEXT NOT NULL,cards INTEGER NOT NULL,correct INTEGER NOT NULL)')
  pending=db.execute('SELECT battle FROM equipment_receipts WHERE battle NOT IN (SELECT battle FROM study_day_counts)').fetchall() if awarded else []
  for (battle,) in pending:
   row=session_db.execute('SELECT v FROM items WHERE k=?',('history.'+battle,)).fetchone()
   if not row:continue
   try:s=json.loads(row[0])
   except (TypeError,ValueError):continue
   if not isinstance(s,dict) or s.get('id')!=battle or not s.get('settlement') or s.get('labyrinth'):continue
   if not isinstance(s.get('frame'),dict) or s['frame'].get('outcome')!='WIN':continue
   record_study_day(db,s,previously_awarded=True)
  # Include retained reviews from retired, lost and active sessions as well.
  sessions={}
  for key,value in session_db.execute("SELECT k,v FROM items WHERE k='active' OR k LIKE 'history.%' ORDER BY k DESC"):
   try:s=json.loads(value)
   except (TypeError,ValueError):continue
   if isinstance(s,dict) and s.get('id'):sessions[s['id']]=s
  for s in sessions.values():sync_study_reviews(db,s)

def streak_state(db):
 day=jst_day()
 row=db.execute('SELECT battles,clears,cards,correct FROM study_streak WHERE day=?',(day,)).fetchone() or (0,0,0,0)
 days=db.execute('SELECT COUNT(*) FROM study_streak WHERE battles>0').fetchone()[0]
 return dict(day=day,battles=row[0],clears=row[1],cards=row[2],correct=row[3],active_days=days,
             badge=next((lv for lv in (10,5,3,2) if days>=lv),None))

def mission_state(db):
 day=jst_day()
 row=db.execute('SELECT battles,clears,cards,correct FROM study_streak WHERE day=?',(day,)).fetchone() or (0,0,0,0)
 conds={'win':row[0]>=1,'cards':row[2]>=4,'clear':row[1]>=1}
 claimed={r[0] for r in db.execute('SELECT mission_id FROM daily_mission WHERE day=? AND claimed=1',(day,))}
 progress={'win':(row[0],1),'cards':(row[2],4),'clear':(row[1],1)}
 missions=[dict(id=k,name=v,done=conds[k],claimed=k in claimed,current=progress[k][0],target=progress[k][1]) for k,v in DAILY_MISSIONS]
 return dict(day=day,missions=missions,claimable=sum(1 for m in missions if m['done'] and not m['claimed']),
             enabled=feature_flag(db,'mission_enabled'),reward=MISSION_REWARD)

def claim_mission(db,mission_id,request):
 """幂等领取：条件真实满足才发放，逐条写入 equipment_ledger 可追溯。"""
 if mission_id not in dict(DAILY_MISSIONS):raise ValueError('任务不存在')
 day=jst_day()
 if db.execute('SELECT 1 FROM daily_mission WHERE day=? AND mission_id=? AND claimed=1',(day,mission_id)).fetchone():return None
 m=next(x for x in mission_state(db)['missions'] if x['id']==mission_id)
 if not m['done']:raise ValueError('任务尚未完成，不能领取')
 for name,amount in (('角色记忆碎片',MISSION_REWARD['shards']),('属性原石',MISSION_REWARD['stones']),('远征强化晶石',MISSION_REWARD['crystals'])):
  db.execute('INSERT INTO equipment_materials VALUES(?,?) ON CONFLICT(name) DO UPDATE SET amount=amount+excluded.amount',(name,amount))
  _ledger(db,'dailyMission',name,amount,'每日任务「'+m['name']+'」')
 db.execute('INSERT INTO daily_mission(day,mission_id,claimed) VALUES(?,?,1) '
            'ON CONFLICT(day,mission_id) DO UPDATE SET claimed=1',(day,mission_id))
 return mission_state(db)

def recruit_state(db,results=None,p=None,accuracy=None,five=None):
 day=jst_day()
 used=db.execute('SELECT used FROM recruit_daily WHERE day=?',(day,)).fetchone()
 used=used[0] if used else 0
 r=max(0.0,min(1.0,float(accuracy if accuracy is not None else 0)))
 return dict(day=day,used=used,limit=RECRUIT_DAILY_LIMIT,remaining=max(0,RECRUIT_DAILY_LIMIT-used),
             tickets=_material_amount(db,'冒险扭蛋券'),cost=RECRUIT_COST_SHARDS,shards=db.execute("SELECT COALESCE(SUM(amount),0) FROM equipment_materials WHERE name='角色记忆碎片'").fetchone()[0],
             enabled=feature_flag(db,'recruit_enabled'),accuracy=r,
             single_rate=(p if p is not None else RECRUIT_P_BASE),
             ten_rate=1-(1-(p if p is not None else RECRUIT_P_BASE))**10,
             results=results,five=five)

def recruit_receipt(db,request):
 row=db.execute('SELECT accuracy,payload,seed FROM recruit_receipts WHERE request=?',(request,)).fetchone()
 if not row:return None
 accuracy,encoded,seed=row;results=json.loads(encoded)
 probability=RECRUIT_P_BASE if seed.startswith('fixed-v1:') else RECRUIT_P_BASE+LEGACY_RECRUIT_P_SCALE*accuracy
 result=recruit_state(db,results,probability,accuracy,
                      sum(r.get('kind')=='five' for r in results))
 command=db.execute('SELECT payload FROM equipment_commands WHERE request=?',(request,)).fetchone()
 if command:
  payload=json.loads(command[0])
  if len(payload)>1 and payload[0] in ('tenPull','singlePull'):result['character_id']=payload[1]
 return result

def last_recruit_receipt(db):
 """Restore the last committed result without rolling, spending, or playing it."""
 row=db.execute('SELECT r.request FROM recruit_receipts r JOIN equipment_commands c '
                'ON c.request=r.request ORDER BY r.rowid DESC LIMIT 1').fetchone()
 return recruit_receipt(db,row[0]) if row else None

def ten_pull(db,request,accuracy,session_id,cid,characters,count=10):
 """每日限次十连：5 星出率固定，确定性种子可复现、可核对。
 抽到 ★5 时把指定角色真实提升至 ★5；其余格产出真实记忆碎片。无付费、无暗改概率。
 """
 prior=recruit_receipt(db,request)
 if prior is not None:return prior
 if not feature_flag(db,'recruit_enabled'):raise ValueError('词卡招募未开启')
 if cid not in characters:raise ValueError('角色不存在')
 day=jst_day()
 row=db.execute('SELECT used FROM recruit_daily WHERE day=?',(day,)).fetchone()
 used=row[0] if row else 0
 if count==10 and used>=RECRUIT_DAILY_LIMIT:raise ValueError('今日十连次数已用完，日本时间 12:00 重置')
 r=max(0.0,min(1.0,float(accuracy or 0)))
 p=RECRUIT_P_BASE
 seed=hashlib.sha256(('recruit:'+('single:'+request if count==1 else day)+':'+str(used+1)+':'+str(session_id)+':'+str(cid)).encode()).hexdigest()
 rg=random.Random(int(seed[:16],16))
 spend(db,'冒险扭蛋券' if count==1 else '角色记忆碎片',1 if count==1 else RECRUIT_COST_SHARDS)
 results=[];five=0
 for i in range(count):
  if rg.random()<p:
   results.append(dict(kind='five',name='五星记忆',amount=1));five+=1
  else:
   n=3+rg.randint(0,3)
   results.append(dict(kind='shard',name='角色记忆碎片',amount=n))
   db.execute('INSERT INTO equipment_materials VALUES(?,?) ON CONFLICT(name) DO UPDATE SET amount=amount+excluded.amount',('角色记忆碎片',n))
 if five>0:
  g=db.execute('SELECT star,shards FROM character_blossom WHERE character_id=?',(cid,)).fetchone() or (1,0)
  db.execute('INSERT INTO character_blossom(character_id,star,shards) VALUES(?,?,0) '
             'ON CONFLICT(character_id) DO UPDATE SET star=MAX(star,5)',(cid,max(5,g[0])))
  _ledger(db,'singlePull' if count==1 else 'tenPull','五星记忆',five,'记忆召唤 · 指定角色升至 ★5')
 _ledger(db,'singlePull' if count==1 else 'tenPull','冒险扭蛋券' if count==1 else '角色记忆碎片',1 if count==1 else RECRUIT_COST_SHARDS,'记忆召唤 · ★5 ×'+str(five))
 if count==10:db.execute('INSERT INTO recruit_daily(day,used) VALUES(?,1) ON CONFLICT(day) DO UPDATE SET used=used+1',(day,))
 db.execute('INSERT INTO recruit_receipts VALUES(?,?,?,?,?,?,?)',
            (request,day,used+1,r,'fixed-v1:'+seed,json.dumps(results,ensure_ascii=False),
             datetime.datetime.now().isoformat(timespec='seconds')))
 result=recruit_state(db,results,p,r,five)
 result['character_id']=cid
 return result

# --- 玩家档案：等级 / 经验 / 体力（真实事件驱动，非占位数值）-------------------
PLAYER_FIELDS=('player_level','exp','exp_to_next','stamina','stamina_max','total_battles')
def grant_battle_exp(db,battle_id,amount):
 """战斗胜利经验入账：battle_id 幂等，升级门槛 100+level*20。

 数值来自真实结算事件与确定性种子，写入 navigation.sqlite3 的独立档案表，
 **不触碰 P21 game.p21-save.sqlite3 的哈希链**。
 """
 db.execute('CREATE TABLE IF NOT EXISTS player_exp_receipts('
            'battle TEXT PRIMARY KEY,amount INTEGER NOT NULL,applied_at TEXT NOT NULL)')
 if db.execute('SELECT 1 FROM player_exp_receipts WHERE battle=?',(battle_id,)).fetchone():return None
 row=db.execute('SELECT player_level,exp,exp_to_next,total_battles FROM player_profile WHERE id=1').fetchone()
 if not row:return None
 level,exp,need,total=row
 exp+=int(amount);total+=1
 while exp>=need:
  exp-=need;level+=1;need=100+level*20
 db.execute('UPDATE player_profile SET player_level=?,exp=?,exp_to_next=?,total_battles=? WHERE id=1',
            (level,exp,need,total))
 db.execute('INSERT INTO player_exp_receipts VALUES(?,?,?)',
            (battle_id,int(amount),datetime.datetime.now().isoformat(timespec='seconds')))
 return dict(player_level=level,exp=exp,exp_to_next=need,total_battles=total)

def refresh_stamina(db):
 """Unlimited adventure stamina is presentation only; preserve legacy balances."""
 return None

def spend_stamina(path,amount,request):
 """Adventure admission never consumes stamina or fails on its legacy balance."""
 return None


def _material_amount(db,name):
    row=db.execute('SELECT COALESCE(SUM(amount),0) FROM equipment_materials WHERE name=?',(name,)).fetchone()
    return int(row[0]) if row else 0
def growth_ready(db):
    """真实可立即执行的养成项数量（用当前材料余额实际能做的次数）。

    只读，不消耗任何资源。按角色 id 升序模拟一遍真实消耗，避免出现
    「看起来能做、材料其实不够」的假红点。
    """
    from character_skills import ex_skill
    shards=_material_amount(db,'角色记忆碎片');stones=_material_amount(db,'属性原石')
    crystals=_material_amount(db,'远征强化晶石')
    stars={r[0]:r[1] for r in db.execute('SELECT character_id,star FROM character_blossom')}
    unlocked={r[0] for r in db.execute('SELECT character_id FROM unique_equipment')}
    ranks={r[0]:r[1] for r in db.execute('SELECT character_id,rank FROM equipment_growth')}
    # A complete loadout permits promotion without touching the shared wallets.
    # Count each hero once. Preserve crystals and shards for the next hero.
    worn={}
    for cid,slot in db.execute('SELECT character_id,slot FROM equipment_loadout'):
        worn.setdefault(cid,set()).add(slot)
    skills={}
    for cid,skill,level in db.execute('SELECT character_id,skill,level FROM equipment_skills'):
        skills.setdefault(cid,{})[skill]=level
    ready=0
    for (cid,) in db.execute('SELECT character_id FROM character_affinity ORDER BY character_id'):
        star=stars.get(cid,1);rank=ranks.get(cid,1);spent=False
        if rank<4 and all(slot in worn.get(cid,()) for slot in SLOTS):
            ready+=1;continue
        for key in ('ub','skill1','skill2','ex'):
            level=skills.get(cid,{}).get(key,1)
            if key=='ex' and not ex_skill(cid,level):continue
            if level<rank*5 and crystals>=level*5:
                crystals-=level*5;ready+=1;spent=True;break
        if spent:continue
        if star<BLOSSOM_MAX_STAR and shards>=blossom_cost(star):
            shards-=blossom_cost(star);ready+=1;continue
        if cid not in unlocked and star>=UNIQUE_UNLOCK['star'] and shards>=UNIQUE_UNLOCK['shards'] and stones>=UNIQUE_UNLOCK['stones']:
            shards-=UNIQUE_UNLOCK['shards'];stones-=UNIQUE_UNLOCK['stones'];ready+=1
    return ready
def recruit_ready(db):
    """真实可立即执行的十连招募次数（碎片足够且今日次数未用完）。"""
    state=recruit_state(db)
    if not state['enabled']:return 0
    return max(0,min(state['remaining'],state['shards']//max(1,state['cost'])))

def player_snapshot(path):
 """供 status / settle 响应读取真实玩家档案；顺带按真实时间恢复体力。"""
 with closing(sqlite3.connect(path,timeout=10)) as db,db:
  schema(db);refresh_stamina(db);db.commit()
  row=db.execute('SELECT '+','.join(PLAYER_FIELDS)+' FROM player_profile WHERE id=1').fetchone()
  if not row:return None
  out=dict(zip(PLAYER_FIELDS,row))
  out['streak']=streak_state(db)
  out['flags']={r[0]:bool(r[1]) for r in db.execute('SELECT key,enabled FROM feature_flags')}
  missions=mission_state(db)
  out['missions_claimable']=missions['claimable']
  # A3：红点只接真实计数 —— 今日未完成的研习任务、可立即执行的养成项、可执行的招募次数。
  # 没有真实依据时为 0，前端据此不显示红点；绝不写死常亮。
  out['missions_pending']=sum(1 for m in missions['missions'] if not m['done'])
  out['growth_ready']=growth_ready(db)
  out['recruit_ready']=recruit_ready(db)
  # 官方对应 #3：顶栏材料胶囊取真实 equipment_materials 余额，无数据时不编造。
  balances=dict(db.execute('SELECT name,amount FROM equipment_materials'))
  out['materials']=[dict(name=n,amount=balances.get(n,0)) for n in MATERIALS]
  # 官方对应 #11/#29：属性筛选读真实 character_affinity，避免前端重复派生规则。
  out['affinity']={cid:aff for cid,aff in db.execute(
      'SELECT character_id,affinity FROM character_affinity')}
  out['stamina_unlimited']=True
  out['stamina_next_seconds']=0
  out['gacha_tickets']=balances.get('冒险扭蛋券',0)
  return out

SHARDS='装备合成碎片'
FORGE_COST={1:10,2:30,3:90}

def _wear_quote(key,free,shards):
 """Net recipe for one item. Never borrow worn copies, including a replacement."""
 if free[key]>0:
  return dict(can_equip=True,auto_craft=False,auto_shards=0,auto_materials=[],auto_note='空闲成品 · 无消耗')
 # Resolve the same 3-to-1 conversions as manual crafting, using existing
 # intermediate tiers first. Only forge the outstanding base pieces.
 needed=1;source=CATALOG[key];parts=[]
 while needed and source['material']:
  needed*=source['cost']
  material=source['material'];source=CATALOG[material]
  used=min(needed,max(0,free[material]))
  if used:parts.append(dict(item_id=material,name=source['name'],amount=used))
  needed-=used
 cost=needed*FORGE_COST[source['rank']]
 lines=[r['name']+'×'+str(r['amount']) for r in parts]
 if cost:lines.append('碎片×'+str(cost))
 enough=shards>=cost
 note='、'.join(lines) if enough else '还差 '+str(cost-shards)+' 枚装备合成碎片'
 return dict(can_equip=enough,auto_craft=enough,auto_shards=cost,auto_materials=parts,auto_note=note)

def _make_for_wear(db,target):
 # Caller holds the same immediate transaction as the loadout, revision and
 # request receipt. A failed step rolls back this entire confirmed operation.
 if not target['can_equip']:raise ValueError(target['auto_note'])
 if not target['auto_craft']:return
 detail='自动合成并穿戴 '+target['name']
 for part in target['auto_materials']:
  used=part['amount'];key=part['item_id']
  changed=db.execute('UPDATE equipment_inventory SET amount=amount-? WHERE item_id=? '
                     'AND amount>=?+(SELECT COUNT(*) FROM equipment_loadout WHERE item_id=?)',
                     (used,key,used,key)).rowcount
  if changed!=1:raise ValueError('空闲合成材料不足，请重新预览')
  _ledger(db,'equipmentCraft',part['name'],used,detail)
 if target['auto_shards']:
  spend(db,SHARDS,target['auto_shards'])
  _ledger(db,'equipmentForge',SHARDS,target['auto_shards'],detail)
 db.execute('INSERT INTO equipment_inventory VALUES(?,1) ON CONFLICT(item_id) DO UPDATE SET amount=amount+1',
            (target['item_id'],))

def _ui_growth(db,state,characters):
 output={cid:growth(db,cid) for cid in characters}
 for cid,g in output.items():
  rank,star=g['rank'],g['star']
  worn={r['slot'] for r in state['loadouts'] if r['character_id']==cid}
  gap=len(set(SLOTS)-worn)
  g['rank_note']=('已达最高 Rank '+str(rank) if rank>=4 else
   'Rank %d→%d · '%(rank,rank+1)+('还差 %d 件装备'%gap if gap else '可晋升，保留装备属性'))
  gap=max(0,g['blossom_cost']-state['memory_shards'])
  g['blossom_note']=('已满星 ★'+str(star) if star>=g['star_max'] else
   '★%d→★%d · '%(star,star+1)+('记忆碎片还差 %d'%gap if gap else '消耗 %d 记忆碎片'%g['blossom_cost']))
 return output

def snapshot(db,with_quotes=True):
 counts=dict(db.execute('SELECT item_id,amount FROM equipment_inventory'))
 loadouts=[dict(character_id=c,slot=s,item_id=i) for c,s,i in db.execute('SELECT character_id,slot,item_id FROM equipment_loadout ORDER BY character_id,slot')]
 used={}
 for row in loadouts:used[row['item_id']]=used.get(row['item_id'],0)+1
 # A2：强化等级是真实存档字段；加成按等级换算后写进 items，页面与战斗口径一致。
 levels=upgrade_levels(db)
 rows=[]
 for k,v in CATALOG.items():
  level=levels.get(k,1)
  bonus3,bonus5=_item_effective(v,level)
  rows.append(dict(v,owned=counts.get(k,0),amount=counts.get(k,0),
                   available=counts.get(k,0)-used.get(k,0),
                   level=level,upgrade_max=EQUIP_UPGRADE_MAX_LEVEL,
                   bonuses=bonus3,bonuses5=bonus5))
 counts=dict(db.execute('SELECT name,amount FROM equipment_materials'))
 if with_quotes:
  free={r['item_id']:r['available'] for r in rows}
  for r in rows:r.update(_wear_quote(r['item_id'],free,counts.get(SHARDS,0)))
 ledger=[dict(op=op,name=name,amount=amount,detail=detail,created=created)
        for op,name,amount,detail,created in db.execute('SELECT op,name,amount,detail,created FROM equipment_ledger ORDER BY seq DESC LIMIT 30')]
 return dict(items=rows,loadouts=loadouts,last_recruit_result=last_recruit_receipt(db),
  materials=[dict(name=k,amount=counts.get(k,0),purpose=v) for k,v in MATERIALS.items()],
  ledger=ledger,revision=db.execute('SELECT revision FROM equipment_version WHERE id=1').fetchone()[0],
  memory_shards=counts.get('角色记忆碎片',0),blossom_max_star=BLOSSOM_MAX_STAR,
  unique_max_level=UNIQUE_MAX_LEVEL,unique_unlock=UNIQUE_UNLOCK,star_bonus=STAR_BONUS,
  shard_sources=('普通关卡战斗胜利掉落','远征宝箱结算','永久商店 · 远征金币兑换'),
  player=dict(zip(PLAYER_FIELDS,db.execute('SELECT '+','.join(PLAYER_FIELDS)+
                 ' FROM player_profile WHERE id=1').fetchone())) if db.execute(
                 'SELECT 1 FROM player_profile WHERE id=1').fetchone() else None,
  activities=dict(missions=mission_state(db),recruit=recruit_state(db),streak=streak_state(db),
   flags={r[0]:bool(r[1]) for r in db.execute('SELECT key,enabled FROM feature_flags')}))

def _batch_upgrade_plan(db,cid):
 # 强化等级按图鉴条目共享。每种装备只扣费一次，属性加成仍按穿戴槽数计算。
 levels=upgrade_levels(db)
 rows=db.execute('SELECT item_id,COUNT(*) FROM equipment_loadout WHERE character_id=? GROUP BY item_id ORDER BY item_id',(cid,))
 return [(key,levels.get(key,1),count) for key,count in rows
         if key in CATALOG and levels.get(key,1)<EQUIP_UPGRADE_MAX_LEVEL]

def _preview_rows(before,after):
 """把 before/after 两组真实属性整理成前端可直接渲染的对比行。

 before/after 均为后端真实字段推导值（不含任何假数值）；字段缺失时该行返回 None，
 前端据此不渲染该行，而不是用 0 顶替。
 """
 keys=(('max_hp','生命'),('attack','攻击'),('defense','防御'))
 rows=[]
 for k,label in keys:
  b=before.get(k);a=after.get(k)
  if b is None or a is None:continue
  rows.append(dict(key=k,label=label,before=b,after=a,delta=a-b))
 return rows

def preview_of(db,cid,op,base=None):
 """只读预览：返回该 op 真实执行前后的属性对比。

 原则（铁律）：
  * 只用后端既有真实字段推导，不引入新常量、不编造数值；
  * before = 当前存档真实状态（base 为后端 roster 派生的真实基础属性）；
    after = 按既有加成公式推导出的真实结果；
  * base 缺失（拿不到真实基础属性）时返回 None，前端保留原占位文案并标注「暂无描述」。
  * 本函数**不写任何表**，不消耗任何资源。
 """
 g=growth(db,cid)
 if g is None:return None
 rank=g['rank'];skills=g['skills'];star=g['star'];star_max=g['star_max']
 sb=g['star_bonuses'];bon=g['bonuses']
 if not base:return None
 # 出战属性 = 真实基础属性 + 养成层 bonuses（Rank）+ **已穿戴装备的真实加成** + 开花累计 star_bonuses
 # 装备加成口径与装备页显示一致（equipment_loadout 逐槽累加 CATALOG[item_id].bonuses），
 # 否则预览里的战力会与页面上的战力对不上。
 worn=dict(max_hp=0,attack=0,defense=0)
 levels=upgrade_levels(db)
 for slot,item_id in db.execute('SELECT slot,item_id FROM equipment_loadout WHERE character_id=?',(cid,)):
  item=CATALOG.get(item_id)
  if not item:continue
  b,_=_item_effective(item,levels.get(item_id,1))
  worn['max_hp']+=b.get('max_hp',0);worn['attack']+=b.get('attack',0);worn['defense']+=b.get('defense',0)
 cur=dict(max_hp=base['max_hp']+bon['max_hp']+worn['max_hp']+sb['max_hp'],
          attack=base['attack']+bon['attack']+worn['attack']+sb['attack'],
          defense=base['defense']+bon['defense']+worn['defense']+sb['defense'])
 # Existing unique equipment contributes to the current value too; previews must
 # compare the same effective attributes displayed by the growth inventory.
 for key,value in ((g.get('unique') or {}).get('bonuses') or {}).items():
  if key in cur:cur[key]+=value
 for key,value in ((g.get('ex_skill') or {}).get('bonuses') or {}).items():
  if key in cur:cur[key]+=value
 after=None;note=None
 if op=='equipmentRankUp':
  if rank>=4:return None
  slots={r[0] for r in db.execute('SELECT slot FROM equipment_loadout WHERE character_id=?',(cid,))}
  missing=len(set(SLOTS)-slots)
  after={k:v+RANK_UP_BONUS[k] for k,v in cur.items()}
  return dict(op=op,note='RANK '+str(rank)+' → '+str(rank+1)+' · 装备属性保留，并获得晋升成长',
              cost={'当前穿戴装备':len(SLOTS)},rows=_preview_rows(cur,after),before=cur,after=after,
              can_execute=not missing,missing=missing,skill_cap=rank*5,after_skill_cap=(rank+1)*5,
              cost_text='消耗已穿装备 6 件 · '+('还差 %d 件'%missing if missing else '已穿齐，无需原石'),
              effect_text='六槽清空，属性保留。技能上限 %d→%d'%(rank*5,(rank+1)*5),
              rank=rank,after_rank=rank+1,skills=skills,star=star)
 if op=='blossom':
  if star>=star_max:return None
  after=dict(max_hp=cur['max_hp']+STAR_BONUS['max_hp'],
             attack=cur['attack']+STAR_BONUS['attack'],
             defense=cur['defense']+STAR_BONUS['defense'])
  note='★'+str(star)+' → ★'+str(star+1)+'（每星 生命 +%d / 攻击 +%d / 防御 +%d）'%(
   STAR_BONUS['max_hp'],STAR_BONUS['attack'],STAR_BONUS['defense'])
  cost=blossom_cost(star);have=_material_amount(db,'角色记忆碎片')
  missing=max(0,cost-have)
  effect='生命+%d 攻击+%d 防御+%d，永久生效'%(STAR_BONUS['max_hp'],STAR_BONUS['attack'],STAR_BONUS['defense'])
  return dict(op=op,note=note,cost={'角色记忆碎片':cost},
              rows=_preview_rows(cur,after),before=cur,after=after,
              can_execute=not missing,missing=missing,after_star=star+1,effect_text=effect,
              cost_text='消耗 %d 记忆碎片 · '%cost+('还差 %d'%missing if missing else '数量充足'),
              rank=rank,skills=skills,star=star)
 if op=='upgradeUniqueSP':
  u=g['unique']
  if not u or u.get('sp_level',0) or cid not in UNIQUE_IDENTITIES:return None
  from character_skills import unique_skill_for_character
  after=dict(cur,attack=cur['attack']+SP_ATTACK)
  return dict(op=op,note='专武 SP 强化（学习版原创，一次性）',
              unique_skill_before=unique_skill_for_character(cid,u),
              unique_skill_after=unique_skill_for_character(cid,dict(u,sp_level=1)),
              cost=SP_COST,rows=_preview_rows(cur,after),before=cur,after=after,
              rank=rank,skills=skills,star=star)
 if op=='upgradeUnique':
  u=g['unique']
  if u is None:return None
  lv=u['level'];lv_max=g['unique_max_level']
  if lv>=lv_max:return None
  after=dict(max_hp=cur['max_hp'],attack=cur['attack']+2,defense=cur['defense'])
  nc=u['next_cost']
  from character_skills import unique_skill_for_character
  effect=unique_skill_for_character(cid,u)
  following=unique_skill_for_character(cid,dict(u,skill_level=u['skill_level']+1))
  return dict(op=op,note='专武 Lv.'+str(lv)+' → Lv.'+str(lv+1)+'（主属性 +2）',
              unique_skill_before=effect,unique_skill_after=following,
              cost={'远征强化晶石':nc['crystal'],'角色记忆碎片':nc['shards']},
              rows=_preview_rows(cur,after),before=cur,after=after,
              rank=rank,skills=skills,star=star)
 if op=='unlockUnique':
  if g['unique'] is not None:return None
  need=g['unique_unlock']
  if star<need['star']:return None
  after=dict(max_hp=cur['max_hp'],attack=cur['attack']+2,defense=cur['defense'])
  from character_skills import unique_skill_for_character
  effect=unique_skill_for_character(cid,dict(skill_level=0))
  return dict(op=op,note='解锁「'+g['unique_definition']['name']+'」Lv.1（主属性 +2）',
              unique_skill_after=effect,
              cost={'角色记忆碎片':need['shards'],'属性原石':need['stones']},
              rows=_preview_rows(cur,after),before=cur,after=after,
              rank=rank,skills=skills,star=star)
 if op=='equipmentBatchUpgrade':
  # まとめて強化：当前角色全部已穿戴装备各 +1 级。先算总消耗，材料不足时整单拒绝。
  plan=_batch_upgrade_plan(db,cid)
  if not plan:return None
  total=0;add5={k:0 for k in STATS5}
  for key,level,count in plan:
   total+=equip_upgrade_cost(level)['远征强化晶石']
   for k,v in _upgrade_bonus5(CATALOG[key].get('bonuses5') or {},1).items():add5[k]+=v*count
  after=dict(max_hp=cur['max_hp']+add5['max_hp'],
             attack=cur['attack']+add5['atk_phys']+add5['atk_magic'],
             defense=cur['defense']+add5['def_phys']+add5['def_magic'])
  return dict(op=op,note='まとめて強化 · '+str(len(plan))+' 种装备 Lv.+1',
              cost={'远征强化晶石':total},
              rows=_preview_rows(cur,after),before=cur,after=after,
              rank=rank,skills=skills,star=star)
 return None

def character_projection(state,member):
 """Read-only UI projection; never replace the base stats used by admission.

 Uses the same three-stat additions as apply(), including stars and unique gear.
 Power is our local summary, not the reference game's undisclosed formula.
 """
 cid=member['character_id'];g=state['growth'].get(cid,{})
 stats={key:int(member['stats'].get(key,0)) for key in ('max_hp','attack','defense')}
 items={item['item_id']:item for item in state['items']}
 additions=[g.get('bonuses',{}),g.get('star_bonuses',{}),(g.get('unique') or {}).get('bonuses',{}),(g.get('ex_skill') or {}).get('bonuses',{})]
 additions.extend(items[row['item_id']]['bonuses'] for row in state['loadouts'] if row['character_id']==cid)
 for bonus in additions:
  for key in stats:stats[key]+=int(bonus.get(key,0))
 skills=g.get('skills',{})
 power=stats['max_hp']+stats['attack']*4+stats['defense']*2+int(g.get('rank',1))*50+sum(int(skills.get(k,0)) for k in ('ub','skill1','skill2'))*3
 kind=unique_definition(cid)['kind']
 stats.update(atk_phys=stats['attack'] if kind=='phys' else 0,atk_magic=stats['attack'] if kind=='magic' else 0)
 from character_skills import reference_skill_amount,unique_skill_for_character,PROFILES
 letters=dict(zip(('MOCK_P04_CHAR_%03d'%i for i in range(1,8)),'ABCEFGH'))
 effect=PROFILES.get('MOCK_P03_CHAR_'+letters.get(cid,''),('','','strike'))[2]
 unique=unique_skill_for_character(cid,g.get('unique')) if g.get('unique') else None
 previews=[]
 for key in ('ub','skill1','skill2'):
  lv=int(skills.get(key,1));role='strike' if key in ('ub','skill2') else effect
  label='治疗量' if role in ('heal','self_heal') else '护盾量' if role in ('party_shield','self_shield') else ('物理伤害' if kind=='phys' else '魔法伤害')
  previews.append(dict(key=key,label=label,before=reference_skill_amount(stats['attack'],key,lv,unique),after=reference_skill_amount(stats['attack'],key,lv+1,unique)))
 return dict(power=power,combat_stats=stats,attack_kind=kind,skill_previews=previews,power_version='growth-stats-v2')

def project_roster(path,roster,party):
 state=view(path,{m['character_id'] for m in roster})
 projections={m['character_id']:character_projection(state,m) for m in roster}
 for member in roster:member.update(projections[member['character_id']])
 for member in party['members']:member.update(projections[member['character_id']])

def item_upgrade_preview(item,level):
 """单件装备的强化预览（只读，不消耗任何资源）。"""
 if level>=EQUIP_UPGRADE_MAX_LEVEL:return None
 before,_=_item_effective(item,level)
 after,_=_item_effective(item,level+1)
 rows=[]
 for key,label in (('max_hp','生命'),('attack','攻击'),('defense','防御')):
  rows.append(dict(key=key,label=label,before=before[key],after=after[key],delta=after[key]-before[key]))
 return dict(op='equipmentUpgrade',level=level,max_level=EQUIP_UPGRADE_MAX_LEVEL,
             note='强化 Lv.'+str(level)+' → Lv.'+str(level+1),
             cost=equip_upgrade_cost(level),rows=rows,before=before,after=after)

def empty_slot_plan(state,cid,with_quotes=True):
 occupied={row['slot'] for row in state['loadouts'] if row['character_id']==cid}
 free={row['item_id']:row['available'] for row in state['items']}
 plan=[]
 shards=next((m['amount'] for m in state.get('materials',[]) if m['name']==SHARDS),0)
 for slot in SLOTS:
  if slot in occupied:continue
  matching=[row for row in state['items'] if row['slot']==slot.rstrip('2')]
  choices=[row for row in matching if free[row['item_id']]>0]
  # Automatic filling reserves stock per slot, then uses only the least
  # expensive tier. Spending a higher tier requires an explicit item choice.
  if not choices and shards>=FORGE_COST[1]:
   choices=[row for row in matching if row['rank']==1]
  if not choices:continue
  chosen=max(choices,key=lambda row:(row['rank'],sum(row['bonuses'].values()),row['item_id']))
  key=chosen['item_id'];quote=_wear_quote(key,free,shards)
  if not quote['can_equip']:continue
  entry=dict(slot=slot,item_id=key,name=chosen['name'],bonuses=chosen['bonuses'])
  if with_quotes or quote['auto_craft']:entry.update(quote)
  plan.append(entry)
  if quote['auto_craft']:shards-=quote['auto_shards']
  else:free[key]-=1
 return plan

def _single_card_profiles(profiles):
 # Only the old preset is replaced, and only for display. Authored edits,
 # stored profiles, non-UI reads and existing battle snapshots are untouched.
 lines={
  'MOCK_P04_CHAR_001':('饭团小队长','饭团带好啦！第一步交给我。','普通行动评一张就出手，忘记也能前进。'),
  'MOCK_P04_CHAR_005':('灯下的约定','先歇一会儿吧，我替你守着灯。','能量满 10 点，点头像直接释放必杀。'),
  'CONTENT_CHAR_LINGZHI':('书签上的星光','这页我替你夹着，回来接着读。','必杀不用答题，结束后继续读原来的卡。'),
 }
 for cid,text in lines.items():
  row=profiles.get(cid)
  if row and row['original']==1 and (row['title'],row['line'],row['tip'])==ORIGINAL_PROFILES[0]:
   row['title'],row['line'],row['tip']=text

def view(path,characters=(),roster_stats=None):
 with closing(sqlite3.connect(path,timeout=10)) as db,db:
  schema(db);ensure_character_meta(db,characters)
  # Only the inventory UI supplies roster stats. Raw state and battle
  # admissions must stay independent of display strings and stock hints.
  ui=roster_stats is not None
  result=snapshot(db,with_quotes=ui)
  result['growth']=_ui_growth(db,result,characters) if ui else {cid:growth(db,cid) for cid in characters}
  result['affinity']={r[0]:r[1] for r in db.execute('SELECT character_id,affinity FROM character_affinity')}
  result['profile']={r[0]:dict(title=r[1],line=r[2],tip=r[3],original=r[4])
                     for r in db.execute('SELECT character_id,title,line,tip,original FROM character_profile')}
  if ui:_single_card_profiles(result['profile'])
  # 养成预览：只读，不写任何表、不消耗任何资源。前端确认弹窗直接渲染这里的 before/after。
  # roster_stats 是后端 roster 派生的真实基础属性（character_id -> stats）。
  base_map=roster_stats or {}
  previews={}
  for cid in characters:
   g=result['growth'][cid]
   base=base_map.get(cid)
   previews[cid]={}
   for op in ('blossom','unlockUnique','upgradeUnique','upgradeUniqueSP','equipmentBatchUpgrade','equipmentRankUp'):
    try:
     p=preview_of(db,cid,op,base)
    except Exception:
     p=None
    if p:previews[cid][op]=p
  result['previews']=previews
  result['fill_previews']={cid:empty_slot_plan(result,cid,with_quotes=ui) for cid in characters}
  # A2：每件装备的强化预览（只读）。后端算不出就不给，前端不贴假角标。
  upgrade_previews={}
  for row in result['items']:
   try:
    p=item_upgrade_preview(CATALOG[row['item_id']],row['level'])
   except Exception:
    p=None
   if p:upgrade_previews[row['item_id']]=p
  result['upgrade_previews']=upgrade_previews
  return result

def mutate(path,body,characters):
 request=body.get('request_id')
 if not isinstance(request,str) or not 8<=len(request)<=128:raise ValueError('操作编号无效，请刷新装备页')
 op=body.get('op');cid=body.get('character_id');item=body.get('item_id');slot=body.get('slot')
 payload=json.dumps([op,cid,item,slot,body.get('revision')],ensure_ascii=False)
 with closing(sqlite3.connect(path,timeout=10)) as db,db:
  db.execute('PRAGMA synchronous=FULL');schema(db);db.commit();db.execute('BEGIN IMMEDIATE')
  prior=db.execute('SELECT payload FROM equipment_commands WHERE request=?',(request,)).fetchone()
  if prior:
   if prior[0]!=payload:raise ValueError('操作编号冲突，请刷新')
   result=snapshot(db);result['growth']=_ui_growth(db,result,characters)
   if op in ('tenPull','singlePull'):result['recruit_result']=recruit_receipt(db,request)
   if op=='claimMission':
    receipt=db.execute('SELECT payload FROM mission_claim_receipts WHERE request=?',(request,)).fetchone()
    if receipt:result['mission_claim']=json.loads(receipt[0])
   return result
  state=snapshot(db);pull_result=None;mission_receipt=None
  if body.get('revision')!=state['revision']:raise ValueError('装备已变化，请刷新后重试')
  items={r['item_id']:r for r in state['items']}
  if op=='equipmentAuto':
   if cid not in characters:raise ValueError('角色不存在')
   from auto_growth import apply_equipment,checked_selection
   selection=None
   if isinstance(slot,str) and slot.startswith('selected:'):
    selection=checked_selection(slot[len('selected:'):].split(','))
   elif slot not in ('all','training'):raise ValueError('无效强化范围')
   apply_equipment(db,state,cid,slot=='training',item,selection)
  elif op=='equipmentCraft':
   target=items.get(item)
   if not target or not target['material']:raise ValueError('此装备没有合成配方')
   material=target['material'];cost=target['cost']
   if items[material]['available']<cost:raise ValueError('未穿戴的合成材料不足，已穿戴装备不会被消耗')
   db.execute('UPDATE equipment_inventory SET amount=amount-? WHERE item_id=?',(cost,material))
   db.execute('INSERT INTO equipment_inventory VALUES(?,1) ON CONFLICT(item_id) DO UPDATE SET amount=amount+1',(item,))
   _ledger(db,'equipmentCraft',items[material]['name'],cost,'合成 '+target['name'])
  elif op=='equipmentForge':
   target=items.get(item)
   if not target:raise ValueError('装备不存在')
   spend(db,'装备合成碎片',FORGE_COST[target['rank']])
   db.execute('INSERT INTO equipment_inventory VALUES(?,1) ON CONFLICT(item_id) DO UPDATE SET amount=amount+1',(item,))
   _ledger(db,'equipmentForge','装备合成碎片',FORGE_COST[target['rank']],'锻造 '+target['name'])
  elif op=='equipmentRankUp':
   if cid not in characters:raise ValueError('角色不存在')
   g=growth(db,cid);rank=g['rank']
   if rank>=4:raise ValueError('当前版本最高 Rank 4')
   worn=[r for r in state['loadouts'] if r['character_id']==cid]
   missing=[s for s in SLOTS if s not in {r['slot'] for r in worn}]
   if missing:
    raise ValueError('尚有 '+str(len(missing))+' 个装备空槽，请穿齐六件装备后晋升')
   # Slots accept the existing catalog at every Rank. A filled legal slot is
   # sufficient; catalog rarity is not a second, hidden promotion requirement.
   # 六件装备本身仍被消耗，属性永久保留、六槽清空的既有语义不变。
   bonus=dict(g['bonuses'])
   bonus5=dict(g.get('bonuses5') or {k:0 for k in STATS5})
   effective={row['item_id']:row for row in state['items']}
   for row in worn:
    item=effective.get(row['item_id']) or {}
    for stat,value in (item.get('bonuses') or {}).items():bonus[stat]+=value
    for stat,value in (item.get('bonuses5') or {}).items():bonus5[stat]=bonus5.get(stat,0)+value
    db.execute('UPDATE equipment_inventory SET amount=amount-1 WHERE item_id=?',(row['item_id'],))
    _ledger(db,'equipmentRankUp',CATALOG[row['item_id']]['name'],1,'晋升消耗')
   for stat,value in RANK_UP_BONUS.items():bonus[stat]+=value
   db.execute('DELETE FROM equipment_loadout WHERE character_id=?',(cid,))
   db.execute('INSERT INTO equipment_growth'
              '(character_id,rank,hp,attack,defense,atk_phys,atk_magic,def_phys,def_magic) '
              'VALUES(?,?,?,?,?,?,?,?,?) ON CONFLICT(character_id) DO UPDATE SET '
              'rank=excluded.rank,hp=excluded.hp,attack=excluded.attack,defense=excluded.defense,'
              'atk_phys=excluded.atk_phys,atk_magic=excluded.atk_magic,'
              'def_phys=excluded.def_phys,def_magic=excluded.def_magic',
              (cid,rank+1,bonus['max_hp'],bonus['attack'],bonus['defense'],
               bonus5.get('atk_phys',0),bonus5.get('atk_magic',0),
               bonus5.get('def_phys',0),bonus5.get('def_magic',0)))
   _ledger(db,'equipmentRankUp','六件装备',6,'晋升 Rank '+str(rank+1)+' · 集齐即升，不再收原石')
  elif op=='equipmentSkillUp':
   if cid not in characters or slot not in ('ub','skill1','skill2','ex'):raise ValueError('技能不存在')
   g=growth(db,cid);level=g['skills'][slot]
   if slot=='ex' and not g.get('ex_skill'):raise ValueError('此角色尚未配置EX被动，不会消耗材料')
   if level>=g['rank']*5:
    raise ValueError('技能已达本版最高 Lv.20' if g['rank']>=4 else '技能已达当前 Rank 上限，请先晋升')
   spend(db,'远征强化晶石',level*5)
   # 显式列名：迁移后 equipment_skills 增了 ex_level 列，不带列名的 VALUES 会列数不匹配。
   db.execute('INSERT INTO equipment_skills(character_id,skill,level) VALUES(?,?,?) '
              'ON CONFLICT(character_id,skill) DO UPDATE SET level=excluded.level',(cid,slot,level+1))
   _ledger(db,'equipmentSkillUp','远征强化晶石',level*5,'技能强化 '+cid+' / '+slot)
  elif op=='equipmentFillEmpty':
   if cid not in characters:raise ValueError('角色不存在')
   plan=empty_slot_plan(state,cid)
   if not plan:
    if set(SLOTS)<={r['slot'] for r in state['loadouts'] if r['character_id']==cid}:raise ValueError('装备已穿齐，没有可填充的空槽')
    raise ValueError('没有空闲成品，装备合成碎片不足 10 枚')
   for target in plan:
    _make_for_wear(db,target)
    db.execute('INSERT INTO equipment_loadout VALUES(?,?,?)',(cid,target['slot'],target['item_id']))
  elif op in ('equipmentEquip','equipmentUnequip'):
   if cid not in characters:raise ValueError('角色不存在')
   if op=='equipmentEquip':
    target=items.get(item)
    if not target:raise ValueError('装备不存在')
    compatible=(target['slot'],target['slot']+'2')
    if slot is None:
     occupied={r['slot'] for r in state['loadouts'] if r['character_id']==cid}
     slot=next((s for s in compatible if s not in occupied),compatible[0])
    if slot not in compatible:raise ValueError('装备不适合此槽位')
    old=next((r['item_id'] for r in state['loadouts'] if r['character_id']==cid and r['slot']==slot),None)
    if old!=item:_make_for_wear(db,target)
    db.execute('INSERT INTO equipment_loadout VALUES(?,?,?) ON CONFLICT(character_id,slot) DO UPDATE SET item_id=excluded.item_id',(cid,slot,item))
   else:
    if slot not in SLOTS:raise ValueError('装备槽位无效')
    db.execute('DELETE FROM equipment_loadout WHERE character_id=? AND slot=?',(cid,slot))
  elif op=='blossom':
   if cid not in characters:raise ValueError('角色不存在')
   g=growth(db,cid);star=g['star']
   if star>=BLOSSOM_MAX_STAR:raise ValueError('已达满星 ★6')
   cost=blossom_cost(star)
   spend(db,'角色记忆碎片',cost)
   db.execute('INSERT INTO character_blossom(character_id,star,shards) VALUES(?,?,?) '
              'ON CONFLICT(character_id) DO UPDATE SET star=excluded.star,shards=shards+excluded.shards',
              (cid,star+1,cost))
   _ledger(db,'blossom','角色记忆碎片',cost,'才能开花 ★'+str(star)+' → ★'+str(star+1))
  elif op=='unlockUnique':
   if cid not in characters:raise ValueError('角色不存在')
   g=growth(db,cid);need=UNIQUE_UNLOCK
   if g['unique']:raise ValueError('专属装备已解锁')
   if g['star']<need['star']:raise ValueError('需先达到 ★'+str(need['star']))
   spend(db,'角色记忆碎片',need['shards'])
   spend(db,'属性原石',need['stones'])
   db.execute('INSERT INTO unique_equipment(character_id,item_id,level,skill_level) VALUES(?,?,?,?)',
              (cid,'unique:'+str(cid),1,0))
   _ledger(db,'unlockUnique','角色记忆碎片',need['shards'],'解锁专武「'+g['unique_definition']['name']+'」')
   _ledger(db,'unlockUnique','属性原石',need['stones'],'解锁专武「'+g['unique_definition']['name']+'」')
  elif op=='upgradeUniqueSP':
   if cid not in characters or cid not in UNIQUE_IDENTITIES:raise ValueError('此角色尚未配置SP强化')
   g=growth(db,cid);u=g['unique']
   if not u:raise ValueError('请先解锁专属装备')
   if u.get('sp_level',0):raise ValueError('SP强化已完成，不会重复消耗')
   if g['star']<SP_REQUIREMENTS['star']:raise ValueError('SP强化需要达到五星')
   if g['rank']<SP_REQUIREMENTS['rank']:raise ValueError('SP强化需要达到Rank4')
   if u['level']<SP_REQUIREMENTS['unique_level']:raise ValueError('SP强化需要专武Lv.10')
   for material,amount in SP_COST.items():spend(db,material,amount)
   db.execute('INSERT INTO unique_sp VALUES(?,1)',(cid,))
   for material,amount in SP_COST.items():_ledger(db,op,material,amount,'专武SP强化 '+cid)
  elif op=='upgradeUnique':
   if cid not in characters:raise ValueError('角色不存在')
   g=growth(db,cid);u=g['unique']
   if not u:raise ValueError('专属装备尚未解锁')
   if u['level']>=UNIQUE_MAX_LEVEL:raise ValueError('专属装备已达 Lv.10 上限')
   cost=unique_cost(u['level'])
   spend(db,'远征强化晶石',cost['crystal'])
   spend(db,'角色记忆碎片',cost['shards'])
   db.execute('UPDATE unique_equipment SET level=level+1,skill_level=skill_level+1 WHERE character_id=?',(cid,))
   _ledger(db,'upgradeUnique','远征强化晶石',cost['crystal'],'专武 Lv.'+str(u['level'])+' → Lv.'+str(u['level']+1))
   _ledger(db,'upgradeUnique','角色记忆碎片',cost['shards'],'专武 Lv.'+str(u['level'])+' → Lv.'+str(u['level']+1))
  elif op=='equipmentUpgrade':
   target=items.get(item)
   if not target:raise ValueError('装备不存在')
   if target['owned']<1:raise ValueError('还没有这件装备，强化前请先获得它')
   level=target['level']
   if level>=EQUIP_UPGRADE_MAX_LEVEL:raise ValueError('装备强化已达 Lv.'+str(EQUIP_UPGRADE_MAX_LEVEL)+' 上限')
   cost=equip_upgrade_cost(level)['远征强化晶石']
   spend(db,'远征强化晶石',cost)
   db.execute('INSERT INTO equipment_upgrade(item_id,level) VALUES(?,?) '
              'ON CONFLICT(item_id) DO UPDATE SET level=excluded.level',(item,level+1))
   _ledger(db,'equipmentUpgrade','远征强化晶石',cost,
           '强化 '+target['name']+' Lv.'+str(level)+' → Lv.'+str(level+1))
  elif op=='equipmentBatchUpgrade':
   # まとめて強化：当前角色全部已穿戴装备各 +1 级。
   # 先算总消耗再扣，材料不足时整单拒绝，绝不做半扣。
   if cid not in characters:raise ValueError('角色不存在')
   plan=_batch_upgrade_plan(db,cid)
   if not plan:raise ValueError('当前角色没有可强化的已穿戴装备')
   total=sum(equip_upgrade_cost(level)['远征强化晶石'] for _,level,_ in plan)
   have=db.execute("SELECT COALESCE(SUM(amount),0) FROM equipment_materials WHERE name='远征强化晶石'").fetchone()[0]
   if have<total:
    raise ValueError('远征强化晶石不足：需要 '+str(total)+'，持有 '+str(have)+'；材料不足时整单不执行')
   spend(db,'远征强化晶石',total)
   for key,level,_ in plan:
    db.execute('INSERT INTO equipment_upgrade(item_id,level) VALUES(?,?) '
               'ON CONFLICT(item_id) DO UPDATE SET level=excluded.level',(key,level+1))
    _ledger(db,'equipmentUpgrade','远征强化晶石',equip_upgrade_cost(level)['远征强化晶石'],
            'まとめて強化 '+CATALOG[key]['name']+' Lv.'+str(level)+' → Lv.'+str(level+1))
  elif op=='claimMission':
   chosen=body.get('mission_id') or item
   if chosen=='all':
    missions=mission_state(db)['missions']
    names=[]
    for mission in missions:
     if mission['done'] and not mission['claimed']:
      claim_mission(db,mission['id'],request);names.append(mission['name'])
   else:
    names=[dict(DAILY_MISSIONS)[chosen]] if claim_mission(db,chosen,request) is not None else []
   mission_receipt=dict(names=names, day=jst_day(), rewards={k:len(names)*v for k,v in MISSION_REWARD.items()})
   db.execute('INSERT INTO mission_claim_receipts VALUES(?,?)',(request,json.dumps(mission_receipt,ensure_ascii=False)))
  elif op in ('tenPull','singlePull'):
   pull_result=ten_pull(db,request,body.get('accuracy') or 0,body.get('session_id') or '',cid,characters,1 if op=='singlePull' else 10)
  else:raise ValueError('未知装备操作')
  db.execute('INSERT INTO equipment_commands VALUES(?,?)',(request,payload))
  db.execute('UPDATE equipment_version SET revision=revision+1 WHERE id=1')
  result=snapshot(db);result['growth']=_ui_growth(db,result,characters)
  if pull_result is not None:result['recruit_result']=pull_result
  if mission_receipt is not None:result['mission_claim']=mission_receipt
  return result

def _five_dimension_bonuses(state,cid,kind):
 """聚合养成层全部 5 维加成，并保证与 3 维加成总量守恒。

 旧档只有 3 维列时按角色主属性归属补齐差额（同一数值的归属标注，不新增数值），
 这样 combat_stat 的物魔合计恒等于既有 attack/defense，战斗平衡零变化。
 """
 out={k:0 for k in STATS5[1:]}
 g=state['growth'].get(cid,{})
 def merge(b5,b3,with_def=True):
  for stat in out:out[stat]+=b5.get(stat,0)
  ka='atk_phys' if kind=='phys' else 'atk_magic'
  d_atk=b3.get('attack',0)-(b5.get('atk_phys',0)+b5.get('atk_magic',0))
  out[ka]+=max(0,d_atk)
  if with_def:
   kd='def_phys' if kind=='phys' else 'def_magic'
   d_def=b3.get('defense',0)-(b5.get('def_phys',0)+b5.get('def_magic',0))
   out[kd]+=max(0,d_def)
 for k5,k3 in (('bonuses5','bonuses'),('star_bonuses5','star_bonuses')):
  merge(g.get(k5) or {},g.get(k3) or {})
 u=g.get('unique')
 if u:merge(u.get('bonuses5') or {},u.get('bonuses') or {},False)
 if g.get('ex_skill'):merge({},g['ex_skill']['bonuses'])
 effective={row['item_id']:row for row in state['items']}
 for row in state['loadouts']:
  if row['character_id']==cid:
   item=effective.get(row['item_id']) or {}
   for stat,value in (item.get('bonuses5') or {}).items():
    if stat in out:out[stat]+=value
 # All attack contribution belongs to the wearer's attack type, including
 # legacy retained gear and equipment of a different catalog attack type.
 total_attack=out['atk_phys']+out['atk_magic']
 out['atk_phys']=total_attack if kind=='phys' else 0
 out['atk_magic']=total_attack if kind=='magic' else 0
 return out

def pin(path,party):
 members={m['character_id'] for m in party['members']};state=view(path,members)
 party['equipment_version']='equipment-wear-v1'
 from character_skills import GROWTH_VERSION
 party['skill_growth_version']=GROWTH_VERSION
 effective={row['item_id']:row for row in state['items']}
 party['equipment_loadout']=[dict(row,bonuses=(effective.get(row['item_id']) or {}).get('bonuses') or {}) for row in state['loadouts'] if row['character_id'] in members]
 party['equipment_growth']=state['growth']
 from character_skills import UNIQUE_VERSION,EX_VERSION
 party['ex_skill_version']=EX_VERSION
 if party.get('character_skills')=='learning-skills-v1':
  party['unique_skill_version']=UNIQUE_VERSION
 # D01：属性克制数据通路。开关为 0 时不注入任何字段；为 1 时注入角色属性与关卡敌方属性。
 # 注入发生在入场快照哈希计算之前，因此它被 P21 的入场摘要一并锁定。
 apply_affinity(path,party)
 # 星级与专武加成以合成 loadout 记录并入既有 apply() 路径：不新增装备槽、
 # 不改六槽语义、不触碰 P17/P21 存档。前端六槽列表读 equipment_loadout 表，
 # 这些合成记录只存在于战斗 party 投影，不会显示成第七个槽。
 for cid,g in state['growth'].items():
  sb=g.get('star_bonuses') or {}
  if any(sb.values()):
   party['equipment_loadout'].append(dict(character_id=cid,slot='star',item_id='blossom:'+cid,bonuses=sb))
  u=g.get('unique')
  if u and any(u['bonuses'].values()):
   party['equipment_loadout'].append(dict(character_id=cid,slot='unique',item_id='unique:'+cid,bonuses=u['bonuses']))
  if party.get('ex_skill_version')==EX_VERSION and g.get('ex_skill'):
   party['equipment_loadout'].append(dict(character_id=cid,slot='ex',item_id='ex:'+cid,bonuses=g['ex_skill']['bonuses']))
 # 5.1b：把 5 维口径真正写入战斗投影。基础攻防按角色主属性归入对应物/魔键，
 # 养成层的 5 维加成以合成 loadout 交给 apply() 累加；两路总量守恒。
 for member in party['members']:
  cid=member['character_id'];s=member['stats']
  kind=unique_definition(cid)['kind']
  base_atk=s.get('attack',0);base_def=s.get('defense',0)
  s['atk_phys']=base_atk if kind=='phys' else 0
  s['atk_magic']=base_atk if kind=='magic' else 0
  s['def_phys']=base_def if kind=='phys' else 0
  s['def_magic']=base_def if kind=='magic' else 0
  five=_five_dimension_bonuses(state,cid,kind)
  if any(five.values()):
   party['equipment_loadout'].append(dict(character_id=cid,slot='stat5',item_id='stat5:'+cid,bonuses=five))
 party['equipment_defense_version']='mitigation-v1'


def apply_affinity(path,party):
    """B1：把角色属性与关卡敌方属性注入 party（官方对应 D01）。

    只在 feature_flags.affinity_enabled=1 时注入；开关为 0 时 party 不多出任何字段，
    战斗数值与现网逐字节一致（离线副本已做对照）。
    """
    stage_id=(party.get('encounter') or {}).get('stage_id')
    if not stage_id:return
    with closing(sqlite3.connect(path,timeout=10)) as db,db:
        schema(db)
        if not feature_flag(db,'affinity_enabled'):return
        sync_stage_affinity(db,[(stage_id,stage_affinity_of(stage_id))])
        row=db.execute('SELECT affinity FROM stage_affinity WHERE stage_id=?',(stage_id,)).fetchone()
        if not row:return
        chars={m['character_id'] for m in party.get('members',[])}
        ensure_character_meta(db,chars)
        table={cid:aff for cid,aff in db.execute('SELECT character_id,affinity FROM character_affinity')}
        party['affinity']={'characters':{cid:table[cid] for cid in sorted(chars) if cid in table},
                           'enemy':row[0]}

def apply(party):
 """Called on the worker's private copy. Immutable admission stays unchanged."""
 if party.get('equipment_version')!='equipment-wear-v1':return
 for member in party['members']:
  for stat,bonus in party.get('equipment_growth',{}).get(member['character_id'],{}).get('bonuses',{}).items():member['stats'][stat]+=bonus
  for row in party.get('equipment_loadout',[]):
   if row['character_id']==member['character_id']:
    for stat,bonus in row['bonuses'].items():member['stats'][stat]+=bonus
