from contextlib import closing
import unittest, tempfile, sqlite3, json, uuid
from pathlib import Path
import party_library as lib
class Presets(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.path=Path(self.tmp.name)/'navigation.sqlite3'
  with closing(sqlite3.connect(self.path)) as db, db:
   db.execute('CREATE TABLE party_presets(slot INTEGER PRIMARY KEY,members TEXT NOT NULL)')
   db.execute('INSERT INTO party_presets VALUES(1,?)',(json.dumps(['a','b']),));lib.initialize(db)
 def tearDown(self):self.tmp.cleanup()
 def state(self):
  with closing(sqlite3.connect(self.path)) as db, db:return lib.project(db),dict(db.execute('SELECT slot,members FROM party_presets'))
 def body(self,op,slot,**kw):return dict(op=op,slot=slot,revision=self.state()[0]['revision'],request_id=str(uuid.uuid4()),**kw)
 def test_migration_copy_clear_metadata_and_restart(self):
  self.assertEqual(json.loads(self.state()[1][1]),['a','b'])
  for op,slot,kw in [('rename',1,dict(name='主力')),('groupName',2,dict(name='练习')),('copy',11,dict(source=1)),('clear',1,{})]:lib.mutate(self.path,self.body(op,slot,**kw),['a','b','c'])
  meta,rows=self.state();self.assertNotIn(1,rows);self.assertEqual(json.loads(rows[11]),['a','b']);self.assertEqual(meta['names']['1'],'主力');self.assertEqual(meta['groups']['2'],'练习')
  with closing(sqlite3.connect(self.path)) as db, db:lib.initialize(db)
  self.assertEqual(self.state(),(meta,rows))
 def test_conflict_overwrite_and_idempotency(self):
  b=self.body('save',1,members=['c'])
  with self.assertRaises(ValueError):lib.mutate(self.path,b,['a','b','c'])
  b['overwrite']=True;r=lib.mutate(self.path,b,['a','b','c']);self.assertEqual(lib.mutate(self.path,b,['a','b','c']),r)
  self.assertEqual(self.state()[0]['revision'],1)
  b['members']=['a']
  with self.assertRaises(ValueError):lib.mutate(self.path,b,['a','b','c'])
  b=self.body('clear',1);b['revision']=0
  with self.assertRaises(ValueError):lib.mutate(self.path,b,['a','b','c'])
  self.assertEqual(json.loads(self.state()[1][1]),['c'])
 def test_invalid_members_and_names_are_atomic(self):
  original=self.state()
  for members in ([],['a','a'],['unknown'],list('abcdef')):
   with self.assertRaises(ValueError):lib.mutate(self.path,self.body('save',50,members=members),list('abcdef'))
  for name in ('',' '*3,'abcdefghijkl','bad\nname'):
   with self.assertRaises(ValueError):lib.mutate(self.path,self.body('rename',1,name=name),['a'])
  self.assertEqual(self.state(),original)
 def test_metadata_atomic_and_legacy_default(self):
  self.assertEqual(self.state()[0]['tags'],{})
  original=self.state()
  with self.assertRaises(ValueError):lib.mutate(self.path,self.body('metadata',1,name='主力',tag='invalid'),['a','b'])
  self.assertEqual(self.state(),original)
  b=self.body('metadata',1,name='任务队',tag='quest');result=lib.mutate(self.path,b,['a','b'])
  self.assertEqual(lib.mutate(self.path,b,['a','b']),result)
  meta,rows=self.state();self.assertEqual(meta['names']['1'],'任务队');self.assertEqual(meta['tags']['1'],'quest');self.assertEqual(meta['revision'],1)
  with closing(sqlite3.connect(self.path)) as db,db:lib.initialize(db)
  self.assertEqual(self.state(),(meta,rows))
if __name__=='__main__':unittest.main()
