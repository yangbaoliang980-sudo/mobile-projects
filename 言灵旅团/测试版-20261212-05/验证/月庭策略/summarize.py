"""Summarize same seed, same opening strategy pairs."""
from pathlib import Path
import json,sys,statistics
r=json.loads(Path(sys.argv[1]).read_text(encoding='utf-8'))
rows=r['rows']
assert len(rows)==96
diff=[]
for a,b in zip(rows[::2],rows[1::2]):
    assert all(a[k]==b[k] for k in ('seed','deck','opponent','hand','after','redraw','first'))
    assert a['strategy']=='快攻' and b['strategy']=='控场'
    if a['result']!=b['result']:diff.append((a,b))
print('96 complete matches, 48 matched openings,',len(diff),'different results')
print('Totals',r['totals'])
print('Pairs',r['pairs'])
for k in ('快攻','控场'):
    group=[row for row in rows if row['strategy']==k]
    print(k,'won',sum(r['result']=='player' for r in group),'of',len(group))
    for name in ('plays','attacks','evolve','superEvolve'):
        print(name,sum(r[name] for r in group))
    print('median player turns',statistics.median(row['turns']['player'] for row in group))
print('First three pairs with different outcomes')
for a,b in diff[:3]:
    for row in (a,b):print(row['seed'],row['deck'],row['opponent'],row['first'],row['strategy'],row['turns'],row['result'])
