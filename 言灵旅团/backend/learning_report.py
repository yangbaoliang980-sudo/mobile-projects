"""Learning-only projection. No scheduler writes; revlog milliseconds define local day."""
from contextlib import closing
from datetime import datetime, timezone, timedelta
from hashlib import sha256
import json
from pathlib import Path
import re
import sqlite3

LOCAL = timezone(timedelta(hours=8))


def native_legacy_scope(source, receipts):
    """Recover old scope-less Duel receipts only if the selected library confirms them."""
    if not receipts or not isinstance(source, dict) or not source.get('file'):
        return None, set()
    try:
        path = Path(source['file']).resolve(strict=True)
        inode = path.stat().st_ino
        wal = path.with_name(path.name + '-wal')
        shm = path.with_name(path.name + '-shm')
        # Read any live WAL only when both sidecars already exist. Otherwise a
        # normal SQLite open can create files in the selected Anki profile.
        if wal.is_file() and wal.stat().st_size > 32:
            if not shm.is_file():
                return None, set()
            query = '?mode=ro'
        else:
            query = '?mode=ro&immutable=1'
        with closing(sqlite3.connect(path.as_uri() + query, uri=True, timeout=.15)) as db:
            header = db.execute('select crt from col').fetchone()
            if not header:
                return None, set()
            verified = {receipt for receipt in receipts if db.execute(
                'select 1 from revlog where id=? and cid=? and ease=?', receipt).fetchone()}
        if path.stat().st_ino != inode:
            return None, set()
    except (OSError, sqlite3.Error, OverflowError, TypeError):
        # A missing or occupied library leaves legacy rows unassigned. Current
        # durable history can still be read without opening that library.
        return None, set()
    identity = (str(path), inode, header[0])
    studio = source.get('studio_collection')
    if source.get('demo') and isinstance(studio, str) and re.fullmatch(r'[a-f0-9]{32}', studio):
        identity = ('studio-demo', studio, header[0])
    return sha256(str(identity).encode()).hexdigest(), verified


def duel_sessions(directory, source):
    """Shape completed Duel receipts for the same projection as other modes."""
    try:
        state = json.loads((Path(directory) / 'card-duel' / 'state.json').read_text('utf-8'))
    except (OSError, ValueError):
        return []
    completed = state.get('completed') if isinstance(state, dict) else None
    if not isinstance(completed, dict):
        return []
    rows, legacy = [], set()
    for request, record in completed.items():
        receipt = record.get('receipt') if isinstance(record, dict) else None
        if (not isinstance(receipt, list) or len(receipt) != 3 or
                any(type(part) is not int or part <= 0 or part > 2**63-1 for part in receipt) or
                receipt[2] not in (1, 3) or type(record.get('rating')) is not int or
                record['rating'] != receipt[2]):
            continue
        scope = record.get('scope')
        card = record.get('study_card')
        if scope is None and card is None:
            legacy.add(tuple(receipt))
        elif not isinstance(scope, str) or not re.fullmatch(r'[a-f0-9]{64}', scope) or (
                not isinstance(card, dict) or card.get('id') != receipt[1]):
            continue
        rows.append((request, record, receipt, scope, card))
    legacy_scope, verified = native_legacy_scope(source, legacy)
    sessions = {}
    for request, record, receipt, scope, card in rows:
        demo = record.get('source_demo')
        if scope is None:
            if tuple(receipt) not in verified:
                continue
            scope, card = legacy_scope, {'id': receipt[1]}
            demo = source.get('demo')
        session = sessions.setdefault(scope, dict(id='card-duel/' + scope, scope=scope,
                                                  source_kind='duel', log=[]))
        session['log'].append(dict(request=request, card=card, review={'review': receipt},
                                   rating=receipt[2], back_display=record.get('back_display'), source_demo=demo))
    return list(sessions.values())


