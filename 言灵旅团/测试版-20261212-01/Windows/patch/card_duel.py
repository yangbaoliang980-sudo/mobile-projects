"""Rules and original starter cards for the independent card duel."""
import json
from pathlib import Path
import random
import re
from card_duel_effects import CONDITIONS, TARGETED, compile_expansion

CATEGORIES = ('名词', '动词', '形容词', '短句', '语法')
DECK_SIZE = 40
COPY_LIMIT = 3
OPENING = 4
LEADER_HP = 20
BOARD_LIMIT = 5
HAND_LIMIT = 9
MAX_PP = 10
MARKET_RULES = 3
HAND_RULES = 4

# id, name, price, attack, health, skill, strength. Zero health marks a tactic.
GROUPS = (
    (
        ('bulwark', '沿堤护卫', 1, 1, 3, 'guard', 0),
        ('watchtower', '纸灯哨卫', 2, 2, 4, 'guard', 0),
        ('ford', '浅滩巨灵', 3, 2, 5, 'guard', 0),
        ('citadel', '铸门旅长', 4, 3, 6, 'guard', 0),
        ('mountain', '石简守灵', 5, 4, 7, 'guard', 0),
        ('shieldkit', '巡河盾匣', 2, 1, 4, 'ward', 2),
        ('sentry', '白石戍卒', 3, 3, 4, 'guard', 0),
        ('aegis', '山门壁垒', 4, 3, 5, 'ward', 3),
    ),
    (
        ('dart', '寻隙一击', 1, 0, 0, 'damage', 2),
        ('pursuit', '逐风信使', 2, 2, 2, 'rush', 0),
        ('spear', '铃枝·突刺', 3, 3, 3, 'rush', 0),
        ('crosswind', '回川穿刺', 4, 0, 0, 'damage', 5),
        ('flare', '窑火驮兽', 5, 5, 4, 'rush', 0),
        ('leap', '踏浪追击', 2, 0, 0, 'damage', 3),
        ('lunge', '霜桥·破阵', 3, 4, 2, 'rush', 0),
        ('spark', '弧光斥候', 4, 4, 4, 'rush', 0),
    ),
    (
        ('bright', '晴空祷言', 1, 0, 0, 'buff', 1),
        ('quiet', '静罗医师', 2, 1, 3, 'heal', 2),
        ('strong', '坚毅鼓舞', 3, 0, 0, 'buff', 2),
        ('warm', '微暖引路人', 4, 3, 4, 'heal', 4),
        ('dense', '密林之息', 5, 0, 0, 'buff', 3),
        ('keen', '锋锐映印', 2, 0, 0, 'buff', 1),
        ('calm', '宁静医者', 3, 2, 4, 'heal', 3),
        ('sturdy', '沉稳铁卫', 4, 3, 5, 'guard', 0),
    ),
    (
        ('lantern', '灯亮了', 1, 1, 2, 'draw', 1),
        ('gather', '沿河集合', 2, 2, 2, 'reinforce', 1),
        ('follow', '跟着浪潮走', 3, 0, 0, 'draw', 2),
        ('together', '并肩跨过长桥', 4, 3, 4, 'reinforce', 1),
        ('echo', '潮声带来回信', 5, 4, 5, 'draw', 2),
        ('lookback', '记得回头看看', 2, 0, 0, 'draw', 1),
        ('hope', '下一班赶上了', 3, 2, 3, 'draw', 1),
        ('company', '同伴靠了过来', 4, 2, 5, 'reinforce', 2),
    ),
    (
        ('clause', '如果灯还亮着', 1, 0, 0, 'weak', 1),
        ('aside', '尽管风很急', 2, 2, 3, 'ward', 1),
        ('inversion', '只有此刻', 3, 0, 0, 'weak', 3),
        ('yet', '即使列阵失守', 4, 3, 4, 'ward', 2),
        ('until', '直到余烬熄灭', 5, 0, 0, 'silence', 0),
        ('unless', '除非晨风停下', 2, 0, 0, 'weak', 2),
        ('though', '就算城门封闭', 3, 2, 4, 'ward', 2),
        ('never', '无论钟声几响', 4, 3, 4, 'ward', 3),
    ),
)
SKILL = {
    'guard': '护卫：敌方随从必须优先攻击护卫。',
    'rush': '迅击：入场当回合可以攻击敌方随从。',
    'damage': '对选中的敌方随从或主战者造成 {} 点伤害。',
    'buff': '使一名己方随从获得 +{0} 攻击、+{0} 生命。',
    'heal': '入场时，为自己的主战者恢复 {} 点生命。',
    'draw': '抽 {} 张牌。',
    'reinforce': '入场时，其他己方随从获得 +{} 攻击。',
    'weak': '使一个敌方随从失去 {} 点攻击，最低降至 0。',
    'ward': '入场时，自己的主战者获得 {} 点护盾。',
    'silence': '移除一个敌方随从的技能和临时增益。',
    'guard_rally': '入场时，其他己方护卫各获得 +{0}/+{0}。',
    'combo_damage': '造成 {0} 点伤害。本回合已打出两张牌时再造成 2 点。',
    'scribe': '在场时，每打出 {} 张战术，抽一张牌。可跨回合累计。',
    'ink_damage': '造成 {} 点伤害。己方抄符学徒在场时增加 2 点。',
}
DAMAGE_SKILLS = {'damage', 'combo_damage', 'ink_damage'}
CATALOG = {
    key: dict(id=key, name=name, category=category, price=price, attack=attack, hp=hp,
              skill=skill, power=power, description=SKILL[skill].format(power),
              kind='unit' if hp else 'tactic')
    for category, group in zip(CATEGORIES, GROUPS)
    for key, name, price, attack, hp, skill, power in group
}
ART_FILE = Path(__file__).resolve().parent / 'assets' / 'card_duel_cards.json'
EXPANSION_FILE = ART_FILE.with_name('card_duel_expansion.json')
ADDITIONAL_PACKS_FILE = ART_FILE.with_name('card_duel_additional_packs.json')


