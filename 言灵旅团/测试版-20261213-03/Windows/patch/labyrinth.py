"""Saved labyrinth expedition; learning reviews remain owned by study_adventure.

The UI observations are in iteration/labyrinth-20261107. This is a local,
learning-driven adaptation, not an authoritative copy of Cygames' tables.
Every mutation is version checked and written with its receipt in one save.
"""
import copy
import hashlib
import json
import os
import random
import uuid
from pathlib import Path
from datetime import datetime, timezone, timedelta

KEY = 'labyrinth.v1'
SAVE_VERSION = 2
RELIC_TRIGGER_LABELS = {
    'shield': '行动护盾', 'lifesteal': '行动吸血', 'additional_damage': '会心追加伤害',
    'poison': '中毒', 'curse': '诅咒', 'black_flame': '黑焰',
    'critical': '会心增伤', 'acceleration_echo': '加速追击',
}
from dawn_encounters import RULES as ENEMY_RULES
DIFFICULTIES=[dict(level=i,multiplier=m,hp_percent=100+(i-1)*18,
    description=f'新远征：同区域小怪生命 ×{ENEMY_RULES["hp_percent"][i-1]/100:g}，攻击 ×{ENEMY_RULES["attack_percent"][i-1]/100:g}；结算积分 ×{m}')
    for i,m in enumerate((1.0,1.2,1.4,1.7,2.0,2.2,2.4,2.6,2.8,3.0),1)]

def passport_day():
    # Local adaptation: one passport per JST noon, cap 99. Existing balances
    # above the cap are preserved. No offline reward on first upgrade.
    return (datetime.now(timezone(timedelta(hours=9)))-timedelta(hours=12)).date().toordinal()
SERIES = {'critical':'会心', 'guard':'守备', 'acceleration':'加速', 'strength':'强化', 'weakness':'弱体'}
# Learning-mode rules: only advertise bonuses executed by prepare/VolleyActions.
# Previously admitted battles retain their pinned effects and replay unchanged.
SERIES_RULES = {
 'critical': [dict(threshold=4,description='普通行动与 UB 主攻击伤害 +8%',implemented='学习制效果'),
              dict(threshold=9,description='主攻击增伤改为会心点数 ×2%（替换 4 点效果）',implemented='学习制效果'),
              dict(threshold=15,description='主攻击追加伤害：会心点数 ×2%',implemented='与前两档叠加')],
 'guard': [dict(threshold=4,description='受到的伤害减少 33%',implemented='学习制效果'),
           dict(threshold=9,description='受到敌方攻击或获得友方护盾时斗志 +1，最多50层；每层造成伤害 +3%',implemented='斗志在本场战斗内保留'),
           dict(threshold=15,description='每名角色每场战斗免于一次致命伤，并恢复全部生命',implemented='与前两档叠加')],
 'acceleration': [dict(threshold=4,description='治疗效果 +10%；普攻或 UB 后获得攻击力 10% 的护盾',implemented='不会自动答题或恢复 UB 蓄力'),
                  dict(threshold=9,description='普通行动伤害额外 +30%',implemented='与前一档叠加'),
                  dict(threshold=15,description='造成伤害额外 +20%',implemented='与前两档叠加')],
 'strength': [dict(threshold=4,description='全体攻击 +20%',implemented='与遗物攻击加成相加'),
              dict(threshold=9,description='全体攻击加成提高到 +40%',implemented='替换前一档'),
              dict(threshold=15,description='全体攻击加成提高到 +60%',implemented='替换前一档')],
}

ENCOUNTER_SCALE=dict(normal=4,extreme=9,hell=13,boss=15,area_step=0.2)

# 004: numeric series payouts are data, not literals buried in battle math.
# A run pins this table in its rule snapshot at departure, so retuning the live
# table later cannot silently change an expedition already in progress.
SERIES_EFFECTS={
 'critical':dict(damage_boost_9=2,damage_boost_4=8,additional_15=2),
 'guard':dict(reduction_4=33),
 'acceleration':dict(heal_shield_4=10,normal_9=30,all_damage_15=20),
 'strength':dict(attack_4=20,attack_9=40,attack_15=60),
}

def series_points(run):
    catalog=run_catalog(run)
    return {key:sum(catalog[r]['points'] for r in run['relics'] if catalog[r]['series']==key) for key in (run_rules(run).get('series_rules') or SERIES)}

def series_thresholds(run):
    """Thresholds come from the run's pinned rules, not from live constants."""
    rules=run_rules(run).get('series_rules') or {}
    out={}
    for key,rows in rules.items():
        out[key]=[int(row.get('threshold',0)) for row in rows if isinstance(row,dict)]
    return out

def run_rules(run):
    if run and run.get('rule_snapshot'):return run['rule_snapshot']
    # The checked-in archive is immutable. Updating the live catalog must not
    # change a run admitted before snapshots were introduced.
    return json.loads(Path(__file__).with_name('labyrinth_rules_v1.json').read_text(encoding='utf-8'))

def run_catalog(run):
    return run_rules(run)['relics']
# Only effects the current combat contract can execute are offered for purchase.
# Values are percentages, except shield which is a percentage of attack.
RELICS = {
 'princess_force':dict(name='公主之力',stars=2,series='guard',points=1,description='全体最大生命 +15%；造成伤害 +15%',hp=15,all_damage_boost=15,price=0),
 'princess_enchant':dict(name='公主祝福',stars=2,series='strength',points=1,description='攻击提高本局加入角色数 ×4%，最多 +100%',recruit_attack=4,price=0),
 'engage':dict(name='萨伦蒂亚订约',stars=2,series='acceleration',points=1,description='本局商店价格 -10%',price=0),
 'noble':dict(name='萨伦蒂亚高贵',stars=2,series='critical',points=1,description='普通行动伤害增加当前远征金币 ×0.01%，最多 +100%',money_normal=True,price=0),
 'fist':dict(name='裂断之拳',stars=1,series='critical',points=1,description='普通行动伤害 +30%',normal=30,price=1000),
 'gauntlet':dict(name='狂喜手甲',stars=2,series='critical',points=2,description='普通行动伤害 +60%',normal=60,price=2000),
 'axe':dict(name='吸命之斧',stars=2,series='critical',points=2,description='普通行动后，恢复相当于本次伤害 20% 的生命',lifesteal=20,price=2000),
 'ring':dict(name='生命指环',stars=1,series='guard',points=1,description='全体最大生命 +10%',hp=10,price=1000),
 'staff':dict(name='再生之杖',stars=1,series='guard',points=1,description='治疗效果 +10%',healing=10,price=1000),
 'green_staff':dict(name='创生翠杖',stars=2,series='guard',points=2,description='治疗效果 +20%',healing=20,price=2000),
 'robe':dict(name='魔护长袍',stars=1,series='guard',points=1,description='普攻或 UB 后获得攻击力 10% 的护盾',shield=10,price=1000),
 'war_banner':dict(name='远征战旗',stars=2,series='strength',points=2,description='全体攻击 +15%',attack=15,price=1800),
 'war_crown':dict(name='勇气冠冕',stars=3,series='strength',points=3,description='全体攻击 +20%；最大生命 +10%',attack=20,hp=10,price=2600),
 'camp_lantern':dict(name='营地提灯',stars=2,series='acceleration',points=2,description='普通行动吸血 +10%；治疗效果 +10%',lifesteal=10,healing=10,price=1600),
 'study_hourglass':dict(name='旅途沙漏',stars=3,series='acceleration',points=3,description='普攻或 UB 后获得攻击力 15% 的护盾',shield=15,price=2200),
 'citadel':dict(name='坚城纹章',stars=3,series='guard',points=3,description='全体最大生命 +20%',hp=20,price=2400),
 'red_blade':dict(name='赤红利刃',stars=3,series='critical',points=3,description='普通行动伤害 +75%',normal=75,price=2600),
 # Guild relics are price 0: they are never sold or offered, only granted at depart.
 'fortress_oath':dict(name='守备誓约',stars=2,series='guard',points=1,description='全体最大生命 +12%；普攻或 UB 后获得攻击力 5% 的护盾',hp=12,shield=5,price=0),
 'iron_banner':dict(name='铁壁军旗',stars=2,series='strength',points=1,description='全体攻击 +8%；普通行动伤害 +10%',attack=8,normal=10,price=0),
}
# New expeditions pin these learning-action adaptations; old snapshots stay intact.
SERIES_RULES.update({
 'weakness':[dict(threshold=4,description='普攻或 UB 后黑炎灼烧全敌，难度8起每两次行动结算。起始为队伍均攻10%，每次增加0.5个百分点；单种持续伤害上限为目标最大生命5%',implemented='秒数转换为手动学习行动；难度8起每两次行动结算'),
             dict(threshold=9,description='毒、诅咒、黑炎伤害提高1000%，仍受单次上限约束',implemented='与4点效果叠加'),
             dict(threshold=15,description='持续伤害再提高1000%；每种持续伤害令目标承伤+30%，最多+90%',implemented='学习制倍率；不会自动评分')],
 'acceleration':[dict(threshold=4,description='完成普通学习行动后追加30%主攻击伤害',implemented='把行动加速转换为同次手动行动的追击'),
                 dict(threshold=9,description='每次手动UB获得烈风1层，全队伤害每层+1%，上限99层',implemented='战斗内保存；不自动获得学习评分'),
                 dict(threshold=15,description='第3回合起，手动UB额外提高100%主攻击伤害',implemented='消耗10能量，无需额外答卡')],
 'strength':[dict(threshold=4,description='第2回合起主攻击+30%；首领初阶段护甲降低10个百分点',implemented='将20秒转换为2回合'),
             dict(threshold=9,description='第4回合起主攻击再+50%；护甲再降低10个百分点',implemented='与前档叠加'),
             dict(threshold=15,description='第6回合起主攻击再+70%；护甲再降低10个百分点',implemented='与前档叠加')],
})
SERIES_RULES['critical'][0]['description']='普攻和 UB 主攻击会心增伤：会心点数×10%'
SERIES_RULES['critical'][1]['description']='主攻击增伤为会心点数×2%；会心增伤升至点数×15%'
SERIES_RULES['guard'][2]['description']='每名角色每场免于一次致命伤并回满生命；按自身剩余生命比例增伤，最高60%'
RELICS.update({
 'poison_blade':dict(name='淬毒短剑',stars=1,series='weakness',points=1,poison=1,price=1000,description='普攻或 UB 后使全体敌人中毒（难度8起每两次行动触发）：队伍平均攻击×弱体点数×1%；同类遗物不重复施毒'),
 'curse_staff':dict(name='咒蚀魔杖',stars=1,series='weakness',points=1,curse=1,price=1000,description='普攻或 UB 后对全体敌人结算诅咒（难度8起每两次行动触发）：队伍平均攻击×弱体点数×1%；与毒独立'),
 'venom_crown':dict(name='灾厄冠冕',stars=3,series='weakness',points=3,poison=1,curse=1,price=2600,description='同时启用毒与诅咒；增加3点弱体，触发条件同淬毒短剑与咒蚀魔杖'),
})

