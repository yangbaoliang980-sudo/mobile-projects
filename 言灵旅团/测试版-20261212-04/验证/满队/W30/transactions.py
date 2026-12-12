"""Read-only queries must not change transactions or mask mismatched directories."""
import sys,tempfile,pathlib,sqlite3,contextlib,os
from unittest.mock import patch
sys.path.insert(0,str(pathlib.Path(sys.argv[1]).resolve()))
os.environ.update(YL_CANDIDATE_DEMO_ONLY="1")
from economy.service import Economy
from interop.service import Interop,EVENT_ID
with tempfile.TemporaryDirectory() as tmp:
 root=pathlib.Path(tmp)
 economy=Economy(root)
 reader=Interop(root,query_economy=economy)
 result=reader.query_demo()
 assert not result['durable']
 with patch('economy.service.Economy',wraps=Economy) as calls:
  submitted=reader.deliver_demo()
  assert calls.call_count==1 and submitted['durable']
  checked=reader.query_demo()
  assert calls.call_count==1 and checked['receipt']==submitted['receipt']
  print('PASS write bound to original Economy path, query reuses same-store instance')
 with contextlib.closing(sqlite3.connect(reader.journal)) as db:
  assert db.execute('select count(*),max(attempts) from deliveries').fetchone()==(1,1)
  assert Interop(root).query_demo()['receipt']==checked['receipt']
  print('PASS one transaction after two reads including standalone transport')
 try:
  Interop(root/'different',query_economy=economy)
 except ValueError as e:
  assert str(e)=='QUERY_ECONOMY_DIRECTORY_MISMATCH'
  print('PASS other root rejected')
 else:raise AssertionError('mismatched root')
 try:
  reader.deliver_demo(drop_reply=True)
 except (OSError,ValueError,RuntimeError):
  assert reader.query_demo()['receipt']==checked['receipt']
  print('PASS lost reply recovery with same receipt')
 else:raise AssertionError('lost reply accepted')
