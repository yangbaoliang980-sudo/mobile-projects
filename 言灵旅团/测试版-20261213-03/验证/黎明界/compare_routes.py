"""Compare text transcripts collected by deep_dawn.py. Does not read any save."""
import re
from pathlib import Path
folder=Path(__file__).resolve().parent
def outcome(ver,tier,policy):
    text=(folder/f'{ver}-{tier}-{policy}.txt').read_text(encoding='utf-8')
    assert text.startswith(f'{policy} 20261213-{ver}\n') and '种子 bc3aad693022 护照 98' in text
    assert '远征完成 路径 16' in text
    row=re.search(r'重开一致 总评分 (\d+) 积分 (\d+) 金币 (\d+) 碎片 (\d+) 开放难度 (\d+)',text)
    reviews,score,coins,shards,next_level=map(int,row.groups())
    matches=[tuple(map(int,x)) for x in re.findall(r"实际评分 (\d+) 含UB评分 (\d+) 行动 \{'normal': (\d+), 'ub': (\d+)\}",text)]
    assert sum(r[0] for r in matches)==reviews and all(r[1]==0 and r[0]==r[2] for r in matches)
    assert next_level==tier+1
    visits=re.findall(r'^节点 .*$',text,re.M)
    assert len(visits)==16
    assert ('区域首胜' in text)==(policy=='rush' and ver=='03')
    return visits,matches,re.findall('^回合 .+$',text,re.M),reviews,score,coins,shards
for t in [1,2,3]:
    for policy in ['guard','rush']:
        old,new=(outcome(v,t,policy) for v in ('02','03'))
        assert old[:4]==new[:4] and old[5]==new[5]
        delta=[600,720,840][t-1] if policy=='rush' else 0
        assert new[4]-old[4]==delta and new[6]-old[6]==delta//10
        print(t,policy,'visits',len(old[0]),'ratings',old[3],'UB',sum(m[-1] for m in old[1]),'score/coin/shards',old[4:],'->',new[4:])
print('PASS identical node sequence, recruit counts, route money, attacks, enemy HP, energy and valid rating counts across versions.')
