"""Learning-paced role skills; v1 is pinned at admission, never retrofitted to active battles.
These are project adaptations, not the JP game's frame data or combat formulas.
"""
VERSION='learning-skills-v1'
UNIQUE_VERSION='learning-unique-v1'
EX_VERSION='learning-ex-v1'
GROWTH_VERSION='learning-skill-growth-v2'

def scaled_skill_amount(base,level):
 """A paid level adds a visible flat increment even at small learning-game stats."""
 extra=max(0,int(level)-1)
 return int(base)*(100+2*extra)//100+extra

def reference_skill_amount(attack,key,level,unique=None):
 """Four correct answers; before enemy mitigation, affinity and relic modifiers."""
 base=(int(attack)*(200 if key=='ub' else 100)*140+5000)//10000
 if key!='ub':base=max(1,base//2)
 amount=scaled_skill_amount(base,level)
 if key=='skill1' and unique:amount=amount*(100+unique['bonus_percent'])//100
 return amount
# Original learning-game passives, not JP skill names or numerical formulas.
EX_PROFILES={
 'MOCK_P04_CHAR_001':('饱腹活力','max_hp',6),
 'MOCK_P04_CHAR_002':('守护心意','defense',1),
 'MOCK_P04_CHAR_003':('魔力研习','attack',1),
 'MOCK_P04_CHAR_004':('斗志积累','attack',1),
 'MOCK_P04_CHAR_005':('治愈专注','attack',1),
 'MOCK_P04_CHAR_006':('剑心守势','defense',1),
 'MOCK_P04_CHAR_007':('祈愿守护','max_hp',6),
}

def ex_skill(cid,level):
 profile=EX_PROFILES.get(cid)
 if not profile:return None
 name,stat,step=profile;level=max(1,int(level));amount=step*level
 label={'max_hp':'生命','attack':'攻击','defense':'防御'}[stat]
 return dict(version=EX_VERSION,name=name,level=level,stat=stat,label=label,amount=amount,
             bonuses={key:amount if key==stat else 0 for key in ('max_hp','attack','defense')},
             description='开战'+label+' +'+str(amount)+'（下一场生效）')
PROFILES={
 'MOCK_P03_CHAR_A':('补给守护','公主斩击','self_heal',(1,0,2,0,0,2)),
 'MOCK_P03_CHAR_B':('精灵加护','三连突刺','party_shield',(2,1,0,0,2,0)),
 'MOCK_P03_CHAR_C':('暗影爆发','魔力弹','blast',(2,0,1,0,0,2)),
 'MOCK_P03_CHAR_E':('斗气连击','跃步拳','strike',(1,0,2,0,0,2)),
 'MOCK_P03_CHAR_F':('治愈之光','光之箭','heal',(2,1,0,0,2,0)),
 'MOCK_P03_CHAR_G':('反击架势','风刃斩','self_shield',(2,0,1,0,2,0)),
 'MOCK_P03_CHAR_H':('治愈祈愿','魔法星光','heal',(1,0,2,0,0,2)),
}
def skill(definition,turn,definitions=None):
 custom=(definitions or {}).get(definition)
 if custom:
  return dict(name=custom["skill"],effect='strike',step=1) if turn%2 else None
 p=PROFILES.get(definition)
 if not p:return None
 step=p[3][max(0,turn-1)%len(p[3])]
 return None if not step else dict(name=p[step-1],effect=p[2] if step==1 else 'strike',step=step)

def unique_skill(definition,unique):
 """Original first-skill enhancement, independent of the weapon's attack bonus.

 Unlock adds 20%; each paid skill level adds 5 percentage points. Only the
 role effect on normal skill 1 changes. UB, ordinary attacks and skill 2 keep
 their existing rules. The version and level are frozen in each admission.
 """
 profile=PROFILES.get(definition)
 if not profile or not unique:return None
 level=max(0,min(9,int(unique.get('skill_level',0))))
 sp=max(0,min(1,int(unique.get("sp_level",0))))
 percent=20+5*level+20*sp
 effect=profile[2]
 label={'self_heal':'自身治疗','heal':'治疗','party_shield':'全队护盾',
        'self_shield':'自身护盾','blast':'追加伤害','strike':'追加伤害'}[effect]
 return dict(version=UNIQUE_VERSION,name=profile[0]+('＋＋' if sp else '＋'),effect=effect,
             level=level,bonus_percent=percent,
             description=profile[0]+('＋＋：' if sp else '＋：')+label+'量 +'+str(percent)+'%（技能1；下一场生效）')

def unique_skill_for_character(cid,unique):
 letters=dict(zip(('MOCK_P04_CHAR_%03d'%i for i in range(1,8)),'ABCEFGH'))
 letter=letters.get(cid)
 return unique_skill('MOCK_P03_CHAR_'+letter,unique) if letter else None
