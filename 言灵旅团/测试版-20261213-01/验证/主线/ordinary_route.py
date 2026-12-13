"""Default or five starters on a new temporary save, synthetic worker actions.
python -B -X utf8 ordinary_route.py EXTRACTED_WINDOWS_PACKAGE [five]
"""
from pathlib import Path
from tempfile import TemporaryDirectory
import json, os, sys

if not __debug__ or len(sys.argv)<2 or sys.argv[2:] not in ([],['five']): raise SystemExit(__doc__)
five=sys.argv[2:]==['five']
root=Path(sys.argv[1]).resolve(strict=True)
build=json.loads((root/'unity-build.json').read_text())
sys.path.insert(0,str(root/'Player/Backend'))
os.environ.update(YL_CANDIDATE_DEMO_ONLY='1',YL_CONTENT_PACK=str(root/build['content_pack']),
                  YL_CONTENT_HISTORY=str(root/'content-studio/releases'))
from launch import App
from study_battle import run

def exercise(folder):
    app=App(folder/'fresh')
    try:
        print('backend',sys.platform,sys.version.split()[0],build['content_revision'],flush=True)
        if five:
            ids=[f'MOCK_P04_CHAR_{i:03d}' for i in range(1,6)]
            command=(ids,'test.five.roster',app.eco.party()['revision'])
            assert not app.eco.set_party(*command)['duplicate']
            assert app.eco.set_party(*command)['duplicate']
            assert [m['character_id'] for m in app.eco.party()['members']]==ids
        print(('five starters' if five else 'default party')+', synthetic volley.normal.4, living actors only, no training or Anki',flush=True)
        balance=app.eco.status()['balance']
        for stage in range(1,6 if five else 26):
            sid=f'MOCK_P07_STAGE_{stage:03d}'
            battle=app.campaign.admit(sid,study=True)
            arena=folder/sid
            arena.mkdir()
            args=dict(directory=str(arena),admission=battle)
            cache={}
            f=run(args,cache)
            def living(side):return sorted([u for u in f['units'] if u['side']==side and u['hp']>0],key=lambda u:u['slot'])
            hp=sum(u['hp'] for u in living('ENEMY'))
            pending=[]
            turn=-1
            for k in range(400):
                if f['outcome']!='ONGOING':break
                if turn!=f['turn']:
                    turn=f['turn']
                    pending=[u['unit_id'] for u in living('PLAYER')]
                valid=[u['unit_id'] for u in living('PLAYER')]
                pending=[u for u in pending if u in valid]
                cmd=dict(command_id=f'fresh.{k}',kind='END_TURN',expected_revision=f['revision'],payload={})
                if pending:
                    cmd.update(kind='PLAY_CARD',payload=dict(actor_id=pending.pop(0),
                               target_ids=[living('ENEMY')[0]['unit_id']],card_instance_id='volley.normal.4'))
                f=run(dict(args,command=cmd),cache)['frame']
            assert f['outcome']!='ONGOING'
            end=run(dict(args,terminal=True),cache)
            def settle():return app.campaign.settle(battle['battle_id'],end['snapshot'],end['result'])
            receipt=settle()
            after=app.eco.status()
            replay=settle()
            assert not receipt['duplicate'] and replay['duplicate'] and receipt['transaction_id']==replay['transaction_id']
            assert app.eco.status()==after
            views={s['stage_id']:s for s in app.campaign.status()['stages']}
            win=f['outcome']=='WIN'
            assert views[sid]['valid_confirmed_clear']==win
            assert receipt['decision']==('FIRST_CLEAR' if win else 'NO_CLEAR')
            if stage<25: assert views[f'MOCK_P07_STAGE_{stage+1:03d}']['unlocked']==win
            assert after['balance']-balance==(views[sid]['first_tokens'] if win else 0)
            print('stage',stage,'turn',turn,'commands',k,'enemy',hp,'->',sum(u['hp'] for u in living('ENEMY')),
                  'living',len(living('PLAYER')),f['outcome'],receipt['decision'],'balance',after['balance'],
                  'duplicate stable','next_unlocked',win if stage<25 else None,flush=True)
            balance=after['balance']
            if not win:break
        print('PASS settlement verified through stage',stage,flush=True)
    finally:app.close()
with TemporaryDirectory(dir=Path.cwd()) as t:exercise(Path(t))
