"""本轮 Windows 便携版·月庭对决的局内规则。只使用公开牌组和内存战局，未读取任何存档。"""
import random, sys
from pathlib import Path
sys.path.insert(0,str(Path(sys.argv[1]).resolve(strict=True)))
import card_duel as g
g.RNG=random.Random(20261212)
def board(first):
    m=g.new_match('林灯守线',g.PRESETS['林灯守线'],0,'林灯守线')
    m['first']=first
    g.confirm_opening(m,[])
    if first=='ai':
        g.end_turn(m,'ai')
    return m,m['sides']['player']
def next_round(m):
    g.end_turn(m,'player')
    g.end_turn(m,'ai')
for first in ('player','ai'):
    m,s=board(first)
    assert s['pp']==1 and s['turns']==1
    assert g.play_options(m,'player','bulwark')==[None]
    assert g.play_options(m,'player','duel_1_33')==[]
    assert g.play_options(m,'player','watchtower')==[]
    assert g.bonus_available(m,'player')==(first=='ai')
    print(first,'first / T1, 1 PP: 沿堤护卫 OK, 抬手挡锋 and 纸灯哨卫 unavailable')
    if first=='ai':
        g.bonus_pp(m,'player')
        assert s['pp']==2 and g.play_options(m,'player','watchtower')==[None]
        assert g.play_options(m,'player','duel_1_36')==[]
        assert g.bonus_cancel_available(m,'player')
        g.cancel_bonus(m,'player')
        assert s['pp']==1 and g.bonus_available(m,'player')
        g.bonus_pp(m,'player')
        # Synthesize a known second-player hand without drawing from any collection.
        s['hand']=['watchtower']
        g.play(m,'player',0,None)
        assert s['pp']==0 and not g.bonus_cancel_available(m,'player')
        print('T1, 2 PP: 纸灯哨卫 OK, 把护卫放在前面 unavailable. Refund before spending OK')
        for _ in range(4):
            next_round(m)
            assert not g.bonus_available(m,'player')
        next_round(m)
        assert s['turns']==6 and g.bonus_available(m,'player')
        g.bonus_pp(m,'player')
        assert s['pp']==7 and not g.bonus_available(m,'player')
        next_round(m)
        assert g.bonus_available(m,'player') and s['pp']==7
        print('Second bonus unavailable through T5, T6 OK, unused amount returned on end')
    m,s=board(first)
    own=g.summon(m,'player','bulwark')
    foe=g.summon(m,'ai','watchtower')
    other=g.summon(m,'ai','lantern')
    assert g.targets(m,'player','scripted',g.CATALOG['duel_1_33'])==[own['id']]
    e=5 if first=='player' else 4
    for i in range(1,e+3):
        assert s['turns']==i
        assert g.attack_targets(m,'player',own)==[foe['id']]
        assert bool(g.evolution_targets(m,'player',False))==(i>=e)
        assert bool(g.evolution_targets(m,'player',True))==(i>=e+2)
        if i<e+2: next_round(m)
    ally2=g.summon(m,'player','lantern')
    g.evolve(m,'player',own['id'],True)
    assert (s['ep'],s['sep'],own['attack'],own['hp'])==(2,1,4,6)
    assert not g.evolution_targets(m,'player',False)
    assert not g.evolution_targets(m,'player',True)
    print(first,'first / evolve T%d / super T%d / guard only / once per turn PASS'%(e,e+2))
m,s=board('ai')
for _ in range(5):next_round(m)
assert s['turns']==6 and g.bonus_available(m,'player')
g.bonus_pp(m,'player')
s['hand']=['mountain','watchtower']
for _ in range(2):g.play(m,'player',0,None)
assert s['pp']==0
next_round(m)
assert not g.bonus_available(m,'player')
print('Banking T1-T5 then spending at T6 leaves no stacked T7 bonus')
