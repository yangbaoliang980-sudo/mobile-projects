"""Cold-read benchmark using packaged content in a new isolated test store."""
from pathlib import Path
from time import monotonic,sleep
from tempfile import TemporaryDirectory
from unittest.mock import patch
import sys,os,json,contextlib,sqlite3
root=Path(sys.argv[1]).resolve()
sys.path.insert(0,str(root/"Player/Backend"))
os.environ.update(YL_CANDIDATE_DEMO_ONLY='1',YL_GAME_PYTHON=str(root/'Runtime/Python/python.exe'),YL_ANKI_PYTHON=str(root/'Runtime/Python/python.exe'),YL_ANKI_PACKAGES=str(root/'Runtime/AnkiPackages'))
os.environ.update(YL_CONTENT_PACK=str(root/json.loads((root/'unity-build.json').read_text())['content_pack']), YL_CONTENT_HISTORY=str(root/'content-studio/releases'))
from launch import App
from economy.service import Economy
from interop.service import Interop,EVENT_ID
with TemporaryDirectory() as tmp:
 app=App(Path(tmp))
 try:
  print(sys.platform,sys.version.split()[0],'new save ready',flush=True)
  def count():
   with contextlib.closing(sqlite3.connect(app.transport.journal)) as db:
    return db.execute('select count(*) from deliveries').fetchone()[0]
  calls=[]
  def slow(*args,**kwargs):
   calls.append(1)
   sleep(5.3)
   return Economy(*args,**kwargs)
  began=monotonic()
  with patch('economy.service.Economy',side_effect=slow):
   try:
    result=app.state()['learning']
   finally:
    print('state elapsed seconds',round(monotonic()-began,3),'reconstructed',len(calls),'outbox',count(),flush=True)
  assert not calls and not result['durable'] and not count()
  for n in range(2):
   t=monotonic()
   got=app.transport.query_demo()
   print('fresh query',n,round(monotonic()-t,3),'durable',got['durable'],flush=True)
   assert got==result and count()==0
  app.eco.deliver(EVENT_ID)
  latest=app.transport.query_demo()
  assert latest['durable'] and latest['receipt'] and not count()
  print('same process reread after separate fixture commit truthful; no outbox synthesized')
  t2=Interop(Path(tmp)/'other')
  assert t2._held_view()['query']['state']=='QUARANTINED'
  assert latest['award_authorized'] is False
  try:
   Interop(Path(tmp)/'other',query_economy=app.eco)
  except ValueError as e:
   assert str(e)=='QUERY_ECONOMY_DIRECTORY_MISMATCH'
  else:
   raise AssertionError('accepted another store')
  print('PASS')
 finally:
  app.close()
  import gc
  gc.collect()
