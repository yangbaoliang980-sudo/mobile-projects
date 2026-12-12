"""Windows portable package only. Run Runtime/Python/python.exe -B -X utf8 stages.py GAME_DIR."""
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

from study_battle import run

def play(d):
    app=App(d/"app")
    try:
        def stages():
            return {s["stage_id"]:s for s in app.campaign.status()["stages"]}
        for i in range(1,4):
            key=f"MOCK_P07_STAGE_{i:03d}"
            assert stages()[key]["unlocked"]
            admission=app.campaign.admit(key,study=True)
            assert app.campaign.admit(key,study=True)==admission
            party=admission["party"]
            path=d/key
            path.mkdir()
            args=dict(admission=admission,directory=str(path))
            cache={}
            f=run(args,cache)
            for seq in range(60):
                hp=[u['hp'] for u in f['units'] if u['side']=='ENEMY']
                print(key,seq,f['turn'],hp,f['outcome'],flush=True)
                if f["outcome"]!="ONGOING":break
                actor=party["members"][min(2,seq%4)]["unit_id"]
                target=next(u["unit_id"] for u in sorted(f["units"],key=lambda u:u["slot"]) if u["side"]=="ENEMY" and u["hp"]>0)
                cmd=dict(command_id=f"try.{seq}",kind="PLAY_CARD",expected_revision=f["revision"],payload=dict(actor_id=actor,target_ids=[target],card_instance_id="volley.normal.4"))
                if seq%4==3:cmd.update(kind="END_TURN",payload={})
                f=run(dict(args,command=cmd),cache)["frame"]
            assert f['outcome']!='ONGOING'
            end=run(dict(args,terminal=True),cache)
            def settle():return app.campaign.settle(admission["battle_id"],end["snapshot"],end["result"])
            credit=settle()
            assert not credit["duplicate"] and settle()["duplicate"]
            assert credit["transaction_id"]==settle()["transaction_id"]
            print("settlement",credit["decision"],"repeat ok",flush=True)
            if f["outcome"]!="WIN":break
            assert stages()[f"MOCK_P07_STAGE_{i+1:03d}"]["unlocked"]
    finally:app.close()

with TemporaryDirectory(dir=Path.cwd()) as tmp:play(Path(tmp))
