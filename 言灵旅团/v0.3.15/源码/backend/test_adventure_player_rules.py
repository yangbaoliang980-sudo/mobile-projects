from contextlib import closing
import unittest,tempfile,sqlite3
from pathlib import Path
from copy import deepcopy
import equipment_system as eq
from equipment_drops import award
from economy.service import Economy
from level_training import quote
from player_level_rules import level_for,require_upgrade

class AdventureRulesTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name);self.path=self.root/'navigation.sqlite3'
  with closing(sqlite3.connect(self.path)) as db,db:eq.schema(db)
 def tearDown(self):self.tmp.cleanup()
 def session(self,key,outcome='WIN'):
  return dict(id=key,settlement={'decision':'COMMIT'},frame={'outcome':outcome},admission={'stage_id':'test-stage','party':{'character_skills':'learning-skills-v1'}},log=[])
 def test_victory_reward_exactly_once_and_repeat_stage(self):
  award(self.path,self.session('battle-one'));award(self.path,self.session('battle-one'))
  self.assertEqual(eq.player_snapshot(self.path)['gacha_tickets'],1)
  award(self.path,self.session('battle-two'));award(self.path,self.session('lost','LOSE'))
  self.assertEqual(eq.player_snapshot(self.path)['gacha_tickets'],2)
  with closing(sqlite3.connect(self.path)) as db,db:self.assertEqual(db.execute('select count(*) from player_exp_receipts').fetchone()[0],2)
 def test_zero_stamina_does_not_block_or_change_balance(self):
  with closing(sqlite3.connect(self.path)) as db,db:db.execute('update player_profile set stamina=0')
  eq.spend_stamina(self.path,3,'entry-test')
  p=eq.player_snapshot(self.path);self.assertTrue(p['stamina_unlimited']);self.assertEqual(p['stamina'],0)
 def test_single_pull_is_atomic_replay_safe(self):
  award(self.path,self.session('battle-one'));state=eq.view(self.path,{'test'})
  body=dict(op='singlePull',character_id='test',revision=state['revision'],request_id='single-test-001',accuracy=0)
  first=eq.mutate(self.path,body,{'test'});again=eq.mutate(self.path,body,{'test'})
  self.assertEqual(first['recruit_result']['results'],again['recruit_result']['results'])
  self.assertEqual(len(first['recruit_result']['results']),1)
  self.assertEqual(eq.player_snapshot(self.path)['gacha_tickets'],0)
  with self.assertRaises(ValueError):eq.mutate(self.path,{**body,'revision':first['revision'],'request_id':'single-test-002'},{'test'})
  self.assertEqual(eq.player_snapshot(self.path)['gacha_tickets'],0)
 def test_rating_does_not_change_recruit_odds_or_receipts(self):
  for index,accuracy in enumerate((0,1)):
   award(self.path,self.session('review-rate-'+str(index)))
   state=eq.view(self.path,{'test'})
   body=dict(op='singlePull',character_id='test',revision=state['revision'],
             request_id='fixed-rate-'+str(index),accuracy=accuracy)
   result=eq.mutate(self.path,body,{'test'})['recruit_result']
   self.assertEqual(result['accuracy'],accuracy)
   self.assertEqual(result['single_rate'],eq.RECRUIT_P_BASE)
   self.assertEqual(eq.mutate(self.path,body,{'test'})['recruit_result'],result)
  self.assertEqual(eq.player_snapshot(self.path)['gacha_tickets'],0)
 def test_player_exp_gate_and_old_character_preservation(self):
  eco=Economy(self.root);meta=eco.store.snapshot().records['meta'].value;cid=meta['characters'][0]['character_id']
  self.assertEqual(level_for(eco),1)
  with self.assertRaises(ValueError):require_upgrade(eco,1)
  self.assertFalse(quote(eco,cid,'small')['can_use'])
  with closing(sqlite3.connect(self.path)) as db,db:eq.grant_battle_exp(db,'level-test',100)
  self.assertEqual(level_for(eco),2);require_upgrade(eco,1)
  old=deepcopy(meta);old['characters'][0]['level']=5
  p=quote(eco,cid,'small',meta=old);self.assertFalse(p['can_use']);self.assertEqual(p['to_level'],5)
  with closing(sqlite3.connect(self.path)) as db,db:db.execute('update player_profile set player_level=6')
  self.assertEqual(quote(eco,cid,'large',meta=old)['max_level'],6)
  self.assertGreater(eco.meta_wallet.catalog.cost(cid,'LEVEL',5)['requires_xp_total'],eco.meta_wallet.catalog.cost(cid,'LEVEL',4)['requires_xp_total'])

if __name__=='__main__':unittest.main()
