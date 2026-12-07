"""Turn-sequence search for the offline duel opponent."""
from collections import Counter
from dataclasses import dataclass
from random import Random

import card_duel as game


@dataclass(frozen=True)
class Move:
    action: str
    source: int | str | None = None
    target: str | None = None


END = Move('end')


def legal_moves(match, team, *, allow_hidden_cards=True):
    side = match['sides'][team]
    if allow_hidden_cards:
        for index, key in enumerate(side['hand']):
            if key is None or key in side['hand'][:index]:
                continue
            for target in game.play_options(match, team, key):
                yield Move('play', index, target)
        if match['rules'] == game.MARKET_RULES:
            available = set()
            for index in game.purchase_options(side):
                key = side['market'][index]
                if key not in available:
                    available.add(key)
                    yield Move('buy', index)
    for unit in side['board']:
        if unit['ready']:
            for target in game.attack_targets(match, team, unit):
                yield Move('attack', unit['id'], target)
    for enhanced in (False, True):
        for unit in game.evolution_targets(match, team, enhanced):
            yield Move('super' if enhanced else 'evolve', unit)
    if game.bonus_available(match, team):
        yield Move('bonus')


def apply_move(match, team, move):
    if move.action == 'play':
        game.play(match, team, move.source, move.target)
    elif move.action == 'buy':
        game.purchase(match, team, move.source)
    elif move.action == 'attack':
        game.attack(match, team, move.source, move.target)
    elif move.action in ('evolve', 'super'):
        game.evolve(match, team, move.source, move.action == 'super')
    elif move.action == 'bonus':
        game.bonus_pp(match, team)
    else:
        game.end_turn(match, team)


def copy_board(match):
    sides = {}
    for team, side in match['sides'].items():
        replica = dict(side)
        for field in ('hand', 'market', 'deck', 'graveyard', 'public_graveyard', 'fallen'):
            replica[field] = list(side.get(field, []))
        replica['board'] = [dict(unit, traits=list(unit.get('traits', []))) for unit in side['board']]
        sides[team] = replica
    return dict(match, sides=sides, log=[], event=None, _analysis=True)


def sample_public_board(match):
    board = copy_board(match)
    own = board['sides']['ai']
    seed = (match.get('duel_id', ''), match['deck_name'], match.get('opponent_deck', ''),
            match.get('first', ''), own['turns'])
    rng = Random(repr(seed))
    own['deck'].sort()
    rng.shuffle(own['deck'])
    foe = board['sides']['player']
    legacy = match['rules'] == game.MARKET_RULES
    public_pack = (game.LEGACY_AMULET_PRESET if legacy and match['deck_name'] == game.AMULET_PRESET
                   else match.get('preset_recipe'))
    if public_pack:
        known_graveyard = foe['graveyard'] if match['rules'] == game.MARKET_RULES else foe['public_graveyard']
        seen = Counter(known_graveyard)
        seen.update(unit['card'] for unit in foe['board'])
        pool = sorted((Counter(public_pack) - seen).elements())
    else:
        pool = [key for key in game.COLLECTIBLE
                if game.CATALOG[key]['price'] <= 6 and not (legacy and key == game.MOON_TIMER)]
    rng.shuffle(pool)
    size = sum(len(foe[field]) for field in ('hand', 'market', 'deck'))
    if len(pool) < size:
        # Custom and older decks can contain cards outside the current preset.
        candidates = public_pack or [key for key in game.COLLECTIBLE if not (legacy and key == game.MOON_TIMER)]
        pool.extend(rng.choices(candidates, k=size-len(pool)))
    for field in ('hand', 'market', 'deck'):
        count = len(foe[field])
        foe[field], pool = pool[:count], pool[count:]
    return board


def terminal_score(match, team):
    winner = match['result']
    if winner == team:
        return 2000
    if winner == game.other(team):
        return -2000
    return 0


def unit_value(unit):
    if unit.get('kind') == 'amulet':
        return 1.8 if unit['countdown'] > 1 else 2.1
    attack, hp = unit['attack'], unit['hp']
    value = attack * .98 + hp * .67 + .45
    value += 1.25 if game.has_trait(unit, 'guard') else 0
    value += 1.4 if game.has_trait(unit, 'lethal') else 0
    value += .7 if game.has_trait(unit, 'drain') else 0
    value += .8 if unit.get('barrier') else 0
    value += .9 if unit.get('evolution') == 'super' else 0
    value -= 1 if unit.get('stunned') else 0
    if unit['skill'] in ('scribe', 'scripted'):
        rules = game.CATALOG[unit['card']].get('rules', ())
        lasting = sum(rule['event'] in ('start','end','spell','ally','loss') for rule in rules)
        value += min(2.4, lasting * 1.1 + .8) if lasting or unit['skill'] == 'scribe' else 0
    return value


