"""Run via the portable Windows Python, -I -B -X utf8 upgrade.py OLD_GAME_ROOT RELEASE_ROOT.
Only a new, anonymous, local Anki database in this script's scratch directory is used.
"""
from pathlib import Path
from contextlib import closing
from tempfile import TemporaryDirectory
import subprocess, json, os, pickle, sqlite3, site, sys

if not __debug__ or os.name!='nt' or len(sys.argv)!=3:raise SystemExit('Windows Python with assertions required')
game=Path(sys.argv[1]).resolve(strict=True)
release=Path(sys.argv[2]).resolve(strict=True)
assert (release/'Start-Yanling.cmd').read_bytes()==(game/'Start-Yanling.cmd').read_bytes()
backend=game/'Player/Backend'
build=json.loads((game/'unity-build.json').read_text(encoding='utf8'))
runtime=game/'Runtime'
name='OfflineFixture'
deck='LocalVocabulary'
assert os.environ.get('YL_CANDIDATE_DEMO_ONLY')!='1', 'Use clean release environment'
assert Path(sys.executable).resolve()==(runtime/'Python/python.exe').resolve()
with TemporaryDirectory(dir=Path(__file__).resolve().parent,prefix='yl-local-') as temp:
    root=Path(temp).resolve()
    assert not root.is_relative_to(game)
    for key in ('APPDATA','LOCALAPPDATA','USERPROFILE','HOME','TEMP','TMP'):
        folder=root/key
        folder.mkdir()
        os.environ[key]=str(folder)
    os.environ.update(YL_GAME_PYTHON=sys.executable,YL_ANKI_PYTHON=sys.executable,
                      YL_ANKI_PACKAGES=str(runtime/'AnkiPackages'),
                      YL_CONTENT_PACK=str(game/build['content_pack']),
                      YL_CONTENT_HISTORY=str(game/'content-studio/releases'))
    sys.path.insert(0,str(backend))
    site.addsitedir(os.environ['YL_ANKI_PACKAGES'])
    from anki.lang import set_lang
    from anki.collection import Collection
    from launch import App
    from study_adventure import handle, ACTIONS
    from anki_probe import desktop_profile
    set_lang('en_US')
    profiles=root/'APPDATA'/'Anki2'
    assert desktop_profile._root().resolve()==profiles
    dbfile=profiles/name/'collection.anki2'
    dbfile.parent.mkdir(parents=True)
    with closing(sqlite3.connect(profiles/'prefs21.db')) as con,con:
        con.execute('CREATE TABLE profiles(name TEXT PRIMARY KEY, data BLOB)')
        con.execute('INSERT INTO profiles VALUES(?,?)',(name,pickle.dumps({})))
    col=Collection(str(dbfile))
    try:
        did=col.decks.id(deck)
        for index in range(3):
            note=col.new_note(col.models.by_name('Basic'))
            note.fields=['prompt'+str(index),'answer'+str(index)]
            col.add_note(note,did)
        # The independent desk accepts due cards only. Seed only the fresh local fixture.
        col.sched.set_due_date(col.find_cards('deck:LocalVocabulary is:new'), '0')
        assert len(col.find_cards('is:due'))==3
    finally:col.close()
    assert Path(desktop_profile.profile_source(name)['file']).resolve()==dbfile
    save=root/'scratch'
    save.mkdir()
    def send(op,**kw):
        assert op in ('profiles','source','config','reviewDesk')
        return handle(app,dict(op=op,**kw))
    def desk(action,**kw):return send('reviewDesk',action=action,**kw)
    app=App(save)
    try:
        assert send('profiles')['profiles']==[dict(name=name,signed_in=False)]
        selected=send('source',demo=False,profile=name)
        assert selected['demo'] is False and selected['source_changed'] and selected['source']==name
        cfg=dict(selected['config'],decks=[deck],fallback=ACTIONS[0])
        send('config',cfg=cfg)
        print('PASS isolated offline profile discovered, selected and deck configured',flush=True)
        state=desk('open')
        assert state['demo'] is False and state['card']
        args=dict(id=state['id'],request=state['request'])
        assert desk('flip',**args)['face']
        assert desk('rate',rating=3,**args)['reviewed']==1
        following=desk('rate',rating=3,**args)['card']['id']
    finally:app.close()
    print("PASS previous Windows release reviewed 1 card, remaining session open", flush=True)
    # The new process uses the same profile, save path and database file.
    script = """
from pathlib import Path
import os,sys,json
release, save = (Path(v) for v in sys.argv[1:3])
sys.path.insert(0,str(release/'Player/Backend'))
from launch import App
from study_adventure import handle
app=App(save)
try:
    resumed=handle(app,dict(op='reviewDesk',action='open'))
    assert not resumed['demo'] and resumed['id']==sys.argv[3] and resumed['reviewed']==1
    assert resumed['card'] and resumed['card']['id']==int(sys.argv[4])
    assert handle(app,dict(op='reviewDesk',action='stop',id=resumed['id']))['ended']
    print("PASS release resumed same desk, source, next card and review count")
finally:app.close()
"""
    runtime=release/'Runtime'
    python=runtime/'Python/python.exe'
    os.environ.update(YL_GAME_PYTHON=str(python),YL_ANKI_PYTHON=str(python),
        YL_ANKI_PACKAGES=str(runtime/'AnkiPackages'),
        YL_CONTENT_PACK=str(release/build['content_pack']),
        YL_CONTENT_HISTORY=str(release/'content-studio/releases'))
    subprocess.run([str(python),'-I','-B','-X','utf8','-c',script,str(release),str(save),args['id'],str(following)],check=True)
    with closing(sqlite3.connect(dbfile.as_uri()+'?mode=ro',uri=True)) as con:
        answers=con.execute('select id,cid,ease from revlog where ease>0').fetchall()
    receipts=[tuple(json.loads(p.read_text(encoding='utf8'))['review'])
              for p in (save/'study-adventure/review-desk').glob('*.json')]
    assert answers==receipts and len(answers)==1 and answers[0][2]==3
    assert not (save/'study-adventure/demo/collection.anki2').exists()
    print('PASS non-demo flip, Good, replay, restart, 1 native review = 1 receipt. No sync requested.')
