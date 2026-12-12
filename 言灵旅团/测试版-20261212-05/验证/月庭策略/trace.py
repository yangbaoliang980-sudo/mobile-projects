"""Replay one paired opening on the final candidate with tactics enabled."""
import sys,json
from pathlib import Path
from unittest.mock import patch
v,backend,report=sys.argv[1:]
sys.argv=['paired.py',v,backend]
# Import the helpers only. The full matrix is run separately.
import paired
game,study,tests=paired.game,paired.study,paired.tests
choose=tests.choose
rows=json.loads(Path(report).read_text(encoding='utf-8'))['rows']
seed=20261313
moves={}
def select(view,rush):
    m=view['match']
    p=m['sides']['player']
    a=m['sides']['ai']
    action,b=choose(view,rush)
    names={unit['id']:game.CATALOG[unit['card']]['name'] for side in (p,a) for unit in side['board']}
    names.update(leader='主战者')
    card=game.CATALOG[p['hand'][b['index']]]['name'] if action=='play' else names.get(b.get('unit'),'')
    moves[rush].append([p['turns'],p['hp'],a['hp'],p['pp'],view['turnCounts'],view['turnAdvice'],action,card,names.get(b.get('target'),'')])
    return action,b
for rush in (True,False):
    moves[rush]=[]
    with patch.object(tests,'choose',select):
        row=paired.run('林灯守线','回声灯会',seed,rush)
    assert row in rows
    print(row['strategy'],[game.CATALOG[k]['name'] for k in row['hand']],row['result'],row['turns'])
    print('回合 我方HP 对方HP 当前PP 提示 行动 行动牌 目标')
    for step in moves[rush]:print(' '.join(map(str,step)).rstrip())
for a,b in zip(moves[True],moves[False]):
    if a!=b:
        print('first difference',a,b)
        break
else:raise AssertionError('same trace')