def load_catalog(path):
    data = json.loads(path.read_text('utf-8'))
    art = data['art']
    cards = {}
    for row in data['cards']:
        key, name, category, skill = (row[k] for k in ('id', 'name', 'category', 'skill'))
        price, attack, hp, power = (row[k] for k in ('price', 'attack', 'hp', 'power'))
        if (not re.fullmatch(r'[a-z][a-z0-9_-]{1,39}', key) or key in CATALOG or key in cards
                or not name.strip() or len(name)>18 or category not in CATEGORIES or skill not in SKILL):
            raise ValueError('卡牌对决目录：请核对唯一编号、名称、类型和技能。')
        if (any(type(n) is not int for n in (price, attack, hp, power)) or not 1<=price<=5
                or not all(0<=n<=20 for n in (attack,hp,power))):
            raise ValueError('卡牌对决目录：价格为 1 至 5，攻、生命和技能数值为 0 至 20 的整数。')
        target_skills = DAMAGE_SKILLS | {'buff','weak','silence'}
        unit_skills = {'guard','rush','heal','ward','reinforce','guard_rally','scribe'}
        if hp and skill in target_skills or not hp and (skill in unit_skills or attack):
            raise ValueError('卡牌对决目录：请使用与随从或战术匹配的技能。')
        if skill == 'scribe' and power < 1:
            raise ValueError('蓄符需要至少打出一张战术。')
        cards[key] = dict(row, description=SKILL[skill].format(power), kind='unit' if hp else 'tactic')
    return cards, art, data['packs']


RNG = random.SystemRandom()


def validate_deck(cards, collection):
    if not isinstance(cards, list) or len(cards) != DECK_SIZE:
        raise ValueError('牌组必须正好 40 张。')
    if any(not isinstance(key, str) or key not in CATALOG or key not in collection or
           not CATALOG[key].get('collectible', True) for key in cards):
        raise ValueError('牌组只可使用已收藏的卡牌。')
    if any(cards.count(key) > COPY_LIMIT for key in set(cards)):
        raise ValueError('每种牌最多编入 3 张。')


def load_packs(definitions):
    packs, presets = {}, {}
    for panel, entry in enumerate(definitions):
        name = entry['name']
        rows = entry['cards']
        if name in packs or name == '自组牌组' or len({key for key, _ in rows}) != len(rows):
            raise ValueError('套牌名称和套牌中的卡牌条目须唯一。')
        if any(type(count) is not int or not 1 <= count <= COPY_LIMIT for _, count in rows):
            raise ValueError('预组中每个条目须为 1 至 3 张。')
        deck = [key for key, count in rows for _ in range(count)]
        validate_deck(deck, CATALOG)
        if len(entry['key_cards']) != 3 or not set(entry['key_cards']) <= set(deck):
            raise ValueError('请指定三张已编入套牌的关键卡。')
        presets[name] = deck
        curve = [sum(min(7, CATALOG[key]['price']) == cost for key in deck) for cost in range(1, 8)]
        packs[name] = dict(entry, panel=panel, curve=curve)
    return packs, presets


additions, card_art, pack_definitions = load_catalog(ART_FILE)
CATALOG.update(additions)
expansion_data = json.loads(EXPANSION_FILE.read_text('utf-8'))
EXPANSION = compile_expansion(expansion_data, CATALOG)
CATALOG.update(EXPANSION)
TOKEN = 'paper_figure'
CATALOG[TOKEN] = dict(id=TOKEN, name='纸偶', category='名词', price=1, attack=1, hp=1, skill='',
                      power=0, description='由其他卡牌召唤。', kind='unit', collectible=False)
MOON_TIMER = 'moonchannel_timer'
CATALOG[MOON_TIMER] = dict(id=MOON_TIMER, name='月渠计时灯', category='名词', price=2, attack=0, hp=0,
                           skill='', power=0, kind='amulet', countdown=2, art='art-moonchannel-timer',
                           description='倒计时 2。每次己方回合开始时倒计时减 1，归零时退场并抽 1 张牌。')
COLLECTIBLE = tuple(key for key, card in CATALOG.items() if card.get('collectible', True))
for card_id, image in card_art.items():
    if card_id not in CATALOG or not isinstance(image,str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,60}',image):
        raise ValueError(f'卡牌对决目录：请检查 {card_id} 的卡牌编号与 CardDuel 资源名称。')
    CATALOG[card_id]['art'] = image
pack_definitions.extend(group['preset'] for group in expansion_data)
pack_definitions.extend(json.loads(ADDITIONAL_PACKS_FILE.read_text('utf-8')))
AMULET_PRESET = '符灯术阵'
amulet_pack = next(pack for pack in pack_definitions if pack['name'] == AMULET_PRESET)
# The old market-mode recipe predates both the amulet and the current preset tuning.
LEGACY_AMULET_PRESET = [key for key in (
    'dart', 'clause', 'bright', 'lantern', 'inkscribe', 'leap', 'lookback', 'unless',
    'follow', 'inversion', 'inkverdict', 'crosswind',
) for _ in range(3)] + ['until', 'until', 'echo', 'echo']
for row in amulet_pack['cards']:
    if row[0] == 'lookback':
        row[1] -= 1
        break
