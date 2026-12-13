"""Verify the production account check with an empty temporary profile and no network."""
from pathlib import Path
from tempfile import TemporaryDirectory
import json,os,socket,sys
if not __debug__ or os.name!='nt' or len(sys.argv)!=2:
    raise SystemExit('Use the bundled Windows Python with GAME_ROOT.')
game=Path(sys.argv[1]).resolve(strict=True)
assert os.environ.get('YL_CANDIDATE_DEMO_ONLY')!='1'
def offline(event,args):
    if event.startswith('socket.connect') or event=='socket.getaddrinfo':
        raise RuntimeError('Network is outside this test')
sys.addaudithook(offline)
with TemporaryDirectory(dir=Path(__file__).resolve().parent) as td:
    root=Path(td).resolve()
    for key in ('APPDATA','LOCALAPPDATA','USERPROFILE','HOME','TEMP','TMP'):
        (root/key).mkdir()
        os.environ[key]=str(root/key)
    runtime=game/'Runtime'
    assert Path(sys.executable).resolve()==(runtime/'Python/python.exe').resolve()
    os.environ.update(YL_GAME_PYTHON=sys.executable,YL_ANKI_PYTHON=sys.executable,
        YL_ANKI_PACKAGES=str(runtime/'AnkiPackages'),
        YL_CONTENT_PACK=str(game/json.loads((game/'unity-build.json').read_text())['content_pack']),
        YL_CONTENT_HISTORY=str(game/'content-studio/releases'))
    sys.path.insert(0,str(game/'Player/Backend'))
    from launch import App
    from study_adventure import handle
    save=root/'empty'
    save.mkdir()
    app=App(save)
    try:
        assert handle(app,dict(op='profiles'))['profiles']==[]
        try:handle(app,dict(op='accountSync'))
        except ValueError as e:
            assert '请先关联 AnkiWeb 档案' in str(e),repr(str(e))
            print('PASS production sync entry requests a linked AnkiWeb profile. Offline only.')
        else:raise AssertionError('Expected the unlinked account check')
    finally:app.close()
