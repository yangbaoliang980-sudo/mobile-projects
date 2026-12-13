"""Verify the two documented window routes after closing the game.
Pass only the isolated demo Save folder created by this reproduction.
"""
import sys,sqlite3,json
from contextlib import closing
from pathlib import Path
ver=sys.argv[1]
assert ver in ('01','02')
save=Path(sys.argv[2]).resolve(strict=True)
def read(rel):
    source=(save/rel).resolve(strict=True)
    assert source.is_relative_to(save)
    return closing(sqlite3.connect(source.as_uri()+'?mode=ro',uri=True))
with read('study-adventure/session.sqlite') as db:
    def item(key):
        return json.loads(db.execute("select v from items where k=?",(key,)).fetchone()[0])
    s=item('active');m=item('labyrinth.v1')
    assert s['source']['demo'] and s.get('labyrinth')
    assert m['tickets']==98
    assert s.get('single_strike',False)==(ver=='02')
    print('Windows',ver,'护照',m['tickets'],'原生评分核对')
    expected=[3,3,3,3] if ver=='01' else [1,3]
    assert [r['rating'] for r in s['log']]==expected
    with read('study-adventure/demo/collection.anki2') as c:
        receipts=[tuple(row) for row in c.execute('select id,cid,ease from revlog where ease in (1,2,3,4) order by id')]
        assert receipts==[tuple(r['review']['review']) for r in s['log']]
    print('日志和独立示例库一致',len(receipts),'次 评分',expected)
    hits=[]
    for row in s['action_log']:
        a=row['action']
        enemies=[u['hp'] for u in row['after']['units'] if u['side']=='ENEMY']
        print('行动',a['kind'],'关联评分',a['ratings'],'敌方剩余生命',enemies)
        hits.append((a['kind'],len(a['ratings']),enemies[0]))
    if ver=='01':
        assert hits==[('normal',4,62)] and s['frame']['outcome']=='ONGOING'
    else:
        assert hits==[('normal',1,438),('ub',0,337),('normal',1,271),('ub',0,0)]
        assert s['closed'] and s['frame']['outcome']=='WIN' and m['run'] is None
        assert len(m['history'])==1 and m['history'][0]['chests']==3
        assert (m['score'],m['shards'],m['coins'],m['difficulty_unlocked'])==(6500,650,450,2)
        print('积分',m['score'],'碎片',m['shards'],'金币',m['coins'],'已解锁难度',m['difficulty_unlocked'])
        loot={}
        for row in m['history'][0]['loot']:
            loot[row['name']]=loot.get(row['name'],0)+row['amount']
        with read('navigation.sqlite3') as db2:
            materials=dict(db2.execute('select * from equipment_materials').fetchall())
        assert loot==m['inventory']==materials=={'远征强化晶石':20,'角色记忆碎片':40}
        print('宝箱、远征库存、装备仓库一致',materials)
    print('PASS')