amulet_pack['cards'].append([MOON_TIMER, 1])
PACKS, PRESETS = load_packs(pack_definitions)


def new_match(name, deck, wins, opponent_pack=None):
    opponent_pack = opponent_pack or tuple(PACKS)[wins % len(PACKS)]
    sides = {key: dict(hp=LEADER_HP, shield=0, hand=[], market=[], board=[], deck=list(cards),
                       pp=0, max_pp=0, turns=0, bonus_used_turn=0, ep=2, sep=2,
                       evolved_this_turn=False, graveyard=[], played_count=0)
             for key, cards in
             [('player', deck), ('ai', PRESETS[opponent_pack])]}
    match = dict(rules=HAND_RULES, deck_name=name, phase='opening', sides=sides, turn=1, revision=0,
                 first=RNG.choice(('player', 'ai')), opponent=PACKS[opponent_pack]['opponent'],
                 opponent_deck=opponent_pack, next_unit=0, log=[], result=None)
    if deck == PRESETS.get(name):
        # Preset recipes are public. Preserve the recipe used at the start of this match.
        match['preset_recipe'] = list(deck)
    for team, side in sides.items():
        RNG.shuffle(side['deck'])
        draw(match, team, OPENING)
    return match


def note(match, message):
    match['log'] = (match['log'] + [message])[-64:]


def add_to_graveyard(side, cards, *, public=True):
    side['graveyard'].extend(cards)
    if public:
        side.setdefault('public_graveyard', []).extend(cards)


def draw(match, team, count=1):
    if match['result'] or settle_depleted_leaders(match):
        return
    side = match['sides'][team]
    placed = discarded = 0
    for _ in range(count):
        if not side['deck']:
            match.update(phase='result', result=other(team), result_reason='deck_out')
            note(match, label(team) + '牌库已空，抽牌失败。')
            break
        card = side['deck'].pop()
        if match['rules'] == MARKET_RULES:
            side['market'].append(card)
        elif len(side['hand']) < HAND_LIMIT:
            side['hand'].append(card)
            placed += 1
        else:
            add_to_graveyard(side, [card], public=False)
            discarded += 1
            note(match, label(team) + '手牌已满，抽到的牌进入墓场。')
    if (placed or discarded) and match['rules'] == HAND_RULES and match['phase'] != 'opening' and not match.get('_analysis'):
        revision = match['revision'] + 1
        previous = match.get('draw')
        if previous and previous['revision'] == revision and previous['team'] == team:
            placed += previous['placed']
            discarded += previous['discarded']
        match['draw'] = dict(team=team, placed=placed, discarded=discarded, revision=revision)


def redraw(side, opening, indices):
    returned = []
    for i in sorted(indices):
        returned.append(opening[i])
        opening[i] = side['deck'].pop()
    if returned:
        side['deck'].extend(returned)
        RNG.shuffle(side['deck'])


def confirm_opening(match, indices):
    field = 'market' if match['rules'] == MARKET_RULES else 'hand'
    player, ai = (match['sides'][team] for team in ('player', 'ai'))
    opening = player[field]
    if (not isinstance(indices, list) or
            any(type(i) is not int or not 0 <= i < len(opening) for i in indices) or
            len(set(indices)) != len(indices)):
        raise ValueError('请选择要重抽的起手牌。')
    redraw(player, opening, indices)
    redraw(ai, ai[field], [i for i, key in enumerate(ai[field]) if CATALOG[key]['price'] > 3])
    if indices:
        note(match, f'你重抽了 {len(indices)} 张起手牌。')
    start_turn(match, match['first'])


def label(team):
    return '你' if team == 'player' else '人机'


def other(team):
    return 'ai' if team == 'player' else 'player'


def followers(side):
    return [unit for unit in side['board'] if unit.get('kind') != 'amulet']


def targets(match, team, skill, card=None):
    allies = followers(match['sides'][team])
    foes = followers(match['sides'][other(team)])
    if skill == 'buff':
        return [u['id'] for u in allies]
    if skill in ('weak', 'silence'):
        return [u['id'] for u in foes]
    if skill in DAMAGE_SKILLS:
        return [u['id'] for u in foes] + ['leader']
    if skill == 'scripted':
        shape = next((rule['target'] for rule in card['rules'] if rule['target'] in TARGETED), '')
        if shape:
            units = allies if shape == 'ally' else foes
            choices = [u['id'] for u in units] + (['leader'] if shape == 'foe' else [])
            if choices or card['kind'] == 'tactic':
                return choices
    return [None]


def attack_targets(match, team, unit):
    if unit.get('kind') == 'amulet':
        return []
    enemies = followers(match['sides'][other(team)])
    guards = [u['id'] for u in enemies if has_trait(u, 'guard')]
    if guards:
        return guards
    return [u['id'] for u in enemies] + ([] if unit['fresh'] and not has_trait(unit, 'storm') else ['leader'])


def has_trait(unit, trait):
    return trait == unit.get('skill') or trait in unit.get('traits', [])


def unit_max_hp(unit):
    if 'max_hp' in unit:
        return unit['max_hp']
    base = CATALOG[unit['card']]['hp'] + {'evolve': 2, 'super': 3}.get(unit.get('evolution'), 0)
    return max(base, unit['hp'])


