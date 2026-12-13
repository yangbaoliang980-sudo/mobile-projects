"""Versioned boss progression; copied to admissions, never retunes active battles."""
VERSION='boss-pressure-v1'
# stage: HP, per-hit addition, phase increment, phase-1 armour percent
CAMPAIGN={2:(360,12,4,8),4:(620,22,6,14),5:(2100,38,9,12),
 9:(3200,48,11,14),10:(4300,58,13,15),14:(5600,72,16,17),15:(7200,86,19,18),
 19:(9200,104,23,20),20:(11600,124,27,21),24:(14500,148,32,23),25:(18000,176,38,24)}

def profile(hp,bonus,phase,armour,rank):
 return dict(pressure_version=VERSION,hp=hp,bonus=bonus,phase_bonus=phase,late_bonus=0,
   armour_percent=armour,enrage_turn=8,enrage_step=10+rank*2,enrage_cap=160+rank*10,
   guide=f'三阶段：100%→60%→30%；初阶段护甲减伤{armour}%，后续解除。每转阶段每段攻击+{phase}；第8回合起逐回合增伤，上限{160+rank*10}%。')

def pressure_guard(result, threshold, excess, restored):
 """Pin one policy per new boss. A volley spends its budget across direct hits."""
 result.update(guard_threshold=threshold,guard_excess=excess,restored_armour_percent=restored)
 result.pop('soft_cap_percent',None)
 traits=result.setdefault('traits',[])
 traits[:]=[row for row in traits if row['tag']!='伤害衰减']
 traits.append(dict(tag=f'护层 {threshold}%',note=f'每次行动直击累计超过首领生命上限{threshold}%的部分只生效{excess}%。裂解期间用 UB，此门槛翻倍。'))

def guarded_total(amount, cap, excess):
 """Monotone soft cap. Never lock a phase or grant immunity at a turn boundary."""
 return min(amount,cap)+max(0,amount-cap)*excess//100

def campaign_profile(stage):
 n=int(stage.rsplit('_',1)[-1]);values=CAMPAIGN.get(n)
 result=profile(*values,max(1,(n-1)//5+1)) if values else {}
 if n==4:
  result.update(fracture_bonus=25,restored_armour_percent=8)
  result['guide']='60% 与 30% 血量各打破一层封印。裂解持续到下一次敌方行动，期间受到的伤害 +25%。随后恢复 8% 护层。'
 if values and n>=5:
  from builtin_content import current
  if current('bosses').get(stage) or current('adventure').get(stage):
   return result
  threshold=(8,6,5,4,3)[(n-1)//5]
  result['fracture_bonus']=20
  armour_for_stage=values[3]//2
  pressure_guard(result,threshold,25,armour_for_stage)
  result['guide']=f'护甲 {values[3]}%，60% 与 30% 裂解。追击 +20%，UB 护层门槛翻倍。随后恢复 {armour_for_stage}% 护甲。第 8 回合起狂暴。'
 return result

def armour_percent(profile,phase,opening):
 if phase==1:return profile.get('armour_percent',0)
 return 0 if opening else profile.get('restored_armour_percent',0)

def dawn_profile(difficulty,base_hp,version=VERSION):
 d=max(1,min(10,int(difficulty)))
 result=profile(int(base_hp*(120+(d-1)*12)//100),32+(d-1)*12,8+(d-1)*3,min(28,12+(d-1)*2),min(5,(d+1)//2))
 if version=='boss-pressure-v2':
  result.update(pressure_version=version,hp=base_hp*(150+(d-1)*25)//100,bonus=40+(d-1)*16,phase_bonus=10+(d-1)*4,dot_taken_percent=200)
  result['guide']+=f' 难度{d}：基础每段增伤{result["bonus"]}，每转阶段再+{result["phase_bonus"]}；持续伤害承伤×2。'
 return result

def skill_base(profile, amount):
 return max(1,amount*profile['base_attack']//18) if profile.get('base_attack') and amount>0 else amount

def enrage_percent(profile,turn):
 if 'enrage_turn' not in profile or turn<profile['enrage_turn']:return 100
 return min(profile['enrage_cap'],100+(turn-profile['enrage_turn']+1)*profile['enrage_step'])

def boosted_amount(profile,amount,phase,turn):
 if amount<=0:return amount
 extra=profile.get('bonus',0)+(phase-1)*profile.get('phase_bonus',0)
 if turn>=5:extra+=profile.get('late_bonus',0)
 amount+=extra
 if profile.get('pressure_version') in (VERSION,'boss-pressure-v2','boss-pressure-v3'):
  amount=amount*enrage_percent(profile,turn)//100
 return amount
