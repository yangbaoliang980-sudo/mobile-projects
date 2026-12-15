"""Fixed, versioned learning-mode encounter budgets (not Cygames numbers).

Every new expedition copies RULES, and admissions copy the resulting profiles.
Party changes and later balance changes cannot retune an existing enemy.
"""
from copy import deepcopy
import hashlib
from boss_pressure import armour_percent, boosted_amount, skill_base

VERSION = 'dawn-encounters-v1'
RULES = dict(version=VERSION, area_percent=[100,135,175],
    hp_percent=[100,130,166,208,256,310,370,436,508,586],
    attack_percent=[100,116,134,154,176,200,226,254,284,316],
    monsters={
      'goblin':dict(name='苔甲斥候',art=0,hp=90,attack=7,armour=8,role='突击',note='平稳的单体攻击，适合优先积累构筑。'),
      'golem':dict(name='晶岩守卫',art=1,hp=150,attack=5,armour=28,role='重甲',note='高生命与护甲；毒、诅咒绕过护甲。'),
      'mage':dict(name='幽灯术士',art=2,hp=65,attack=10,armour=0,ramp=8,role='蓄势',note='每经过一回合攻击增加8%，最多增加40%。若在最后排，凯露的 UB 可越过前排命中它。'),
      'wolf':dict(name='霜牙猎狼',art=3,hp=85,attack=8,armour=4,execute=35,role='追猎',note='对生命不足一半的目标造成额外35%伤害。'),
      'brute':dict(name='熔角巨兽',art=4,hp=230,attack=13,armour=15,rage=30,role='狂暴',note='自身生命低于一半时伤害增加30%。'),
      'gargoyle':dict(name='深渊翼魔',art=5,hp=195,attack=12,armour=20,ramp=10,role='压制',note='每经过一回合攻击增加10%，最多增加50%。'),
    }, kind_percent=dict(normal=100,extreme=150,hell=225),
    boss_hp=1500,boss_bonus=14,boss_phase_bonus=6,
    boss_guard=dict(threshold=[0,0,7,6,5,4,4,3,3,3],excess=10,
                    recoil=dict(first=7,layers=3,scale=2,caps=[35,40,75,80])),
    boss_fracture=dict(standard=20,high=30),
    # Only newly departed runs carry the transition curve. Existing expeditions,
    # saved boss profiles and authored stats retain their original values.
    frost_curve={
        '3':dict(base_hp=540,core_percent=18,opening_charge=6),
        '4':dict(base_hp=780,core_percent=12,opening_charge=4),
        '5':dict(base_hp=1020,core_percent=8,opening_charge=2),
        '6':dict(base_hp=1260,core_percent=5,opening_charge=0)},
    introductory_frost=dict(base_hp=320,core_percent=35,opening_charge=6,through_difficulty=2))

def lineup(kind,node_id,area):
    groups={'normal':(('goblin','wolf','mage'),('golem','goblin','mage'),('wolf','goblin','wolf')),
            'extreme':(('brute','golem','mage'),('brute','wolf','mage')),
            'hell':(('gargoyle','brute','mage'),('golem','gargoyle','gargoyle'))}
    n=int(hashlib.sha256(str(node_id).encode()).hexdigest()[:8],16)+area
    return groups[kind][n%len(groups[kind])]

def boss_intent(profile,action,phase):
    if profile.get('encounter_version')!=VERSION or profile.get('art') not in (6,7):return None
    names=(('霜爪突击','冰环横扫','冻息蓄势','冰锥坠落','收拢霜翼'),
           ('龙爪贯击','黑焰横扫','龙息蓄势','冠焰坠击','龙息冷却'))[profile['art']==7]
    kind=action['kind']
    if kind=='ENTRY_WAIT':
        bonus=profile.get('fracture_bonus',0)
        return f'换阶段 · 停攻，本轮直击 +{bonus}%' if bonus else '换阶段 · 本次停攻'
    if kind=='RECOVER':return names[4]+' · 本次停攻'
    if kind=='CHARGE':
        hint=' · 压过血线可破冰核' if profile.get('frost_core_percent') and phase<3 else ''
        return f'{names[2]} · 下回合重击预计 {action["future_release_base_amount"]}'+hint
    if kind=='RELEASE':
        return names[3]+(' · 可转阶段打断或护盾应对' if phase<3 else ' · 护盾应对')
    return {'STRIKE':names[0],'SWEEP':names[1]}.get(kind)