def increase(unit, attack, health):
    unit['max_hp'] = unit_max_hp(unit) + health
    unit['attack'] += attack
    unit['hp'] += health


def protected_in_turn(match, side, unit):
    active = 'ai' if match['phase'] == 'opponent' else 'player'
    return unit['evolution'] == 'super' and side is match['sides'][active]


def unit_name(unit):
    return '主战者' if unit == 'leader' else CATALOG[unit['card']]['name']


def show_impact(match, side, target, before, source, reason, dealt, blocked=False):
    if match.get('_analysis'):
        return
    owner = 'player' if side is match['sides']['player'] else 'ai'
    hp = max(0, side['hp'] if target == 'leader' else target['hp'])
    verb = {'attack':'攻击','counter':'反伤','effect':'效果','super':'超进化',
            'lethal':'毁灭','destroy':'破坏'}[reason]
    name = unit_name(target)
    detail = ('伤害被抵消' if blocked else verb if reason in ('lethal','destroy') else f'{dealt} 点伤害')
    caption = f'{source} · {verb}「{name}」 · {detail}（{before} → {hp}）'
    if hp==0 and target!='leader':
        caption += ' · 退场'
    note(match,caption)
    event=match.get('event')
    if event is None:
        event=match['event']=dict(kind='effect',team=other(owner),caption=caption)
    event.setdefault('impacts',[]).append(dict(team=owner,target='leader' if target=='leader' else target['id'],
          before=before,hp=hp,amount=dealt,blocked=blocked,title=name,caption=caption))


def strike(match, side, target, amount, source, reason):
    subject = side if target == 'leader' else target
    before = max(0,subject['hp'])
    if not amount:
        return 0
    prevented = 0
    if target == 'leader':
        prevented = min(amount, side['shield'])
        side['shield'] -= prevented
    elif protected_in_turn(match,side,target):
        prevented = amount
    elif target.get('barrier'):
        target['barrier'] = False
        prevented = amount
    dealt = amount - prevented
    subject['hp'] = max(0, before - dealt)
    show_impact(match,side,target,before,source,reason,before-subject['hp'],prevented==amount)
    return dealt


def destroy_unit(match, side, unit, source, reason):
    if unit['hp']<=0 or protected_in_turn(match,side,unit):
        return
    before=unit['hp']
    unit['hp']=0
    show_impact(match,side,unit,before,source,reason,0)


def public_targets(match, team, side):
    return [{"id":unit['id'], "targets":attack_targets(match,team,unit)}
            for unit in side['board'] if unit['ready']]


def settle_depleted_leaders(match):
    losers = [team for team, side in match['sides'].items() if side['hp'] <= 0]
    if not losers:
        return False
    simultaneous = len(losers) == 2
    match.update(phase='result', result='draw' if simultaneous else other(losers[0]),
                 result_reason='simultaneous_leaders' if simultaneous else 'leader_depleted')
    return True


def remove_defeated(match):
    while True:
        sides = match['sides']
        if not match['result']:
            settle_depleted_leaders(match)
        fallen = []
        for team, side in sides.items():
            dead = [u for u in side['board'] if u['hp'] <= 0]
            if dead:
                cards = [u['card'] for u in dead]
                add_to_graveyard(side, cards)
                fallen_units = [u for u in dead if u.get('kind') != 'amulet']
                side.setdefault('fallen', []).extend(u['card'] for u in fallen_units)
                side['board'] = [u for u in side['board'] if u['hp'] > 0]
                fallen.extend((team, unit) for unit in fallen_units)
        if not fallen or match['result']:
            break
        for team, unit in fallen:
            resolve_rules(match, team, CATALOG[unit['card']], 'death', unit)
            signal_board(match, team, 'loss')


def purchase_options(side):
    if len(side['hand']) >= HAND_LIMIT:
        return []
    return [index for index, key in enumerate(side['market']) if CATALOG[key]['price'] <= side['pp']]


def purchase(match, team, index):
    if match['rules'] != MARKET_RULES:
        raise ValueError('本局从牌库抽牌，只在打出手牌时消耗 PP。')
    side = match['sides'][team]
    if type(index) is not int or index not in purchase_options(side):
        raise ValueError('无法买入，请核对待买牌、剩余 PP 和手牌空位。')
    key = side['market'].pop(index)
    card = CATALOG[key]
    side['pp'] -= card['price']
    side['hand'].append(key)
    # A bought card enters its owner's hand face down to the other player.
    caption = label(team) + f"花费 {card['price']} PP 买入" + (f"「{card['name']}」。" if team == 'player' else '一张牌。')
    note(match, caption)
    match['event'] = dict(kind='buy', team=team, caption=caption)


def play_options(match, team, key):
    side = match['sides'][team]
    card = CATALOG[key]
    if card['kind'] in ('unit', 'amulet') and len(side['board']) >= BOARD_LIMIT:
        return []
    if card['kind'] == 'amulet' and match['rules'] != HAND_RULES:
        return []
    if match['rules'] != MARKET_RULES and side['pp'] < card['price']:
        return []
    options = targets(match, team, card['skill'], card)
    return options or ([None] if card['kind'] == 'unit' else [])


def validate_play(match, team, index, target):
    side = match['sides'][team]
    if type(index) is not int or not 0 <= index < len(side['hand']):
        raise ValueError('请选择手里的一张牌。')
    key = side['hand'][index]
    if target not in play_options(match, team, key):
        raise ValueError('当前无法出牌，请核对场上空位和卡牌目标。' if match['rules'] == MARKET_RULES
                         else '请核对剩余 PP、场上空位和卡牌目标。')
    return key


