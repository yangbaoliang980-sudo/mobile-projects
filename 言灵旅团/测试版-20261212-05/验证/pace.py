"""Backend time for two fresh demo collections. No frame or user think time."""
from pathlib import Path
import os, sys, sqlite3
from contextlib import closing
from tempfile import TemporaryDirectory
from time import perf_counter
from statistics import median

root = Path(sys.argv[1]).resolve(strict=True)
sys.path.insert(0, str(root/'Player/Backend'))
os.environ.update(YL_ANKI_PYTHON=str(root/'Runtime/Python/python.exe'),
                  YL_ANKI_PACKAGES=str(root/'Runtime/AnkiPackages'),
                  YL_CANDIDATE_DEMO_ONLY='1')
from launch import App
from study_adventure import handle
ratings = [3, 1, 3, 3]

def measure(d, mode):
    app = App(d)
    def op(name, **body):
        if mode == 'desk':
            return handle(app,dict(op='reviewDesk',action=name,**body))
        return handle(app,dict(op=name,**body))
    elapsed = []
    try:
        if mode == 'desk':
            s = op('open')
            assert s['demo']
        else:
            s = op('start')['session']
            assert s['source']['demo']
        for i, rating in enumerate(ratings,1):
            if mode == 'desk':
                b = dict(id=s['id'],request=s['request'])
            else:
                b = dict(battle=s['id'],revision=s['frame']['revision'],
                         target='enemy1',token=s['hand'][0]['token'])
                b['request']=op('front',**b)['selected']['request']
            start=perf_counter()
            if mode == 'desk':
                assert op('flip', **b)['face']
            else:
                assert op('back', rating=rating, **b)['html']
            flip=perf_counter()
            updated=op('rate',rating=rating,**b)
            end=perf_counter()
            s=updated if mode=='desk' else updated['session']
            assert (s['reviewed'] if mode=='desk' else len(s['log']))==i
            elapsed.append(round(1000*(end-start)))
            print(mode,i,'flip_ms',round(1000*(flip-start)),'rate_ms',round(1000*(end-flip)), 'combined_ms',elapsed[-1],flush=True)
    finally:
        app.close()
    db = d/'study-adventure/demo/collection.anki2'
    with closing(sqlite3.connect(db.as_uri()+'?mode=ro',uri=True)) as con:
        actual = [v[0] for v in con.execute('SELECT ease FROM revlog WHERE ease>0 ORDER BY id')]
    assert ratings==actual
    print(mode,'verified',actual,'median_ms',median(elapsed))
    return median(elapsed)

with TemporaryDirectory() as tmp:
    base=Path(tmp)
    study=measure(base/'desk','desk')
    combat=measure(base/'battle','battle')
    print('battle_minus_desk_medians_ms',combat-study)
