"""Run python -B dawn_preview.py PATH_TO_Player_Backend. No save or network."""
import sys
from copy import deepcopy
from pathlib import Path
sys.path.insert(0,str(Path(sys.argv[1]).resolve(strict=True)))
from dawn_encounters import profile, RULES
from boss_pressure import armour_percent, boosted_amount, skill_base

def verify(base):
    p=profile(base,'boss','test',RULES)
    initial=deepcopy(p)
    count=0
    for hp,phase in [(p['hp'],1),(p['hp']*60//100+1,1),(p['hp']*60//100,2),
                     (p['hp']*30//100+1,2),(p['hp']*30//100,3),(1,3)]:
        resumed=profile(dict(base,remaining_hp=hp,boss_encounter=p),'boss','test',RULES)
        preview=resumed['enemies'][0]
        attack,pulse,heavy=[boosted_amount(p,skill_base(p,x),phase,1) for x in (18,6,36)]
        armour=armour_percent(p,phase,False)
        print(p['enemy'],hp,phase,'preview',preview['attack'],preview['armour_percent'],'combat',attack,armour)
        assert (preview['attack'],preview['armour_percent'])==(attack,armour)
        assert resumed['initial_phase']==phase and preview['hp']==hp
        assert p==initial
        # Admission parameters remain pinned for the actual fight.
        assert all(p[k]==resumed[k] for k in ('hp','bonus','armour_percent','phase_bonus'))
        if preview.get('traits'):
            note=preview['traits'][-1]['note']
            assert f'普攻{attack}、震荡{pulse}、重击{heavy}' in note
        count+=1
    return count

total=sum(verify(dict(difficulty=level,area=2)) for level in (1,8,10))
custom=dict(difficulty=1,area=2,
           authored_route={'nodes':[dict(id='test',boss='qa',kind='boss',name='Fixture')]},
           authored_bosses={'qa':dict(name='Fixture',art='qa',levels=[
               dict(hp=600,armour=22,attack=30,phase_bonus=9,enrage_turn=8)])})
total+=verify(custom)
print('PASS',total)