def guards(side):
    return [unit for unit in side['board'] if has_trait(unit, 'guard')]


def scribes(side):
    return [unit for unit in side['board'] if unit['skill'] == 'scribe']


def damage_value(side, card):
    skill = card['skill']
    linked = (skill == 'combo_damage' and side.get('played_count', 0) >= 2 or
              skill == 'ink_damage' and bool(scribes(side)))
    return card['power'] + (2 if linked else 0)


def revival_index(fallen, limit):
    return next((i for i in reversed(range(len(fallen)))
                 if CATALOG[fallen[i]]['kind'] == 'unit' and CATALOG[fallen[i]]['price'] <= limit), None)


def revival_hint(side, card):
    # Mirror sequential revivals on copies. Legacy tactics already count in the graveyard.
    fallen = list(side.get('fallen', []))
    remaining = len(side['graveyard'])
    slots = BOARD_LIMIT - len(side['board'])
    for rule in card['rules']:
        if rule['event'] != 'play' or rule['action'] != 'revive':
            continue
        index = revival_index(fallen, rule['amount'])
        if rule['condition'] == 'ashes':
            if remaining < 3:
                return f'追加召回未满足 · 判定时墓场 {remaining}/3 张'
            if slots <= 0:
                return '追加召回 · 场上无空位'
            if index is None:
                return f"追加召回 · 无可召回的 {rule['amount']} PP 及以下随从"
            return f'追加召回已满足 · 判定时墓场 {remaining}/3 张'
        if rule['condition'] == 'always' and index is not None and slots > 0:
            fallen.pop(index)
            remaining -= 1
            slots -= 1
    return ''


def play_context(side, card, *, foe=None, in_hand=True, rules=HAND_RULES):
    skill = card['skill']
    if skill == 'combo_damage':
        count = min(2, side.get('played_count', 0))
        return f"已出 {count}/2 张 · 本次 {damage_value(side, card)} 点伤害"
    if skill == 'guard_rally':
        return f"已有 {len(guards(side))} 名护卫可获强化"
    if skill == 'ink_damage':
        return f"学徒 {len(scribes(side))} 名在场 · 本次 {damage_value(side, card)} 点伤害"

    conditions = dict.fromkeys(rule['condition'] for rule in card.get('rules', ())
                               if rule['event'] == 'play' and rule['condition'] != 'always')
    if not conditions or foe is None:
        return ''
    # Resolve conditions using the state after this card enters play, before its effects.
    projected = dict(side, hand=side['hand'][:-1] if in_hand else side['hand'])
    source = None
    if card['kind'] == 'unit':
        source = dict(card, max_hp=card['hp'], evolution='')
        projected['board'] = [*side['board'], source]
    elif rules != HAND_RULES:
        projected['graveyard'] = [*side['graveyard'], card['id']]
    if 'ashes' in conditions and (hint := revival_hint(projected, card)):
        return hint
    return '\n'.join(f"{'当前已满足' if condition_met(cond, projected, foe, source) else '当前未满足'}"
                     f" · {CONDITIONS[cond].removesuffix('时')}" for cond in conditions)


def register_synergy(match, team, summary):
    note(match, label(team) + '触发联动 · ' + summary)
    event = match.get('event')
    if event is None:
        event = match['event'] = dict(kind='effect', team=team, caption=summary)
    event['synergies'] = event.get('synergies', []) + [summary]


def summon(match, team, key, *, from_hand=False):
    side = match['sides'][team]
    card = CATALOG[key]
    if len(side['board']) >= BOARD_LIMIT or (card['kind'] != 'unit' and not (from_hand and card['kind'] == 'amulet')):
        return None
    match['next_unit'] += 1
    unit = dict(id=str(match['next_unit']), card=key, skill=card['skill'],
                attack=card['attack'], hp=card['hp'], max_hp=card['hp'], fresh=True,
                attacked=False, evolution='', ready=False, traits=list(card.get('traits', [])))
    unit['ready'] = has_trait(unit, 'rush') or has_trait(unit, 'storm')
    unit['barrier'] = has_trait(unit, 'barrier')
    if card['kind'] == 'amulet':
        unit.update(kind='amulet', countdown=card['countdown'], hp=1, max_hp=1)
    side['board'].append(unit)
    return unit


def condition_met(condition, side, foe, source):
    if condition == 'injured':
        return source is not None and source['hp'] < unit_max_hp(source)
    if condition == 'evolved':
        return source is not None and bool(source['evolution'])
    return {
        'always': True, 'chain': side.get('played_count', 0) >= 2,
        'spellcast': side.get('spell_count', 0) > 0, 'crowd': len(followers(side)) >= 3,
        'outnumbered': len(followers(side)) < len(followers(foe)), 'wounded': side['hp'] <= 10,
        'empty': not any(u is not source for u in followers(side)), 'ramp': side['max_pp'] >= 7,
        'ashes': len(side['graveyard']) >= 3, 'shielded': side['shield'] > 0,
        'guarded': bool(guards(side)), 'few': len(side['hand']) <= 3, 'behind': side['hp'] < foe['hp'],
        'flood': len(followers(foe)) >= 3,
    }[condition]


