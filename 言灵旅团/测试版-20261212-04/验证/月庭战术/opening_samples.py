"""Count specific differences from 03 price-only guidance for fixed synthetic openings."""
import random, sys, json
from pathlib import Path
from unittest.mock import patch
from copy import deepcopy

sys.dont_write_bytecode = True
sys.path.insert(0,str(Path(sys.argv[1]).resolve(strict=True)))
import card_duel as game
import card_duel_study as study

results = dict(presets=len(game.PRESETS), trials=0, cheap_hands=0,
               only_targeted_cheap_hands=0, second_pp_recovery=0, second_two_pp_choices=0,
               second_recovery_example=None)
for name,deck in game.PRESETS.items():
    for seed in range(20261212,20261224):
        with patch.object(game,'RNG',random.Random(seed)):
            m = game.new_match(name,deck,0)
        h=m['sides']['player']['hand']
        assert len(h)==4
        original=deepcopy(m)
        both=[]
        for first in ['player','ai']:
            # Pair the same hand with both seats, replaying scripted test states only.
            candidate = deepcopy(m)
            candidate['first']=first
            state=study.initial()
            state['match']=candidate
            curve=study.present(state,dict(demo=True),show_tactics=True).get('openingCurve')
            for i,key in enumerate(h):
                side=candidate['sides']['player']
                side.update(pp=1,max_pp=1,turns=1)
                low = bool(game.play_options(candidate,'player',key))
                bonus=False
                if first=='ai':
                    game.bonus_pp(candidate,'player')
                    bonus = bool(game.play_options(candidate,'player',key))
                    game.cancel_bonus(candidate,'player')
                assert curve[i]==(1 if low else 2 if bonus else 0)
            both.append(curve)
        assert m==original
        legacy = sum(game.CATALOG[key]['price']<=1 for key in h)
        results['trials']+=1
        results['cheap_hands']+=bool(legacy)
        results['only_targeted_cheap_hands']+=bool(legacy and 1 not in both[0])
        results['second_two_pp_choices']+=bool(2 in both[1])
        if 1 not in both[0] and 2 in both[1]:
            results['second_pp_recovery']+=1
            if results['second_recovery_example'] is None:
                results['second_recovery_example']=dict(deck=name,seed=seed,hand=[game.CATALOG[k]['name'] for k in h],
                                                     legacy_cheap_count=legacy,first=both[0],second=both[1])
print(json.dumps(results,ensure_ascii=False,indent=2))
