import unittest,tempfile,sqlite3
from pathlib import Path
from contextlib import closing
from types import SimpleNamespace
from unittest.mock import patch
import auto_growth as ag
import equipment_system as eq

class AutoGrowthTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.db=Path(self.tmp.name)/'nav.sqlite';self.cid='004'
  with closing(sqlite3.connect(self.db)) as c,c:
   eq.schema(c)
   c.execute('INSERT INTO equipment_materials VALUES(?,?)',('远征强化晶石',1000))
   for key,item in eq.CATALOG.items():
    if item['rank']==1:c.execute('INSERT INTO equipment_inventory VALUES(?,?)',(key,3))
  self.calls=[];self.fail=False
  def train(cid,request,level):
   if self.fail:raise RuntimeError('level unavailable')
   if request not in self.calls:self.calls.append(request)
  self.app=SimpleNamespace(ui_db=self.db,eco=SimpleNamespace(roster=lambda:[{'character_id':self.cid}],train=train))
 def tearDown(self):self.tmp.cleanup()
 def plan(self,only=False):
  state=eq.view(self.db,{self.cid});ep=ag.equipment_plan(state,state['growth'][self.cid],self.cid,only)
  p=dict(character_id=self.cid,only_training=only,revision=state['revision'],equipment=ep,level=dict(before=1,after=2,cost=5),can_execute=True)
  p['fingerprint']=ag.digest(p);return p
 def body(self,p):return dict(character_id=self.cid,only_training=p['only_training'],fingerprint=p['fingerprint'],request_id='auto.test.0001')
 def amount(self):
  with closing(sqlite3.connect(self.db)) as c,c:return c.execute('SELECT amount FROM equipment_materials').fetchone()[0]
 def test_complete_and_replay(self):
  p=self.plan();before=self.amount()
  with patch.object(ag,'current_plan',return_value=p):
   self.assertTrue(ag.execute(self.app,self.body(p))['complete'])
   self.assertTrue(ag.execute(self.app,self.body(p))['replayed'])
  self.assertEqual(self.amount(),before-p['equipment']['cost']);self.assertEqual(len(self.calls),1)
  state=eq.view(self.db,{self.cid});self.assertEqual(len(state['loadouts']),6)
  ids=[x['item_id'] for x in p['equipment']['upgrades']];self.assertEqual(len(ids),len(set(ids)))
 def test_commit_before_checkpoint_crash(self):
  p=self.plan();real=eq.mutate
  def crash(*args):real(*args);raise RuntimeError('lost after commit')
  with patch.object(ag,'current_plan',return_value=p),patch.object(eq,'mutate',side_effect=crash):
   with self.assertRaises(RuntimeError):ag.execute(self.app,self.body(p))
  paid=self.amount();self.assertEqual(ag.preview(self.app,{'character_id':self.cid})['pending_request'],'auto.test.0001')
  self.assertTrue(ag.execute(self.app,self.body(p))['complete']);self.assertEqual(self.amount(),paid)
 def test_level_failure_resumes(self):
  p=self.plan(True);self.fail=True
  with patch.object(ag,'current_plan',return_value=p):
   with self.assertRaises(RuntimeError):ag.execute(self.app,self.body(p))
  paid=self.amount();self.fail=False
  ag.execute(self.app,self.body(p));self.assertEqual(self.amount(),paid);self.assertEqual(len(self.calls),1)
  self.assertFalse(eq.view(self.db,{self.cid})['loadouts'])
 def test_insufficient_rolls_back(self):
  p=self.plan();before=eq.view(self.db,{self.cid})
  with closing(sqlite3.connect(self.db)) as c,c:c.execute('UPDATE equipment_materials SET amount=0')
  with self.assertRaises(ValueError):eq.mutate(self.db,dict(op='equipmentAuto',character_id=self.cid,item_id=ag.digest(p['equipment']),slot='all',revision=p['revision'],request_id='atomic.test'),{self.cid})
  after=eq.view(self.db,{self.cid});self.assertEqual(before['loadouts'],after['loadouts']);self.assertEqual(before['revision'],after['revision']);self.assertEqual(before['growth'],after['growth'])
 def test_fill_only_with_no_crystals_does_not_upgrade_or_train(self):
  with closing(sqlite3.connect(self.db)) as c,c:c.execute('UPDATE equipment_materials SET amount=0')
  before=eq.view(self.db,{self.cid})
  selection=['fills']
  ep=ag.equipment_plan(before,before['growth'][self.cid],self.cid,False,selection)
  self.assertEqual(len(ep['fills']),6)
  self.assertEqual(ep['cost'],0)
  self.assertFalse(ep['skills'] or ep['upgrades'])
  p=dict(character_id=self.cid,only_training=False,revision=before['revision'],equipment=ep,level=None,can_execute=True,selection=selection)
  p['fingerprint']=ag.digest(p)
  body={**self.body(p),'selection':selection}
  with patch.object(ag,'current_plan',return_value=p):
   self.assertTrue(ag.execute(self.app,body)['complete'])
   self.assertTrue(ag.execute(self.app,body)['replayed'])
   with self.assertRaisesRegex(ValueError,'凭据冲突'):
    ag.execute(self.app,{**body,'selection':['fills','skills']})
  after=eq.view(self.db,{self.cid})
  self.assertEqual(len(after['loadouts']),6)
  self.assertEqual(after['growth'],before['growth'])
  self.assertEqual(after['materials'],before['materials'])
  self.assertEqual(self.calls,[])
 def test_stale_and_receipt_tamper_rejected(self):
  p=self.plan();bad=self.body(p);bad['fingerprint']='bad'
  with patch.object(ag,'current_plan',return_value=p):
   with self.assertRaises(ValueError):ag.execute(self.app,bad)
   ag.execute(self.app,self.body(p))
   with self.assertRaises(ValueError):ag.execute(self.app,bad)

 def test_other_characters_equipment_is_not_taken(self):
  key=next(k for k,v in eq.CATALOG.items() if v['slot']=='weapon' and v['rank']==3)
  with closing(sqlite3.connect(self.db)) as c,c:
   c.execute('INSERT INTO equipment_inventory VALUES(?,1)',(key,))
   c.execute('INSERT INTO equipment_loadout VALUES(?,?,?)',('other','weapon',key))
  p=self.plan()
  self.assertNotIn(key,[x['item_id'] for x in p['equipment']['fills']])
  with patch.object(ag,'current_plan',return_value=p):ag.execute(self.app,self.body(p))
  state=eq.view(self.db,{self.cid,'other'})
  self.assertIn(dict(character_id='other',slot='weapon',item_id=key),state['loadouts'])

if __name__=='__main__':unittest.main()
