"""Connect player deployments to native vocabulary reviews and durable receipts."""
import json
import logging
import math
import time
import uuid

from content_runtime import atomic_json, read
import card_duel as game


def initial():
    return dict(wins=0, losses=0, collection=list(game.COLLECTIBLE), deck=[], match=None,
                purchase=None, completed={}, hint='')


def present(state, source, study_unavailable=False, compact=False, study_commit=None):
    value = {key: state[key] for key in ('wins', 'losses', 'collection', 'deck', 'hint')}
    value.update(demo=bool(source['demo']), studyUnavailable=study_unavailable)
    if not compact:
        value.update(catalog=game.CATALOG, packs=list(game.PACKS.values()), presetDeck=game.PRESETS['林灯守线'])
    if state['purchase']:
        order = state['purchase']
        value['demo'] = bool(order['demo'])
        value['purchase'] = {field: order[field] for field in
                             ('id', 'key', 'card', 'face', 'rating', 'practice', 'demo', 'word_category')}
        if 'index' in order:
            value['purchase']['index'] = order['index']
        if type(order.get('swipe')) is int and order['swipe'] in (1, 3):
            value['purchase']['swipe'] = order['swipe']
    if study_commit:
        value['studyCommit'] = study_commit
    match = state['match']
    if not match:
        return value
    public = {key: match.get(key) for key in ('phase', 'turn', 'opponent', 'opponent_deck', 'log', 'result', 'deck_name',
                                             'revision', 'first', 'event', 'seconds', 'rules')}
    if match['rules'] == game.HAND_RULES and (draw := match.get('draw')) and draw['revision'] == match['revision']:
        public['draw'] = draw
    if match.get('result_reason'):
        public['resultReason'] = match['result_reason']
    value['match'] = public
    seats = public['sides'] = {}
    for team, side in match['sides'].items():
        seats[team] = {field: side[field] for field in ('hp', 'shield', 'board', 'pp', 'max_pp', 'turns', 'ep', 'sep')}
        seats[team].update(deckCount=len(side['deck']), handCount=len(side['hand']),
                           marketCount=len(side.get('market', ())), graveCount=len(side['graveyard']))
        # Old snapshots may contain draws that burned face down before visibility was tracked.
        graveyard = side['graveyard'] if team == 'player' else side.get('public_graveyard', [])
        seats[team].update(graveyard=graveyard, graveyardComplete=len(graveyard) == len(side['graveyard']))
    player = match['sides']['player']
    seats['player'].update(hand=player['hand'], market=player.get('market', []))
    if match['phase'] == 'battle' and not state['purchase']:
        foe = match['sides']['ai']
        value['legalBuy'] = game.purchase_options(player) if match['rules'] == game.MARKET_RULES else []
        value['legalPlay'] = [game.play_options(match, 'player', key) for key in player['hand']]
        value['playContext'] = [game.play_context(player, game.CATALOG[key], foe=foe, rules=match['rules'])
                                for key in player['hand']]
        value['marketContext'] = [game.play_context(player, game.CATALOG[key], foe=foe, in_hand=False, rules=match['rules'])
                                  for key in player.get('market', ())]
        value['legalAttack'] = game.public_targets(match, 'player', player)
        value['bonusAvailable'] = game.bonus_available(match, 'player')
        value['bonusCancelable'] = game.bonus_cancel_available(match, 'player')
        value['legalEvolution'] = game.evolution_targets(match, 'player', False)
        value['legalSuperEvolution'] = game.evolution_targets(match, 'player', True)
    return value


def commit_view(request, record):
    receipt = record.get('receipt')
    if not receipt or type(record.get('source_demo')) is not bool:
        return None
    review_id, card_id, rating = receipt
    return dict(request=request, reviewId=review_id, cardId=card_id, rating=rating,
                demo=record['source_demo'], queue=record.get('queue'))


