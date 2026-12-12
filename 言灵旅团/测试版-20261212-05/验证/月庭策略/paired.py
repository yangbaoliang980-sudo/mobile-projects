"""Inputs: previous 04 validation directory and target backend. Use isolated synthetic native receipts."""
from pathlib import Path
from unittest.mock import patch
from tempfile import TemporaryDirectory
from uuid import UUID
from types import SimpleNamespace
from collections import Counter
import random, sys, json
if not __debug__: raise SystemExit('use Python without -O')
v, backend=map(lambda p: Path(p).resolve(strict=True),sys.argv[1:])
sys.argv=['autoplay.py',str(backend)]
sys.path.insert(0,str(v))
import autoplay as tests
study,game=tests.study,tests.game
orig=study.dispatch
def run(deck,opponent,seed,rush):
    ids=random.Random(seed ^ 921)
    uuids=SimpleNamespace(uuid4=lambda:UUID(int=ids.getrandbits(128)))
    meta={'bonus':0}
    def send(root,body,*args):
        data=orig(root,dict(body,tacticsV1=True),*args)
        m=data.get('match')
        if m:
            ai=m['sides']['ai']
            assert not set(ai).intersection(('hand','deck','market'))
            if m['phase']=='opening':
                meta.update(hand=m['sides']['player']['hand'],curve=data['openingCurve'])
            if body['action']=='opening':
                meta.update(redraw=body['indices'],after=m['sides']['player']['hand'])
            if body['action']=='bonus':
                meta['bonus']+=1
            if m['phase']=='battle' and not data.get('purchase'):
                n=sum(map(bool,data['legalPlay']))
                a=sum(bool(row['targets']) for row in data['legalAttack'])
                assert data['turnCounts']==f'可出 {n} 张   可攻 {a} 人'
                assert len(data['turnAdvice'])<=14
            else:
                assert 'turnAdvice' not in data and 'turnCounts' not in data
        return data
    with TemporaryDirectory() as tmp,patch.object(game,'RNG',random.Random(seed)),patch.object(study,'uuid',uuids),patch.object(study,'dispatch',send):
        return dict(tests.duel(Path(tmp),deck,opponent,seed,rush),**meta)
if __name__=='__main__':
    decks=list(game.PRESETS)
    assert len(decks)==12
    games=[];pairs=Counter()
    for j in range(4):
        for i,deck in enumerate(decks):
            seed=20261212+i+j*101
            opponent=decks[(i+5+j)%len(decks)]
            a,b=[run(deck,opponent,seed,rush) for rush in (True,False)]
            assert all(a[k]==b[k] for k in ('deck','opponent','seed','first','hand','curve','redraw','after'))
            pairs[a['result']+' / '+b['result']]+=1
            games.extend([a,b])
        print('completed',len(games),file=sys.stderr,flush=True)
    keys=('plays','attacks','evolve','superEvolve','bonus','cancel','good','forgot','retries','opponentSteps')
    print(json.dumps(dict(games=len(games),pairs=dict(pairs),totals={k:sum(row[k] for row in games) for k in keys},
                          rows=games),ensure_ascii=False,indent=1))
