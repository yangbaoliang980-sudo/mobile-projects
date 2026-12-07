"""Data schema and player-facing wording for the duel expansion."""

EVENTS = {
    'play': '打出时', 'start': '己方回合开始时', 'end': '己方回合结束时',
    'attack': '攻击时（伤害结算前）', 'death': '退场时', 'spell': '每当己方打出战术后',
    'ally': '每当另一名己方随从上场后', 'evolve': '进化或超进化时',
    'loss': '每当另一名己方随从退场后',
}
TARGETS = {
    'foe': '选中的敌方随从或主战者', 'enemy': '选中的敌方随从', 'ally': '选中的己方随从',
    'self': '自身', 'allies': '所有己方随从', 'others': '其他己方随从',
    'enemies': '所有敌方随从', 'weak_ally': '生命最低的己方随从',
    'weak_enemy': '生命最低的敌方随从', 'strong_enemy': '攻击最高的敌方随从',
    'rear_ally': '最右边的己方随从', 'left_enemy': '最左边的敌方随从',
    'face': '敌方主战者', 'leader': '己方主战者', 'guards': '所有己方护卫', 'our': '己方',
}
CONDITIONS = {
    'always': '', 'chain': '本回合已打出至少两张其他牌时',
    'spellcast': '本回合已打出过战术时', 'crowd': '己方场上有至少三名随从时',
    'outnumbered': '敌方场上随从更多时', 'wounded': '己方主战者生命不高于 10 时',
    'empty': '己方场上没有随从时', 'ramp': '己方 PP 上限至少为 7 时',
    'ashes': '己方墓场至少有三张牌时', 'shielded': '己方主战者有护盾时',
    'guarded': '己方场上有护卫时', 'few': '己方手牌不超过三张时',
    'behind': '己方主战者生命低于对手时', 'injured': '自身受伤时',
    'evolved': '自身已进化时', 'flood': '敌方场上有至少三名随从时',
}
TRAITS = {
    'guard': '护卫（拦截敌方随从的攻击）',
    'rush': '突进（上场即可攻击敌方随从）',
    'storm': '疾驰（上场即可攻击随从或主战者）',
    'drain': '汲取（攻击造成的伤害回复主战者）',
    'lethal': '必杀（随从交战时使对手退场，伤害为 0 时也生效）',
    'barrier': '屏障（抵消下一次伤害）',
}
TARGETED = {'foe', 'enemy', 'ally'}
SIDE_ACTIONS = {'draw', 'pp', 'ramp', 'revive', 'recruit'}
UNIT_ACTIONS = {'attack', 'buff', 'barrier', 'stun', 'destroy', 'guard', 'ready', 'swap', 'remove_guard'}
ACTIONS = SIDE_ACTIONS | UNIT_ACTIONS | {'damage', 'heal', 'shield'}


def parse_script(raw, is_unit):
    rules = []
    for segment in raw.split(';'):
        event, target, action, amount, *conditions = segment.split(':')
        amount = int(amount)
        condition = conditions[0] if conditions else 'always'
        if (event not in EVENTS or target not in TARGETS or action not in ACTIONS or
                condition not in CONDITIONS or len(conditions) > 1 or not 1 <= amount <= 12 or
                (not is_unit and (event != 'play' or target == 'self' or condition in ('injured', 'evolved'))) or
                (event != 'play' and target in TARGETED) or (action in SIDE_ACTIONS) != (target == 'our') or
                (action in UNIT_ACTIONS and target in ('leader', 'face', 'foe')) or
                (action == 'shield' and target != 'leader')):
            raise ValueError(f'卡牌对决规则无效：{segment}')
        rules.append(dict(event=event, target=target, action=action, amount=amount, condition=condition))
    if len({rule['target'] for rule in rules if rule['target'] in TARGETED}) > 1:
        raise ValueError('一张牌只能使用一种手动选目标的范围。')
    return rules


def rule_text(rule):
    amount, action = rule['amount'], rule['action']
    target = TARGETS[rule['target']]
    effects = {
        'draw': f'抽 {amount} 张牌', 'pp': f'本回合回复 {amount} PP（至多 10）',
        'ramp': f'提高 {amount} 点 PP 上限（至多 10）',
        'recruit': f'召唤 {amount} 名 1/1 纸偶',
        'revive': f'从墓场召回最近退场且费用不超过 {amount} PP 的一名随从',
        'damage': f'对{target}造成 {amount} 点伤害',
        'heal': f'为{target}恢复 {amount} 点生命',
        'attack': f'使{target}获得 +{amount} 攻击',
        'buff': f'使{target}获得 +{amount}/+{amount}',
        'shield': f'为{target}增加 {amount} 点护盾',
        'barrier': f'使{target}获得一次抵消伤害的屏障',
        'stun': f'使{target}下个己方回合无法攻击',
        'destroy': f'{target}的生命不超过 {amount} 时，使其退场',
        'guard': f'使{target}获得护卫',
        'ready': f'使{target}能再攻击一次',
        'swap': f'交换{target}的当前攻击和生命',
        'remove_guard': f'移除{target}的护卫',
    }
    condition = CONDITIONS[rule['condition']]
    return EVENTS[rule['event']] + '，' + ((condition + '，') if condition else '') + effects[action] + '。'


def compile_expansion(data, existing):
    cards = {}
    unique = set()
    for group in data:
        for key, name, category, price, attack, hp, tags, script in group['cards']:
            if (key in existing or key in cards or name in {card['name'] for card in cards.values()} or
                    category not in ('名词', '动词', '形容词', '短句', '语法') or
                    any(type(value) is not int for value in (price, attack, hp)) or
                    not 1 <= price <= 10 or not 0 <= attack <= 20 or not 0 <= hp <= 20 or not hp and (attack or tags)):
                raise ValueError(f'卡牌定义无效：{name}')
            traits = tags.split(',') if tags else []
            if set(traits) - TRAITS.keys():
                raise ValueError(f'卡牌特性无效：{name}')
            rules = parse_script(script, hp > 0)
            signature = tuple(sorted((r['event'], r['target'], r['action'], r['condition']) for r in rules))
            if signature in unique:
                raise ValueError(f'重复的效果组合：{name}')
            unique.add(signature)
            desc = (' · '.join(TRAITS[tag] for tag in traits) + '。') if traits else ''
            desc += ''.join(rule_text(rule) for rule in rules)
            cards[key] = dict(id=key, name=name, category=category, price=price, attack=attack, hp=hp,
                              skill='scripted', power=0, description=desc, kind='unit' if hp else 'tactic',
                              traits=traits, theme=group['name'], rules=rules)
    if len(cards) != 200:
        raise ValueError(f'扩展应有 200 个不同效果，实际读取 {len(cards)}。')
    return cards
