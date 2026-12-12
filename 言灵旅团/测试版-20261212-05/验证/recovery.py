"""Windows-only, fresh demo. Reopen at each simulated process restart."""
import sys
import json
import sqlite3
from contextlib import closing
import os
import tempfile
from pathlib import Path

root = Path(sys.argv[1]).resolve(strict=True)
sys.path.insert(0, str(root/'Player/Backend'))
os.environ.update(YL_ANKI_PYTHON=str(root/'Runtime/Python/python.exe'),
                  YL_ANKI_PACKAGES=str(root/'Runtime/AnkiPackages'),
                  YL_CANDIDATE_DEMO_ONLY='1')
from launch import App
from study_adventure import handle
from study_battle import run


def exercise(d):
    app = App(d)
    try:
        s = handle(app, dict(op='start'))['session']
        assert len(s['hand']) == 4
        if '--low-attack' in sys.argv:
            # Match the original test_volley_v3 low-attack fixture to force a second hand.
            for member in s['admission']['party']['members']:
                member['stats']['attack'] = 1
            s['cfg']['limit'] = 100
            with closing(sqlite3.connect(d/'study-adventure/session.sqlite')) as db, db:
                db.execute('update items set v=? where k=?',(json.dumps(s),'active'))
        for i in range(4):
            b = dict(battle=s['id'], revision=s['frame']['revision'],
                     token=s['hand'][0]['token'], target='enemy1', rating=3)
            b['request'] = handle(app, dict(b,op='front'))['selected']['request']
            assert handle(app, dict(b,op='back'))['html']
            app.close()
            app = App(d)
            s = handle(app, dict(b,op='rate'))['session']
            again = handle(app, dict(b,op='rate'))['session']
            assert len(s['log']) == len(again['log']) == i+1
            print('reviews', i+1, 'retry OK', flush=True)
        assert s['pending_action']
        run(dict(admission=s['admission'],directory=str(d/'study-adventure'/s['id']),
                 command=s['pending_action']))
        app.close()
        app = App(d)
        for _ in range(2):
            s = handle(app, dict(op='recover', battle=s['id']))['session']
            assert len(s['action_log']) == 1 and len(s['log']) == 4
        assert s['frame']['outcome']=='WIN' or s['hand'], s.get('draw_issue')
        if '--low-attack' in sys.argv:
            assert s['frame']['outcome'] == 'ONGOING' and len(s['hand']) == 4
        print('recovery OK', s['frame']['outcome'], 'next hand', len(s['hand']))
    finally:
        app.close()


with tempfile.TemporaryDirectory() as tmp:
    exercise(Path(tmp))