# 048: one structured metadata table for when a relic effect fires and what it
# affects, so a description can never drift from what combat actually executes.
# build_bonuses and VolleyActions consume exactly these keys; the verify_048
# audit enforces both directions (no described-but-unexecuted key, no key here
# left unconsumed).
EFFECT_META = {
    'poison': dict(trigger='普攻或 UB 后',target='敌方全体'),
    'curse': dict(trigger='普攻或 UB 后',target='敌方全体'),
    'hp':                dict(trigger='入场生效', target='全体'),
    'attack':            dict(trigger='入场生效', target='全体'),
    'all_damage_boost':  dict(trigger='每次造成伤害', target='全体'),
    'recruit_attack':    dict(trigger='入场按成员数', target='全体'),
    'money_normal':      dict(trigger='每次普通行动', target='自身'),
    'normal':            dict(trigger='每次普通行动', target='自身'),
    'lifesteal':         dict(trigger='每次普通行动后', target='自身'),
    'healing':           dict(trigger='每次治疗', target='友方'),
    'shield':            dict(trigger='普攻或 UB 后', target='自身'),
}
def _relic_meta(relic):
    keys=[k for k in EFFECT_META if relic.get(k)]
    if keys:
        relic['trigger']='、'.join(sorted({EFFECT_META[k]['trigger'] for k in keys}))
        relic['target']='、'.join(sorted({EFFECT_META[k]['target'] for k in keys}))
    else:
        # A guild relic carrying no numeric effect: its shop discount is borne by
        # the guild's own discount field, never silently claimed by this relic.
        relic['trigger']='本局商店结算';relic['target']='全局'
    return relic
for _k,_r in RELICS.items():_relic_meta(_r)
# initial_roles limits the departure candidate pool to roles the guild can support.
# None means the whole roster; every pool is checked to hold at least three
# members so a guild can never dead-end the initial selection screen.
GUILDS = [dict(id='gourmet',name='美食殿',description='生命与伤害 +15%；根据本局加入角色数提高攻击',relics=['princess_force','princess_enchant'],discount=0,
               initial_roles=None,initial_note='不限定位，从全部名册中任选三人'),
          dict(id='rescue',name='萨伦蒂亚救护院',description='商店价格 -10%；根据持有的远征金币强化普通行动',relics=['engage','noble'],discount=10,
               initial_roles=('heal','party_shield','self_heal','self_shield'),initial_note='候选偏向治疗与护盾；仍需自行决定出战顺序'),
          dict(id='fortress',name='要塞守备队',description='全体生命 +12%、护盾 +5%、攻击 +8%；没有商店折扣',relics=['fortress_oath','iron_banner'],discount=0,
               initial_roles=('self_heal','self_shield','party_shield','strike'),initial_note='候选偏向能站在前排承受攻击的定位')]
KINDS = dict(normal='NORMAL',extreme='EXTREME',hell='HELL',boss='BOSS',event='事件',sign='连接印记',relic='遗物',shop='商店')
PHASE_LABELS={'initial':'选择初始成员','receipt':'领取出发奖励','map':'路线选择','area':'前往下一区域',
 'encounter':'节点确认','formation':'出战编队','battle':'战斗进行中','relic':'遗物选择','recruit':'招募伙伴',
 'event':'事件','sign':'连接印记','shop':'商店','collection':'本局收集','score':'积分结算',
 'chests':'开启宝箱','summary':'获得物品','join':'伙伴加入'}
# 091: first-expedition walkthrough. Steps are short, always skippable, and
# explain route/recruit/reward rather than dumping the whole rule-set at once.
GUIDE_STEPS=[dict(title='第 1 步 · 选路线',
                  body='点亮起的节点前往。确认后本列其它分支会关闭，不能反悔；青色线表示已经走过的路。'),
             dict(title='第 2 步 · 补队伍',
                  body='事件与连接印记可以补充伙伴或金币，商店用远征金币换遗物。招募和遗物只对本局生效。'),
             dict(title='第 3 步 · 编队与奖励',
                  body='出战前确认职责覆盖与入场属性。新战斗每评一张就出手，攒满能量直接放 UB。胜利拿金币与宝箱。')]
# 080: the permanent tree is organised into three capped routes — survival,
# economy and recruit. Each node is bought once (never re-rolled), so every
# route has a hard upper bound rather than an unbounded repeatable upgrade.
ALPHA = [dict(id='vitality',name='生命强化',route='生存',cost=500,requires=None,description='本模式全体最大生命 +5%'),
         dict(id='bulwark',name='壁垒强化',route='生存',cost=900,requires='vitality',description='普攻或 UB 后获得攻击力 10% 的额外护盾'),
         dict(id='mending',name='复苏祝福',route='生存',cost=1600,requires='bulwark',description='本模式治疗效果 +10%'),
         dict(id='attack',name='攻击强化',route='经济',cost=800,requires='vitality',description='本模式全体攻击 +5%'),
         dict(id='discount',name='商旅支援',route='经济',cost=1600,requires='attack',description='局内商店再优惠 5%'),
         dict(id='bounty',name='讨伐赏金',route='经济',cost=2400,requires='discount',description='奖励远征结算金币 +10%'),
         dict(id='swift',name='迅捷行动',route='经济',cost=2000,requires='attack',description='普通行动伤害 +10%'),
         dict(id='recruit',name='出发援助',route='招募',cost=1200,requires='vitality',description='出发额外招募一名未加入的成员'),
         dict(id='bond',name='深厚羁绊',route='招募',cost=2200,requires='recruit',description='招募候选由 3 名增加到 4 名')]
PERMANENT_SHOP=[dict(id='crystal',name='远征强化晶石',amount=10,cost=300),
                dict(id='ore',name='属性原石',amount=10,cost=300),
                dict(id='fragment',name='装备合成碎片',amount=10,cost=300),
                dict(id='memory_shard',name='角色记忆碎片',amount=10,cost=300)]
MILESTONES=[dict(id='score-'+str(n),name=f'累计积分达到 {n}',kind='score',target=n,coins=150,shards=100)
            for n in (1000,5000,10000,25000,50000)]
MISSIONS=[dict(id='collection-'+str(n),name=f'收集 {n} 种遗物',kind='collection',target=n,coins=150,shards=100)
          for n in (5,10,17)]+[dict(id='first-boss',name='通关一次奖励远征',kind='clear',target=1,coins=300,shards=200)]

def objectives(state):
    from builtin_content import dawn_rows
    values=dict(score=state['score'],collection=len(state['collection']),clear=int(state.get('difficulty_unlocked',1)>1))
    claimed=state.get('claimed_objectives',[])
    return [dict(row,progress=values[row['kind']],claimed=row['id'] in claimed,
                 ready=values[row['kind']]>=row['target'] and row['id'] not in claimed)
            for row in dawn_rows("objective", MILESTONES+MISSIONS)]

def fresh():
    # Local tickets, currencies and growth never debit the connected game.
    return dict(version=SAVE_VERSION,revision=0,tickets=99,score=0,shards=0,coins=0,alpha=[],collection=[],
                inventory={},history=[],run=None,receipts={},audit=[],passport_day=passport_day(),difficulty_unlocked=1,
                team_presets={})

def validate(state):
    """Reject malformed currency/run data without replacing a player's save."""
    error='远征存档结构异常，原数据未覆盖。请保留 study-adventure/session.sqlite 和 backups 目录后修复；不要删除存档。'
    if not isinstance(state,dict) or state.get('version') not in (1,SAVE_VERSION):raise ValueError(error)
    for key in ('revision','tickets','score','shards','coins'):
        if type(state.get(key)) is not int or state[key]<0:raise ValueError(error)
    for key in ('alpha','collection','history'):
        if not isinstance(state.get(key),list):raise ValueError(error)
    for key in ('inventory','receipts'):
        if not isinstance(state.get(key),dict):raise ValueError(error)
    presets=state.get('team_presets')
    if presets is not None:
        if not isinstance(presets,dict) or len(presets)>8:raise ValueError(error)
        for name,teams in presets.items():
            if not isinstance(name,str) or not name or not isinstance(teams,list) or len(teams)!=3:raise ValueError(error)
            ids=[]
            for team in teams:
                if not isinstance(team,list) or len(team)>5:raise ValueError(error)
                ids+=team
            if any(not isinstance(cid,str) or not cid for cid in ids) or len(set(ids))!=len(ids):raise ValueError(error)
    if any(type(v) is not int or v<0 for v in state['inventory'].values()):raise ValueError(error)
    run=state.get('run')
    if run is not None:
        if not isinstance(run,dict) or not isinstance(run.get('id'),str):raise ValueError(error)
        for key in ('members','relics','areas','teams'):
            if not isinstance(run.get(key),list):raise ValueError(error)
        if any(k not in run_catalog(run) for k in run['relics']):raise ValueError(error)
        if run.get('phase') not in ('initial','join','receipt','map','area','encounter','formation','battle','relic','recruit','event','sign','shop','collection','score','chests','summary'):raise ValueError(error)
        if type(run.get('area')) is not int or not 0<=run['area']<len(run['areas']):raise ValueError(error)

def migrate(state):
    validate(state)
    run=state.get('run')
    # A run admitted before series payouts were data carries only the textual
    # rules. Freeze today's numbers into it once, so a later retune cannot
    # change an expedition that was already under way.
    needs_pin=bool(run and run.get('rule_snapshot')
                   and ('series_effects' not in run['rule_snapshot'] or 'encounter_scale' not in run['rule_snapshot']))
    missing_presets='team_presets' not in state
    if state['version']==SAVE_VERSION and not needs_pin and not missing_presets:return state
    value=copy.deepcopy(state)
    if value['version']!=SAVE_VERSION:
        value['audit']=[]
        # Admissions and old run data remain byte-for-byte equivalent; additive
        # bookkeeping never rewrites an active battle or gives migration rewards.
        value['version']=SAVE_VERSION
    if needs_pin:
        value['run']['rule_snapshot'].setdefault('series_effects',copy.deepcopy(SERIES_EFFECTS))
        value['run']['rule_snapshot'].setdefault('encounter_scale',copy.deepcopy(ENCOUNTER_SCALE))
    if missing_presets:
        # 040: team presets arrived after older saves were written. Nothing to
        # invent here - the player just starts with an empty preset list.
        value['team_presets']={}
    return value