def report(sessions, day=None):
    day = day or datetime.now(LOCAL).date().isoformat()
    datetime.strptime(day, '%Y-%m-%d')
    unique = {}; excluded = 0
    for s in sessions:
        if s.get('source_kind') == 'duel':
            source = 'duel'
        elif s.get('labyrinth'):
            source = 'dawn'
        elif 'cfg' in s and 'frame' not in s:
            source = 'independent'
        else:
            source = 'adventure'
        for r in s.get('log', []):
            review = r.get('review') if isinstance(r, dict) else None
            proof = review.get('review') if isinstance(review, dict) else None
            if not isinstance(proof, (list, tuple)) or len(proof) != 3 or not s.get('scope') or not isinstance(r.get('card'), dict):
                excluded += 1; continue
            rid, cid, rating = proof
            if not all(type(v) is int for v in proof) or rating not in (1,2,3,4) or r.get('rating') != rating or r.get('card',{}).get('id') != cid:
                excluded += 1; continue
            try: local = datetime.fromtimestamp(rid/1000, LOCAL).isoformat()
            except (ValueError,OverflowError,OSError):
                excluded += 1; continue
            key = (s['scope'], rid)
            summary = r['card'].get('summary')
            row = dict(session=s['id'], scope=s['scope'], review_id=rid, card_id=cid,
                rating=rating, time=local, word=summary if isinstance(summary,str) and summary.strip() else None,
                request=r.get('request'), source=source, front_display=r['card'].get('front_display'),
                back_display=r.get('back_display') or None)
            if type(r.get('source_demo')) is bool:
                row['demo'] = r['source_demo']
            unique.setdefault(key, row)
    all_rows=sorted(unique.values(),key=lambda r:(r['review_id'],r['scope']))
    by_day={}
    for row in all_rows:
        group=by_day.setdefault(row['time'][:10],dict(attempts=0,forgot=0))
        group['attempts']+=1
        group['forgot']+=row['rating']==1
    rows=[r for r in all_rows if r['time'][:10]==day]
    previous_ratings = {}
    for record in all_rows:
        if record['time'][:10] < day:
            previous_ratings[(record['scope'], record['card_id'])] = record['rating']
    groups={}
    card_words={}
    for r in rows:
        card_key = (r['scope'], r['card_id'])
        groups.setdefault(card_key, []).append(r)
        if r['word'] is not None:
            card_words[card_key] = r['word']
        else:
            r['word'] = '词面未记录'
    cards=[]
    for (scope,cid), attempts in groups.items():
        first,last=attempts[0],attempts[-1]
        previous = previous_ratings.get((scope, cid))
        back_display=next((r['back_display'] for r in reversed(attempts) if r['back_display']),None)
        cards.append(dict(scope=scope,card_id=cid,word=card_words.get((scope,cid), last['word']),
            front_display=last['front_display'],back_display=back_display,attempts=len(attempts),first_recalled=first['rating']>=2,
            corrected=first['rating']==1 and any(r['rating']>=2 for r in attempts[1:]),
            needs_practice=last['rating']<=2,previous_rating=previous,
            forgotten=sum(row['rating']==1 for row in attempts),
            improved=previous == 1 and first['rating'] >= 2,records=attempts))
    sources={name:sum(row['source']==name for row in rows) for name in ('adventure','dawn','independent','duel')}
    return dict(day=day,timezone='Asia/Shanghai',attempts=len(rows),cards=len(cards),repeats=len(rows)-len(cards),sources=sources,
        first_recalled=sum(c['first_recalled'] for c in cards),corrected=sum(c['corrected'] for c in cards),
        needs_practice=sum(c['needs_practice'] for c in cards),improved=sum(c['improved'] for c in cards),
        excluded=excluded,items=cards,records=rows,
        days=[dict(day=date,**by_day[date]) for date in sorted(by_day,reverse=True)],
        rule='按原生评分时间的北京时间自然日；评分2–4表示自评想起，1表示重来。首答指当日首次；订正不计首答。进步仅指较上次记录从重来到首答想起，不代表掌握。历史外部复习、撤销需在原库核对。')