def effect_targets(side, foe, selector, source, target):
    allies = [u for u in followers(side) if u['hp'] > 0]
    enemies = [u for u in followers(foe) if u['hp'] > 0]
    if selector in TARGETED:
        if target == 'leader':
            return [(foe, 'leader')]
        board, owner = (allies, side) if selector == 'ally' else (enemies, foe)
        return [(owner, unit) for unit in board if unit['id'] == target]
    if selector in ('leader', 'face'):
        return [(side if selector == 'leader' else foe, 'leader')]
    if selector == 'self':
        return [(side, source)] if source and source['hp'] > 0 else []
    if selector in ('allies', 'others', 'guards', 'enemies'):
        owner, board = (foe, enemies) if selector == 'enemies' else (side, allies)
        return [(owner, u) for u in board if
                (selector != 'others' or u is not source) and (selector != 'guards' or has_trait(u, 'guard'))]
    board, owner = (enemies, foe) if selector in ('weak_enemy', 'strong_enemy', 'left_enemy') else (allies, side)
    if not board:
        return []
    if selector in ('weak_ally', 'weak_enemy'):
        chosen = min(board, key=lambda u: (u['hp'], -u['attack']))
    elif selector == 'strong_enemy':
        chosen = max(board, key=lambda u: (u['attack'], u['hp']))
    else:
        chosen = board[-1] if selector == 'rear_ally' else board[0]
    return [(owner, chosen)]


def resolve_rules(match, team, card, event, source=None, target=None):
    if source and source.get('skill') != 'scripted':
        return
    side, foe = match['sides'][team], match['sides'][other(team)]
    for rule in card.get('rules', []):
        if match['result']:
            return
        condition = rule['condition']
        if rule['event'] != event or not condition_met(condition, side, foe, source):
            continue
        selector, action, amount = rule['target'], rule['action'], rule['amount']
        visible = not match.get('_analysis') and (event != 'play' or condition != 'always' or
                                                  action in ('ramp', 'revive', 'ready'))
        before = effect_snapshot(side, foe) if visible else None
        if selector == 'our':
            if action == 'draw':
                draw(match, team, amount)
            elif action == 'pp':
                cap = max(MAX_PP, side['pp']) if match['rules'] == HAND_RULES else MAX_PP
                side['pp'] = min(cap, side['pp'] + amount)
            elif action == 'ramp':
                gain = min(MAX_PP - side['max_pp'], amount)
                side['ramp'] = side.get('ramp', 0) + gain
                side['max_pp'] += gain
            elif action == 'recruit':
                for _ in range(amount):
                    summoned = summon(match, team, TOKEN)
                    if summoned is None:
                        break
                    signal_board(match, team, 'ally', summoned)
            elif action == 'revive' and len(side['board']) < BOARD_LIMIT:
                fallen = side.get('fallen', [])
                index = revival_index(fallen, amount)
                if index is not None:
                    key = fallen.pop(index)
                    side['graveyard'].remove(key)
                    visible_graves = side.get('public_graveyard', [])
                    if key in visible_graves:
                        visible_graves.remove(key)
                    revived = summon(match, team, key)
                    signal_board(match, team, 'ally', revived)
            log_resolution(match, team, side, foe, card, rule, before)
            continue
        for owner, unit in effect_targets(side, foe, selector, source, target):
            if unit == 'leader':
                if action == 'damage':
                    strike(match,owner,unit,amount,card['name'],'effect')
                elif action == 'heal':
                    owner['hp'] = min(LEADER_HP, owner['hp'] + amount)
                elif action == 'shield':
                    owner['shield'] = min(LEADER_HP, owner['shield'] + amount)
                continue
            if action == 'damage':
                strike(match,owner,unit,amount,card['name'],'effect')
            elif action == 'destroy' and unit['hp'] <= amount:
                destroy_unit(match,owner,unit,card['name'],'destroy')
            elif action == 'heal':
                unit['hp'] = min(unit_max_hp(unit), unit['hp'] + amount)
            elif action == 'buff':
                increase(unit, amount, amount)
            elif action == 'attack':
                unit['attack'] += amount
            elif action == 'barrier':
                unit['barrier'] = True
            elif action == 'stun':
                unit['stunned'] = True
            elif action == 'guard' and not has_trait(unit, 'guard'):
                unit.setdefault('traits', []).append('guard')
            elif action == 'remove_guard':
                unit['traits'] = [trait for trait in unit.get('traits', []) if trait != 'guard']
                if unit['skill'] == 'guard':
                    unit['skill'] = ''
            elif action == 'ready' and not unit.get('stunned_this_turn'):
                unit.update(ready=True, attacked=False)
            elif action == 'swap':
                unit['max_hp'] = max(unit_max_hp(unit), unit['attack'])
                unit['attack'], unit['hp'] = unit['hp'], unit['attack']
        log_resolution(match, team, side, foe, card, rule, before)
        if action == 'damage' and settle_depleted_leaders(match):
            return


def effect_snapshot(side, foe):
    return tuple((seat['hp'], seat['shield'], seat['pp'], seat['max_pp'], len(seat['deck']),
                  tuple((u['id'], u['skill'], u['attack'], u['hp'], u['ready'], u.get('barrier'),
                         u.get('stunned'), tuple(u.get('traits', ()))) for u in seat['board']))
                 for seat in (side, foe))


def log_resolution(match, team, side, foe, card, rule, before):
    if before is not None and before != effect_snapshot(side, foe):
        event, condition, action = rule['event'], rule['condition'], rule['action']
        label = '退场' if event == 'death' else '发动效果'
        if event == 'play':
            label = (CONDITIONS[condition].removesuffix('时') if condition != 'always' else
                     {'ramp': '提高 PP 上限', 'revive': '从墓场召回随从', 'ready': '使随从可再攻击'}[action])
        register_synergy(match, team, f"{card['name']} · {label}")


