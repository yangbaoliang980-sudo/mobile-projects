"""Ingest only native hook observations into the dedicated quarantine table."""
import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from interop.service import Interop

def ingest(save_dir, evidence_file):
    journal = Interop(save_dir)
    accepted = []
    for line in Path(evidence_file).read_text(encoding="utf-8-sig").splitlines():
        row = json.loads(line)
        if row.get("kind") in ("reviewer_did_answer_card", "state_did_undo"):
            accepted.append(journal.observe_probe(row))
    return {"imported":len(accepted),"new":sum(not r["duplicate"] for r in accepted),
            "rows":journal.list_probe(),"formal_awards":0}

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("save_dir")
    parser.add_argument("jsonl")
    args=parser.parse_args()
    print(json.dumps(ingest(args.save_dir,args.jsonl),indent=2,ensure_ascii=False))
