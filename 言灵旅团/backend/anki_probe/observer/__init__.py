"""P10 test-only observer. No scheduler writes, scoring or synchronization."""
import json
import os
from pathlib import Path
from datetime import datetime, timezone
import aqt
from aqt import gui_hooks

previous = {}
recent = []
ordinal = 0

def paired_profile():
    return getattr(aqt.mw.pm,"name",None) == "YL-S04" and (Path(aqt.mw.pm.base)/"yl-s04-test.json").is_file()

def record(kind, **fields):
    global ordinal
    marker = Path(aqt.mw.pm.base) / "yl-s04-test.json"
    if not paired_profile():
        return
    settings = json.loads(marker.read_text(encoding="utf-8"))
    out = Path(aqt.mw.pm.base) / "p10-observed.jsonl"
    ordinal += 1
    row = dict(probe="P10/0.1-lab", native_version=aqt.appVersion,
               scope="TEST_PROFILE_ONLY", award_status="QUARANTINED",
               kind=kind, ordinal=ordinal, phase=os.environ.get("YL_S04_PHASE"),
               at=datetime.now(timezone.utc).isoformat(), lab_generation=settings["lab_generation"], **fields)
    with out.open("a",encoding="utf-8") as sink:
        sink.write(json.dumps(row,ensure_ascii=False)+"\n")

def track(kind, rid=None):
    journal=os.environ.get("YL_PAIRED_JOURNAL")
    base=Path(aqt.mw.pm.base)
    if journal and paired_profile():
        from .continuity import observe
        history=aqt.mw.col.db.all("select id,cid,ease,ivl,lastIvl,type from revlog order by id")
        observe(journal,base,kind,history,rid)

def rows(card_id):
    return aqt.mw.col.db.all("select id,cid,ease,ivl,lastIvl,type from revlog where cid=? order by id",card_id)

def question(card):
    if not paired_profile():
        return
    previous[card.id] = {r[0] for r in rows(card.id)}

def answered(reviewer, card, ease):
    if not paired_profile():
        return
    known = previous.get(card.id)
    new = [] if known is None else [r for r in rows(card.id) if r[0] not in known]
    verified = len(new) == 1 and new[0][1:3] == [card.id,ease]
    if len(new)==1 and tuple(new[0][1:3])==(card.id,ease):
        verified=True
    record("reviewer_did_answer_card",cid=card.id,ease=ease,rows_added=new,
           state=reviewer.state,observed_identity=new[0][0] if verified else None)
    track("ANSWER",new[0][0] if verified else None)
    if verified:
        recent.append((new[0][0],card.id))
    previous.pop(card.id,None)

def undone(changes):
    if not paired_profile():
        return
    missing=[(rid,cid) for rid,cid in recent if not aqt.mw.col.db.scalar("select count(*) from revlog where id=?",rid)]
    record("state_did_undo",operation=changes.operation,missing=missing,
           observed_target=missing[0][0] if len(missing)==1 else None)
    track("UNDO",missing[0][0] if len(missing)==1 else None)
    for pair in missing:
        recent.remove(pair)

gui_hooks.reviewer_did_show_question.append(question)
gui_hooks.reviewer_did_answer_card.append(answered)
gui_hooks.state_did_undo.append(undone)
gui_hooks.profile_did_open.append(lambda:(record("profile_did_open"),track("OPEN")))


