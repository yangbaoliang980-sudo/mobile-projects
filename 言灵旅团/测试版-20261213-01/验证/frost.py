"""Frozen turn + interrupted charge. Synthetic input, no study or save data."""
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
root=Path(sys.argv[1]).resolve(strict=True)
sys.path.insert(0,str(root/'Player/Backend'))
from launch import App
from study_battle import run
from dawn_encounters import profile,RULES

def exercise(d):
    app=App(d/'app')
    try:
        party=app.eco.party()
    finally:app.close()
    encounter=profile(dict(difficulty=1,area=2,remaining_hp=337),'boss','test',RULES)
    party.update(study_mode='volley-v3',ub_percent=200,chapter_tactics='chapter-one-v1',encounter=encounter)
    admission=dict(battle_id='boss.test001',stage_id='MOCK_P07_STAGE_002',
                   enemy_id='MOCK_P06_ENEMY_003',profile_scope='study.local',
                   party=party,seed=12345)
    (d/'test').mkdir()
    args=dict(admission=admission,directory=str(d/'test'))
    cache={}
    f=run(args,cache)
    for i in range(16):
        b=f['boss_pressure']
        hp=next(u['hp'] for u in f['units'] if u['side']=='ENEMY')
        print(i,b['phase'],hp,f['intent'].get('label'),b.get('frost_core_damage',0))
        if i==0:assert hp==337 and b['phase']==1 and b['frost_core_damage']==0
        elif i==1:assert b['phase']==2 and hp<=336 and b['frost_core_damage']==196
        elif i==2:assert b['phase']==3 and hp<168 and b['frost_core_damage']==0
        if f['outcome']=='WIN':break
        actor=party['members'][min(2,i%4)]['unit_id']
        cmd=dict(command_id=f'try.{i}',kind='PLAY_CARD',expected_revision=f['revision'],
                 payload=dict(actor_id=actor,target_ids=['enemy1'],card_instance_id='volley.normal.4'))
        if i%4==3:cmd.update(kind='END_TURN',payload={})
        f=run(dict(args,command=cmd),cache)['frame']
        assert run(dict(args,command=cmd),cache)['frame']==f
        assert run(args)==f
    assert f['outcome']=='WIN'
    print('WIN. Replayed and reopened after every command.')
with TemporaryDirectory(dir=Path.cwd()) as tmp:exercise(Path(tmp))
