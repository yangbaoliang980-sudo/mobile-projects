"""Authenticated P12 loopback for a single observation selected under the paired journal lock."""
import json
import secrets
from threading import Thread
from types import SimpleNamespace

import hashlib
from economy.service import review, p11, Event, encode, digest, FlatPolicy, WalletBinding, P11AtomicAdapter, StudyLedger
from .service import protocol, wire


class PairedPolicy(FlatPolicy):
    def decide(self, original_review, resolution_ref=None):
        if original_review.source_id != "paired:observer":
            return p11.PolicyDecision(False,"SOURCE_OUTSIDE_LAB")
        return p11.PolicyDecision(True,"LOCAL_CANDIDATE_POLICY",{
            "version":self.version,"approval_ref":"local-candidate-flat-four",
            "source_sha256":self.source_sha,"mapping_version":"basic-no-pos-v1",
            "mapping_sha256":digest("no verified linguistic metadata"),"category":"UNKNOWN",
            "reward_day":"local:uncapped","reward_day_rule":"local:uncapped",
            "entitlement":dict(self.entitlement),"budget_ref":"local:uncapped",
            "reclaim_unspent":True,"restore_allowed":True,"scope":list(original_review.scope),
            "evidence_scope":"ISOLATED_SYNTHETIC_ARITHMETIC"})


class JournalEvidence:
    def __init__(self, event):
        self.expected = Event.parse(encode(event))

    def assess(self, event, supplemental_ref=None):
        if event.fingerprint != self.expected.fingerprint:
            return p11.Admission(reason="JOURNAL_BYTES_MISMATCH")
        return p11.Admission(True,True,True,True,True,"paired:"+event.fingerprint,"LAB_JOURNAL_ONLY")

    def resolve(self, *args):
        return None


def observation(economy, kind, event_id, rating, sid, record):
    row = json.loads(record)
    canonical = json.dumps([sid,row],separators=(",",":")).encode()
    if hashlib.sha256(canonical).hexdigest() != event_id or row[2] != ("Again","Hard","Good","Easy").index(rating)+1:
        raise ValueError("JOURNAL_IDENTITY_MISMATCH")
    origin = review(event_id,rating)
    legacy = economy.query(event_id,rating)["durable"]
    if not legacy:
        origin.update(source_id="paired:observer",collection_lineage="paired:"+sid,
                      collection_epoch="paired:"+sid,card_reference="cid:"+str(row[1]),
                      source_evidence_sha256=digest([sid,"ANSWER",row]))
    if kind == "ANSWER":
        return origin,legacy
    undo = dict(origin,kind="UNDO",revision=1,rating=None,predecessor_event_id=event_id,event_id="undo."+event_id)
    if legacy:
        undo = p11.control("UNDO","undo."+event_id,event_id,1,family_id=origin["family_id"])
    else:
        undo["source_evidence_sha256"] = digest([sid,"UNDO",row])
    return undo,legacy


def exchange(economy, event, legacy, *, drop_after_commit=False):
    inbox = protocol.digest(event)
    scope = {k:event[k] for k in ("beneficiary_id","collection_lineage","source_id")}
    def request(kind, payload):
        return protocol.canonical(protocol.request(kind, payload, message_id=protocol.digest([kind,inbox])[:32],
                                    producer_id="paired:observer", scope=scope))
    query = request("QUERY_STATUS", {"inbox_id":inbox})
    submit = request("SUBMIT_EVENT", {"event":event})
    class Receiver:
        pairing = SimpleNamespace(secret=secrets.token_bytes(32))

        def handle(self, raw):
            protocol.decode_request(raw)
            if raw == submit:
                if legacy:
                    economy._deliver(event)
                else:
                    parsed = Event.parse(encode(event))
                    adapter = P11AtomicAdapter(economy.store,WalletBinding(economy.meta_wallet,parsed))
                    ledger = StudyLedger(adapter,p11.FixtureWallet(),JournalEvidence(event),PairedPolicy())
                    ledger.handle(encode(event))
            elif raw != query:
                raise ValueError("unexpected observation")
            result = economy._query_raw(event)
            return protocol.canonical({"request_sha256":protocol.byte_hash(raw),"inbox":inbox,
                                       "receipt":result["receipt"],"balance":result["balance"],
                                       "transaction_id":result["transaction_id"],"state":result["state"]})

    receiver = Receiver()
    def send(raw):
        def lose_ack(_request, _response):
            raise OSError("LOST_AFTER_COMMIT")
        server = wire.LoopbackServer(receiver, timeout=5,
                    before_send=lose_ack if drop_after_commit and raw == submit else None)
        thread = Thread(target=server.serve_one,daemon=True)
        thread.start()
        try:
            response = wire.LoopbackClient(server.address,receiver.pairing,timeout=5).exchange_raw(raw)
            result = json.loads(response)
            if result["request_sha256"] != protocol.byte_hash(raw) or result["inbox"] != inbox:
                raise ValueError("receipt mismatch")
            return result
        finally:
            thread.join(6)
            server.close()
    previous = send(query)
    return previous if previous["receipt"] else send(submit)