def rng(run,label):
    return random.Random(hashlib.sha256((run['id']+':'+label).encode()).digest())


def departure_id(state):
    seed = os.getenv('YL_PAGE_STUDIO_SEED')
    if not seed or os.getenv('YL_CANDIDATE_DEMO_ONLY') != '1':
        return uuid.uuid4().hex
    # Replaying a recorded trial starts from the same isolated progress.
    # Preserve its generated route across replays, including consecutive runs.
    sequence = state.get('studio_departures', 0) + 1
    state['studio_departures'] = sequence
    return hashlib.sha256(f'{seed}:dawn:{sequence}'.encode('ascii')).hexdigest()[:32]

# Route plan per area. Each area has a fixed head column, shuffled branch
# columns, then fixed tail columns. The last area always ends with relic,
# shop and boss; HELL is only generated there, so a run can never face the
# highest-risk node before it has had two areas to build its composition.
AREA_PLAN={
 0:dict(head=['normal'],branches=[['normal','event'],['sign','extreme','normal'],['event','shop']],tail=['relic']),
 1:dict(head=['normal','event'],branches=[['sign','extreme','normal'],['event','shop'],['extreme','normal']],tail=['relic']),
 2:dict(head=['normal','event'],branches=[['sign','extreme','normal'],['event','extreme','hell']],tail=['relic','shop','boss']),
}

def make_map(run):
    areas=[]
    for area in range(3):
        randomizer=rng(run,'map:'+str(area))
        plan=run.get('rule_snapshot',{}).get('area_plan',{}).get(str(area), AREA_PLAN[area])
        branches=copy.deepcopy(plan['branches'])
        randomizer.shuffle(branches)
        for branch in branches:randomizer.shuffle(branch)
        kinds=[plan['head'],*branches,*[[kind] for kind in plan['tail']]]
        nodes=[]
        for col,types in enumerate(kinds):
            for row,kind in enumerate(types):
                nodes.append(dict(id=f'{area}:{col}:{row}',area=area,col=col,row=row,rows=len(types),kind=kind,status='open'))
        for node in nodes:
            following=[n for n in nodes if n['col']==node['col']+1]
            node['next']=[n['id'] for n in following if abs((node['row']+.5)/node['rows']-(n['row']+.5)/n['rows'])<=.51]
        areas.append(nodes)
    check_map(areas)
    return areas

def check_map(areas):
    """Distribution control: refuse a generated route that breaks the plan."""
    for index,area in enumerate(areas):
        kinds=[n['kind'] for n in area]
        if kinds.count('relic')!=1:raise ValueError('路线生成错误：每片区域必须恰好一个遗物节点')
        if 'shop' not in kinds:raise ValueError('路线生成错误：每片区域必须至少一个商店')
        if kinds.count('boss')!=(1 if index==len(areas)-1 else 0):
            raise ValueError('路线生成错误：首领只能出现在最后一片区域')
        if ('hell' in kinds)!=(index==len(areas)-1):
            raise ValueError('路线生成错误：HELL 只出现在最后一片区域')

def current(run):
    return next((n for area in run['areas'] for n in area if n['id']==run.get('node')),None)

def battle_kind(run):
    return run.get('event_battle') or current(run)['kind']

def available(run):
    if run['phase']!='map':return []
    if not run.get('node'):return [n['id'] for n in run['areas'][run['area']] if n['col']==0]
    node=current(run)
    return node['next']

def pools(run,roster):
    return [m['character_id'] for m in roster if m['character_id'] not in run['members']]

def guild_of(run):
    return next(g for g in run_rules(run)['guilds'] if g['id']==run['guild'])

def initial_pool(run,roster):
    """Departure candidates allowed by the guild's role theme.

    A guild theme narrows the choice, it never removes the player's decision.
    If the themed pool somehow holds fewer than three members the whole roster
    is used instead, so a data change can never dead-end departure.
    """
    pool=pools(run,roster)
    roles=guild_of(run).get('initial_roles')
    if roles:
        from character_skills import PROFILES
        themed=[m['character_id'] for m in roster if m['character_id'] in pool
                and PROFILES.get(m.get('p03_link',{}).get('character_id'),('','',''))[2] in roles]
        if len(themed)>=3:return themed
    return pool

def receipt(run,title,lines,after='map'):
    run['receipt']=dict(title=title,lines=lines,after=after)
    run['phase']='join' if run.get('joined') else 'receipt'
    run['join_cursor']=0

def initial_departure(state,run,roster,ids,show_summary):
    allowed=initial_pool(run,roster);guild=guild_of(run)
    required=min(3,len(allowed))
    if (not isinstance(ids,list) or any(not isinstance(cid,str) for cid in ids)
            or len(ids)!=required or len(set(ids))!=len(ids) or not set(ids)<=set(allowed)):
        raise ValueError(f'{guild["name"]}的初始候选需要 {required} 名不同角色；不属于该公会候选池的角色不能选择')
    state['last_departure']=dict(guild=run['guild'],difficulty=run['difficulty'],practice=run['practice'],members=ids[:])
    run['members']=ids[:]
    if 'recruit' in state['alpha']:
        extra=pools(run,roster)
        if extra:run['members'].append(rng(run,'bonus').choice(extra))
    run['teams'][0]=run['members'][:5]
    legend=[f"公会遗物 · {run_catalog(run)[key]['name']}：{run_catalog(run)[key]['description']}" for key in run['relics']]
    discount=[f"商店价格 -{guild['discount']}%"] if guild['discount'] else []
    lines=[f"公会：{guild['name']}"]+discount+legend+[f"初始候选：{guild['initial_note']}",f"路线种子：{run['id'][:12]}"]
    first=run_rules(run).get('first_clear_points')
    if first:lines.insert(1,f"每区首胜非首领战，基础积分 +{first}。绕行不影响通关。")
    run['departure_receipt']=dict(title='出发奖励',lines=lines)
    if show_summary:
        run['joined']=run['members'][:]
        receipt(run,'出发奖励',lines,'map')
    else:
        run['phase']='map'

def finish_node(run,passed=False):
    node=current(run)
    node['status']='pass' if passed else 'clear'
    run['visited']+=1
    for other in run['areas'][run['area']]:
        if other['col']==node['col'] and other['id']!=node['id']:other['status']='closed'
    if node['kind']=='boss' or (run.get('authored_route') and not node['next'] and run['area']==len(run['areas'])-1):run['phase']='collection'
    elif not node['next']:
        run['area']+=1;run['node']=None;run['phase']='area'
    else:run['phase']='map'

def offer_relic(run,after):
    catalog=run_catalog(run)
    buyable=[k for k,v in catalog.items() if v['price']>0]
    picker=rng(run,'relic:'+str(run['node'])+':'+str(len(run['relics'])))
    run['choices']=picker.sample(buyable,3)
    # A series that never received a single point could otherwise be locked out
    # of its 4-point threshold by luck alone. While a series is still at zero,
    # one of the three candidates must belong to it. This only widens the
    # offer; it never selects a relic for the player.
    points=series_points(run)
    missing=[k for k in points if points[k]==0]
    run.pop('relic_bias',None)
    if missing:
        # Prefer a missing series that the current offer does not cover at all,
        # otherwise the guarantee could be spent on a series already on screen.
        absent=[k for k in missing if not any(catalog[k2]['series']==k for k2 in run['choices'])]
        target=(absent or missing)[0]
        if not any(catalog[k]['series']==target for k in run['choices']):
            pool=[k for k in buyable if catalog[k]['series']==target and k not in run['choices']]
            if pool:
                run['choices'][picker.randrange(len(run['choices']))]=picker.choice(pool)
                run['relic_bias']=target
    run['after_choice']=after;run['phase']='relic'

def offer_recruit(state,run,roster,after):
    options=pools(run,roster)
    rng(run,'recruit:'+str(run['node'])).shuffle(options)
    if not options:
        run['money']+=200
        receipt(run,'招募名册已齐全',['当地角色已经全部加入','替代补给：远征金币 +200'],after)
    else:
        limit=4 if 'bond' in state.get('alpha',[]) else 3
        run['choices']=options[:limit];run['after_choice']=after;run['phase']='recruit'

def move_after(state,run,after,roster):
    if after=='finish':finish_node(run)
    elif after=='recruit':offer_recruit(state,run,roster,'finish')
    elif after=='relic_recruit':offer_relic(run,'recruit')
    elif after=='boss':finish_node(run)
    else:run['phase']=after

def first_clear_awards(run):
    """One award per area, pinned at departure. Only wins create battle decisions."""
    bonus=(run.get('rule_snapshot') or {}).get('first_clear_points',0)
    awards={}
    if bonus:
        for row in run.get('decisions',()):
            if row.get('action')=='battle' and row.get('choice') in ('normal','extreme','hell'):
                awards.setdefault(row['area'],(row['choice'],bonus))
    return awards

def score_run(run):
    wins=run['wins']
    parts=dict(traversal=run['visited']*200,recruits=len(run['members'])*100,relics=len(run['relics'])*200,
               normal=wins.get('normal',0)*100,extreme=wins.get('extreme',0)*1000,hell=wins.get('hell',0)*2000,
               boss=wins.get('boss',0)*1500)
    for kind,bonus in first_clear_awards(run).values():
        parts[kind]+=bonus
    multiplier=run.get('score_multiplier',1.0)
    return dict(parts=parts,total=round(sum(parts.values())*multiplier),multiplier=multiplier)

