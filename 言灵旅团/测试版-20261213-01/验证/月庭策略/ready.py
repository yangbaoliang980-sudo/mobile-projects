"""Run with Python without -O and the Windows Player/Backend folder as argv[1].

Rebuild the public turn-nine board, then play legal tactics on independent copies.
No player files, Anki collection, OS window, or hidden opponent choices are required.
"""
from collections import Counter
from copy import deepcopy
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory
import random
import sys

if not __debug__:
    raise SystemExit('do not disable Python assertions')
sys.path.insert(0, str(Path(sys.argv[1]).resolve(strict=True)))
import card_duel as game
import card_duel_study as study
from content_runtime import atomic_json

game.RNG = random.Random(20261213)
guard, chain, weakest = cards = ('duel_1_36', 'duel_2_25', 'duel_2_36')
assert set(cards) == {k for k, c in game.CATALOG.items()
                      for r in c.get('rules', []) if r['event'] == 'play' and r['action'] == 'ready'}
source = dict(demo=True)
legacy_text = '当前已满足 · 己方场上有护卫'


def board(hand):
    m = game.new_match('林灯守线', game.PRESETS['林灯守线'], 0, '卫垒军阵')
    m.update(phase='battle', first='ai', turn=9, revision=141, seconds=75)
    own, foe = m['sides']['player'], m['sides']['ai']
    own.update(hp=2, pp=9, max_pp=9, turns=9, hand=list(hand))
    foe.update(hp=18, pp=4, max_pp=9, turns=9)
    return m, own, foe


def read(m, missing=False):
    state = dict(study.initial(), match=m)
    snapshot = deepcopy(state)
    legacy = study.present(state, source, missing)
    view = study.present(state, source, missing, show_tactics=True)
    assert state == snapshot
    assert not {'hand', 'deck', 'market'} & view['match']['sides']['ai'].keys()
    assert legacy == {k: v for k, v in dict(view, playContext=legacy['playContext']).items()
                      if k not in ('turnAdvice', 'turnCounts')}
    return legacy, view


def turn9():
    m, own, foe = board([guard, guard, 'watchtower'])
    captains = [game.summon(m, 'player', 'lampcaptain') for _ in range(2)]
    for c in captains:
        c.update(ready=True, fresh=False, attack=5, hp=7, max_hp=7, evolution='super')
    game.summon(m, 'player', 'lantern').update(ready=True, fresh=False)
    game.summon(m, 'ai', 'duel_1_11').update(attacked=True, fresh=False, attack=4,
                                           hp=9, max_hp=9, evolution='super')
    game.summon(m, 'ai', 'duel_1_16')
    own['sep'] = 0
    return m, captains


def t9(after):
    m, captains = turn9()
    own, foe = m['sides']['player'], m['sides']['ai']
    assert read(m)[1]['playContext'][0].startswith('当前未满足')
    trace = [foe['hp']]
    hints = []

    def hit(c):
        game.attack(m, 'player', c['id'], 'leader')
        trace.append(foe['hp'])

    def reset(c):
        old, new = read(m)
        assert old['playContext'][0] == legacy_text and c['id'] in new['legalPlay'][0]
        hints.append(new['playContext'][0])
        game.play(m, 'player', 0, c['id'])

    if after:
        for c in captains:
            hit(c)
    game.play(m, 'player', 2, None)
    for c in captains:
        reset(c)
    for c in captains:
        hit(c)
    print('reset after both attacks' if after else 'reset before attacking',
          'hints', hints, 'opponent HP', trace, 'PP', own['pp'], 'result', m['result'])
    assert own['pp'] == 3
    assert trace == ([18, 13, 8, 3, 0] if after else [18, 13, 8])
    assert m['result'] == ('player' if after else None)
    return hints


