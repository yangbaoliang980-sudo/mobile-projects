"""Reproduce economic checks using new processes, isolated temporary databases."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT.parent))
from economy.service import Economy, FrozenMessage, p11, p17, WalletBinding, UNIT

def command(path, op, *args):
    return [sys.executable,"-B","-X","utf8",str(Path(__file__).resolve()),"worker",str(path),op,*args]

def worker(path,op,*args):
    economy=Economy(path)
    if op=="crash":
        hit=args[0]
        def fault(point,conn):
            if point==hit:
                # #2 is the joint P11/P17 grant; #1 only persists the input inbox.
                seq=conn.execute("select count(*) from transactions").fetchone()[0] if conn is not None else 0
                if conn is not None and seq >= (2 if hit=="after_sql_commit" else 1):
                    os._exit(77)
        economy.store.fault=fault
        return economy.deliver("review-1")
    return getattr(economy,op)(*args)

class Checks(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path=Path(self.temp.name)/"game"
    def run_process(self,op,*args):
        return json.loads(subprocess.check_output(command(self.path,op,*args)))
    def test_restart_duplicate(self):
        self.assertEqual(self.run_process("status")["balance"],0)
        first=self.run_process("deliver","review-1")
        self.assertEqual((first["state"],first["balance"],first["sequence"]),("APPLIED",4,2))
        duplicate=self.run_process("deliver","review-1")
        restarted=self.run_process("query","review-1")
        for key in ("transaction_id","receipt","proof","balance","state_sha256","sequence"):
            self.assertEqual(first[key],duplicate[key])
            self.assertEqual(first[key],restarted[key])
        self.assertTrue(duplicate["duplicate"])
        print("process restart / duplicate / query", first["transaction_id"],first["proof"]["receipt_sha256"])
    def test_four_ratings_and_reversal(self):
        e=Economy(self.path)
        for i,rating in enumerate(("Again","Hard","Good","Easy"),1):
            self.assertEqual(e.deliver("evt-"+str(i),rating)["balance"],i*4)
        self.assertEqual(e.undo("evt-2","Hard")["balance"],12)
        self.assertEqual(e.undo("evt-2","Hard")["balance"],12)
        self.assertEqual(e.query("evt-2","Hard")["state"],"REVERTED")
    def test_one_id_different_rating(self):
        e=Economy(self.path)
        e.deliver("evt-1","Again")
        after=e.deliver("evt-1","Easy")
        self.assertEqual(after["balance"],4)
        self.assertNotEqual(after["state"],"APPLIED")
    def test_spend_and_undo(self):
        e=Economy(self.path)
        with self.assertRaises(ValueError): e.train(p17.CHARS[0],"try-empty")
        e.deliver("review-1")
        r=e.train(p17.CHARS[0],"train-1")
        self.assertEqual((r["balance"],r["party"]["members"][0]["level"]),(0,2))
        self.assertTrue(e.train(p17.CHARS[0],"train-1")["duplicate"])
        r=e.undo("review-1")
        self.assertEqual((r["balance"],r["state"]),(0,"PENDING_RECONCILIATION"))
        self.assertEqual(e.party()["members"][0]["level"],2)
        meta=e.store.snapshot().records["meta"].value
        lot=next(x for x in meta["wallet"]["lots"] if x["source"]["source_kind"]=="STUDY")
        self.assertEqual((lot["quantity"],lot["spent"],lot["available"]),(4,4,0))
        self.assertEqual(e.query("review-1")["state"],"PENDING_RECONCILIATION")
    def test_concurrent_process_delivery(self):
        self.run_process("status")
        children=[subprocess.Popen(command(self.path,"deliver","review-1"),stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE) for _ in range(4)]
        receipts=[]
        for p in children:
            out,err=p.communicate(timeout=60)
            self.assertEqual(p.returncode,0,err)
            receipts.append(json.loads(out)["receipt"])
        self.assertEqual(len({p["sequence"] for p in receipts}),1)
        self.assertEqual(self.run_process("status")["balance"],4)
    def test_process_death_between_domain_rows(self):
        self.run_process("status")
        self.assertEqual(subprocess.run(command(self.path,"crash","after_record:ledger")).returncode,77)
        before=self.run_process("query","review-1")
        self.assertEqual((before["balance"],before["durable"]),(0,False))
        after=self.run_process("deliver","review-1")
        self.assertEqual((after["balance"],after["durable"]),(4,True))
    def test_process_death_after_commit_before_ack(self):
        self.run_process("status")
        self.assertEqual(subprocess.run(command(self.path,"crash","after_sql_commit")).returncode,77)
        before=self.run_process("query","review-1")
        self.assertEqual((before["balance"],before["durable"]),(4,True))
        self.assertEqual(self.run_process("deliver","review-1")["receipt"],before["receipt"])

if __name__=="__main__":
    if len(sys.argv)>1 and sys.argv[1]=="worker":
        print(json.dumps(worker(*sys.argv[2:]),ensure_ascii=True))
    else:
        unittest.main(verbosity=2)