def evaluate(match, team):
    if match['result']:
        return terminal_score(match, team)
    own, enemy = (match['sides'][key] for key in (team, game.other(team)))

    def value(side):
        hp, shield = side['hp'], side['shield']
        survival = hp * .56 + min(6, hp) * 1.24 + min(shield, 10) * .45
        board = sum(unit_value(unit) for unit in side['board'])
        economy = len(side['hand']) * 1.38 + side.get('ramp', 0) * 1.1 + (side['ep'] + side['sep'] * 1.7) * .65
        economy += min(8, len(side.get('market', ()))) * .26
        economy -= max(0, 5-len(side['deck'])) * .92
        return survival + board + economy

    return value(own) - value(enemy)


def position_key(match):
    sides = []
    for side in match['sides'].values():
        units = tuple((u['card'], u['skill'], u['attack'], u['hp'], game.unit_max_hp(u),
                       u['evolution'], u['ready'], u['fresh'], u['attacked'], u.get('barrier'),
                       u.get('stunned'), u.get('stunned_this_turn'), u.get('charge'), u.get('countdown'),
                       tuple(u.get('traits', ())))
                      for u in side['board'])
        sides.append((side['hp'], side['shield'], side['pp'], side['max_pp'], side['ep'], side['sep'],
                      side['bonus_used_turn'], side.get('bonus_previous_turn'),
                      side.get('played_count', 0), side.get('spell_count', 0),
                      side.get('ramp', 0), side.get('evolved_this_turn', False),
                      tuple(side['hand']), tuple(side.get('market', ())), len(side['deck']),
                      tuple(side['graveyard']), tuple(side.get('fallen', ())), units))
    return (match['result'], *sides)


def search_sequences(root, team, budget, depth, width, diverse=False, *, allow_hidden_cards=True):
    """Return the strongest reachable positions and the first move for each."""
    base = evaluate(root, team)
    frontier = [(base, END, root, 0)]
    winners = {END: frontier[0]}
    visited = {position_key(root)}
    count = 0
    for _ in range(depth):
        upcoming = []
        for _, first, match, length in frontier:
            if match['result']:
                continue
            for move in legal_moves(match, team, allow_hidden_cards=allow_hidden_cards):
                child = copy_board(match)
                apply_move(child, team, move)
                count += 1
                opening = move if length == 0 else first
                score = evaluate(child, team)
                node = (score, opening, child, length + 1)
                if score >= 2000:
                    return [node]
                best = winners.get(opening)
                if best is None or (score, -length) > (best[0], 1-best[3]):
                    winners[opening] = node
                key = position_key(child)
                if key not in visited:
                    visited.add(key)
                    upcoming.append(node)
                if count >= budget:
                    break
            if count >= budget:
                break
        if not upcoming or count >= budget:
            break
        upcoming.sort(key=lambda n: (n[0], n[2]['sides'][team]['pp']), reverse=True)
        if diverse:
            # Keep promising lines with different first actions as well as the highest-scoring line.
            buckets = {}
            for node in upcoming:
                buckets.setdefault(node[1], node)
            frontier = list(buckets.values())[:width]
            selected = {id(node) for node in frontier}
            frontier += [node for node in upcoming if id(node) not in selected][:max(0, width-len(frontier))]
        else:
            frontier = upcoming[:width]
    return sorted(winners.values(), key=lambda n: (n[0], -n[3]), reverse=True)


def choose(match):
    root = sample_public_board(match)
    if root['rules'] == game.HAND_RULES:
        # A card drawn by this line occupies a hand slot, but cannot be part of a
        # guaranteed combo until the actual draw has made its identity known.
        root['sides']['ai']['deck'] = [None] * len(root['sides']['ai']['deck'])
    options = search_sequences(root, 'ai', budget=690, depth=9, width=8, diverse=True)
    if options[0][0] >= 2000:
        return options[0][1]
    planned = options[:5]
    hold = next((node for node in options if node[1] == END), None)
    if hold is not None and hold not in planned:
        planned.append(hold)
    board_clear = min(options, key=lambda node: (
        sum(unit_value(unit) for unit in game.followers(node[2]['sides']['player'])), -node[0]))
    if board_clear not in planned:
        planned.append(board_clear)

    def after_reply(node):
        score, _, position, length = node
        if position['result']:
            return score
        future = copy_board(position)
        game.end_turn(future, 'ai')
        if future['result']:
            return terminal_score(future, 'ai')
        visible_reply = search_sequences(future, 'player', budget=96, depth=6, width=5,
                                         allow_hidden_cards=False)[0][0]
        if visible_reply >= 2000:
            return -2000 + score * .01
        possible_reply = search_sequences(future, 'player', budget=132, depth=4, width=4)[0][0]
        # A guessed hand can affect risk without deciding the game as a known combo would.
        possible_reply = min(possible_reply, visible_reply + 13)
        return score * .34 - visible_reply * .46 - possible_reply * .20 - length * .014

    return max(planned, key=after_reply)[1]