def dispatch(directory, body, native, config, source, reserved_notes, *, sync_checkpoint=False):
    root = directory / 'card-duel'
    path = root / 'state.json'
    state = read(path) if path.is_file() else initial()
    action = body.get('action', 'open')
    turn_expired = False
    study_commit = None
    order = state['purchase']
    match = state['match']
    selection = dict(config, sample_hand=False, due_only=True)

    def view(**extra):
        return present(state, source, compact=body.get('compact') is True, **extra)

    def save():
        root.mkdir(exist_ok=True)
        atomic_json(path, state)

    def review(op, **extra):
        return native(op, source=order['source'], scope=order['scope'], cfg=order['config'], **extra)

    def reveal_answer():
        if order['face'] is None:
            order['face'] = order['practice_face'] if order['practice'] else review('back', token=order['card']['token'])

    def review_receipt():
        proof = root / (order['id'] + '.json')
        intent = proof.with_suffix('.intent')
        checked_native = False
        if not proof.is_file() and not intent.is_file():
            try:
                review('rate', token=order['card']['token'], rating=order['rating'],
                       started=order['started'], proof=str(proof))
            except (ValueError, OSError):
                if not proof.is_file() and not intent.is_file():
                    order['rating'] = None
                    save()
                raise
            checked_native = True
        if not proof.is_file():
            review('check', proof=str(proof))
            checked_native = True
        if checked_native:
            # Embedded recovery can complete the original review as part of check.
            try:
                review('releaseReview')
            except (ValueError, OSError):
                logging.getLogger(__name__).warning('Unable to release the completed duel review session')
        result = json.loads(proof.read_text('utf-8'))
        receipt = result.get('review')
        if (not isinstance(receipt, list) or len(receipt) != 3 or
                any(type(item) is not int for item in receipt) or receipt[0] <= 0 or
                receipt[1:] != [order['card']['id'], order['rating']]):
            raise ValueError('这次学习的评分与原生凭据不一致，请重新核对。')
        return result

    def remember_score(key, result):
        record = {'rating': order['rating'], 'receipt': result['review'] if result else None, 'card': key,
                  'source_file': order['source']['file'], 'match': match.get('duel_id')}
        if result:
            card = order['card']
            record.update(scope=order['scope'], source_demo=bool(order['source']['demo']), queue=result.get('queue'),
                          study_card={field: card.get(field) for field in ('id', 'summary', 'front_display')},
                          back_display=(order.get('face') or {}).get('back_display'))
        state['completed'][order['id']] = record
        return commit_view(order['id'], record)

    def count_result():
        if match['result'] in ('player', 'ai'):
            field = 'wins' if match['result'] == 'player' else 'losses'
            state[field] += 1

    def finish():
        key = game.validate_play(match, 'player', order['index'], order['target'])
        if order['revision'] != match['revision'] or key != order['key']:
            raise ValueError('待结算的手牌位置已变化，请恢复此对局后再继续。')
        result = None if order['practice'] else review_receipt()
        game.play(match, 'player', order['index'], order['target'])
        match['revision'] += 1
        count_result()
        confirmation = remember_score(key, result)
        state['purchase'] = None
        save()
        return confirmation

    def migrate_paid_hands():
        # Old unreleased hand cards had never been paid for. Keep them available
        # at their existing prices. Resolve a pending rating against its old rules first.
        match = state['match']
        if not match or match.get('rules') != 2 or state['purchase']:
            return False
        for side in match['sides'].values():
            side['market'], side['hand'] = side['hand'], []
        match['rules'] = game.MARKET_RULES
        match['revision'] += 1
        match['event'] = None
        game.note(match, '已切换到待买区。原手牌可在待买区买入。')
        return True

    if match and match.get('rules') not in (2, game.MARKET_RULES, game.HAND_RULES):
        if order and order['rating'] is not None:
            study_commit = remember_score(order['key'], None if order['practice'] else review_receipt())
        atomic_json(root / 'previous-market-match.json', match)
        state.update(match=None, purchase=None, hint='旧商店对局已归档，选择牌组即可进入 PP 对战。')
        match = order = None
        save()

    # The duel uses its original card library for building decks. Keep existing drafts and past receipts.
    if any(key not in state['collection'] for key in game.COLLECTIBLE):
        state['collection'] = list(dict.fromkeys([*state['collection'], *game.COLLECTIBLE]))
        save()

    if sync_checkpoint:
        if not match or match['phase'] not in ('battle', 'opponent', 'opening', 'result'):
            raise ValueError('当前没有可继续的对决。')
        if order and order['rating'] is None and order.get('swipe') in (1, 3):
            if body.get('direction') == 'download':
                raise ValueError('全量下载可能覆盖本场已选的评分，请保留本机记录。')
            order['rating'] = order['swipe']
            save()
        if order and order['rating'] is not None:
            study_commit = finish()
            order = None
        protected = any(
            receipt.get('receipt') and receipt.get('match') == match.get('duel_id')
            and receipt.get('source_file', source['file']) == source['file']
            for receipt in state['completed'].values()
        )
        if protected and body.get('direction') == 'download':
            raise ValueError('全量下载可能覆盖本场已保存的评分，请保留本机记录。')
        replay = None
        clock = body.get('clock')
        keep_clock = match['phase'] == 'battle' and type(clock) in (int, float) and math.isfinite(clock)
        if keep_clock:
            match['seconds'] = max(0, min(match.get('seconds', 60), clock))
        if order:
            replay = {key: order[key] for key in ('index', 'target', 'revision')}
            state['purchase'] = None
        if order or keep_clock:
            save()
        output = dict(replay=replay, protected=protected)
        if study_commit:
            output['studyCommit'] = study_commit
        return output

    if action == 'open':
        if order and order['rating'] is not None:
            study_commit = finish()
        if migrate_paid_hands():
            save()
        result = view(study_commit=study_commit)
        today = time.localtime()
        day_start = int(time.mktime((today.tm_year, today.tm_mon, today.tm_mday, 0, 0, 0, 0, 0, -1))) * 1000
        today_ratings = sum(1 for row in state['completed'].values()
                            if row.get('receipt') and row['receipt'][0] >= day_start
                            and row.get('source_file') == source['file'])
        result['study'] = dict(todayRatings=today_ratings)
        # A lobby visit reads the queue once. Play and rating keep the compact fast path.
        if match is None or match['phase'] == 'result':
            try:
                available = native('duelPoolCount', cfg=selection, excluded_notes=sorted(reserved_notes))
                result['study'].update(available)
            except (ValueError, OSError):
                pass
        return result
    if action == 'rate':
        rating = body.get('rating')
        if type(rating) is not int or rating not in (1, 3):
            raise ValueError('请选择良好或忘记。')
        if body.get('request') in state['completed']:
            record = state['completed'][body['request']]
            if rating != record['rating']:
                raise ValueError('这次复习已经按原评分入账。')
            return view(study_commit=commit_view(body['request'], record))
    if order and action not in ('flip', 'rate', 'undoFlip', 'cancel'):
        raise ValueError('请先完成这张出牌词卡，或取消出牌。')

    if action == 'saveDeck':
        cards = body.get('cards')
        game.validate_deck(cards, state['collection'])
        state.update(deck=cards, hint='自组牌组已保存。')
    elif action == 'prepare':
        if match and match['phase'] != 'result':
            raise ValueError('已有进行中的对决，请从保存处继续。')
        name = body.get('deck')
        if name not in (*game.PRESETS, '自组牌组'):
            raise ValueError('请选择牌组。')
        cards = state['deck'] if name == '自组牌组' else game.PRESETS[name]
        game.validate_deck(cards, state['collection'])
        opponent = body.get('opponent')
        if opponent is not None and (not isinstance(opponent, str) or opponent not in game.PACKS):
            raise ValueError('请选择一个可挑战的人机套牌。')
        if opponent is None:
            previous = state.get('last_opponent') or (match or {}).get('opponent_deck')
            opponent = game.RNG.choice(tuple(pack for pack in game.PACKS if pack != previous))
        next_match = game.new_match(name, cards, state['wins'], opponent)
        next_match['duel_id'] = uuid.uuid4().hex
        state.update(match=next_match, last_opponent=opponent, hint='')
    elif not match:
        raise ValueError('请先选择牌组。')
    elif action in ('flip', 'rate', 'undoFlip', 'cancel'):
        if not order or body.get('request') != order['id']:
            raise ValueError('这次出牌已经变化，请重新打开。')
        if action == 'cancel':
            if order['rating'] is not None:
                raise ValueError('评分正在入账，请先重试核对。')
            state['purchase'] = None
        elif action == 'undoFlip':
            if order['rating'] is not None:
                raise ValueError('评分正在入账，请先重试核对。')
            order['face'] = None
            order.pop('swipe', None)
        elif action == 'flip':
            if 'swipe' in body:
                swipe = body['swipe']
                if type(swipe) is not int or swipe not in (1, 3):
                    raise ValueError('请选择良好或忘记。')
                if order.get('swipe', swipe) != swipe or order['rating'] not in (None, swipe):
                    raise ValueError('这张词卡已有滑动评分，请按原方向完成复习。')
                order['swipe'] = swipe
            reveal_answer()
        else:
            if order['rating'] not in (None, rating):
                raise ValueError('这次复习已有待核对的评分。')
            if order.get('swipe', rating) != rating:
                raise ValueError('这张词卡已有滑动评分，请按原方向完成复习。')
            reveal_answer()
            order['rating'] = rating
            save()
            study_commit = finish()
    elif action == 'forfeit':
        if match['phase'] not in ('battle', 'opponent') or body.get('revision') != match['revision']:
            raise ValueError('对局已变化，请重新打开后再继续。')
        game.forfeit(match, 'player')
        match['revision'] += 1
        count_result()
    elif action == 'leave':
        if match['phase'] in ('battle', 'opponent'):
            state['losses'] += 1
        state.update(match=None, hint='已返回牌组。')
    else:
        required_phase = {'opening': 'opening', 'opponentStep': 'opponent'}.get(action, 'battle')
        if match['phase'] != required_phase or body.get('revision') != match['revision']:
            raise ValueError('对局已变化，请重新打开后再继续。')
        clock = body.get('clock')
        if required_phase == 'battle' and type(clock) in (int, float) and math.isfinite(clock):
            match['seconds'] = max(0, min(match.get('seconds', 60), clock))
        if (match['rules'] == game.HAND_RULES and required_phase == 'battle' and match.get('seconds') == 0
                and action in ('clock', 'play', 'attack', 'bonus', 'cancelBonus', 'evolve', 'super')):
            action, turn_expired = 'end', True
        if action == 'clock':
            save()
            return view()
        if action == 'play':
            index, target = body.get('index'), body.get('target')
            key = game.validate_play(match, 'player', index, target)
            result = native('duelPool', cfg=selection, excluded_notes=list(reserved_notes))
            if not result.get('card'):
                save()
                return view(study_unavailable=True)
            state['purchase'] = dict(id=uuid.uuid4().hex, key=key, card=result['card'], face=None, rating=None,
                                     scope=result['scope'], config=selection, source=source, demo=bool(source['demo']),
                                     index=index, target=target, revision=match['revision'], started=time.time()*1000,
                                     word_category=None, practice=False)
        else:
            if action == 'opening':
                game.confirm_opening(match, body.get('indices'))
            elif action == 'buy':
                game.purchase(match, 'player', body.get('index'))
            elif action == 'attack':
                game.attack(match, 'player', body.get('unit'), body.get('target'))
            elif action == 'end':
                game.end_turn(match, 'player')
            elif action == 'opponentStep':
                game.ai_step(match)
            elif action == 'bonus':
                game.bonus_pp(match, 'player')
            elif action == 'cancelBonus':
                game.cancel_bonus(match, 'player')
            elif action in ('evolve', 'super'):
                game.evolve(match, 'player', body.get('unit'), action == 'super')
            else:
                raise ValueError('未识别的卡牌对决操作。')
            match['revision'] += 1
            count_result()
    migrate_paid_hands()
    save()
    response = view(study_commit=study_commit)
    if turn_expired:
        response['turnExpired'] = True
    return response