def signal_board(match, team, event, excluded=None):
    for unit in tuple(match['sides'][team]['board']):
        if unit is not excluded and unit['hp'] > 0:
            resolve_rules(match, team, CATALOG[unit['card']], event, unit)


def charge_scribes(match, team, side):
    for unit in scribes(side):
        required = CATALOG[unit['card']]['power']
        unit['charge'] = unit.get('charge', 0) + 1
        if unit['charge'] >= required:
            unit['charge'] = 0
            draw(match, team)
            register_synergy(match, team, '蓄符 · 抄符学徒抽 1 张')
            if match['result']:
                break


def play(match, team, index, target):
    side, enemy = (match['sides'][key] for key in (team, other(team)))
    key = validate_play(match, team, index, target)
    card = CATALOG[key]
    kind, skill, power = card['kind'], card['skill'], card['power']
    side['hand'].pop(index)
    cost = ''
    if match['rules'] != MARKET_RULES:
        side['pp'] -= card['price']
        if match['rules'] == HAND_RULES and side['pp'] == 0:
            side.pop('bonus_previous_turn', None)
        cost = f"花费 {card['price']} PP "
    note(match, label(team) + cost + '打出「' + card['name'] + '」。')
    match['event'] = dict(kind='play', team=team, card=key, target=target, caption=match['log'][-1])
    unit = None
    if kind in ('unit', 'amulet'):
        unit = summon(match, team, key, from_hand=True)
        match['event']['unit'] = unit['id']
    elif match['rules'] != HAND_RULES:
        add_to_graveyard(side, [key])
    if skill == 'draw':
        draw(match, team, power)
    elif skill == 'heal':
        side['hp'] = min(LEADER_HP, side['hp'] + power)
    elif skill == 'ward':
        side['shield'] = min(LEADER_HP, side['shield'] + power)
    elif skill == 'reinforce':
        for u in followers(side)[:-1]:
            u['attack'] += power
    elif skill == 'guard_rally':
        allies = guards(side)
        for ally in allies:
            increase(ally, power, power)
        if allies:
            register_synergy(match, team, f'守线 · {len(allies)} 名护卫各 +{power}/+{power}')
    elif skill in DAMAGE_SKILLS:
        damage = damage_value(side, card)
        defender = target if target == 'leader' else next(u for u in enemy['board'] if u['id'] == target)
        strike(match,enemy,defender,damage,card['name'],'effect')
        if damage != power:
            mode = '连刺' if skill == 'combo_damage' else '墨阵'
            register_synergy(match, team, f'{mode} · {power} → {damage} 点伤害')
    elif skill == 'buff':
        increase(next(u for u in side['board'] if u['id'] == target), power, power)
    elif skill in ('weak', 'silence'):
        unit = next(u for u in enemy['board'] if u['id'] == target)
        if skill == 'weak':
            unit['attack'] = max(0, unit['attack'] - power)
        else:
            spec = CATALOG[unit['card']]
            bonus = {'evolve': 2, 'super': 3}.get(unit['evolution'], 0)
            unit.update(skill='', attack=min(unit['attack'], spec['attack'] + bonus),
                        hp=min(unit['hp'], spec['hp'] + bonus), traits=[], barrier=False, max_hp=spec['hp']+bonus)
    elif skill == 'scripted':
        resolve_rules(match, team, card, 'play', unit, target)
    if kind == 'tactic' and match['rules'] == HAND_RULES:
        add_to_graveyard(side, [key])
    side['played_count'] = side.get('played_count', 0) + 1
    remove_defeated(match)
    if match['result']:
        return
    if kind == 'tactic':
        charge_scribes(match, team, side)
        side['spell_count'] = side.get('spell_count', 0) + 1
        signal_board(match, team, 'spell')
    elif kind == 'unit':
        signal_board(match, team, 'ally', unit)
    remove_defeated(match)


def attack(match, team, origin, target):
    side, enemy = (match['sides'][key] for key in (team, other(team)))
    unit = next((u for u in side['board'] if u['id'] == origin), None)
    if not unit or not unit['ready'] or target not in attack_targets(match, team, unit):
        raise ValueError('该随从暂时不能攻击这个目标。')
    unit.update(ready=False, attacked=True)
    defender = target if target == 'leader' else next(u for u in enemy['board'] if u['id'] == target)
    attacker_name, defender_name = unit_name(unit), unit_name(defender)
    note(match, attacker_name + '攻击' + defender_name + '。')
    match['event'] = dict(kind='attack',team=team,card=unit['card'],unit=origin,
                          target=target,caption=match['log'][-1])
    resolve_rules(match,team,CATALOG[unit['card']],'attack',unit,target)
    if not match['result'] and unit['hp']>0 and (target=='leader' or defender['hp']>0):
        damage = strike(match,enemy,defender,unit['attack'],attacker_name,'attack')
        if damage and has_trait(unit,'drain'):
            side['hp'] = min(LEADER_HP,side['hp']+damage)
        if target!='leader':
            strike(match,side,unit,defender['attack'],defender_name,'counter')
            if has_trait(unit,'lethal'):
                destroy_unit(match,enemy,defender,attacker_name,'lethal')
            if has_trait(defender,'lethal'):
                destroy_unit(match,side,unit,defender_name,'lethal')
    if not match['result'] and target!='leader' and unit['evolution']=='super' and defender['hp']<=0:
        strike(match,enemy,'leader',1,attacker_name,'super')
    remove_defeated(match)


