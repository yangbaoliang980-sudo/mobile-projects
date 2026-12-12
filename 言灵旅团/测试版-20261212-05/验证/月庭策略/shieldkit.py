"""Fixed real opening. Extra PP, return PP, redraw, keep, no hidden cards."""
from pathlib import Path
from copy import deepcopy
from random import Random
import sys
if not __debug__:raise SystemExit('Use unoptimized Python')
sys.path.insert(0,str(Path(sys.argv[1]).resolve(strict=True)))
import card_duel as g
import card_duel_study as st

for first in ('player','ai'):
    for seed in range(30000):
        g.RNG=Random(seed)
        m=g.new_match('林灯守线',g.PRESETS['林灯守线'],0,'林灯守线')
        hand=m['sides']['player']['hand']
        if m['first']==first and hand.count('duel_1_33')==2 and 'shieldkit' in hand:
            break
    else: raise AssertionError(first)
    s=st.initial()
    s['match']=m
    view=st.present(s,dict(demo=True),show_tactics=True)
    keep=hand.index('shieldkit')
    cards=[g.CATALOG[k]['name'] for k in hand]
    for i,k in enumerate(hand):
        if k=='duel_1_33':assert view['openingCurve'][i]==0
    assert view['openingCurve'][keep]==(2 if first=='ai' else 0)
    assert 'hand' not in view['match']['sides']['ai']
    print('seed',seed,first,'hand',cards,'availability',view['openingCurve'])
    old=g.RNG.getstate()
    for swap in ([],[i for i in range(4) if i!=keep]):
        g.RNG.setstate(old)
        n=deepcopy(m)
        s['match']=n
        g.confirm_opening(n,swap)
        if first=='ai':
            assert n['phase']=='opponent'
            assert 'turnAdvice' not in st.present(s,dict(demo=True),show_tactics=True)
            for i in range(30):
                if n['phase']=='battle':break
                g.ai_step(n)
        assert n['phase']=='battle'
        p=n['sides']['player']
        assert p['hand'][keep]=='shieldkit'
        assert p['pp']==1 and not g.play_options(n,'player','shieldkit')
        print('swap',swap,'opening four',[g.CATALOG[k]['name'] for k in p['hand'][:4]],'shieldkit slot',keep)
        if first=='player':
            assert not g.bonus_available(n,'player')
            continue
        g.bonus_pp(n,'player')
        assert g.play_options(n,'player','shieldkit')==[None]
        g.cancel_bonus(n,'player')
        assert p['pp']==1 and not g.play_options(n,'player','shieldkit')
        g.bonus_pp(n,'player')
        g.play(n,'player',keep,None)
        assert p['pp']==0 and p['shield']==2 and not g.bonus_cancel_available(n,'player')
        print('PP 1 -> 2 -> 1 -> 2 -> 0, shield',p['shield'])
print('PASS')
