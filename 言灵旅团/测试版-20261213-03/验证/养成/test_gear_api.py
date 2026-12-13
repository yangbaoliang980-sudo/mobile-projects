"""Isolated backend, no Windows file lock, game window or Anki process.
python -B -X utf8 test_gear_api.py BACKEND01 [UPDATED_BACKEND]
"""
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
import json,sys,os,sqlite3
if not __debug__ or len(sys.argv) not in (2,3):raise SystemExit(__doc__)
sys.path[:0]=sys.argv[1:][::-1]
root=Path(sys.argv[1]).resolve(strict=True).parent.parent
build=json.loads((root/'unity-build.json').read_text())
os.environ.update(YL_CANDIDATE_DEMO_ONLY='1',YL_CONTENT_TEST='{}',
                  YL_CONTENT_PACK=str(root/build['content_pack']),
                  YL_CONTENT_HISTORY=str(root/'content-studio/releases'))
import equipment_system as eq
from launch import App
from study_adventure import locked
assert Path(eq.__file__).parent.resolve()==Path(sys.argv[-1]).resolve()
F,S='装备合成碎片','角色记忆碎片'
def run(d):
    app=App(d)
    try:
        assert Path(app.ui_db).resolve().is_relative_to(d)
        cid=app.eco.roster()[0]['character_id']
        def apply(body):
            result=json.loads(json.dumps(locked(app,body),ensure_ascii=False))
            assert len(result['items'])==18
            assert all({'can_equip','auto_craft','auto_note','auto_shards'}<=set(item) for item in result['items'])
            assert all({'rank_note','blossom_note'}<=set(g) for g in result['growth'].values())
            assert all({'auto_craft','auto_note','auto_shards'}<=set(q) for q in result['fill_previews'][cid])
            return result
        def read():return apply(dict(op='equipmentInventory'))
        def state(v):
            return (len([r for r in v['loadouts'] if r['character_id']==cid]),
                    next(m['amount'] for m in v['materials'] if m['name']==F),v['memory_shards'],
                    v['growth'][cid]['rank'],v['growth'][cid]['star'])
        def cmd(view,op,suffix,**kw):
            return dict(op=op,request_id='sample.api.'+suffix,revision=view['revision'],character_id=cid,**kw)
        def verify(body,expect):
            answer=apply(body)
            assert state(answer)==expect
            again=apply(body)
            for checked in ('loadouts','growth','previews','fill_previews','revision','materials','items','ledger'):
                assert answer[checked]==again[checked]
            print(body['op'],expect,answer['growth'][cid]['rank_note'],answer['growth'][cid]['blossom_note'],flush=True)
            return answer
        def blocked(body,text):
            previous=read()
            try:apply(body)
            except ValueError as exc: assert text in str(exc),str(exc)
            else:raise AssertionError('unexpected acceptance')
            after=read()
            assert state(previous)==state(after) and previous['revision']==after['revision']
        with closing(sqlite3.connect(app.ui_db)) as db,db:
            eq.schema(db)
            db.execute("INSERT INTO equipment_inventory VALUES('travel_blade',3)")
        eq.sync_expedition(app.ui_db,dict(inventory={F:43,S:19}))
        v=read()
        assert state(v)==(0,43,19,1,1)
        v=verify(cmd(v,'equipmentEquip','one',item_id='travel_blade_r2',slot='weapon'),(1,43,19,1,1))
        assert len(v['fill_previews'][cid])==4
        v=verify(cmd(v,'equipmentFillEmpty','fill'),(5,3,19,1,1))
        assert v['previews'][cid]['equipmentRankUp']['missing']==1
        assert v['previews'][cid]['blossom']['missing']==1
        blocked(cmd(v,'equipmentRankUp','tooearly'),'空槽')
        blocked(cmd(v,'blossom','short'),'不足')
        stale=cmd(v,'equipmentFillEmpty','stale')
        eq.sync_expedition(app.ui_db,dict(inventory={F:53,S:20}))
        blocked(stale,'刷新')
        v=verify(cmd(read(),'equipmentFillEmpty','last'),(6,3,20,1,1))
        for op,expected in [('equipmentRankUp',(0,3,20,2,1)),('blossom',(0,3,0,2,2))]:
            p=v['previews'][cid][op]
            assert p['can_execute']
            v=verify(cmd(v,op,op),expected)
            current=next(m['combat_stats'] for m in v['characters'] if m['character_id']==cid)
            assert p['after']=={k:current[k] for k in p['after']}
            print(op,p['cost_text'],p['effect_text'],p['before'],p['after'],flush=True)
        expected=state(v)
        app.close()
        app=App(d)
        assert state(read())==expected
        party=app.eco.party()
        eq.pin(app.ui_db,party)
        assert all('rank_note' not in g and 'blossom_note' not in g for g in party['equipment_growth'].values())
        assert not (d/'study-adventure'/'demo'/'collection.anki2').exists()
        print('PASS reload, stale command, no Anki, no UI strings in admission')
    finally:app.close()
print(sys.platform,sys.version.split()[0],build['content_revision'],'(slots, equipment fragments, memory, rank, stars)',flush=True)
with TemporaryDirectory() as tmp:run(Path(tmp).resolve())
