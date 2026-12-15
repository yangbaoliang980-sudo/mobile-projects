"""Windows demo only. Simulate one incomplete local JSON after native Anki succeeds."""
import json
import os
from pathlib import Path
import sqlite3
import sys
from contextlib import closing
from tempfile import TemporaryDirectory
from time import perf_counter
from unittest.mock import patch

root = Path(sys.argv[1]).resolve(strict=True)
sys.path.insert(0, str(root/'Player/Backend'))
os.environ.update(YL_ANKI_PYTHON=str(root/'Runtime/Python/python.exe'),
                  YL_ANKI_PACKAGES=str(root/'Runtime/AnkiPackages'),
                  YL_CANDIDATE_DEMO_ONLY='1')
from launch import App
from study_adventure import handle
import study_review_desk as desk


def exercise(directory):
    app = App(directory)
    original = desk.dispatch
    counts = {'rate':0,'check':0}

    def inject(body, where, get, put, native, *args):
        def wrapper(op, **params):
            response = native(op, **params)
            if op in counts:
                counts[op] += 1
            if op == 'rate' and counts['rate'] == 2:
                proof = Path(params['proof'])
                assert proof.resolve().is_relative_to(directory.resolve())
                assert proof.with_suffix('.intent').is_file()
                proof.write_text('{', encoding='utf-8')
            return response
        return original(body, where, get, put, wrapper, *args)

    def action(kind, **kw):
        return handle(app, dict(op='reviewDesk', action=kind, **kw))

    try:
        with patch.object(desk,'dispatch',inject):
            state = action('open')
            assert state['demo'] and state['card']
            session = state['id']
            for n, rating in enumerate([3,1,3,3],1):
                body = dict(id=session, request=state['request'])
                t = perf_counter()
                flipped = action('flip', **body)
                assert flipped['face']
                flip = perf_counter()
                state = action('rate', rating=rating, **body)
                end = perf_counter()
                assert action('rate', rating=rating, **body)['reviewed']==state['reviewed']==n
                print('review', n, 'flip_ms',round(1000*(flip-t)),'rate_ms',round(1000*(end-flip)),flush=True)
            assert state['forgotten']==1
            assert action('stop', id=session)['ended']
            assert counts=={'rate':4,'check':1}
    finally:
        app.close()
    db = directory/'study-adventure/demo/collection.anki2'
    assert db.exists()
    with closing(sqlite3.connect(db)) as con:
        answers = con.execute("SELECT id,cid,ease FROM revlog WHERE ease>0 ORDER BY id").fetchall()
    files = directory/'study-adventure/review-desk'
    receipts = sorted(tuple(json.loads(p.read_text(encoding='utf8'))['review']) for p in files.glob('*.json'))
    assert answers == receipts and [x[2] for x in answers]==[3,1,3,3]
    print('PASS 4 native reviews, 4 repeated inputs, 1 repaired receipt, 0 duplicate writes')


with TemporaryDirectory() as tmp:
    exercise(Path(tmp).resolve(strict=True))
