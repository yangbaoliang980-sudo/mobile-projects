"""Run in a fresh directory. Uses separate processes for recovery after lost reply."""
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from interop.service import Interop

def child(folder, op):
    result = subprocess.run([sys.executable,"-B","-X","utf8",__file__,str(folder),op],
                            cwd=ROOT,capture_output=True,encoding="utf-8",check=True)
    return json.loads(result.stdout)

def run():
    with TemporaryDirectory() as tmp:
        path=Path(tmp)
        missing=child(path,"query")
        assert not missing["durable"]
        cut=child(path,"drop")
        restored=child(path,"query")
        replay=child(path,"deliver")
        again=child(path,"query")
        assert cut["reply_lost"]
        assert restored["durable"] and replay["duplicate"] and replay["durable"]
        assert restored["receipt"] == replay["receipt"] == again["receipt"]
        assert restored["transaction_id"] == replay["transaction_id"] == again["transaction_id"]
        assert restored["balance"] == replay["balance"] == again["balance"]
        assert all(not x["award_authorized"] for x in (missing,restored,replay,again))
        assert again["transport"]["attempts"] == 2
        interop=Interop(path)
        observed={"kind":"reviewer_did_answer_card","cid":123,"ease":3,"phase":"MOCK_TEST_ONLY"}
        assert not interop.observe_probe(observed)["duplicate"]
        assert interop.observe_probe(observed)["duplicate"]
        held=interop.list_probe()
        assert len(held)==1 and held[0]["state"]=="QUARANTINED"
        assert child(path,"query")["receipt"]==again["receipt"]
        print(json.dumps({"test":"PASS","scope":"ISOLATED_SYNTHETIC","unknown":missing,"injected_loss":cut,
                          "read_after_restart":restored,"duplicate":replay,"second_restart":again,
                          "quarantine_negative_control":held},indent=2,ensure_ascii=False))

if __name__=="__main__":
    if len(sys.argv)==1:
        run()
    else:
        obj=Interop(Path(sys.argv[1]))
        action=sys.argv[2]
        if action=="drop":
            try:
                obj.deliver_demo(drop_reply=True)
            except OSError as error:
                payload={"reply_lost":True,"error":str(error)}
            else:
                raise RuntimeError("EXPECTED_CONNECTION_LOSS")
        elif action=="query":
            payload=obj.query_demo()
        else:
            payload=obj.deliver_demo()
        print(json.dumps(payload))
