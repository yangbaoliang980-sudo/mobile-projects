"""Windows 月庭对决回归。python autoplay.py <Player/Backend>
仅读取指定的可信游戏代码和牌库，使用临时存档。真实 dispatch、AI 和战斗结算，
模拟词卡、评分凭据与玩家操作，不调用 Anki 或 Unity，不接触用户资料。
"""
import json
import random
import sys
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch
from uuid import UUID

sys.dont_write_bytecode = True
if len(sys.argv) != 2:
    raise SystemExit("python autoplay.py <Player/Backend>")
backend = Path(sys.argv[1]).resolve(strict=True)
sys.path.insert(0, str(backend))
import card_duel as game
import card_duel_study as study


def check(value, label):
    if not value:
        raise AssertionError(label)


def choose(view, rush):
    """两种基于可见信息的固定策略：快攻优先打主战者，控场优先清随从。"""
    sides = view['match']['sides']
    player = sides['player']
    friends = {unit['id']: unit for unit in player['board']}
    enemies = {unit['id']: unit for unit in sides['ai']['board']}

    def target_score(target):
        if target == 'leader':
            return 100 if rush else -1
        unit = enemies.get(target) or friends.get(target) or {}
        return unit.get('attack', 0)

    if view['bonusAvailable']:
        return 'bonus', {}
    options = [(i, max(targets, key=target_score), game.CATALOG[player['hand'][i]])
               for i, targets in enumerate(view['legalPlay']) if targets]
    if options:
        index, target, _ = max(options, key=lambda x: (
            x[1] == 'leader' if rush else x[1] in enemies,
            x[2]['price'], x[2]['attack']))
        return 'play', dict(index=index, target=target)
    for field, action in [('legalSuperEvolution', 'super'), ('legalEvolution', 'evolve')]:
        if view[field]:
            unit = max(view[field], key=lambda uid: (not friends[uid]['attacked'], friends[uid]['attack']))
            return action, dict(unit=unit)
    attacks = [(row['id'], target) for row in view['legalAttack'] for target in row['targets']]
    if attacks:
        unit, target = max(attacks, key=lambda x: (target_score(x[1]), friends[x[0]]['attack']))
        return 'attack', dict(unit=unit, target=target)
    return 'end', {}


def duel(root, deck, opponent, seed, rush):
    counts = Counter()
    calls = Counter()
    source = dict(file='synthetic-demo', demo=True)

    def native(op, **kw):
        calls[op] += 1
        if op == 'duelPool':
            card_id = 10000 + calls[op]
            return dict(scope='b' * 64, card=dict(id=card_id, token=str(card_id), summary='模拟词卡'))
        if op == 'back':
            return dict(back_display='模拟答案')
        if op == 'rate':
            path = Path(kw['proof'])
            check(path.parent == root / 'card-duel' and not path.exists(), '凭据路径或重复写入')
            receipt = [1800000000000 + calls[op], int(kw['token']), kw['rating']]
            path.write_text(json.dumps(dict(review=receipt)), encoding='utf-8')
            return {}
        if op == 'releaseReview':
            return {}
        raise AssertionError(op)

    def send(action, **kw):
        counts[action] += 1
        return study.dispatch(root, dict(action=action, **kw), native, {}, source, [])

    view = send('prepare', deck=deck, opponent=opponent)
    match = view['match']
    player = match['sides']['player']
    check(match['rules'] == game.HAND_RULES and len(player['hand']) == 4 and not player['market'], '新局起手错误')
    indices = [i for i, key in enumerate(player['hand']) if game.CATALOG[key]['price'] > 3]
    view = send('opening', revision=match['revision'], indices=indices)
    for _ in range(800):
        match = view['match']
        phase = match['phase']
        if phase == 'result':
            break
        rev = match['revision']
        if phase == 'opponent':
            view = send('opponentStep', revision=rev)
            continue
        check(phase == 'battle', '未知对局阶段')
        action, body = choose(view, rush)
        view = send(action, revision=rev, **body)
        if action != 'play':
            continue
        check(view['match'] == match, '翻面前提前扣费或改变对局')
        request = view['purchase']['id']
        if not counts['cancel']:
            send('flip', request=request, swipe=1)
            send('undoFlip', request=request)
            view = send('cancel', request=request)
            check(view['match'] == match and not calls['rate'] and 'purchase' not in view, '取消后发生结算')
            view = send('play', revision=rev, **body)
            request = view['purchase']['id']
        rating = 1 if calls['rate'] % 4 == 0 else 3
        send('flip', request=request, swipe=rating)
        view = send('open')
        check(view['purchase']['id'] == request and view['match'] == match, '重新打开未恢复未结算出牌')
        writes = calls['rate']
        view = send('rate', request=request, rating=rating)
        retry = send('rate', request=request, rating=rating)
        check(retry == view and calls['rate'] == writes + 1 and view['match']['revision'] == rev + 1,
              '重复评分未保持幂等')
        check(view['studyCommit']['rating'] == rating and view['studyCommit']['request'] == request,
              '评分凭据不匹配')
        counts['forgot' if rating == 1 else 'good'] += 1
    else:
        raise AssertionError('对局超过 800 步')
    reopened = send('open')
    check(reopened['match'] == match, '重开结算不一致')
    check((reopened['wins'], reopened['losses']) == (int(match['result'] == 'player'), int(match['result'] == 'ai')),
          '胜负统计错误')
    check(counts['cancel'] == 1 and calls['rate'] == counts['play'] - 1, '取消或出牌数量异常')
    return dict(seed=seed, deck=deck, opponent=opponent, strategy='快攻' if rush else '控场',
                first=match['first'], result=match['result'], reason=match.get('resultReason'),
                turns={k: v['turns'] for k, v in match['sides'].items()},
                attacks=counts['attack'], evolve=counts['evolve'], superEvolve=counts['super'],
                plays=calls['rate'], good=counts['good'], forgot=counts['forgot'], cancel=counts['cancel'],
                retries=counts['rate'] - calls['rate'], opponentSteps=counts['opponentStep'])


def main():
    decks = list(game.PRESETS)
    check(len(decks) >= 12, '预设牌组不足 12 套')
    rows = []
    for i, deck in enumerate(decks):
        seed = 20261212 + i
        opponent = decks[(i + 5) % len(decks)]
        for rush in (True, False):
            ids = random.Random(seed ^ 921)
            fake_uuid = SimpleNamespace(uuid4=lambda: UUID(int=ids.getrandbits(128)))
            with TemporaryDirectory() as tmp, patch.object(game, 'RNG', random.Random(seed)), \
                    patch.object(study, 'uuid', fake_uuid):
                rows.append(duel(Path(tmp), deck, opponent, seed, rush))
    totals = {k: sum(r[k] for r in rows) for k in ('plays', 'attacks', 'evolve', 'superEvolve',
                                                    'good', 'forgot', 'cancel', 'retries', 'opponentSteps')}
    report = dict(scope='Windows 月庭后端，正式牌库与 AI。模拟玩家、词卡及原生评分凭据，未运行 Unity 或 Anki。',
                  matches=len(rows), results=dict(Counter(r['result'] for r in rows)), totals=totals, games=rows)
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8')
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