def profile(run,kind,node_id,rules):
    if run.get('authored_route'):
        from managed_gameplay import dawn_encounter
        custom=dawn_encounter(run,kind,node_id)
        if custom is not None:
            if kind=='boss' and custom.get('initial_phase',1)>1:
                phase=custom['initial_phase']
                custom['enemies'][0].update(
                    attack=boosted_amount(custom,skill_base(custom,18),phase,1),
                    armour_percent=armour_percent(custom,phase,False))
            return custom
    d=max(1,min(len(rules['hp_percent']),int(run['difficulty'])));a=max(0,min(2,int(run['area'])))
    hp_pct=rules['hp_percent'][d-1]*rules['area_percent'][a]
    atk_pct=rules['attack_percent'][d-1]*rules['area_percent'][a]
    common=dict(name='黎明界',encounter_version=VERSION,fixed_stats=True,bonus=0,
                phase_bonus=0,late_bonus=0,guide='敌人属性由难度、区域和种类固定，换队不改变强度。')
    if kind=='boss':
        p=deepcopy(run.get('boss_encounter'))
        if not p:
            armour=min(32,12+(d-1)*2);phase=rules['boss_phase_bonus']+(d-1)*3
            p=dict(common,enemy='霜境灾厄' if d<8 else '深渊冠龙',art=6 if d<8 else 7,
               hp=rules['boss_hp']*hp_pct//10000,pressure_version='boss-pressure-v3',
               bonus=rules['boss_bonus']+(d-1)*8,phase_bonus=phase,armour_percent=armour,
               enrage_turn=8 if d<8 else 6,enrage_step=10+d*2,enrage_cap=160+d*10,
               dot_taken_percent=200,soft_cap_percent=20,
               traits=[dict(tag='三阶段',note=f'生命60%和30%转阶段，每阶段每段攻击增加{phase}。'),
                       dict(tag='持续伤害弱点',note='毒、诅咒和黑炎承伤为两倍。'),
                       dict(tag='伤害衰减',note='单次直击超过最大生命20%的部分仅生效25%。')])
            from builtin_content import apply_boss
            edits=run.get("rule_snapshot", {}).get("boss_overrides", {}).get(str(d), {})
            frost=rules.get('introductory_frost',{})
            # Expeditions pin this payload on departure. Older snapshots cover difficulty one only.
            intro=frost if d<=frost.get('through_difficulty',1) and not edits else None
            if not (intro or edits or run.get('authored_route')):
                intro=rules.get('frost_curve',{}).get(str(d))
            if intro:
                p.update(hp=max(1,intro['base_hp']*hp_pct//10000),frost_core_percent=intro['core_percent'],
                         opening_charge=intro['opening_charge'])
            apply_boss(p, edits)
            p['traits'][0]['note']=f'生命降至60%和30%时转阶段，取消当前蓄势。每转一阶段，每段攻击增加{p["phase_bonus"]}。'
            if 'boss_fracture' in rules:
                p['fracture_bonus']=rules['boss_fracture']['high' if d>=8 else 'standard']
                p['counterplay']=f'打至60%或30%可取消蓄势。趁换阶段追击，直击伤害提高{p["fracture_bonus"]}%。'
            if intro:
                p['counterplay']=f'冻息期间压过60%或30%血线打断；下回合结束前首次直击追加{p["hp"]*p["frost_core_percent"]//100}伤害。'
                if intro['opening_charge']<6:
                    p['traits'].append(dict(tag='破冰',note=f'初始能量 {intro["opening_charge"]}。留好 UB，冻息蓄势时压过阶段血线，再用直击打碎冰核。'))
                else:
                    p['traits'].append(dict(tag='起手蓄能',note=f'每人初始有{p["opening_charge"]}点能量，首次普通出手后即可释放 UB。可留到冰锥释放前压过阶段血线。'))
            p['guide']=f'初始护甲减伤{p["armour_percent"]}%，换阶段后解除。第{p["enrage_turn"]}回合起攻击倍率每回合增加{p["enrage_step"]}个百分点，最高{p["enrage_cap"]}%。'
            guard=rules.get('boss_guard')
            if guard and not edits and guard['threshold'][d-1]:
                from boss_pressure import pressure_guard
                restored=armour//2
                pressure_guard(p,guard['threshold'][d-1],guard['excess'],restored)
                p['guide']=f'初始护甲 {armour}%，裂解时解除，随后恢复 {restored}%。第{p["enrage_turn"]}回合起狂暴。'
                p['counterplay']=p.get('counterplay','')+' 裂解期间用 UB，护层门槛翻倍。'
                recoil=guard.get('recoil')
                if recoil and d>=recoil['first']:
                    recoil=dict(layers=recoil['layers'],scale=recoil['scale'],limit=recoil['caps'][d-recoil['first']])
                    p['recoil']=recoil
                    limit=p['hp']*p['guard_threshold']//100*recoil['layers']
                    p['counterplay']+=' 逆鳞会反击强力 UB。趁裂解放，或先加盾。'
                    p['traits'].append(dict(tag='逆鳞',note=f'非裂解时，UB 衰减前直击超过 {limit}，超出部分的 {recoil["scale"]} 倍反震施术者。基础值最多为其生命上限的 {recoil["limit"]}%，可用防御与护盾减免。击败首领免反震。'))
        if run.get('remaining_hp') is not None:
            p['initial_hp']=max(1,min(p['hp'],run['remaining_hp']))
            p['initial_phase']=3 if p['initial_hp']*100<=p['hp']*30 else 2 if p['initial_hp']*100<=p['hp']*60 else 1
        art_asset=(p.get("enemies") or [{}])[0].get("art_asset")
        # A replacement team inherits the boss phase, but starts its own turn one.
        # Only the display row is phase-adjusted. Keep pinned combat inputs unchanged.
        opening_phase=p.get('initial_phase',1)
        strike,pulse,heavy=(boosted_amount(p,skill_base(p,base),opening_phase,1) for base in (18,6,36))
        p['enemies']=[dict(id='enemy1',name=p['enemy'],art=p['art'],art_asset=art_asset,max_hp=p['hp'],hp=p.get('initial_hp',p['hp']),
             attack=strike,armour_percent=armour_percent(p,opening_phase,False),phase_bonus=p['phase_bonus'],
             enrage_turn=p['enrage_turn'],guide=p['guide'],counterplay=p.get('counterplay'),
             traits=p['traits']+[dict(tag='首回合伤害基准',note=f'每段基础伤害：普攻{strike}、震荡{pulse}、重击{heavy}。蓄势时可为点名队员加盾。')])]
        return p
    enemies=[];kp=rules['kind_percent'][kind]
    for i,key in enumerate(lineup(kind,node_id,a)):
        spec=deepcopy(rules['monsters'][key]);hp=max(1,spec['hp']*hp_pct*kp//1000000)
        attack=max(1,spec['attack']*atk_pct*kp//1000000)
        enemies.append(dict(spec,id='enemy'+str(i+1),key=key,max_hp=hp,hp=hp,attack=attack,
            armour_percent=spec['armour'],phase_bonus=0,enrage_turn=0,guide=common['guide'],
            traits=[dict(tag=spec['role'],note=spec['note']),dict(tag='护甲',note=f'直击减伤{spec["armour"]}%，持续伤害绕过护甲。')]))
    return dict(common,enemy={'normal':'遗迹巡逻队','extreme':'熔岩猎团','hell':'深渊魔群'}[kind],
                hp=sum(e['hp'] for e in enemies),enemies=enemies,traits=[dict(tag='混合编队',note='三种独立属性，逐个敌人行动；详情可查看各自弱点。')])

def attack_amount(spec,turn,actor_hp=None,actor_max=None,target_hp=None,target_max=None):
    value=spec['attack']*(100+min(5,max(0,turn-1))*spec.get('ramp',0))//100
    if actor_hp is not None and actor_hp*2<actor_max:value=value*(100+spec.get('rage',0))//100
    if target_hp is not None and target_hp*2<target_max:value=value*(100+spec.get('execute',0))//100
    return max(1,value)
