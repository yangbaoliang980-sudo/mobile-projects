"""Only use with the 93-rating demo created by manual04.py full. Never use with player data."""
import os,sys,json,time,uuid
from pathlib import Path
from tempfile import TemporaryDirectory
root=Path(sys.argv[1]).resolve(strict=True)
assert len(sys.argv) in (2,3)
sys.path.insert(0,str(root/'Player/Backend'))
if len(sys.argv)>2:sys.path.insert(0,str(Path(sys.argv[2]).resolve(strict=True)))
for key in ['YL_GAME_PYTHON','YL_ANKI_PYTHON']:os.environ[key]=str(root/'Runtime/Python/python.exe')
os.environ.update(YL_ANKI_PACKAGES=str(root/'Runtime/AnkiPackages'),
                  YL_CANDIDATE_DEMO_ONLY='1',
                  YL_CONTENT_PACK=str(root/json.loads((root/'unity-build.json').read_text())['content_pack']),
                  YL_CONTENT_HISTORY=str(root/'content-studio/releases'))
from launch import App
from study_adventure import handle
t0=time.monotonic()

def log(*args):print(f'{time.monotonic()-t0:.1f}s',*args,flush=True)

def visit():
    import sqlite3, contextlib
    d=Path.cwd()/'W16-fixture'
    assert d.is_dir() and (d/'study-adventure/demo/collection.anki2').is_file()
    # Restrict reuse to this exact synthetic, full sample created by manual04.
    assert (d/'sample-only.marker').read_text()=='manual04-full'
    with contextlib.closing(sqlite3.connect(d/'study-adventure/session.sqlite')) as db:
        s=json.loads(db.execute("select v from items where k='active'").fetchone()[0])
    assert s['source']['demo'] and Path(s['source']['file']).resolve()==(d/'study-adventure/demo/collection.anki2').resolve()
    assert s['admission']['stage_id']=='CONTENT_STAGE_KILNWORK-DUEL.TARGET'
    assert len(s['log'])==93 and not s['hand'] and s['frame']['outcome']=='ONGOING'
    assert len(s['action_log'])==24 and len(s['action_log'][-1]['action']['ratings'])==1
    app=App(d)
    def op(name):return handle(app,dict(op=name,battle=s['id'],unity_view=True))
    try:
        notes=op('preflight')['notes']
        first=op('refreshEmpty')
        nxt=op('refreshEmpty')
        a=first['session']; b=nxt['session']
        assert a['hand']==b['hand'] and nxt['refresh_count']==0
        assert a['frame']==s['frame']==b['frame'] and a['charge']==s['charge']==b['charge']
        status=handle(app,dict(op='status'))['session']
        assert len(status['log'])==93 and len(status['action_log'])==24
        assert a['hand'] or not notes
        if a['hand']:assert a['action']['required']==len(a['hand'])
        log('same sample confirmed, 93 ratings, 24 actions, last single card')
        log('notes',notes,'dealt',len(a['hand']),'second refresh',nxt['refresh_count'],'turn',a['frame']['turn'])
        log('hint',a.get('draw_issue'))
    finally:app.close()
visit()
