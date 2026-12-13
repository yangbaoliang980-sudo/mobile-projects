"""Temporary demo economies only. python -B test_checkpoint.py BACKEND05 [CANDIDATE_DIR]"""
import gc, json, sqlite3, sys, tempfile, unittest
from contextlib import closing
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import patch

if not __debug__ or len(sys.argv) not in (2, 3):
    raise SystemExit(__doc__)
sys.path[:0] = sys.argv[1:][::-1]
from economy.service import Economy
import equipment_system as eq
import auto_growth as ag
assert Path(ag.__file__).parent.resolve() == Path(sys.argv[-1]).resolve()
spec = spec_from_file_location('previous', Path(sys.argv[1]) / 'auto_growth.py')
old = module_from_spec(spec)
spec.loader.exec_module(old)
GEM = '远征强化晶石'
BAD = 'r' * 91
GOOD = 'r' * 90

class Checkpoint(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='demo-invoice-')
        eco = Economy(Path(self.tmp.name))
        self.app = NS(eco=eco, ui_db=eco.progression_path)
        with self.db() as db, db:
            eq.schema(db)
            eq.grant_battle_exp(db, 'sample.level', 100)
            db.execute('INSERT INTO equipment_materials VALUES (?,?)', (GEM,50))
        self.cid, self.other = [x['character_id'] for x in eco.roster()[:2]]
        eco.deliver('sample.review.01')
        self.pick = dict(character_id=self.cid, selection=['skills','level'])
        self.alt = dict(self.pick, character_id=self.other)
        self.plan = old.preview(self.app, self.pick)
        assert self.plan['level'] == dict(before=1,after=2,cost=4)
        assert self.plan['equipment']['cost'] == 20
        self.cmd = dict(self.pick, fingerprint=self.plan['fingerprint'], request_id=GOOD)
    def tearDown(self):
        del self.app
        gc.collect()
        self.tmp.cleanup()
    def db(self):
        return closing(sqlite3.connect(self.app.ui_db))
    def state(self):
        with self.db() as db:
            crystals = eq._material_amount(db, GEM)
            ledger = db.execute("SELECT COUNT(*) FROM equipment_ledger WHERE op='equipmentAuto'").fetchone()[0]
            rows = db.execute('SELECT stage,done FROM auto_growth_jobs ORDER BY rowid').fetchall()
        levels = [m['level'] for m in self.app.eco.roster()[:2]]
        return crystals,ledger,levels,self.app.eco.status()['balance'],rows
    def inject(self, paid=True, module=old):
        mutate = eq.mutate
        def crash(*args):
            if paid:
                mutate(*args)
            raise OSError('simulated interruption')
        with patch.object(eq, 'mutate', side_effect=crash), self.assertRaises(OSError):
            module.execute(self.app, self.cmd)
    def preview(self):
        before = self.state()
        restored = ag.preview(self.app, self.alt)
        self.assertEqual(restored.get('pending_request'), self.cmd['request_id'])
        self.assertEqual(restored['fingerprint'], self.cmd['fingerprint'])
        self.assertEqual(restored['selection'], self.cmd['selection'])
        self.assertEqual(before, self.state())
        price = (restored['equipment']['cost'], restored['crystal_have'],
                 (restored['level'] or {}).get('cost',0), restored['token_have'])
        print('preview gems cost/held, token cost/held', price, 'actual', before, flush=True)
        return restored,price
    def finish(self):
        self.assertTrue(ag.execute(self.app, self.cmd)['complete'])
        self.assertTrue(ag.execute(self.app, self.cmd)['replayed'])
        with self.assertRaisesRegex(ValueError,'冲突'):
            ag.execute(self.app, dict(self.cmd,fingerprint='not-original'))
        self.assertEqual(ag.preview(self.app,self.alt)['character_id'], self.other)
        print('after retry and replay',self.state(),flush=True)
    def test_a_commit_before_checkpoint(self):
        self.inject()
        self.assertEqual(self.state(),(30,1,[1,1],4,[(0,0)]))
        restored,price = self.preview()
        self.assertEqual(price,(0,30,4,4))
        self.assertFalse(restored['equipment']['skills'])
        self.finish()
        self.assertEqual(self.state(),(30,1,[2,1],0,[(2,1)]))
    def test_b_uncommitted_still_charged_once(self):
        self.inject(False,module=ag)
        self.assertEqual(self.preview()[1],(20,50,4,4))
        self.finish()
        self.assertEqual(self.state(),(30,1,[2,1],0,[(2,1)]))
    def test_c_other_member_spent_last_tokens(self):
        self.inject()
        self.app.eco.train(self.other,'demo.other.training',1)
        restored,price = self.preview()
        self.assertEqual(price,(0,30,4,0))
        self.assertIn('还差 4',restored['note'])
        with self.assertRaisesRegex(ValueError,'代币'):
            ag.execute(self.app,self.cmd)
        self.assertEqual(self.state(),(30,1,[1,2],0,[(1,0)]))
        self.app.eco.deliver('sample.review.02')
        self.finish()
        self.assertEqual(self.state(),(30,1,[2,2],0,[(2,1)]))
    def test_d_invalid_training_id(self):
        before = self.state()
        for identity in (BAD, 'a'*100, 'auto.含空格 001'):
            with self.assertRaises(ValueError) as failure:
                ag.execute(self.app, dict(self.cmd,request_id=identity))
            print('identifier length',len(identity),'refused',str(failure.exception),'after',self.state(),flush=True)
            self.assertEqual(self.state(), before)
            self.assertEqual(ag.preview(self.app,self.alt)['character_id'],self.other)
        self.finish()
        self.assertEqual(self.state(),(30,1,[2,1],0,[(2,1)]))
    def test_e_old_paid_invalid_id(self):
        self.cmd['request_id'] = BAD
        with self.assertRaisesRegex(ValueError,'identifier'):
            old.execute(self.app,self.cmd)
        self.assertEqual(self.state(),(30,1,[1,1],4,[(1,0)]))
        restored,price=self.preview()
        self.assertEqual(price,(0,30,4,4))
        self.assertIn('单独',restored['note'])
        with self.assertRaisesRegex(ValueError,'单独'):
            ag.execute(self.app,self.cmd)
        self.assertEqual(self.state(),(30,1,[1,1],4,[(1,0)]))
        self.app.eco.train(self.cid,'demo.accepted.training',1)
        self.assertEqual(self.preview()[1],(0,30,0,0))
        self.finish()
        self.assertEqual(self.state(),(30,1,[2,1],0,[(2,1)]))
    def test_f_old_unpaid_invalid_id(self):
        self.cmd['request_id']=BAD
        self.inject(False)
        self.assertEqual(self.state(),(50,0,[1,1],4,[(0,0)]))
        with self.assertRaises(ValueError):
            ag.execute(self.app,self.cmd)
        other=ag.preview(self.app,self.alt)
        self.assertEqual(other['character_id'],self.other)
        self.assertEqual(self.state(),(50,0,[1,1],4,[]))
    def test_g_other_equipment_receipt(self):
        self.inject()
        with self.db() as db, db:
            raw = json.loads(db.execute("SELECT payload FROM equipment_commands").fetchone()[0])
            raw[1]=self.other
            db.execute("UPDATE equipment_commands SET payload=?",(json.dumps(raw,ensure_ascii=False),))
        with self.assertRaisesRegex(ValueError,'冲突'):
            ag.execute(self.app,self.cmd)
        self.assertEqual(self.state(),(30,1,[1,1],4,[(0,0)]))
        with self.assertRaisesRegex(ValueError,'冲突'):
            ag.preview(self.app,self.alt)
        self.assertEqual(self.state(),(30,1,[1,1],4,[(0,0)]))
    def test_h_legacy_commit_without_checkpoint(self):
        self.cmd['request_id']=BAD
        self.inject()
        self.assertIn('单独', self.preview()[0]['note'])
        self.app.eco.train(self.cid,'demo.valid.training',1)
        self.finish()
        self.assertEqual(self.state(),(30,1,[2,1],0,[(2,1)]))

    def test_i_stage_one_missing_receipt(self):
        with patch.object(self.app.eco,'train',side_effect=OSError('simulated interruption')):
            with self.assertRaises(OSError):
                old.execute(self.app,self.cmd)
        with self.db() as db, db:
            db.execute('DELETE FROM equipment_commands WHERE request=?',(GOOD+'.equipment',))
        with self.assertRaisesRegex(ValueError,'凭据缺失'):
            ag.preview(self.app,self.alt)
        with self.assertRaisesRegex(ValueError,'凭据缺失'):
            ag.execute(self.app,self.cmd)
        self.assertEqual(self.state(),(30,1,[1,1],4,[(1,0)]))
    def test_j_skill_only_long_id(self):
        chosen = dict(self.pick,selection=['skills'])
        plan = ag.preview(self.app,chosen)
        self.cmd = dict(chosen,request_id='r'*100,fingerprint=plan['fingerprint'])
        self.finish()
        self.assertEqual(self.state(),(30,1,[1,1],4,[(2,1)]))

if __name__=='__main__':
    print(sys.platform,sys.version.split()[0],'(crystals, ledger rows, levels, tokens, [(stage,done)])',flush=True)
    unittest.main(argv=[sys.argv[0]],verbosity=2)
