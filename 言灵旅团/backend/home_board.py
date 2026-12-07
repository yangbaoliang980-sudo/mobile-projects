"""Transactional home presentation slots; no economy or formal preference mutations."""
import json

def initialize(db):
    db.execute('CREATE TABLE IF NOT EXISTS home_board(id INTEGER PRIMARY KEY CHECK(id=1), slots TEXT NOT NULL)')

def read(db):
    row=db.execute('SELECT slots FROM home_board WHERE id=1').fetchone()
    if row:return json.loads(row[0])
    old=db.execute('SELECT member FROM home_display WHERE id=1').fetchone()
    return [old[0] if old else 'MOCK_P04_CHAR_003',None,None,None,None]

def save(db,slots,owned):
    if not isinstance(slots,list) or len(slots)!=5:raise ValueError('看板需要五个槽位')
    if any(x is not None and (not isinstance(x,str) or x not in owned) for x in slots):raise ValueError('角色未加入旅团')
    if not any(slots):raise ValueError('至少保留一个看板')
    db.execute('INSERT OR REPLACE INTO home_board VALUES(1,?)',(json.dumps(slots),))
    member=next(x for x in slots if x)
    db.execute('INSERT OR REPLACE INTO home_display VALUES(1,?)',(member,))
    return {'home_slots':slots,'member':member}
