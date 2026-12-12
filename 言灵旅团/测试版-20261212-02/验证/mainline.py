"""Windows portable package only. Run Runtime/Python/python.exe -B -X utf8 mainline.py GAME_DIR."""
from pathlib import Path
from tempfile import TemporaryDirectory
import os, sys, json
from uuid import uuid4
root=Path(sys.argv[1]).resolve(strict=True)
backend=root/'Player/Backend'
sys.path.insert(0,str(backend))
os.environ.update(YL_GAME_PYTHON=str(root/'Runtime/Python/python.exe'),
                  YL_ANKI_PYTHON=str(root/'Runtime/Python/python.exe'),
                  YL_ANKI_PACKAGES=str(root/'Runtime/AnkiPackages'),
                  YL_CANDIDATE_DEMO_ONLY='1',
                  YL_CONTENT_PACK=str(root/json.loads((root/'unity-build.json').read_text())['content_pack']),
                  YL_CONTENT_HISTORY=str(root/'content-studio/releases'))
from launch import App
from study_adventure import handle

def play(d):
    app=App(d)
    def op(name,**data):return handle(app,dict(op=name,**data))
    try:
        assert op('labyrinth', action='status')['environment']['demo']
        for index in range(3):
            stages=app.campaign.status()['stages']
            stage=stages[index]
            print('stage',stage['stage_id'],stage['unlocked'], 'first award',stage['first_tokens'],flush=True)
            assert stage['unlocked']
            req=dict(stage=stage['stage_id'],request=uuid4().hex)
            s=op('start',**req)['session']
            assert s['id']==op('start',**req)['session']['id']
            for i in range(450):
                if s['frame']['outcome']!='ONGOING':break
                if any(s.get(k) for k in ['pending_action','pending_end','pending','sentry_wait','timeline','overlay_exit']):
                    s=op('recover',battle=s['id'])['session']
                    continue
                assert s['hand'],s.get('draw_issue')
                enemy=next(u for u in sorted(s['frame']['units'],key=lambda u:u['slot']) if u['side']=='ENEMY' and u['hp']>0)
                b=dict(battle=s['id'],revision=s['frame']['revision'],token=s['hand'][0]['token'],target=enemy['unit_id'],rating=3)
                b['request']=op('front',**b)['selected']['request']
                assert op('back',**b)['html']
                s=op('rate',**b)['session']
                print('reviews',len(s['log']),'turn',s['frame']['turn'],flush=True)
            print('outcome',s['frame']['outcome'],'actions',len(s['action_log']),flush=True)
            assert s['frame']['outcome']!='ONGOING'
            settled=op('settle',battle=s['id'])['session']
            assert op('settle',battle=s['id'])['session']['settlement']==settled['settlement']
            print('credited',settled['settlement']['credited'],flush=True)
            if s['frame']['outcome']!='WIN':break
            assert app.campaign.status()['stages'][index+1]['unlocked']
            print('unlocked',index+2,flush=True)
    finally:app.close()

with TemporaryDirectory(dir=Path.cwd()) as tmp:play(Path(tmp))
