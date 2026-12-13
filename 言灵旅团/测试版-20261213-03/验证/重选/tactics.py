"""Replay 3 PP and 6 PP branches with an isolated, real native review per play.
Arguments are BACKEND, ANKI_PACKAGES, PREVIOUS_02_VERIFICATION, PREVIOUS_01_VERIFICATION.
"""
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
import json, os, sqlite3, sys

backend,packages,second,first=[Path(s).resolve(strict=True) for s in sys.argv[1:]]
os.environ.update(YL_CANDIDATE_DEMO_ONLY='1',YL_ANKI_PACKAGES=str(packages))
sys.path[:0]=[str(backend),str(first/'月庭策略')]
sys.argv[1]=str(backend)
import ready
import card_duel_study as study
from content_runtime import atomic_json
from study_adventure import DEFAULT
from anki_probe import study_queue

def run(root,cost,first_hits):
    src=dict(demo=True,file=str(root/'demo/collection.anki2'))
    def native(op,**kwargs):
        args=kwargs.pop('source',src)
        assert args==src
        return study_queue.main(dict(args,op=op,text_only=True,**kwargs))
    if cost==3:
        match=json.loads((second/'月庭/public3.json').read_text(encoding='utf8'))
        units=['3','1']
    else:
        match,captains=ready.turn9()
        match['sides']['player']['pp']=6
        units=[u['id'] for u in captains]
    path=root/'card-duel'/'state.json'
    path.parent.mkdir()
    atomic_json(path,dict(study.initial(),match=match))
    view=None
    def send(action,**kwargs):
        nonlocal view
        rev=view['match']['revision'] if view else match['revision']
        view=study.dispatch(root,dict(action=action,revision=rev,tacticsV1=True,**kwargs),
                            native,DEFAULT,src,[])
        return view
    def strike():
        for unit in units:
            send('attack',unit=unit,target='leader')
    def play(i,target=None,rating=3):
        old=view['match']
        request=send('play',index=i,target=target)['purchase']['id']
        assert view['match']==old
        send('flip',request=request)
        scored=send('rate',request=request,rating=rating)
        assert send('rate',request=request,rating=rating)==scored
    send('open')
    if first_hits:strike()
    if cost==3:play(1)
    else:
        play(2)
        for idx,unit in enumerate(units):
            text=view['playContext'][0].splitlines()[-1]
            print(cost,'first hits',first_hits,'reset',idx+1,text)
            assert ('可再攻主战者' in text)==first_hits
            play(0,unit,[1,3][idx])
    if cost==6 or not first_hits:strike()
    result=view['match']
    player,other=result['sides']['player'],result['sides']['ai']
    assert player['pp']==0
    assert other['hp']==((16 if first_hits else 14) if cost==3 else (0 if first_hits else 8))
    assert bool(view['wins'])==(first_hits and cost==6)
    with closing(sqlite3.connect(Path(src['file']).as_uri()+'?mode=ro',uri=True)) as db:
        rows=db.execute('select id,cid,ease from revlog where ease>0 order by id').fetchall()
    completed=json.loads(path.read_text(encoding='utf8'))['completed']
    assert rows==sorted(tuple(item['receipt']) for item in completed.values())
    assert [v[2] for v in rows]==([3] if cost==3 else [3,1,3])
    print(cost,'first hits',first_hits,'HP',player['hp'],other['hp'],'PP',player['pp'],
          'wins',view['wins'],'native ratings',[v[2] for v in rows],flush=True)

for pp in [3,6]:
    for attack in [False,True]:
        with TemporaryDirectory() as directory:
            run(Path(directory).resolve(),pp,attack)
