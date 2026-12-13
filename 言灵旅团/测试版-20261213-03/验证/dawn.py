"""Windows portable package only. Run Runtime/Python/python.exe -B -X utf8 dawn.py GAME_DIR."""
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
    def reject(label,fn):
        try: fn()
        except ValueError as e:
            print(label, 'rejected', str(e), flush=True)
            return
        raise AssertionError(label)
    def status():return op('labyrinth',action='status')
    maze=status()
    assert maze['environment']['demo']
    total=0
    def action(name,**data):
        nonlocal maze,total
        req=dict(action=name,revision=maze['revision'],request=uuid4().hex,**data)
        maze=op('labyrinth',**req)
        again=op('labyrinth',**req)
        assert maze['revision']==again['revision'] and json.dumps(maze['run'],sort_keys=True)==json.dumps(again['run'],sort_keys=True)
        total+=1
        print(name,(maze['run'] or {}).get('phase'),maze['tickets'],'idempotent',flush=True)
    try:
        stages=app.campaign.status()['stages']
        closed=next(s for s in stages if not s['unlocked'])
        reject('locked stage',lambda:op('start',stage=closed['stage_id'],request=uuid4().hex))
        tickets=maze['tickets']
        guild=maze['guilds'][0]['id']
        reject('difficulty',lambda:action('depart', guild=guild,difficulty=2,practice=True))
        action('depart',guild=guild,difficulty=1,practice=True)
        action('initial',members=maze['run']['initial_allowed'][:3])
        for _ in range(8):
            if maze['run']['phase']=='map':break
            action('next',skip_join=True)
        run=maze['run']
        nodes=run['areas'][run['area']]
        locked=next(n for n in nodes if n['id'] not in run['available'])
        reject('unreachable node',lambda:action('node',choice=locked['id']))
        start=next(n for n in nodes if n['id'] in run['available'] and n['kind']=='normal')
        action('node',choice=start['id'])
        action('formation')
        run=maze['run']
        args=dict(labyrinth=run['id'],labyrinth_revision=maze['revision'],request=uuid4().hex)
        team=run['members'][:5]
        reject('duplicate member',lambda:op('start',**args,teams=[team,team[:1],[]]))
        reject('second team',lambda:op('start',**args,teams=[team[:1],team[1:],[]]))
        args['teams']=[team,[],[]]
        s=op('start',**args)['session']
        assert s['id']==op('start',**args)['session']['id']
        enemies=sorted((u for u in s['frame']['units'] if u['side']=='ENEMY'),key=lambda u:u['slot'])
        print('opponents', [u['hp'] for u in enemies], 'preview', [u['hp'] for u in run['enemy_preview']['enemies']],flush=True)
        assert len(s['hand'])==4
        reject('occupied node',lambda:op('labyrinth',action='retreat',request=uuid4().hex,revision=status()['revision']))
        reject('rear target',lambda:op('front',battle=s['id'],revision=s['frame']['revision'],token=s['hand'][0]['token'],target=enemies[-1]['unit_id']))
        for i in range(100):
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
            assert len(op('rate',**b)['session']['log'])==len(s['log'])
            print('reviews',len(s['log']),'turn',s['frame']['turn'],flush=True)
        print('outcome',s['frame']['outcome'],'actions',len(s['action_log']),flush=True)
        assert s['frame']['outcome']!='ONGOING'
        settled=op('settle',battle=s['id'])['session']
        first=status()
        assert op('settle',battle=s['id'])['session']['settlement']==settled['settlement']
        assert first['run']==status()['run']
        app.close()
        app=App(d)
        maze=status()
        assert maze['run']==first['run'] and tickets==maze['tickets']
        print('after reopen',maze['run']['phase'],maze['run']['money'],maze['run']['chests'],flush=True)
        action('retreat')
        assert maze['run'] is None and maze['tickets']==tickets
        print('PASS',total,'operations replayed')
    finally:app.close()

with TemporaryDirectory(dir=Path.cwd()) as tmp:play(Path(tmp))
