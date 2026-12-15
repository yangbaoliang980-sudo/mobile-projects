"""Run with the supplied game root. No data files required."""
import sys,json,copy
from pathlib import Path
sys.path.insert(0,str(Path(sys.argv[1])/'Player/Backend'))
from dawn_encounters import RULES,profile
def boss(n,rules,**kw):
    return profile(dict(area=2,difficulty=n,**kw),'boss','test',rules)
old=copy.deepcopy(RULES)
old.pop('frost_curve',None)
hp=[]
for n in range(1,11):
    original=boss(n,old)
    fresh=boss(n,RULES)
    hp.append(fresh['hp'])
    print(n,original['hp'],fresh['hp'],fresh.get('opening_charge',0),fresh.get('frost_core_percent',0))
    assert boss(n,RULES,boss_encounter=original)==original
    if n not in range(3,7):assert original==fresh
    assert boss(n,json.loads(json.dumps(old)))==original
    assert boss(n,json.loads(json.dumps(RULES)))==fresh
    edits={'boss_overrides':{str(n):{'hp':2001}}}
    assert boss(n,RULES,rule_snapshot=edits)==boss(n,old,rule_snapshot=edits)
    assert boss(n,RULES,remaining_hp=1)['initial_phase']==3
    assert boss(n,RULES,remaining_hp=1)['initial_hp']==1
assert all(a<b<=2.2*a for a,b in zip(hp,hp[1:])),hp
assert [boss(n,RULES).get('opening_charge',0) for n in range(2,8)]==[6,6,4,2,0,0]
print('PASS smooth HP, preserved old snapshots, pinned bosses, edits, low/high tiers, phase')