def expedition_rewards(state,run,score):
    if run.get('practice'):return dict(score=0,shards=0,coins=0)
    coins=run['chests']*150
    if 'bounty' in state.get('alpha',[]):coins=coins*110//100
    return dict(score=score['total'],shards=score['total']//10,coins=coins)

def finish_run(state,run,returned=False):
    if run.get('paid'):return
    score=score_run(run)
    practice=run.get('practice',False)
    rewards=expedition_rewards(state,run,score)
    loot=[]
    r=rng(run,'chests')
    for i in range(0 if practice else run['chests']):
        item=r.choice(['远征强化晶石','属性原石','装备合成碎片','角色记忆碎片']);amount=r.choice([10,20,30])
        loot.append(dict(name=item,amount=amount));state['inventory'][item]=state['inventory'].get(item,0)+amount
    state['score']+=rewards['score'];state['shards']+=rewards['shards'];state['coins']+=rewards['coins']
    if not practice and not returned and run['wins']['boss']:
        state['difficulty_unlocked']=max(state.get('difficulty_unlocked',1),min(10,run['difficulty']+1))
    run.update(paid=True,score=score,rewards=rewards,loot=loot,returned=returned,phase='score')
    state['history'].insert(0,dict(id=run['id'],difficulty=run['difficulty'],guild=run['guild'],score=rewards['score'],practice=practice,returned=returned,chests=0 if practice else run['chests'],members=run['members'][:],relics=run['relics'][:],loot=loot))
    state['history'][0].update(completed_at=datetime.now(timezone.utc).isoformat(),
        score_detail=copy.deepcopy(score),rewards=copy.deepcopy(rewards),
        # 009: a completed expedition keeps the identifiers needed to explain
        # itself later. The route seed is the run id itself, which is what
        # every deterministic map/reward roll is derived from.
        rules_version=run.get('rules_version','learning-labyrinth-1'),
        save_version=state['version'],combat_version=run.get('combat_version','labyrinth-single-v1'),
        seed=run['id'][:12],guild_name=next((g['name'] for g in run_rules(run)['guilds'] if g['id']==run['guild']),run['guild']),
        route=[dict(id=n['id'],area=n['area'],kind=n['kind'],status=n['status'])
               for area in run['areas'] for n in area if n['status'] in ('clear','pass')],
        relic_names=[run_catalog(run)[key]['name'] for key in run['relics']],
        series=series_points(run),wins=copy.deepcopy(run['wins']),decisions=copy.deepcopy(run.get('decisions',[])))
    state['history']=state['history'][:30]

def guide_view(state):
    """Return the current walkthrough step, or None once finished/skipped."""
    if state.get('guide_done'):return None
    step=int(state.get('guide_step',0) or 0)
    if step>=len(GUIDE_STEPS):return None
    row=GUIDE_STEPS[step]
    return dict(step=step+1,total=len(GUIDE_STEPS),title=row['title'],body=row['body'])

ENTRY_STATS=('max_hp','attack','defense')

def entry_previews(roster,equipment,bonus):
    """Use effective item levels and each of the worker's pinned growth sources."""
    from equipment_system import CATALOG
    load=equipment or {}
    items={item['item_id']:item for item in load.get('items',[])}
    by_character={}
    for row in load.get('loadouts',[]):
        item=items.get(row['item_id']) or CATALOG.get(row['item_id']) or {}
        by_character.setdefault(row['character_id'],[]).append(item.get('bonuses',{}))
    pct=dict(max_hp=100+int(bonus.get('hp',0)),attack=100+int(bonus.get('attack',0)),defense=100)
    previews={}
    for member in roster:
        cid=member['character_id']
        growth=(load.get('growth') or {}).get(cid,{})
        worn=by_character.get(cid,[])
        sources=[*worn,growth.get('star_bonuses') or {},
                 (growth.get('unique') or {}).get('bonuses',{}),
                 (growth.get('ex_skill') or {}).get('bonuses',{})]
        details={}
        for stat in ENTRY_STATS:
            base=member['stats'].get(stat,0)
            rank=(growth.get('bonuses') or {}).get(stat,0)
            gear=sum(item.get(stat,0) for item in sources)
            total=max(0 if stat=='defense' else 1,(base+rank+gear)*pct[stat]//100)
            details[stat]=dict(base=base,rank=rank,equipment=gear,percent=pct[stat],total=total)
        previews[cid]=dict(stats=details,rank=growth.get('rank',1),skills=growth.get('skills',{}),equipped=len(worn))
    return previews

def team_entry_totals(run,roster,equipment,bonus,previews=None):
    if previews is None:
        previews=entry_previews(roster,equipment,bonus)
    teams=[]
    for team in run.get('teams') or []:
        rows=[]
        for cid in team:
            if cid not in previews:continue
            details=previews[cid]['stats']
            rows.append(dict(id=cid,base={s:details[s]['base'] for s in ENTRY_STATS},
                             equipment={s:details[s]['rank']+details[s]['equipment'] for s in ENTRY_STATS},
                             entry={s:details[s]['total'] for s in ENTRY_STATS}))
        totals={field:{s:sum(row[field][s] for row in rows) for s in ENTRY_STATS}
                for field in ('base','equipment','entry')}
        teams.append(dict(count=len(team),members=rows,**totals))
    pct=dict(max_hp=100+int(bonus.get('hp',0)),attack=100+int(bonus.get('attack',0)))
    return dict(percent=pct,equipment_known=bool((equipment or {}).get('growth')),teams=teams)

def victory_rewards(node,kind,area,event=False):
    return dict(coins=node['managed']['reward'] if node.get('managed') else
                (1600 if kind=='hell' else 1290)+area*30,
                chests={'normal':1,'extreme':2,'hell':3,'boss':3}[kind],
                recruit=kind!='boss' and not event, relic=kind in ('extreme','hell') and not event)

def view(state,roster,equipment=None,environment=None):
    value=copy.deepcopy(state);value.pop('receipts',None)
    from character_skills import PROFILES
    role_names={'self_heal':'自愈前卫','party_shield':'全队护盾','blast':'魔法输出','strike':'物理输出','heal':'治疗支援','self_shield':'自护前卫'}
    effects={'self_heal':'技能1恢复自身生命；UB同时自疗','party_shield':'技能1与UB为存活队友提供护盾','heal':'技能1治疗生命比例最低的队友；UB治疗全队','self_shield':'技能1与UB为自身提供护盾','blast':'技能触发时追加攻击伤害','strike':'技能触发时追加攻击伤害'}
    profiles={}
    for member in roster:
        profile=PROFILES.get(member.get('p03_link',{}).get('character_id'))
        if profile:
            first,second,effect,cycle=profile
            profiles[member['character_id']]=dict(role=role_names[effect],role_key=effect,effect=effects[effect],
                cycle=' → '.join('普攻' if i==0 else first if i==1 else second for i in cycle),
                detail='新战斗每评一张就出手，UB 不耗卡。技能按轮次触发，技能2追击。装备栏加成含强化、星级、专武及 EX。')
    # 075: per-guild clear records for the departure screen; practice runs and
    # returned expeditions never count as clears.
    records={}
    for row in state.get('history') or []:
        if row.get('practice') or row.get('returned'):continue
        guild=row.get('guild');rec=records.setdefault(guild,dict(clears=0,best_score=0,best_difficulty=0))
        rec['clears']+=1
        rec['best_score']=max(rec['best_score'],row.get('score') or 0)
        rec['best_difficulty']=max(rec['best_difficulty'],row.get('difficulty') or 1)
    value['guild_records']=records
    if value['run']:
        value['run']['available']=available(value['run'])
        value['run']['series']=series_points(value['run'])
        run=value['run'];guild=next(g for g in run_rules(run)['guilds'] if g['id']==run['guild'])
        combat_kinds=('normal','extreme','hell','boss')
        for ai,area_nodes in enumerate(run['areas']):
            for node in area_nodes:
                if node['kind'] in combat_kinds:
                    node['victory_rewards']=victory_rewards(node,node['kind'],ai)
        if run_rules(run).get('enemy_design'):
            from dawn_encounters import profile as enemy_profile
            for ai,area_nodes in enumerate(run['areas']):
                for node in area_nodes:
                    if node['kind'] in ('normal','extreme','hell','boss'):
                        probe=dict(run,area=ai,boss_encounter=None,remaining_hp=None)
                        p=enemy_profile(probe,node['kind'],node['id'],run_rules(run)['enemy_design'])
                        node['enemy_art']=p['enemies'][0]['art']
                        node['enemy_names']=[e['name'] for e in p['enemies']]
        run['discount_detail']=dict(guild=guild['discount'],alpha=5 if 'discount' in state['alpha'] else 0)
        run['build_bonuses']=build_bonuses(state,run)
        if run.get('event_variant')=='tablet' and run.get('phase')=='event':
            catalog=run_catalog(run)
            for i,option in enumerate(run.get('event_options',[])):
                projected=dict(run,money=max(0,run['money']-option['cost']))
                option['money_normal_after']=build_bonuses(state,projected).get('money_normal_bp',0)
                if i==1:
                    option['relic_candidates']=[v['name'] for v in catalog.values() if v['price']>0 and v['stars'] in (2,3)]
        previews=entry_previews(roster,equipment,run['build_bonuses'])
        run['team_entry']=team_entry_totals(run,roster,equipment,run['build_bonuses'],previews)
        run['guide']=guide_view(state)
        if current(run) and battle_kind(run) in ('normal','extreme','hell','boss'):
            run['victory_rewards']=victory_rewards(current(run),battle_kind(run),run['area'],bool(run.get('event_money')))
            team=run.get('teams',[[],[],[]])[run.get('team_index',0)]
            provisional=not bool(team)
            if not team:team=run['members'][:5]
            attack=sum(m['stats']['attack'] for m in roster if m['character_id'] in team)
            profile=encounter_profile(run,attack)
            count=3 if battle_kind(run)=='normal' and run.get('combat_version')=='labyrinth-group-v1' else 1
            total=profile['hp'];rows=[]
            for i in range(count):
                hp=max(1,total//count+(total%count if i==count-1 else 0))
                rows.append(dict(id='enemy'+str(i+1),name=profile['enemy']+(' · '+str(i+1) if count>1 else ''),max_hp=hp,hp=profile.get('initial_hp',hp),guide=profile['guide'],traits=profile['traits'],armour_percent=profile.get('armour_percent',0),phase_bonus=profile.get('phase_bonus',0),enrage_turn=profile.get('enrage_turn',0)))
            run['enemy_preview']=dict(provisional=provisional,team=team,enemies=rows,difficulty=run['difficulty'])
            if profile.get('fixed_stats'):
                run['enemy_preview'].update(provisional=False,fixed_stats=True,enemies=profile['enemies'])

        run['relic_stacks']=[dict(id=key,count=run['relics'].count(key),points=run_catalog(run)[key]['points']*run['relics'].count(key)) for key in dict.fromkeys(run['relics'])]
        run['progress']=dict(total=sum(len({n['col'] for n in a}) for a in run['areas']),visited=run['visited'])
        # 020/092: everything the home screen needs to describe an unfinished
        # expedition, so reopening the mode never drops the player into a page
        # without context. The phase itself is persisted, not rebuilt here.
        run['seed']=run['id'][:12]
        run['guild_name']=guild['name']
        run['phase_label']=PHASE_LABELS.get(run['phase'],run['phase'])
        if run['phase']=='receipt' and run.get('receipt'):
            note=run['receipt']
            run['phase_label']=note.get('title') or run['phase_label']
            # Older losses can be reopened. Only correct the detached display copy.
            stale=f'本局仍有 {run["money"]} 金币，可以先去商店或事件补充生命与护盾。'
            if stale in (note.get('lines') or []):
                note['lines']=[failure_advice(run) if line==stale else line for line in note['lines']]
        run['initial_allowed']=initial_pool(run,roster) if run['phase']=='initial' else []
        node=current(run)
        run['resume']=dict(area=run['area']+1,phase=run['phase'],label=run['phase_label'],
            node=node['id'] if node else None,node_kind=node['kind'] if node else None,
            money=run['money'],chests=run['chests'],members=len(run['members']),team=run['team_index']+1,
            battles=sum(run['wins'].values()),practice=bool(run.get('practice')))
        if not run.get('paid') and run.get('phase') not in ('initial','join','score','chests','summary'):
            sc=score_run(run)
            run['return_preview']=dict(expedition_rewards(state,run,sc),chests=0 if run.get('practice') else run['chests'])
    if equipment is not None:
        value['member_previews']=previews if value['run'] else entry_previews(roster,equipment,{})
    if value['run'] and run_rules(value['run']).get('boss_pressure')=='boss-pressure-v3':
        from dawn_encounters import profile
        value['boss_design']=profile(value['run'],'boss','preview',run_rules(value['run'])['enemy_design'])
    elif value['run'] and run_rules(value['run']).get('boss_pressure') in ('boss-pressure-v1','boss-pressure-v2'):
        from boss_pressure import dawn_profile
        value['boss_design']=dawn_profile(value['run']['difficulty'],0,run_rules(value['run'])['boss_pressure'])
    from builtin_content import dawn_relics, dawn_rows, current as studio_current
    difficulty_rows = [dict(d, multiplier=studio_current("dawn").get(f"difficulty:{d['level']}",{}).get("score",d["multiplier"]))
                       for d in DIFFICULTIES]
    value.update(roster=roster,relic_catalog=run_catalog(value['run']) if value['run'] else dawn_relics(RELICS),
                 guilds=dawn_rows("guild", GUILDS),kinds=KINDS,alpha_catalog=dawn_rows("alpha", ALPHA),
                 series_names=SERIES,series_rules=run_rules(value['run'])['series_rules'] if value['run'] else SERIES_RULES,character_profiles=profiles,
                 difficulties=difficulty_rows,difficulty_unlocked=state.get('difficulty_unlocked',1),
                 permanent_shop=dawn_rows("shop", PERMANENT_SHOP),objectives=objectives(state),environment=environment)
    # Wording only on a detached view. Never re-pin a saved expedition.
    if value['run'] and run_rules(value['run']).get('build_version')=='series-actions-v2':
        for key,index,field in (('critical',0,'description'),('critical',1,'description'),('acceleration',2,'implemented')):
            rows=value['series_rules'].get(key,[])
            if index<len(rows) and any(token in rows[index].get(field,'') for token in ('四张','全答对','四卡')):
                rows[index][field]=SERIES_RULES[key][index][field]
    return value

def dispatch(state,b,roster,active):
    validate(state)
    action=b.get('action','status')
    if action=='status':
        day=passport_day();previous=state.get('passport_day',day)
        if 'passport_day' not in state or day>previous:
            state=copy.deepcopy(state)
            state['tickets']+=min(max(0,99-state['tickets']),max(0,day-previous))
            state['passport_day']=day;state['revision']+=1
        return state
    request=b.get('request')
    if not isinstance(request,str) or not 8<=len(request)<=128:raise ValueError('缺少操作回执编号')
    fingerprint=json.dumps({k:v for k,v in b.items() if k not in ('unity_view','request')},sort_keys=True)
    prior=state['receipts'].get(request)
    if prior:
        if prior!=fingerprint:raise ValueError('同一操作编号对应了不同选择，请刷新')
        return state
    if b.get('revision')!=state['revision']:raise ValueError('远征进度已变化，请刷新后继续')
    state=copy.deepcopy(state);run=state['run']
    decision_before=copy.deepcopy(run) if run and action in ('event','sign','buy','refresh','relic','recruit') else None
    if active and active.get('labyrinth') and not active.get('closed'):
        raise ValueError('当前远征战斗尚未结束，请先返回战斗处理结果')
    if action=='depart':
        if run:raise ValueError('请先结束当前远征')
        practice=b.get('practice') is True
        if not practice and state['tickets']<=0:raise ValueError('本地远征护照不足，可以选择无奖励练习')
        from builtin_content import dawn_rows
        guild_config=dawn_rows("guild", GUILDS)
        guild=next((g for g in guild_config if g['id']==b.get('guild')),None)
        if not guild:raise ValueError('请选择出发公会')
        difficulty=b.get('difficulty',1)
        if type(difficulty) is not int or not 1<=difficulty<=state.get('difficulty_unlocked',1):raise ValueError('请先通关前一难度的奖励远征')
        rules=DIFFICULTIES[difficulty-1]
        run=dict(id=departure_id(state),phase='initial',area=0,node=None,guild=guild['id'],difficulty=difficulty,
                 score_multiplier=rules['multiplier'],enemy_hp_percent=rules['hp_percent'],
                 members=[],relics=list(guild['relics']),money=0,chests=0,visited=0,
                 wins=dict(normal=0,extreme=0,hell=0,boss=0),teams=[[],[],[]],team_index=0,paid=False,
                 practice=practice,ticket_paid=0 if practice else 1,rules_version='learning-labyrinth-2',
                 map_plan_version='area-plan-v2',event_schema=2)
        run['rule_snapshot']=copy.deepcopy(dict(relics=RELICS,series_rules=SERIES_RULES,guilds=guild_config,
                                                series_effects=SERIES_EFFECTS,encounter_scale=ENCOUNTER_SCALE,boss_pressure="boss-pressure-v2",build_version="series-actions-v2"))
        run['combat_version']='labyrinth-group-v1'
        from dawn_encounters import RULES as encounter_rules
        from builtin_content import current as studio_current, dawn_rules
        dawn_rules(run['rule_snapshot'], encounter_rules)
        run["score_multiplier"] = studio_current("dawn").get(f"difficulty:{difficulty}", {}).get("score", run["score_multiplier"])
        run['rule_snapshot']['boss_pressure']='boss-pressure-v3'
        from managed_gameplay import setup_dawn, dawn_map, test_options
        supplied=test_options().get("relics",[])
        if any(key not in RELICS for key in supplied):
            raise ValueError("试玩中指定了不存在的遗物 ID")
        for relic in supplied:
            if relic not in run["relics"]:
                run["relics"].append(relic)
        setup_dawn(run,b.get('route'))
        if not practice and difficulty<=3 and not run.get('authored_route'):
            run['rule_snapshot']['first_clear_points']=600
        run['areas']=dawn_map(run) if run.get('authored_route') else make_map(run)
        state['run']=run;state['tickets']-=run['ticket_paid']
        for key in run['relics']:
            if not practice and key not in state['collection']:state['collection'].append(key)
        if b.get('reuse') is True:
            previous=state.get('last_departure') or {}
            if (previous.get('guild'),previous.get('difficulty'),previous.get('practice'))!=(guild['id'],difficulty,practice):
                raise ValueError('上次出发配置已变化，请重新选择。')
            initial_departure(state,run,roster,previous.get('members'),False)
    elif action=='alpha':
        from builtin_content import dawn_rows
        if run:raise ValueError('请在远征结束后进行永久强化')
        node=next((n for n in dawn_rows("alpha", ALPHA) if n['id']==b.get('choice')),None)
        if not node or node['id'] in state['alpha']:raise ValueError('该强化不可购买')
        if node['requires'] and node['requires'] not in state['alpha']:raise ValueError('请先解锁前置节点')
        if state['shards']<node['cost']:raise ValueError('强化碎片不足')
        state['shards']-=node['cost'];state['alpha'].append(node['id'])
    elif action=='permanent_buy':
        from builtin_content import dawn_rows
        if run:raise ValueError('请结束远征后使用永久商店')
        item=next((row for row in dawn_rows("shop", PERMANENT_SHOP) if row['id']==b.get('choice')),None)
        if not item:raise ValueError('商品不存在')
        if state['coins']<item['cost']:raise ValueError('永久远征金币不足；通过奖励远征宝箱结算获得')
        state['coins']-=item['cost']
        state['inventory'][item['name']]=state['inventory'].get(item['name'],0)+item['amount']
    elif action=='preset_save':
        # 040: reusable local drafts. Saved against the full roster, applied
        # later only to members the current run has actually recruited.
        name=b.get('name')
        if not isinstance(name,str) or not 1<=len(name)<=12:raise ValueError('方案槽位无效')
        teams=b.get('teams')
        if not isinstance(teams,list) or len(teams)!=3 or any(not isinstance(t,list) or len(t)>5 for t in teams):raise ValueError('每队最多五人，需要完整的三队方案')
        ids=[cid for team in teams for cid in team]
        if any(not isinstance(cid,str) or not cid for cid in ids) or len(set(ids))!=len(ids):raise ValueError('方案角色不能重复')
        valid={m.get('character_id') for m in roster}
        if not set(ids)<=valid:raise ValueError('方案包含名册之外的角色')
        presets=copy.deepcopy(state.get('team_presets') or {})
        if name not in presets and len(presets)>=8:raise ValueError('方案槽位已满（最多 8 个）')
        presets[name]=copy.deepcopy(teams)
        state['team_presets']=presets
    elif action=='preset_delete':
        name=b.get('name')
        presets=state.get('team_presets') or {}
        if not isinstance(name,str) or name not in presets:raise ValueError('该方案槽位为空')
        presets=copy.deepcopy(presets);presets.pop(name)
        state['team_presets']=presets
    elif action=='claim_objective':
        row=next((r for r in objectives(state) if r['id']==b.get('choice')),None)
        if not row or not row['ready']:raise ValueError('目标尚未达成或已领取')
        state.setdefault('claimed_objectives',[]).append(row['id'])
        state['coins']+=row['coins'];state['shards']+=row['shards']
    elif not run:raise ValueError('请先出发')
    elif action=='guide_next':
        step=int(state.get('guide_step',0) or 0)+1
        state['guide_step']=step
        if step>=len(GUIDE_STEPS):state['guide_done']=True
    elif action=='guide_skip':
        state['guide_done']=True
    elif action=='initial' and run['phase']=='initial':
        initial_departure(state,run,roster,b.get('members',[]),b.get('direct_map') is not True)
    elif action=='node' and run['phase']=='map':
        node_id=b.get('choice')
        if node_id not in available(run):raise ValueError('只能前往当前路线直接连接的地点')
        run['node']=node_id;node=current(run);kind=node['kind']
        if kind in ('normal','extreme','hell','boss'):
            run['phase']='encounter';run['team_index']=0;run.pop('remaining_hp',None)
        elif kind=='relic':offer_relic(run,'finish')
        elif kind=='event':
            run['phase']='event';run.pop('event_battle',None);run.pop('event_money',None)
            from builtin_content import EVENT_DEFAULTS
            event_rules=run_rules(run).get('events',EVENT_DEFAULTS)
            # 053/054: a mysterious tablet trades certainty for odds. Only runs
            # admitted with event_schema>=2 can roll it, so a run already in
            # progress keeps the event types it was promised.
            if node.get('managed'):
                run['event_variant']='studio'
                run['event_options']=copy.deepcopy(node['managed'].get('options') or [
                    dict(label='领取补给',cost=0,reward=node['managed']['reward'],note=node['managed'].get('text','')),
                    dict(label='继续前行',cost=0,reward=0,note='保留当前远征资源')])
            elif run.get('event_schema',0)>=2 and rng(run,'event-tablet:'+node_id).random()*100<event_rules['tablet_odds']:
                run['event_variant']='tablet';run['event_rule']='tablet-v1'
                run['event_options']=[
                    dict(label='直接触碰石板',cost=0,odds=f'50% 金币 +{event_rules["tablet_gold_low"]} ／ 50% 金币 +{event_rules["tablet_gold_high"]}',
                         note='两种结果都是收益，只是多少不同'),
                    dict(label='用金币换一件遗物',cost=event_rules['tablet_relic_cost'],odds='50% ★2 遗物 ／ 50% ★3 遗物',
                         note='从本局可购买的遗物中随机一件'),
                    dict(label='用金币换伙伴',cost=300,odds='50% 1 人加入 ／ 50% 2 人加入',
                         note='从尚未加入的名册中随机')]
                run['event_candidates']={}
            else:
                run.pop('event_options',None)
                run['event_variant']='arena' if run['area']==2 and node['col']==2 else 'association'
            if run['event_variant']=='association':
                from character_skills import PROFILES
                run['event_rule']='role-recruit-v2';run['event_candidates']={}
                for option,effects in (('0',('self_heal','self_shield')),('1',('heal','party_shield'))):
                    candidates=[m['character_id'] for m in roster if m['character_id'] not in run['members'] and
                                PROFILES.get(m.get('p03_link',{}).get('character_id'),('','',''))[2] in effects]
                    rng(run,'event-role:'+node_id+':'+option).shuffle(candidates)
                    run['event_candidates'][option]=candidates[:2]
        elif kind=='sign':run['phase']='sign'
        elif kind=='shop':
            run['phase']='shop';run['refreshes']=0;stock_shop(state,run)
    elif action=='pass' and run['phase']=='encounter':
        if current(run)['kind']=='boss':raise ValueError('最终首领不能跳过')
        finish_node(run,True)
        if run.get('event_money'):
            money=run.pop('event_money');run['money']+=money
            receipt(run,'事件报酬',[f'远征金币 +{money}','跳过战斗仍保留事件的约定报酬'],run['phase'])
        run.pop('event_battle',None)
    elif action=='cancel_formation' and run['phase']=='formation':
        run['phase']='encounter'
    elif action=='formation' and run['phase'] in ('encounter','formation'):
        run['phase']='formation'
    elif action=='save_formation' and run['phase']=='formation':
        teams=b.get('teams')
        if not isinstance(teams,list) or len(teams)!=3 or any(not isinstance(t,list) or len(t)>5 for t in teams):raise ValueError('每队最多五人，需要完整的三队草稿')
        ids=[cid for team in teams for cid in team]
        if any(not isinstance(cid,str) for cid in ids) or len(set(ids))!=len(ids) or not set(ids)<=set(run['members']):raise ValueError('草稿角色不能重复，也不能使用未加入的成员')
        if current(run)['kind']!='boss' and any(teams[1:]):raise ValueError('普通战只允许一个队伍')
        first=run['team_index']
        if teams[:first]!=run['teams'][:first]:raise ValueError('已出战的队伍不能修改')
        run['teams']=copy.deepcopy(teams)
    elif action=='relic' and run['phase']=='relic':
        key=b.get('choice')
        if key not in run['choices']:raise ValueError('该遗物不在当前候选中')
        run['relics'].append(key)
        if not run.get('practice') and key not in state['collection']:state['collection'].append(key)
        relic=run_catalog(run)[key]
        receipt(run,'获得遗物',[relic['name'],relic['description']],run['after_choice'])
    elif action=='recruit' and run['phase']=='recruit':
        cid=b.get('choice')
        if cid not in run['choices'] or cid in run['members']:raise ValueError('该角色不在当前招募候选中')
        run['members'].append(cid);run['joined']=[cid]
        receipt(run,'角色加入',['新伙伴已加入，可以在下次战斗编队'],run['after_choice'])
    elif action in ('event','sign') and run['phase']==action:
        option=b.get('choice')
        if option not in ('0','1','2'):raise ValueError('请选择一个有效选项')
        if action=='event' and run.get('event_variant')=='studio':
            choices=run['event_options']
            pick=int(option)
            if pick>=len(choices):raise ValueError('请选择有效的事件选项')
            offer=choices[pick]
            if run['money']<offer['cost']:raise ValueError('当前远征金币不足')
            run['money']+=offer['reward']-offer['cost']
            receipt(run,current(run)['managed']['name'],[offer['label'],f"金币 -{offer['cost']} / +{offer['reward']}"],'finish')
        elif action=='event' and run.get('event_variant')=='arena':
            if option not in ('0','1'):raise ValueError('请选择普通或高难度挑战')
            from builtin_content import EVENT_DEFAULTS
            rules=run_rules(run).get('events',EVENT_DEFAULTS)
            kind='normal' if option=='0' else 'extreme'
            run.update(event_battle=kind,event_money=rules[f'arena_{kind}_gold'],
                       phase='encounter',team_index=0)
            run.pop('remaining_hp',None)
        elif action=='event' and run.get('event_variant')=='tablet':
            opts=run.get('event_options') or []
            if not opts:raise ValueError('这次石板事件没有可选项，请结束本节点')
            pick=int(option)
            if pick>=len(opts):raise ValueError('请选择一个有效选项')
            cost=opts[pick]['cost']
            if cost and run['money']<cost:raise ValueError(f'需要 {cost} 金币，当前只有 {run["money"]}')
            run['money']-=cost
            win=rng(run,'tablet-roll:'+str(run['node'])+':'+option).random()<0.5
            head=[f'支付 {cost} 金币'] if cost else []
            run.pop('joined',None)
            if pick==0:
                # Free probe: both outcomes pay, so the choice is only about variance.
                from builtin_content import EVENT_DEFAULTS
                rules=run_rules(run).get('events',EVENT_DEFAULTS)
                gain=rules['tablet_gold_low' if win else 'tablet_gold_high'];run['money']+=gain
                lines=head+[('石板回应平淡' if win else '石板回应强烈'),f'远征金币 +{gain}']
            elif pick==1:
                catalog=run_catalog(run);stars=2 if win else 3
                pool=[k for k,v in catalog.items() if v['price']>0 and v['stars']==stars]
                if not pool:
                    run['money']+=cost
                    lines=[f'没有 ★{stars} 遗物可换，已退还 {cost} 金币']
                else:
                    key=rng(run,'tablet-relic:'+str(run['node'])).choice(pool)
                    run['relics'].append(key)
                    if not run.get('practice') and key not in state['collection']:state['collection'].append(key)
                    relic=catalog[key]
                    lines=head+[f'★{stars} 遗物 · {relic["name"]}',relic['description']]
            else:
                options=pools(run,roster)
                rng(run,'tablet-sign:'+str(run['node'])).shuffle(options)
                count=1 if win else 2
                joined=options[:count];run['members'].extend(joined);run['joined']=joined
                missing=max(0,count-len(joined))
                if missing:run['money']+=missing*100
                lines=head+[f'{len(joined)} 名伙伴加入']+([f'名册不足补偿 {missing*100} 金币'] if missing else [])
            receipt(run,'石板事件',[opts[pick]['odds']]+lines,'finish')
        elif action=='event' and run.get('event_rule')=='role-recruit-v2':
            if option not in ('0','1'):raise ValueError('请选择前卫守护或治疗支援')
            joined=run['event_candidates'][option]
            run['members'].extend(joined);run['joined']=joined
            compensation=(2-len(joined))*100;run['money']+=200+compensation
            receipt(run,'定位援助',[f'{len(joined)} 名伙伴加入',f'远征金币 +{200+compensation}',
                    f'其中名册不足补偿 {compensation} 金币'],'finish')
        else:
            options=pools(run,roster);rng(run,action+str(run['node'])+option).shuffle(options)
            count=(3 if option=='0' else 1 if option=='1' else 0) if action=='sign' else (2 if option=='0' else 0)
            joined=options[:count]
            run['members'].extend(joined);run['joined']=joined
            money=(200 if option=='0' else 800) if action=='event' else (0 if option=='0' else 500 if option=='1' else 900)
            money+=max(0,count-len(joined))*100;run['money']+=money
            receipt(run,'事件奖励' if action=='event' else '连接印记',[f'{len(joined)} 名新伙伴加入',f'远征金币 +{money}'],'finish')
    elif action=='buy' and run['phase']=='shop':
        entry=next((e for e in run['stock'] if e['id']==b.get('choice')),None)
        if not entry or entry['sold']:raise ValueError('该商品已售完或货架已刷新')
        if run['money']<entry['price']:raise ValueError('远征金币不足')
        run['money']-=entry['price'];entry['sold']=True
        if entry.get('kind')=='sign':
            options=pools(run,roster)
            if options:
                cid=rng(run,'shop-sign:'+entry['id']).choice(options);run['members'].append(cid);run['joined']=[cid]
                lines=['连接印记：一名伙伴加入']
            else:
                run['money']+=100;lines=['名册已齐全，替代补给 +100']
        else:
            run['relics'].append(entry['relic'])
            if not run.get('practice') and entry['relic'] not in state['collection']:state['collection'].append(entry['relic'])
            lines=[run_catalog(run)[entry['relic']]['name']]
        receipt(run,'购买完成',lines+[f"剩余远征金币：{run['money']}"],'shop')
    elif action=='refresh' and run['phase']=='shop':
        if run['money']<300:raise ValueError('刷新需要 300 远征金币')
        run['money']-=300;run['refreshes']+=1;stock_shop(state,run)
    elif action=='exit_shop' and run['phase']=='shop':finish_node(run)
    elif action=='next':
        if run['phase']=='join':
            run['join_cursor']=len(run['joined']) if b.get('skip_join') is True else run['join_cursor']+1
            if run['join_cursor']>=len(run['joined']):run['phase']='receipt'
        elif run['phase']=='receipt':
            after=run['receipt']['after'];run.pop('joined',None);move_after(state,run,after,roster)
        elif run['phase']=='area':run['phase']='map'
        elif run['phase']=='collection':
            if run.get('paid'):run['phase']='score'
            else:finish_run(state,run)
        elif run['phase']=='score':
            if not run.get('loot'):state['run']=None
            else:run['phase']='chests'
        elif run['phase']=='chests':run['phase']='summary'
        elif run['phase']=='summary':state['run']=None
        else:raise ValueError('当前没有待确认的奖励')
    elif action=='return':
        if run['paid']:raise ValueError('奖励已经结算，请关闭结算页')
        finish_run(state,run,True)
        run['phase']='collection'
    elif action=='retreat':
        if run['paid']:raise ValueError('奖励已经结算，请关闭结算页')
        state['tickets']+=run.get('ticket_paid',0 if run.get('practice') else 1)
        state['run']=None
    else:raise ValueError('当前页面不接受此操作，请刷新')
    if decision_before is not None:
        before=decision_before
        added_members=[cid for cid in run['members'] if cid not in before['members']]
        old_relics=before['relics'][:];added_relics=[]
        for key in run['relics']:
            if key in old_relics:old_relics.remove(key)
            else:added_relics.append(key)
        labels={'event':'事件选择','sign':'连接印记','buy':'商店购买','refresh':'刷新货架','relic':'选择遗物','recruit':'招募伙伴'}
        choice=b.get('choice');choice_name=''
        if action=='event':
            tablet=before.get('event_options') or []
            options=tuple(row['label'] for row in tablet) if tablet else ('普通挑战','高难挑战') if before.get('event_variant')=='arena' else ('前卫守护','治疗与护盾支援') if before.get('event_rule')=='role-recruit-v2' else ('伙伴援助','商旅资金')
            choice_name=options[int(choice)] if int(choice)<len(options) else '商旅资金'
        elif action=='sign':choice_name=('招募三人','招募一人及金币','领取金币')[int(choice)]
        elif action=='relic':choice_name=run_catalog(run)[choice]['name']
        elif action=='refresh':choice_name='刷新全部货架'
        elif action=='buy':
            item=next(e for e in before['stock'] if e['id']==choice)
            choice_name='角色连接印记' if item['kind']=='sign' else run_catalog(run)[item['relic']]['name']
        elif action=='recruit':choice_name='伙伴加入'
        run.setdefault('decisions',[]).append(dict(action=action,label=labels[action],area=before['area']+1,
            node=before['node'],choice=choice,choice_name=choice_name,money_before=before['money'],money_after=run['money'],
            members=added_members,relic_names=[run_catalog(run)[k]['name'] for k in added_relics],
            battle=run.get('event_battle') if action=='event' else None,
            promised_money=run.get('event_money',0) if action=='event' else 0))
    state['revision']+=1;state['receipts'][request]=fingerprint
    state.setdefault('audit',[]).append(dict(revision=state['revision'],action=action,request=request,
        run=run.get('id') if run else None,phase=state['run']['phase'] if state['run'] else 'home'))
    state['audit']=state['audit'][-200:]
    # Bound recent network retries, keeping all current-run receipts.
    if len(state['receipts'])>2048:state['receipts']=dict(list(state['receipts'].items())[-1024:])
    return state

def stock_shop(state,run):
    guild=next(g for g in run_rules(run)['guilds'] if g['id']==run['guild'])
    catalog=run_catalog(run)
    discount=guild['discount']+(5 if 'discount' in state['alpha'] else 0)
    custom=(current(run) or {}).get('managed',{}).get('stock') or None
    keys=[item['relic'] for item in custom] if custom else rng(run,'shop:'+str(run['node'])+':'+str(run['refreshes'])).sample([k for k,v in catalog.items() if v['price']>0],3)
    run['stock']=[dict(id=f"{run['refreshes']}:{i}",kind='relic',relic=k,price=(custom[i]['price'] if custom else catalog[k]['price'])*(100-discount)//100,sold=False) for i,k in enumerate(keys)]
    run['stock'] += [dict(id=f"{run['refreshes']}:{i}",kind='sign',price=600*(100-discount)//100,sold=False) for i in range(3,6)]

def build_bonuses(state,run):
    bonus={k:0 for k in ('normal','hp','healing','lifesteal','shield','all_damage_boost','attack')}
    catalog=run_catalog(run)
    for key in run['relics']:
        for effect in bonus:bonus[effect]+=catalog[key].get(effect,0)
        # Basis points preserve fractional percent: 1290 coins means 12.90%,
        # not 12%. Integer arithmetic stays deterministic in battle replays.
        if catalog[key].get('money_normal'):bonus['money_normal_bp']=bonus.get('money_normal_bp',0)+min(10000,run['money'])
        per=catalog[key].get('recruit_attack')
        # Runs admitted before the per-member value existed pinned True;
        # they keep the 4% that the description promised them.
        if per:bonus['attack']+=min(100,len(run['members'])*(4 if per is True else int(per)))
    points=series_points(run)
    thresholds=series_thresholds(run)
    effects=(run_rules(run).get('series_effects') or SERIES_EFFECTS)
    def reached(key,index):
        rows=thresholds.get(key) or [4,9,15]
        return index<len(rows) and points[key]>=rows[index]
    guard=effects.get('guard') or SERIES_EFFECTS['guard']
    critical=effects.get('critical') or SERIES_EFFECTS['critical']
    accel=effects.get('acceleration') or SERIES_EFFECTS['acceleration']
    strength=effects.get('strength') or SERIES_EFFECTS['strength']
    bonus['guard_reduction']=guard['reduction_4'] if reached('guard',0) else 0
    bonus['guard_spirit']=reached('guard',1)
    bonus['guard_recovery']=reached('guard',2)
    if reached('critical',1):bonus['damage_boost']=points['critical']*critical['damage_boost_9']
    elif reached('critical',0):bonus['damage_boost']=critical['damage_boost_4']
    else:bonus['damage_boost']=0
    bonus['additional_damage']=points['critical']*critical['additional_15'] if reached('critical',2) else 0
    if reached('strength',2):bonus['attack']+=strength['attack_15']
    elif reached('strength',1):bonus['attack']+=strength['attack_9']
    elif reached('strength',0):bonus['attack']+=strength['attack_4']
    if reached('acceleration',0):
        bonus['healing']+=accel['heal_shield_4'];bonus['shield']+=accel['heal_shield_4']
    if reached('acceleration',1):bonus['normal']+=accel['normal_9']
    if reached('acceleration',2):bonus['all_damage_boost']+=accel['all_damage_15']
    if run_rules(run).get('build_version')=='series-actions-v2':
        bonus['build_version']='series-actions-v2'
        bonus['series_points']=points
        bonus['poison']=any(catalog[k].get('poison') for k in run['relics'])
        bonus['curse']=any(catalog[k].get('curse') for k in run['relics'])
        bonus['dot_interval']=2 if run['difficulty']>=8 else 1
        # Remove only the legacy series contributions, retaining relic effects.
        if reached('acceleration',0):bonus['healing']-=accel['heal_shield_4'];bonus['shield']-=accel['heal_shield_4']
        if reached('acceleration',1):bonus['normal']-=accel['normal_9']
        if reached('acceleration',2):bonus['all_damage_boost']-=accel['all_damage_15']
        if reached('strength',2):bonus['attack']-=strength['attack_15']
        elif reached('strength',1):bonus['attack']-=strength['attack_9']
        elif reached('strength',0):bonus['attack']-=strength['attack_4']
        if not reached('critical',1):bonus['damage_boost']=0
    if 'vitality' in state['alpha']:bonus['hp']+=5
    bonus['attack']+=5 if 'attack' in state['alpha'] else 0
    if 'bulwark' in state['alpha']:bonus['shield']+=10
    if 'mending' in state['alpha']:bonus['healing']+=10
    if 'swift' in state['alpha']:bonus['normal']+=10
    return bonus

# 068: name every active relic and reached series effect so the battle can show
# what is boosting it and why (来源). Numeric values are read from build_bonuses,
# so this is presentation-only and never re-computes combat math.
def relic_feedback(state,run):
    catalog=run_catalog(run)
    out=[]
    for key in dict.fromkeys(run['relics']):
        r=catalog.get(key)
        if r:out.append(dict(name=r['name'],note=r['description'],source='遗物'))
    points=series_points(run);thresholds=series_thresholds(run)
    names=SERIES
    series_rules=run_rules(run).get('series_rules') or {}
    for key in points:
        rows=thresholds.get(key) or []
        for idx,th in enumerate(rows):
            if points[key]>=th:
                desc=(series_rules.get(key) or [{}])
                desc=desc[idx]['description'] if idx<len(desc) else ''
                out.append(dict(name=names[key]+' '+str(th)+' 点',note=desc,source='系列'))
    return out

# 065: readable traits per enemy kind. These describe behaviour that is actually
# implemented, never fabricate a mechanic that combat does not execute.
def enemy_traits(run,kind):
    tag={'normal':'突击','extreme':'强攻','hell':'狱界','boss':'首领'}.get(kind,'突击')
    note={'normal':'单体攻击，逐名点名目标','extreme':'敌方生命显著提高','hell':'敌方生命极高，胜利得三宝箱','boss':'三阶段：封印护层 → 裂解窗口 → 终章'}.get(kind,'单体攻击')
    traits=[dict(tag=tag,note=note)]
    if kind=='normal' and run.get('combat_version')=='labyrinth-group-v1':
        traits.append(dict(tag='三体',note='三名敌人依次行动，需要逐个击破'))
    return traits

def encounter_profile(run,encounter_attack):
    """One source for preview and actual admission; base attack excludes relics."""
    kind=battle_kind(run);boss=kind=='boss'
    if run_rules(run).get('enemy_design'):
        from dawn_encounters import profile
        return profile(run,kind,current(run)['id'],run_rules(run)['enemy_design'])
    scale=run_rules(run).get('encounter_scale') or ENCOUNTER_SCALE
    hp=max(100,encounter_attack*int(scale.get(kind,scale.get('boss',15))))
    hp=int(hp*(1+run['area']*float(scale.get('area_step',0.2)))*run.get('enemy_hp_percent',100)/100)
    full_hp=hp
    if run.get('remaining_hp') is not None:hp=run['remaining_hp']
    result=dict(name='黎明界',enemy='霜境首领' if boss else '熔岩巨兽' if kind=='extreme' else '深渊守望者' if kind=='hell' else '遗迹守卫',hp=hp,bonus=0,phase_bonus=0,late_bonus=0,guide='完成学习行动后推进战斗',traits=enemy_traits(run,kind))
    if boss and run_rules(run).get('boss_pressure') in ('boss-pressure-v1','boss-pressure-v2'):
        from boss_pressure import dawn_profile
        pressure=copy.deepcopy(run.get('boss_encounter')) or dawn_profile(run['difficulty'],full_hp,run_rules(run)['boss_pressure'])
        if run.get('remaining_hp') is not None:
            pressure['initial_hp']=min(hp,pressure['hp'])
            pressure['initial_phase']=3 if hp*100<=pressure['hp']*30 else 2 if hp*100<=pressure['hp']*60 else 1
        result.update(pressure)
    return result

def prepare(state,b,roster,party):
    run=state.get('run')
    if not run or b.get('labyrinth')!=run['id'] or run['phase']!='formation':raise ValueError('远征编队状态已变化')
    if b.get('labyrinth_revision')!=state['revision']:raise ValueError('远征进度已变化，请刷新编队')
    teams=b.get('teams');boss=current(run)['kind']=='boss'
    if not isinstance(teams,list) or len(teams)!=3 or any(not isinstance(t,list) for t in teams):raise ValueError('编队数据不完整')
    all_ids=[cid for team in teams for cid in team]
    if len(set(all_ids))!=len(all_ids) or not set(all_ids)<=set(run['members']) or any(len(t)>5 for t in teams):raise ValueError('每队最多五人，同一角色不能重复出战')
    index=run['team_index']
    if not boss and any(teams[1:]):raise ValueError('普通战只允许一个队伍')
    if not teams[index]:raise ValueError('当前队伍至少需要一名角色')
    if index and teams[:index]!=run['teams'][:index]:raise ValueError('已经出战的队伍不能更改')
    members={m['character_id']:m for m in roster};party=copy.deepcopy(party)
    party['members']=[dict(copy.deepcopy(members[cid]),slot=i) for i,cid in enumerate(teams[index])]
    encounter_attack=sum(m['stats']['attack'] for m in party['members'])
    bonus=build_bonuses(state,run)
    # Keep base attributes and modifiers separate in the admission. The worker
    # applies equipment first, then these pinned multipliers on its private copy.
    # Admissions without this marker retain their previous replay semantics.
    party['labyrinth_stat_version']='after-equipment-v1'
    party['labyrinth_stat_percent']=dict(max_hp=100+bonus['hp'],attack=100+bonus['attack'])
    kind=battle_kind(run)
    party.update(roster_version='seven-v1',character_skills='learning-skills-v1',labyrinth_effects=bonus,
                 relic_feedback=relic_feedback(state,run),encounter=encounter_profile(run,encounter_attack))
    from managed_gameplay import configure_party, fixture_boss_start
    configure_party(party)
    from motion_rules import pin_motion
    boss_id = (current(run).get("managed") or {}).get("boss") or "dawn:" + str(run["difficulty"])
    pin_motion(party, boss_id if battle_kind(run) == "boss" else None)
    if boss and run.get('remaining_hp') is None:
        party["encounter"]=fixture_boss_start(party["encounter"])
    if kind=='normal' and run.get('combat_version')=='labyrinth-group-v1':party['enemy_group_version']='labyrinth-group-v1'
    if not boss and party['encounter'].get('fixed_stats'):party['enemy_group_version']='labyrinth-group-v1'
    return party,copy.deepcopy(teams)

def entered(state,s,teams):
    state=copy.deepcopy(state);run=state['run']
    run.update(phase='battle',battle=s['id'],teams=teams)
    profile=s.get('admission',{}).get('party',{}).get('encounter',{})
    if profile.get('pressure_version') in ('boss-pressure-v1','boss-pressure-v2','boss-pressure-v3'):
        run['boss_encounter']={k:v for k,v in profile.items() if k not in ('initial_hp','initial_phase')}
    state['revision']+=1
    return state

def failure_advice(run):
    node=current(run) if run.get('areas') else None
    if node and battle_kind(run)=='boss':
        return '首领战无法返回商店。下次远征可在挑战前选购生命或护盾遗物。'
    return '下次远征遇到商店时，可优先选购生命或护盾遗物。'

def failure_summary(run,battle,retired=False):
    """069: explain a loss with numbers from the pinned battle frame."""
    frame=battle.get('frame') or {}
    units=frame.get('units') or []
    heroes=[u for u in units if u.get('side')=='PLAYER']
    enemies=[u for u in units if u.get('side')=='ENEMY' and u.get('hp',0)>0]
    down=[u for u in heroes if u.get('hp',0)<=0]
    turn=frame.get('turn')
    lines=[]
    if turn:
        when=f'在第 {turn} 回合主动退出时' if retired else f'战斗在第 {turn} 回合结束时'
        lines.append(f'{when}，出战 {len(heroes)} 人中 {len(down)} 人倒下。')
    else:lines.append(f'出战 {len(heroes)} 人中 {len(down)} 人倒下。')
    lines.append(f'敌方仍有 {len(enemies)} 名存活，合计剩余生命 {sum(u.get("hp",0) for u in enemies)}。')
    from character_skills import PROFILES
    members=((battle.get('admission') or {}).get('party') or {}).get('members') or []
    roles={PROFILES.get(m.get('p03_link',{}).get('character_id'),('','',''))[2] for m in members}
    if roles and not roles&{'heal','party_shield'}:lines.append('本场出战队伍没有治疗或护盾定位，承伤只能靠遗物和系列效果。')
    if run.get('money',0)>=300:lines.append(failure_advice(run))
    lines.append('可以重新编队再试，或归还结算已有收获；已提交的学习记录保留。')
    return lines

def settled(state,s,roster,retired=False):
    state=copy.deepcopy(state);run=state['run']
    if not run or run['id']!=s.get('labyrinth') or run.get('battle')!=s['id']:raise ValueError('战斗与远征节点不匹配')
    if run['phase']!='battle':raise ValueError('该远征战斗已处理')
    if s['frame']['outcome']=='ONGOING':raise ValueError('战斗还未结束')
    node=current(run);kind=battle_kind(run)
    reviews=len(s.get('log') or [])
    run['review_count']=run.get('review_count',0)+reviews
    if s['frame']['outcome']=='WIN':
        money_before=run['money']
        run['wins'][kind]=run['wins'].get(kind,0)+1
        rewards=victory_rewards(node,kind,run['area'],bool(run.get('event_money')))
        chests,money=rewards['chests'],rewards['coins']
        run['chests']+=chests;run['money']+=money
        first=kind!='boss' and run['area']+1 not in first_clear_awards(run)
        bonus=run_rules(run).get('first_clear_points',0) if first else 0
        label=f'区域首胜 · 基础积分 +{bonus}' if bonus else '战斗奖励'
        run.setdefault('decisions',[]).append(dict(action='battle',label=label,area=run['area']+1,
            node=run['node'],choice=kind,choice_name=KINDS.get(kind,kind),money_before=money_before,money_after=run['money'],
            members=[],relic_names=[],chests=chests))
        lines=[f'远征金币 +{money}',f'宝箱 +{chests}']
        if bonus:lines[1]+=f"  ·  {label}"
        lines.append(f'本场有效评分 {reviews} 次，计入学习记录与评分任务。玩家经验、角色经验与训练代币本场 +0。')
        triggers={}
        for action in s.get('action_log',[]):
            rows=action['after'].get('relic_triggers',[])
            for effect,source in {(row['effect'],row.get('source')) for row in rows}:
                key=RELIC_TRIGGER_LABELS.get(effect,effect)
                targets={row.get('unit_id') for row in rows if row['effect']==effect and row.get('source')==source}
                counts=triggers.setdefault(key,[0,0])
                counts[0]+=1;counts[1]+=len(targets-{None})
        lines.extend(f'{effect} 共触发 {counts[0]} 次，覆盖 {counts[1]} 个目标次' for effect,counts in triggers.items())
        if kind=='hell':lines.append('HELL 奖励：额外遗物三选一与招募机会')
        after='boss' if kind=='boss' else 'relic_recruit' if kind in ('extreme','hell') else 'recruit'
        if run.get('event_money'):
            event_money=run.pop('event_money');run['money']+=event_money;lines.append(f'事件报酬 +{event_money}');after='finish'
            run.pop('event_battle',None)
        receipt(run,'获得战利品',lines,after)
    elif not retired and kind=='boss' and any(run['teams'][run['team_index']+1:]):
        run['remaining_hp']=max(1,sum(u['hp'] for u in s['frame']['units'] if u['side']=='ENEMY'))
        run['team_index']=next(i for i in range(run['team_index']+1,3) if run['teams'][i])
        receipt(run,'下一队出战',['敌方剩余生命已保存','已提交的学习记录保留'],'formation')
    else:
        title='已放弃本场' if retired else '达到回合上限' if s['frame']['outcome']=='DRAW' else '挑战未成功'
        lines=failure_summary(run,s,retired)
        if retired:lines.insert(0,'主动结束这场战斗。已提交的评分保留，未完成的挑战奖励不发放。')
        receipt(run,title,lines,'formation')
    run['receipt']['battle_id']=s['id']
    state['revision']+=1
    return state
