"""Test-only synthetic equipment projection, no collection or review access.
python -B -X utf8 progress_route.py EXTRACTED_WINDOWS_PACKAGE
"""
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
import json, os, sqlite3, sys, time

if not __debug__ or len(sys.argv)!=2: raise SystemExit(__doc__)
root=Path(sys.argv[1]).resolve(strict=True)
backend=root/'Player/Backend'
build=json.loads((root/'unity-build.json').read_text())
sys.path.insert(0,str(backend))
os.environ.update(YL_CANDIDATE_DEMO_ONLY='1',YL_CONTENT_PACK=str(root/build['content_pack']),
                  YL_CONTENT_HISTORY=str(root/'content-studio/releases'))
from launch import App
from study_battle import run
from stage_runtime.projection import progress_view
from economy.service import FrozenMessage
import equipment_system

ids=[f'MOCK_P07_STAGE_{i:03d}' for i in range(1,26)]
def progress(app,clears):
    snap=app.eco.store.snapshot()
    state=snap.records['stage']
    view=progress_view(FrozenMessage(state.payload),app.campaign.catalog).value
    rows={s['stage_id']:s for s in view['stages']}
    for ix,key in enumerate(ids):
        row=rows[key]
        assert row['unlocked']==(ix<=clears)
        assert row['first_clear_consumed']==row['valid_confirmed_clear']==(ix<clears)
    chapter=next(c for c in view['chapters'] if c['chapter_id']==rows[ids[0]]['chapter_id'])
    assert chapter['complete']==(clears==len(ids))
    assert len(state.value['first_clears'])==clears and not view['active_battle_id']
    return app.eco._status(snap)['balance'],snap.state_sha256

def main(folder):
    start=time.monotonic()
    app=App(folder/'synth')
    try:
        stages=app.campaign.catalog.value['stages']
        print('backend',sys.platform,sys.version.split()[0],build['content_revision'],'catalog',len(stages),flush=True)
        print('synthetic party equipment attack +30000, volley.normal.4 commands, no review or Anki',flush=True)
        assert Path(app.ui_db).resolve().is_relative_to(folder)
        with closing(sqlite3.connect(app.ui_db)) as db,db:
            equipment_system.schema(db)
            for m in app.eco.party()['members']:
                db.execute('INSERT INTO equipment_growth(character_id,rank,hp,attack,defense) VALUES(?,1,0,30000,0)',(m['character_id'],))
        initial=progress(app,0)
        try: app.campaign.admit(ids[-1],study=True)
        except ValueError as e:
            print('locked final',str(e),flush=True)
            assert 'LOCKED_STAGE' in str(e)
        else:raise AssertionError('unexpected admission')
        assert progress(app,0)==initial
        before=initial[0]
        for i,key in enumerate(ids+[ids[-1]]):
            config=app.campaign.catalog.stage(key)
            admission=app.campaign.admit(key,study=True)
            if i in (0,4,5,23,24,25):assert app.campaign.admit(key,study=True)==admission
            battle_dir=folder/str(i)
            battle_dir.mkdir()
            args=dict(directory=str(battle_dir),admission=admission)
            cache={}
            f=run(args,cache)
            start_hp=sum(u['hp'] for u in f['units'] if u['side']=='ENEMY')
            for seq in range(20):
                if f['outcome']!='ONGOING':break
                actor=next(u['unit_id'] for u in f['units'] if u['side']=='PLAYER' and u['hp']>0)
                target=next(u['unit_id'] for u in f['units'] if u['side']=='ENEMY' and u['hp']>0)
                cmd=dict(command_id=f'route.{seq}',kind='PLAY_CARD',expected_revision=f['revision'],
                         payload=dict(actor_id=actor,target_ids=[target],card_instance_id='volley.normal.4'))
                if seq%4==3: cmd.update(kind='END_TURN',payload={})
                f=run(dict(args,command=cmd),cache)['frame']
            assert f['outcome']=='WIN'
            end=run(dict(args,terminal=True),cache)
            def settle():return app.campaign.settle(admission['battle_id'],end['snapshot'],end['result'])
            credit=settle()
            first=i<len(ids)
            expected='FIRST_CLEAR' if first else 'REPEAT_CLEAR' if config['repeat_enabled'] else 'REPEAT_DISABLED'
            assert credit['decision']==expected and not credit['duplicate']
            j=min(i+1,len(ids))
            after,h=progress(app,j)
            amount=config['first' if first else 'repeat']['tokens']
            assert after-before==amount,(before,after,amount)
            replay=settle()
            assert replay['duplicate'] and replay['transaction_id']==credit['transaction_id']
            assert replay['receipt']==credit['receipt'] and app.eco.store.snapshot().state_sha256==h
            print('stage',key[-3:],'hp',start_hp,'steps',seq,credit['decision'],'grant',amount,
                  'balance',after,'duplicate stable','clears',j,'elapsed',round(time.monotonic()-start,1),flush=True)
            before=after
        app.close()
        app=App(folder/'synth')
        assert progress(app,len(ids))==(before,h)
        replay=settle()
        assert replay['duplicate'] and replay['transaction_id']==credit['transaction_id']
        assert progress(app,len(ids))==(before,h)
        print('PASS 25 stages, final replay, reopened save and duplicate',flush=True)
    finally:app.close()

with TemporaryDirectory(dir=Path.cwd()) as tmp:main(Path(tmp).resolve())
