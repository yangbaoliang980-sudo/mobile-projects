"""Independent due review, using the same native Anki receipts as an expedition."""
import json
import time
import uuid

KEY = 'reviewDesk.active'
ARCHIVE_PREFIX = 'reviewDesk.history.'


def held_notes(battle, scope):
    if not battle or battle['scope'] != scope or battle.get('closed') or battle.get('settlement'):
        return set()
    hand = battle.get('hand', []) + (battle.get('suspended') or {}).get('hand', [])
    return {card['note_id'] for card in hand}


def dispatch(body, root, get, put, native, config, source, battle):
    action = body.get('action', 'open')
    run = get(KEY)

    def save():
        put(KEY, run)

    def present():
        return dict(id=run['id'], request=run.get('request'), card=run['card'], face=run['face'],
                    demo=bool(run['source'].get('demo')),
                    reviewed=len(run['log']), forgotten=sum(row['rating'] == 1 for row in run['log']),
                    forgotten_cards=[row['card']['summary'] for row in run['log'] if row['rating'] == 1],
                    ended=run['ended'])

    def query(op, **values):
        return native(op, source=run['source'], scope=run['scope'], cfg=run['cfg'], **values)

    def finish_pending():
        pending = run['pending']
        proof = root / 'review-desk' / (pending['request'] + '.json')
        if not proof.is_file() and not proof.with_suffix('.intent').is_file():
            try:
                query('rate', token=pending['card']['token'], rating=pending['rating'],
                      started=pending['started'], proof=str(proof))
            except ValueError:
                if not proof.is_file() and not proof.with_suffix('.intent').is_file():
                    run['pending'] = None
                    save()
                raise
        def verified_receipt():
            try:
                result = json.loads(proof.read_text(encoding='utf-8'))
            except (FileNotFoundError, UnicodeError, json.JSONDecodeError):
                return None
            row = result.get('review') if isinstance(result, dict) else None
            if (isinstance(row, list) and len(row) == 3
                    and all(type(n) is int and n > 0 for n in row)
                    and row[1:] == [pending['card']['id'], pending['rating']]):
                return result
            return None

        receipt = verified_receipt()
        if receipt is None and proof.with_suffix('.intent').is_file():
            # A check only reads the native review and repairs its local receipt.
            # Never resubmit a grade to repair an inconsistent file.
            query('check', proof=str(proof))
            receipt = verified_receipt()
        if receipt is None:
            raise ValueError('评分凭据与当前词卡或评分不符。已保留进度，请重新打开复习核对。')
        run['log'].append(dict(request=pending['request'], card=pending['card'],
                               back_display=(run.get('face') or {}).get('back_display', ''),
                               rating=pending['rating'], review=receipt))
        run.update(card=None, face=None, pending=None)
        save()

    def next_card():
        if run['card'] or run['ended']:
            return
        reserved = held_notes(battle, run['scope'])
        visited = {row['card']['id'] for row in run['log']}
        candidates = query('pool', excluded_notes=list(reserved), excluded_cards=list(visited))['cards']
        if candidates:
            run.update(card=candidates[0], face=None, request=uuid.uuid4().hex, started=time.time()*1000)
            save()

    if battle and any(battle.get(key) for key in ('pending', 'pending_action', 'pending_end')):
        raise ValueError('请先回战斗核对已提交的评分或行动，再开始独立复习。')
    if action == 'open':
        if not run or run['ended']:
            scope = native('info', source=source)['scope']
            run = dict(id=uuid.uuid4().hex, scope=scope, source=source, cfg=dict(config, due_only=True,sample_hand=True),
                       log=[], pending=None, ended=False, card=None, face=None)
            save()
        if run['pending']:
            finish_pending()
        next_card()
        return present()
    if not run or body.get('id') != run['id']:
        raise ValueError('复习会话已变化，请重新打开。')
    request = body.get('request')
    if action == 'rate':
        rating = body.get('rating')
        previous = next((row for row in run['log'] if row['request'] == request), None)
        if type(rating) is not int or rating not in (1, 3):
            raise ValueError('请选择忘记或良好。')
        if previous:
            if previous['rating'] != rating:
                raise ValueError('该卡已按原评分入账。')
            next_card()
            return present()
        if run['ended'] or not run['card'] or run.get('request') != request or not run['face']:
            raise ValueError('请先翻开当前词卡，再提交评分。')
        if run['card']['note_id'] in held_notes(battle, run['scope']):
            run.update(card=None, face=None)
            save()
            next_card()
            return present()
        if not run['pending']:
            (root / 'review-desk').mkdir(exist_ok=True)
            run['pending'] = dict(request=request, card=run['card'], rating=rating, started=run['started'])
            save()
        if run['pending']['rating'] != rating:
            raise ValueError('上一次评分正在等待核对。')
        finish_pending()
        next_card()
    elif action == 'flip':
        if run['ended'] or not run['card'] or request != run.get('request') or run['pending']:
            raise ValueError('词卡已变化，请刷新。')
        if not run['face']:
            run['face'] = query('back', token=run['card']['token'])
            save()
    elif action == 'refresh':
        if run['pending']:
            finish_pending()
        run.update(card=None, face=None)
        save()
        next_card()
    elif action == 'stop':
        if run['pending']:
            finish_pending()
        run['ended'] = True
        if run['log']:
            put(ARCHIVE_PREFIX + run['id'], run)
        save()
    else:
        raise ValueError('未知复习操作。')
    return present()
