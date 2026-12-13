"""Read-only backend sources, temporary demo data only. See 养成复验.md."""
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
import json,sys,os,sqlite3
if not __debug__ or len(sys.argv) not in (2,3):raise SystemExit("python growth_contract.py BACKEND [UPDATED_MODULES]")
sys.path.insert(0,sys.argv[1])
if len(sys.argv)==3:
    from importlib.machinery import PathFinder
    class Overlay:
        def find_spec(self,name,path,target=None):
            if path is None and name in ('equipment_system','study_adventure'):
                return PathFinder.find_spec(name,[sys.argv[2]])
    sys.meta_path.insert(0,Overlay())
base=Path(sys.argv[1]).resolve(strict=True)
root=base.parent.parent
build=json.loads((root/'unity-build.json').read_text())
os.environ.update(YL_CANDIDATE_DEMO_ONLY='1',YL_CONTENT_TEST='{}',
                  YL_CONTENT_PACK=str(root/build['content_pack']),
                  YL_CONTENT_HISTORY=str(root/'content-studio/releases'))
import equipment_system as eq
from launch import App
from study_adventure import locked
A,B='MOCK_P04_CHAR_001','MOCK_P04_CHAR_005'
F,S='装备合成碎片','角色记忆碎片'
from battle_worker import Encounter
import study_adventure
assert all(Path(m.__file__).resolve().parent==Path(sys.argv[-1]).resolve() for m in [eq,study_adventure])
C='CONTENT_CHAR_LINGZHI'
errors=[]
def observe(name,ok,values):
    print(name,'PASS' if ok else 'FAIL',values,flush=True)
    if not ok:errors.append(name)