def tick_amulets(match, team, side):
    for amulet in tuple(side['board']):
        if amulet.get('kind') != 'amulet' or match['result']:
            continue
        amulet['countdown'] -= 1
        name = CATALOG[amulet['card']]['name']
        if amulet['countdown'] > 0:
            note(match, f"{label(team)}的「{name}」倒计时剩余 {amulet['countdown']}。")
            continue
        side['board'].remove(amulet)
        add_to_graveyard(side, [amulet['card']])
        note(match, f"{label(team)}的「{name}」倒计时归零，退场并尝试抽 1 张牌。")
        draw(match, team)


def start_turn(match, team, closing_event=None):
    side = match['sides'][team]
    side['turns'] += 1
    side['max_pp'] = min(MAX_PP, side['turns'] + side.get('ramp', 0))
    side['pp'] = side['max_pp']
    side['evolved_this_turn'] = False
    side['played_count'] = 0
    side['spell_count'] = 0
    for u in side['board']:
        if u.get('kind') == 'amulet':
            continue
        stunned = u.pop('stunned', False)
        u.update(fresh=False, ready=not stunned, attacked=False, stunned_this_turn=stunned)
    evo_turn = 5 - (team != match['first'])
    match.update(phase='battle' if team == 'player' else 'opponent', event=closing_event, turn=side['turns'],
                 seconds=75 if side['turns'] >= evo_turn else 60)
    note(match, f"第 {match['turn']} 回合 · {'轮到你' if team == 'player' else '对手行动'}。")
    hand_count = len(side['hand'])
    draw(match, team)
    if match['rules'] == HAND_RULES and len(side['hand']) > hand_count:
        note(match, label(team) + '抽取了 1 张牌。')
    if match['rules'] == HAND_RULES:
        tick_amulets(match, team, side)
    signal_board(match, team, 'start')
    remove_defeated(match)


def end_turn(match, team):
    match['event'] = None
    if bonus_cancel_available(match, team):
        restore_bonus(match['sides'][team])
    signal_board(match, team, 'end')
    remove_defeated(match)
    if not match['result']:
        start_turn(match, other(team), match['event'])


def forfeit(match, team):
    caption = label(team) + '弃权。'
    match.update(phase='result', result=other(team), result_reason='concede',
                 event=dict(kind='forfeit', team=team, caption=caption))
    note(match, caption)


def bonus_available(match, team):
    side = match['sides'][team]
    used = side['bonus_used_turn']
    room = match['rules'] == HAND_RULES or side['pp'] < MAX_PP
    return team != match['first'] and room and (not used or used < 6 <= side['turns'])


def bonus_pp(match, team):
    if not bonus_available(match, team):
        raise ValueError('当前无法使用额外 PP。')
    side = match['sides'][team]
    if match['rules'] == HAND_RULES:
        side['bonus_previous_turn'] = side['bonus_used_turn']
    side['pp'] += 1
    side['bonus_used_turn'] = side['turns']
    note(match, label(team) + '获得本回合额外 1 PP。')
    match['event'] = dict(kind='bonus', team=team, caption=match['log'][-1])


def bonus_cancel_available(match, team):
    side = match['sides'][team]
    return (match['rules'] == HAND_RULES and side['pp'] > 0 and side['bonus_used_turn'] == side['turns']
            and 'bonus_previous_turn' in side)


def restore_bonus(side):
    side['pp'] -= 1
    side['bonus_used_turn'] = side.pop('bonus_previous_turn')


def cancel_bonus(match, team):
    if not bonus_cancel_available(match, team):
        raise ValueError('额外 PP 已经用完。')
    restore_bonus(match['sides'][team])
    note(match, label(team) + '收回本回合尚未花费的额外 PP。')
    match['event'] = dict(kind='bonus', team=team, caption=match['log'][-1])


def evolution_targets(match, team, super_evolution):
    side = match['sides'][team]
    threshold = (7 if super_evolution else 5) - (team != match['first'])
    points = side['sep' if super_evolution else 'ep']
    if not points or side['turns'] < threshold or side['evolved_this_turn']:
        return []
    return [u['id'] for u in followers(side) if not u['evolution']]


def evolve(match, team, unit_id, super_evolution):
    if unit_id not in evolution_targets(match, team, super_evolution):
        raise ValueError('当前不能强化这个随从。')
    side = match['sides'][team]
    unit = next(u for u in side['board'] if u['id'] == unit_id)
    bonus = 3 if super_evolution else 2
    increase(unit, bonus, bonus)
    unit['evolution'] = 'super' if super_evolution else 'evolve'
    if not unit['attacked'] and not unit.get('stunned_this_turn'):
        unit['ready'] = True
    side['sep' if super_evolution else 'ep'] -= 1
    side['evolved_this_turn'] = True
    note(match, label(team) + '使「' + CATALOG[unit['card']]['name'] + '」' +
         ('超进化。' if super_evolution else '进化。'))
    match['event'] = dict(kind='evolve', team=team, card=unit['card'], unit=unit_id,
                          caption=match['log'][-1])
    resolve_rules(match, team, CATALOG[unit['card']], 'evolve', unit)
    remove_defeated(match)


def ai_step(match):
    """Execute one move from the turn search on the authoritative battle state."""
    from card_duel_ai import apply_move, choose
    apply_move(match, 'ai', choose(match))
