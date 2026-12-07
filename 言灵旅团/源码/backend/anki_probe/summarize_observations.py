import hashlib,json,sys
from pathlib import Path

def export(base, output):
    raw=(base/"p10-observed.jsonl").read_bytes()
    records=[json.loads(line) for line in raw.splitlines()]
    events=[e for e in records if e["phase"]=="enabled" and e["kind"] in ("reviewer_did_answer_card","state_did_undo")]
    assert [e.get("ease") for e in events]==[1,2,3,4,None,3]
    assert all(e["observed_identity"] for e in events if "ease" in e)
    assert events[4]["observed_target"]==events[3]["observed_identity"] and events[5]["cid"]==events[3]["cid"]
    assert events[5]["observed_identity"]!=events[3]["observed_identity"]
    (output/"observed-native.jsonl").write_bytes(raw)
    payload=dict(schema="YL-P10-NATIVE-OBSERVATIONS/0.1",scope="TEST_PROFILE_ONLY",native_version="26.09.3",
        evidence="observed-native.jsonl",evidence_sha256=hashlib.sha256(raw).hexdigest(),
        identity_scope="One marked profile; correlation is lab evidence only.",
        source_generation_status="BLOCKED_FOR_PRODUCTION",undo_association_status="PASS_SINGLE_NATIVE_UNDO",
        policy="QUARANTINED",observations=events)
    (output/"probe-observations.json").write_text(json.dumps(payload,indent=2,ensure_ascii=False)+"\n",encoding="utf-8")
if __name__=="__main__":
    export(Path(sys.argv[1]),Path(sys.argv[2]))