def run(d):
    app=App(d)
    try:
        assert Path(app.ui_db).resolve().is_relative_to(d)
        def db():return closing(sqlite3.connect(app.ui_db))
        def invoke(body):return json.loads(json.dumps(locked(app,body),ensure_ascii=False))
        def inventory():return invoke(dict(op='equipmentInventory'))
        def request(v,op):return dict(op=op,character_id=A,request_id='synthetic.03.'+op,revision=v['revision'])
        def state():
            tables=('equipment_inventory','equipment_loadout','equipment_materials','equipment_version',
                    'equipment_commands','equipment_ledger','equipment_growth','character_blossom','character_profile')
            with db() as conn:return [tuple(conn.execute('SELECT * FROM '+table+' ORDER BY rowid')) for table in tables]
        def safe_send(body,abort_at_ledger=False):
            previous=state()
            if abort_at_ledger:
                with db() as conn,conn:
                    conn.execute("CREATE TRIGGER stop_ledger BEFORE INSERT ON equipment_ledger BEGIN SELECT RAISE(ABORT,'fail while recording material cost'); END")
                try:invoke(body)
                except sqlite3.IntegrityError as ex:assert 'fail while recording' in str(ex)
                else:raise AssertionError('expected interrupted transaction')
                assert state()==previous
                with db() as conn,conn:conn.execute('DROP TRIGGER stop_ledger')
            a=invoke(body);after=state();b=invoke(body)
            assert after==state() and a['revision']==b['revision']==body['revision']+1
            for data in (a,b):
                if not all(data.get(k)==initial[k] for k in ('profile','affinity')):
                    errors.append(body['op']+' lost profile or affinity')
            return a
        def material(v,name):return next(m['amount'] for m in v['materials'] if m['name']==name)
        def hero(v):
            return next(m['combat_stats'] for m in v['characters'] if m['character_id']==A)
        def preview(v,op):return v['previews'][A][op]
        def blocked(body,error):
            before=state()
            try:invoke(body)
            except ValueError as exc:assert error in str(exc),exc
            else:raise AssertionError('unexpected command acceptance')
            assert before==state()
        eq.sync_expedition(app.ui_db,dict(inventory={F:60,S:19}))
        initial=inventory()
        rows=[initial['profile'][cid] for cid in (A,B,C)]
        observe('W64 details',len({m['line'] for m in rows})==3 and not any('四张' in m['tip'] for m in rows),rows)
        assert not initial['player']['growth_ready']
        base_stats=hero(initial)
        assert len(initial['fill_previews'][A])==6 and sum(q['auto_shards'] for q in initial['fill_previews'][A])==60
        assert preview(initial,'blossom')['missing']==1
        before=state()
        inventory()  # declining the preview submits no mutation
        assert before==state()
        fill=safe_send(request(initial,'equipmentFillEmpty'))
        assert material(fill,F)==0 and material(fill,S)==19 and len(fill['loadouts'])==6
        p=preview(fill,'equipmentRankUp')
        assert p['can_execute'] and p['skill_cap']==5 and p['after_skill_cap']==10
        observe('W63 six slots',fill['player']['growth_ready']==1,[fill['growth'][A]['rank_note'],fill['player']['growth_ready']])
        observe('W64 response',not errors or all('lost profile' not in e for e in errors),sorted({'profile','affinity'} & set(fill)))
        assert not preview(fill,'blossom')['can_execute']
        blocked(request(fill,'blossom'),'不足')
        stale=request(initial,'equipmentRankUp')
        blocked(stale,'刷新')
        rank=safe_send(request(fill,'equipmentRankUp'),True)
        assert not rank['loadouts'] and rank['growth'][A]['rank']==2
        for key,delta in eq.RANK_UP_BONUS.items():
            assert hero(rank)[key]==hero(fill)[key]+delta
            assert hero(rank)[key]==base_stats[key]+delta+sum(r['bonuses'][key] for r in initial['fill_previews'][A])
        assert not rank['player']['growth_ready'] and all(hero(rank)[k]==v for k,v in p['after'].items())
        print('Rank',p['before'],p['after'],p['effect_text'],'memory 19 rejected')
        eq.sync_expedition(app.ui_db,dict(inventory={F:60,S:20}))
        enough=inventory();p=preview(enough,'blossom')
        assert p['can_execute'] and p['cost']=={S:20} and enough['player']['growth_ready']==1
        star=safe_send(request(enough,'blossom'),True)
        assert material(star,S)==material(star,F)==0
        assert star['growth'][A]['star']==2 and star['growth'][A]['invested']==20
        assert all(hero(star)[k]==hero(rank)[k]+v for k,v in eq.STAR_BONUS.items())
        assert preview(star,'blossom')['missing']==40 and not star['player']['growth_ready']
        print('Star',p['before'],p['after'],'20 paid, next 40')
        app.close()
        app=App(d)
        assert all(hero(inventory())[k]==v for k,v in p['after'].items())
        adm=app.campaign.admit('MOCK_P07_STAGE_001',study=True,manual_study=True)
        assert all('rank_note' not in g and 'blossom_note' not in g for g in adm['party']['equipment_growth'].values())
        uid=next(m['unit_id'] for m in adm['party']['members'] if m['character_id']==A)
        with TemporaryDirectory(dir=d) as scratch:
            check=Encounter(adm,Path(scratch))
            try:
                frame=check.core.snapshot(adm['battle_id']).value
                row=next(u for u in frame['units'] if u['unit_id']==uid)
                actual=dict(max_hp=row['max_hp'],attack=check.foe.volley_attacks[uid],defense=check.foe.defenses[uid])
                print('Reopened campaign, first frame',actual)
                assert actual==p['after']
            finally:check.journal.close()
        with db() as conn,conn:
            conn.execute('UPDATE character_profile SET tip=? WHERE character_id=?',('保留既有的个性化说明',B))
            conn.execute('UPDATE character_profile SET original=0 WHERE character_id=?',(A,))
            raw=list(conn.execute('SELECT * FROM character_profile ORDER BY character_id'))
        customized=inventory()
        assert customized['profile'][B]['tip']=='保留既有的个性化说明'
        assert customized['profile'][A]['original']==0
        for cid in (A,B):
            stored=next(r for r in raw if r[0]==cid)
            assert tuple(customized['profile'][cid][k] for k in ('title','line','tip','original'))==stored[1:]
        with db() as conn:assert list(conn.execute('SELECT * FROM character_profile ORDER BY character_id'))==raw
        assert not (d/'study-adventure'/'demo'/'collection.anki2').exists()
        print('PASS preview, interruption and replay, stale revision, reload, battle projection, custom details')
    finally:app.close()

print('runtime',sys.platform,sys.version.split()[0],build['content_revision'])
with TemporaryDirectory() as td:run(Path(td).resolve())
if errors:raise SystemExit('FAIL '+' / '.join(sorted(set(errors))))
print('All checks passed')
