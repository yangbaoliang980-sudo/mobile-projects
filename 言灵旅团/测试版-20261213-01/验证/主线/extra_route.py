"""Independent content node. Isolated synthetic save and equipment only.
python -B -X utf8 extra_route.py EXTRACTED_WINDOWS_PACKAGE
"""
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
import json, os, sqlite3, sys
if not __debug__ or len(sys.argv)!=2: raise SystemExit(__doc__)
root=Path(sys.argv[1]).resolve(strict=True)
build=json.loads((root/'unity-build.json').read_text())
sys.path.insert(0,str(root/'Player/Backend'))
os.environ.update(YL_CANDIDATE_DEMO_ONLY='1', YL_CONTENT_TEST='{}',
                  YL_CONTENT_PACK=str(root/build['content_pack']),
                  YL_CONTENT_HISTORY=str(root/'content-studio/releases'))
from launch import App
from study_battle import run
import equipment_system as equipment
from equipment_drops import award, player_experience_receipt

def counters(app):
    with closing(sqlite3.connect(app.ui_db)) as db:
        return (db.execute('SELECT COUNT(*) FROM equipment_receipts').fetchone()[0],
                db.execute('SELECT COUNT(*) FROM player_exp_receipts').fetchone()[0],
                db.execute('SELECT total_battles FROM player_profile WHERE id=1').fetchone()[0],
                db.execute("SELECT amount FROM equipment_materials WHERE name='冒险扭蛋券'").fetchone()[0],
                db.execute('SELECT SUM(cards),SUM(correct) FROM study_day_counts').fetchone())

def exercise(folder):
    storage=folder/'memo'
    app=App(storage)
    try:
        print('backend',sys.platform,sys.version.split()[0],build['content_revision'],flush=True)
        print('synthetic party equipment attack +30000, volley.normal.4 commands, no reviews',flush=True)
        assert Path(app.ui_db).resolve().is_relative_to(folder)
        with closing(sqlite3.connect(app.ui_db)) as db,db:
            equipment.schema(db)
            for m in app.eco.party()['members']:
                db.execute('INSERT INTO equipment_growth(character_id,rank,hp,attack,defense) VALUES(?,1,0,30000,0)',(m['character_id'],))
        sid='CONTENT_STAGE_KILNWORK-DUEL.TARGET'
        stages=app.campaign.status()['stages']
        rows={s['stage_id']:s for s in stages}
        ids=[f'MOCK_P07_STAGE_{i:03d}' for i in range(1,26)]
        assert set(rows)==set(ids+[sid])
        assert {k for k,v in rows.items() if v['unlocked']}=={ids[0],sid}
        for i,key in enumerate(ids):
            assert app.campaign.catalog.stage(key)['prerequisites']==([ids[i-1]] if i else [])
        print('main stages',len(ids),'prerequisites checked, final',rows[ids[-1]]['name'],
              'other entry',rows[sid]['route_name'],rows[sid]['name'],flush=True)
        for n,expected in enumerate(('FIRST_CLEAR','REPEAT_CLEAR'),1):
            before=app.eco.status()['balance']
            admission=app.campaign.admit(sid,study=True)
            app.close()
            app=App(storage)
            assert app.campaign.admit(sid,study=True)==admission
            arena=folder/f'round{n}'
            arena.mkdir()
            args=dict(directory=str(arena),admission=admission)
            cache={}
            f=run(args,cache)
            initial_hp=sum(u['hp'] for u in f['units'] if u['side']=='ENEMY')
            for seq in range(3):
                if f['outcome']!='ONGOING':break
                actor=next(u['unit_id'] for u in f['units'] if u['side']=='PLAYER' and u['hp']>0)
                target=next(u['unit_id'] for u in f['units'] if u['side']=='ENEMY' and u['hp']>0)
                cmd=dict(command_id=f'kiln.{seq}',kind='PLAY_CARD',expected_revision=f['revision'],
                         payload=dict(actor_id=actor,target_ids=[target],card_instance_id='volley.normal.4'))
                f=run(dict(args,command=cmd),cache)['frame']
            assert f['outcome']=='WIN'
            end=run(dict(args,terminal=True),cache)
            bid=admission['battle_id']
            def settle():return app.campaign.settle(bid,end['snapshot'],end['result'])
            credit=settle()
            assert not credit['duplicate'] and credit['decision']==expected
            after=app.eco.status()
            assert before==after['balance']==0
            session=dict(id=bid,admission=admission,frame=f,settlement=credit,log=[])
            drops=award(app.ui_db,session)
            xp=player_experience_receipt(app.ui_db,bid)
            assert len(drops)==7 and 20<=xp<=30
            assert counters(app)==(n,n,n,n,(0,0))
            replay=settle()
            assert replay['duplicate'] and replay['transaction_id']==credit['transaction_id']
            assert award(app.ui_db,session)==drops
            assert counters(app)==(n,n,n,n,(0,0))
            assert app.eco.status()==after
            updated={s['stage_id']:s for s in app.campaign.status()['stages']}
            assert updated[sid]['valid_confirmed_clear'] and updated[sid]['first_clear_consumed']
            assert all(updated[key]['unlocked']==(i==0) for i,key in enumerate(ids))
            print('independent',n,'hp',initial_hp,credit['decision'],'tokens',after['balance'],
                  'drop rows',len(drops),'player XP',xp,'tickets',n,'replay stable, main route unchanged',flush=True)
        print('PASS independent chapter, two admissions reopened, no duplicate rewards',flush=True)
    finally:app.close()
with TemporaryDirectory(dir=Path.cwd()) as tmp:exercise(Path(tmp).resolve())
