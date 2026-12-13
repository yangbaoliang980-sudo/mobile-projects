"""Temporary SQLite only. python -B -X utf8 test_quick_gear.py BACKEND01 [NEW_BACKEND]"""
from contextlib import closing
from concurrent.futures import ThreadPoolExecutor
from importlib.util import spec_from_file_location, module_from_spec
from pathlib import Path
from tempfile import TemporaryDirectory
import sqlite3, sys, unittest

if not __debug__ or len(sys.argv) not in (2,3):
    raise SystemExit(__doc__)
sys.path[:0]=sys.argv[1:][::-1]
import equipment_system as eq
import auto_growth
assert Path(eq.__file__).parent==Path(sys.argv[-1]).resolve()
spec=spec_from_file_location('previous_gear',Path(sys.argv[1])/'equipment_system.py')
old=module_from_spec(spec)
spec.loader.exec_module(old)
A,B='MOCK_P04_CHAR_001','MOCK_P04_CHAR_002'
STATS={m:dict(max_hp=100,attack=20,defense=10) for m in (A,B)}
F,S='装备合成碎片','角色记忆碎片'
X,Y,Z='travel_blade','travel_blade_r2','travel_blade_r3'

class Gear(unittest.TestCase):
    def setUp(self):
        self.temp=TemporaryDirectory(prefix='sample-gear-')
        self.addCleanup(self.temp.cleanup)
        self.path=Path(self.temp.name)/'demo.sqlite'
        self.index=0
        with self.db() as db,db:old.schema(db)
    def db(self):
        return closing(sqlite3.connect(self.path))
    def seed(self,items=None,frag=0,star=0,worn=()):
        with self.db() as db,db:
            db.executemany('INSERT INTO equipment_inventory VALUES(?,?)',(items or {}).items())
            db.executemany('INSERT INTO equipment_materials VALUES(?,?)',((F,frag),(S,star)))
            db.executemany('INSERT INTO equipment_loadout VALUES(?,?,?)',worn)
    def read(self,mod=eq):
        return mod.view(self.path,set(STATS),STATS)
    def state(self):
        with self.db() as db:
            return tuple(tuple(db.execute('SELECT * FROM '+t+' ORDER BY rowid')) for t in (
                'equipment_inventory','equipment_loadout','equipment_materials','equipment_version',
                'equipment_commands','equipment_ledger','equipment_growth','character_blossom'))
    def item(self,key):return next(i for i in self.read()['items'] if i['item_id']==key)
    def fragments(self):return next(m['amount'] for m in self.read()['materials'] if m['name']==F)
    def req(self,op='equipmentEquip',item=Z,slot='weapon',cid=A):
        self.index+=1
        return dict(op=op,item_id=item,character_id=cid,slot=slot,revision=self.read()['revision'],
                    request_id='sample.gear.'+str(self.index))
    def send(self,req,mod=eq):return mod.mutate(self.path,req,set(STATS))
    def replay(self,req):
        self.send(req)
        state=self.state()
        self.send(req)
        self.assertEqual(state,self.state())
    def test_01_recipe_without_fragments(self):
        self.seed({X:9})
        req=self.req()
        self.replay(req)
        self.assertEqual((self.item(X)['owned'],self.item(Z)['owned'],self.item(Z)['available']),(0,1,0))
        self.assertEqual(self.read()['loadouts'][0]['item_id'],Z)
    def test_02_mixed_and_other_member(self):
        self.seed({X:3,Y:2},10,worn=((B,'weapon',X),))
        p=self.item(Z)
        print('mixed',p.get('auto_note'),flush=True)
        self.assertTrue(p['can_equip'] and p['auto_craft'])
        self.assertEqual(p['auto_shards'],10)
        self.replay(self.req())
        self.assertEqual([self.item(k)['owned'] for k in (X,Y,Z)],[1,0,1])
        self.assertEqual(self.fragments(),0)
        self.assertEqual({(r['character_id'],r['item_id']) for r in self.read()['loadouts']},{(B,X),(A,Z)})
        self.assertEqual(sum(r['amount'] for r in self.read()['ledger'] if r['name']==F),10)
    def test_03_existing_and_old_receipt(self):
        self.seed({Z:1,Y:3,X:9},90)
        req=self.req()
        self.send(req,old)
        state=self.state()
        self.send(req)
        self.assertEqual(self.state(),state)
        self.replay(self.req())
        self.assertEqual([self.item(k)['owned'] for k in (X,Y,Z)],[9,3,1])
        self.assertEqual(self.fragments(),90)
        self.assertFalse(self.read()['ledger'])
        with self.assertRaisesRegex(ValueError,'冲突'):self.send(dict(req,item_id=X))
    def test_04_short_by_one_and_worn_replacement(self):
        self.seed({X:3,Y:2},9,worn=((A,'weapon',X),))
        cmd=self.req()
        state=self.state()
        with self.assertRaises(ValueError):self.send(cmd)
        self.assertEqual(state,self.state())
        p=self.item(Z)
        self.assertFalse(p['can_equip'])
        self.assertIn('还差 1 ',p['auto_note'])
        with self.db() as db,db:db.execute('UPDATE equipment_materials SET amount=10 WHERE name=?',(F,))
        self.replay(self.req())
        self.assertEqual(self.item(X)['available'],1)
        self.assertEqual(self.item(Z)['available'],0)
    def test_05_preview_and_shared_budget(self):
        self.seed({Y:1,X:1},29,worn=((B,'weapon',X),))
        before=self.read()
        plan=before['fill_previews'][A]
        print('quick fill',[(r['slot'],r['item_id'],r.get('auto_note')) for r in plan],flush=True)
        self.assertEqual(before,self.read())
        self.assertEqual(len(plan),3)
        self.assertEqual(plan[0]['item_id'],Y)
        self.assertFalse(plan[0]['auto_craft'])
        self.assertEqual(sum(r['auto_shards'] for r in plan),20)
        self.replay(self.req('equipmentFillEmpty',None,None))
        state=self.read()
        self.assertEqual(self.fragments(),9)
        self.assertEqual({(r['slot'],r['item_id']) for r in plan},
                         {(r['slot'],r['item_id']) for r in state['loadouts'] if r['character_id']==A})
        self.assertFalse(state['fill_previews'][A])
        self.assertEqual(self.item(X)['owned']-self.item(X)['available'],
                         sum(r['item_id']==X for r in state['loadouts']))
    def test_06_fill_empty_rollback(self):
        self.seed(frag=60)
        cmd=self.req('equipmentFillEmpty',None,None)
        with self.db() as db,db:
            db.execute("CREATE TRIGGER fail_slot BEFORE INSERT ON equipment_loadout WHEN NEW.slot='armor2' BEGIN SELECT RAISE(ABORT,'simulated failure'); END")
        previous=self.state()
        with self.assertRaisesRegex(sqlite3.IntegrityError,'simulated failure'):self.send(cmd)
        self.assertEqual(self.state(),previous)
        with self.db() as db,db:db.execute('DROP TRIGGER fail_slot')
        self.replay(cmd)
        self.assertEqual((self.fragments(),len(self.read()['loadouts'])),(0,6))
        self.assertEqual(sum(r['amount'] for r in self.read()['ledger'] if r['name']==F),60)
    def test_07_duplicate_threads_and_stale_request(self):
        self.seed(frag=90)
        cmd=self.req()
        with ThreadPoolExecutor(max_workers=2) as pool:
            list(pool.map(self.send,[cmd,cmd]))
        self.assertEqual((self.fragments(),self.item(Z)['owned'],self.read()['revision']),(0,1,1))
        state=self.state()
        with self.assertRaisesRegex(ValueError,'刷新'):self.send(dict(cmd,request_id='sample.stale.1'))
        self.assertEqual(self.state(),state)
    def test_08_growth_preview(self):
        self.seed({X:6,'guard_mail':6,'healing_ring':6},star=300)
        p=self.read()['previews'][A]['equipmentRankUp']
        self.assertEqual(p['cost']['当前穿戴装备'],6)
        self.assertFalse(p['can_execute'])
        self.assertEqual(p['missing'],6)
        for rank in (2,3,4):
            self.replay(self.req('equipmentFillEmpty',None,None))
            view=self.read()
            p=view['previews'][A]['equipmentRankUp']
            self.assertTrue(p['can_execute'])
            self.assertEqual((p['after_rank'],p['skill_cap'],p['after_skill_cap']),(rank,5*(rank-1),5*rank))
            member=dict(character_id=A,stats=STATS[A])
            self.assertEqual(p['before'],{k:eq.character_projection(view,member)['combat_stats'][k] for k in STATS[A]})
            self.replay(self.req('equipmentRankUp',None,None))
            after=self.read()
            self.assertEqual(p['after'],{k:eq.character_projection(after,member)['combat_stats'][k] for k in STATS[A]})
            self.assertFalse(after['loadouts'])
            print('rank',rank,p['cost_text'],p['effect_text'],p['before'],p['after'],flush=True)
        for star in (2,3,4,5,6):
            view=self.read()
            p=view['previews'][A]['blossom']
            self.assertTrue(p['can_execute'])
            self.assertEqual((p['after_star'],p['cost'][S]),(star,(star-1)*20))
            self.replay(self.req('blossom',None,None))
            after=self.read()
            self.assertEqual(p['after'],{k:eq.character_projection(after,member)['combat_stats'][k] for k in STATS[A]})
            self.assertEqual(view['memory_shards']-after['memory_shards'],(star-1)*20)
            print('star',star,p['cost_text'],p['effect_text'],p['before'],p['after'],flush=True)
        self.assertFalse({'blossom','equipmentRankUp'}&set(after['previews'][A]))
        self.assertIn('满',after['growth'][A]['blossom_note'])
        self.assertIn('最高',after['growth'][A]['rank_note'])
    def test_09_insufficient_stars_and_bad_slot(self):
        self.seed(star=19,frag=90)
        p=self.read()['previews'][A]['blossom']
        self.assertFalse(p['can_execute'])
        self.assertEqual(p['missing'],1)
        for cmd in (self.req('blossom',None,None),self.req(slot='armor'),self.req(cid='not-in-roster')):
            before=self.state()
            with self.assertRaises(ValueError):self.send(cmd)
            self.assertEqual(self.state(),before)
    def test_10_auto_growth_never_spends_fragments(self):
        self.seed(frag=90)
        inventory=self.read()
        plan=auto_growth.equipment_plan(inventory,inventory['growth'][A],A,False,['fills'])
        self.assertEqual(plan,dict(fills=[],upgrades=[],skills=[],cost=0))
        with self.assertRaises(ValueError):
            self.send(self.req('equipmentAuto',auto_growth.digest(plan),'selected:fills'))
        self.assertEqual(self.fragments(),90)
    def test_11_existing_stock_first(self):
        self.seed({Z:1,Y:3,X:9},90)
        req=self.req()
        self.replay(req)
        self.assertEqual([self.item(k)['owned'] for k in (X,Y,Z)],[9,3,1])
        self.assertEqual(self.fragments(),90)
        self.assertFalse(self.read()['ledger'])
    def test_12_note_lengths_and_exact_prices(self):
        self.seed(frag=90)
        for row in self.read()['items']:
            self.assertEqual(row['auto_shards'],{1:10,2:30,3:90}[row['rank']])
            self.assertTrue(row['can_equip'] and row['auto_craft'])
            self.assertLessEqual(len(row['auto_note']),26)
        self.assertLessEqual(len(self.read()['growth'][A]['rank_note']),30)
        self.assertLessEqual(len(self.read()['growth'][A]['blossom_note']),30)
        for op in ('equipmentRankUp','blossom'):
            p=self.read()['previews'][A][op]
            self.assertLessEqual(len(p['effect_text']),27)
            self.assertLessEqual(len(p['cost_text']),28)
if __name__=='__main__':
    print(sys.platform,sys.version.split()[0],'isolated synthetic SQLite only',flush=True)
    unittest.main(argv=[sys.argv[0]],verbosity=2)