def flags():
    m, own, foe = board(cards)
    own.update(played_count=3)
    game.summon(m, 'player', 'bulwark').update(fresh=False, attacked=True)
    old, fresh = read(m)
    assert old['playContext'] != fresh['playContext']
    assert read(m, True)[1]['playContext'] == old['playContext']
    with TemporaryDirectory() as d:
        path = Path(d) / 'card-duel/state.json'
        atomic_json(path, dict(study.initial(), match=m))
        snapshot = path.read_bytes()

        def send(**extra):
            return study.dispatch(Path(d), dict(action='open', **extra), None, {}, source, [])

        assert send() == old and send(tacticsV1=True) == fresh
        for flag in (False, None, 0, 1, 'true', {}, []):
            assert send(tacticsV1=flag) == old
        assert snapshot == path.read_bytes()
    foe['hand'] = ['dart'] * len(foe['hand'])
    foe['deck'].reverse()
    assert read(m)[1] == fresh
    own['pp'] = 1
    old, fresh = read(m)
    assert old['playContext'] == fresh['playContext'] and not any(fresh['legalPlay'])
    m['rules'] = game.MARKET_RULES
    old, fresh = read(m)
    assert old == fresh
    print('PASS legacy, version flags, unavailable cards, PP, market, hidden cards and read-only dispatch')


def targets(m):
    return {(row['id'], t) for row in game.public_targets(m, 'player', m['sides']['player'])
            for t in row['targets']}


def compare():
    # Ask the engine to play each legal branch and measure actual new attack options.
    # This oracle never uses the hint's selector or its prediction function.
    totals = Counter()
    results = Counter()
    modes = ('ready', 'spent', 'fresh', 'stunned', 'spent_storm', 'amulet')
    for a, b, enemy, count, own_guard in product(modes, modes, (None, 'lantern', 'watchtower'),
                                                  (1, 2, 3), (False, True)):
        m, own, foe = board(cards)
        own['played_count'] = count
        if enemy:
            game.summon(m, 'ai', enemy)
        for i, mode in enumerate((a, b)):
            if mode == 'amulet':
                game.summon(m, 'player', game.MOON_TIMER, from_hand=True)
                continue
            key = 'duel_2_03' if mode == 'spent_storm' else 'lantern'
            unit = game.summon(m, 'player', key)
            # Equal HP with differing attack tests lowest-HP tie resolution.
            unit.update(ready=mode == 'ready', attacked=mode in ('spent', 'spent_storm'),
                        fresh=mode in ('fresh', 'spent_storm'), stunned_this_turn=mode == 'stunned',
                        attack=i + 1)
        if own_guard:
            game.summon(m, 'player', 'bulwark').update(ready=True, fresh=False)
        old, new = read(m)
        before = targets(m)
        totals['boards'] += 1
        for i, key in enumerate(cards):
            options = new['legalPlay'][i]
            text = new['playContext'][i]
            direct = 0
            any_new = False
            for opt in options:
                copy = deepcopy(m)
                game.play(copy, 'player', i, opt)
                p = copy['sides']['player']
                assert p['pp'] == 7
                if key == weakest:
                    assert p['shield'] == 1
                if key == chain:
                    attack = lambda side: next(u['attack'] for u in side['board'] if u['id'] == opt)
                    assert attack(p) == attack(own) + 1
                gained = targets(copy) - before
                direct += any(t == 'leader' for _, t in gained)
                any_new |= bool(gained)
                totals['plays'] += 1
            if not options or (key == guard and not own_guard) or (key == chain and count < 2):
                assert text == old['playContext'][i] and not any_new
                totals['original'] += 1
                continue
            assert all(len(line) <= 15 for line in text.splitlines()) and len(text.splitlines()) <= 2
            assert text != old['playContext'][i]
            if direct > 1:
                assert text.endswith(f'可再攻主战者 · {direct} 选 1')
            elif direct:
                assert text.endswith('1 名可再攻主战者')
            elif any_new:
                assert text.endswith('当前再攻只能打随从')
            else:
                assert text.endswith(('当前无法追加攻击', '眩晕中，无法再攻', '没有己方随从可再攻'))
            if a == b == 'stunned' and not own_guard:
                assert text.endswith('眩晕中，无法再攻')
            if a == b == 'amulet' and not own_guard:
                assert text == '没有己方随从可再攻'
            results[text.splitlines()[-1]] += 1
            totals['updated'] += 1
    assert totals['original'] + totals['updated'] == 3 * totals['boards']
    print('PASS compared with actual legal plays', dict(totals))
    print('Updated projections', dict(results))


if __name__ == '__main__':
    early, late = t9(False), t9(True)
    assert early != late, '05 fails here: same reminder before and after both attacks'
    assert all('已就绪不叠加' in h for h in early + late)
    assert all(h.endswith('当前再攻只能打随从') for h in early)
    assert late[0].endswith('可再攻主战者 · 2 选 1') and late[1].endswith('1 名可再攻主战者')
    flags()
    compare()
