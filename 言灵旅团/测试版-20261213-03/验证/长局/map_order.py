"""Print actual campaign status order and check unlocks. Temporary sample only."""
from pathlib import Path
from tempfile import TemporaryDirectory
import json,os,sys
root=Path(sys.argv[1]).resolve(strict=True)
build=json.loads((root/'unity-build.json').read_text())
sys.path.insert(0,str(root/'Player/Backend'))
os.environ.update(YL_CANDIDATE_DEMO_ONLY='1',YL_CONTENT_PACK=str(root/build['content_pack']),
                  YL_CONTENT_HISTORY=str(root/'content-studio/releases'))
from launch import App
with TemporaryDirectory() as tmp:
    game=App(Path(tmp)/'demo')
    try:
        rows=game.campaign.status()['stages']
        primary=[f'MOCK_P07_STAGE_{i:03d}' for i in range(1,26)]
        extra='CONTENT_STAGE_KILNWORK-DUEL.TARGET'
        print('content revision',build['content_revision'])
        print('pos  id  name  unlocked  prerequisites')
        for index,row in enumerate(rows,1):
            key=row['stage_id']
            prereq=game.campaign.catalog.stage(key)['prerequisites']
            print(index,key,row.get('name'),row['unlocked'],','.join(prereq) or '-')
            assert row['unlocked']==(key in [extra,primary[0]])
            if key in primary:
                pos=primary.index(key)
                assert prereq==([primary[pos-1]] if pos else [])
        assert len(rows)==26 and set(r['stage_id'] for r in rows)==set(primary+[extra])
    finally:game.close()
