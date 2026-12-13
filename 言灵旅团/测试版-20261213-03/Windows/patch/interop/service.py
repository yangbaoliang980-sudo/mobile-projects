"""Isolated P12 transport binding. Accepts only one pinned synthetic fact."""
import json
import secrets
import sqlite3
from contextlib import closing
from pathlib import Path
from threading import Thread
from types import SimpleNamespace

from .vendor.P12.runtime.anki.transport.ipc_server_client import protocol, wire

HERE = Path(__file__).parent
VECTORS = HERE / "vendor/P12/mocks/anki_transport/fixtures"
SUBMIT = protocol.canonical(json.loads((VECTORS / "02_review.request.json").read_bytes()))
QUERY = protocol.canonical(json.loads((VECTORS / "04_query_applied.request.json").read_bytes()))
EVENT = protocol.decode_request(SUBMIT)["payload"]["event"]
EVENT_ID = EVENT["event_id"]
INBOX = protocol.digest(EVENT)
assert protocol.decode_request(QUERY)["payload"]["inbox_id"] == INBOX


def proof(row):
    if row.get("durable") and row.get("receipt") and row.get("transaction_id"):
        return row["transaction_id"], protocol.digest(row["receipt"])
    return None


class Ingress:
    """Internal fixture endpoint. No general Anki submission or award capability."""
    def __init__(self, save_dir, pairing, query_economy=None):
        self.query_economy = query_economy
        self.save_dir, self.pairing = save_dir, pairing

    def handle(self, raw):
        protocol.decode_request(raw)
        if raw not in (SUBMIT, QUERY):
            raise ValueError("UNAPPROVED_FIXTURE")
        from economy.service import Economy
        # A status refresh is read-only. Reuse the same catalog, never the
        # result. Economy.query still projects the current locked store snapshot.
        if raw == QUERY and self.query_economy is not None:
            economy = self.query_economy
        else:
            economy = Economy(self.save_dir)
        duplicate = False
        if raw == SUBMIT:
            applied = economy.deliver(EVENT_ID)
            duplicate = applied["duplicate"]
            current = economy.query(EVENT_ID)
            if not proof(current) or proof(current) != proof(applied):
                raise ValueError("PERSISTED_RECEIPT_NOT_VERIFIED")
        else:
            current = economy.query(EVENT_ID)
        if current.get("event_id") != EVENT_ID:
            raise ValueError("WRONG_EVENT")
        committed = proof(current)
        if committed and current["transaction_id"] != "process:" + INBOX:
            raise ValueError("RECEIPT_BOUND_TO_DIFFERENT_INPUT")
        return protocol.canonical({
            "version": "YLTT-S05-TEST-READBACK/1", "scope": "ISOLATED_SYNTHETIC",
            "request_sha256": protocol.byte_hash(raw), "inbox_id": INBOX, "event_id": EVENT_ID,
            "transaction_id":current.get("transaction_id"), "receipt":current.get("receipt"),
            "balance":current["balance"], "durable":bool(committed), "duplicate":duplicate,
            "disposition":"TEST_COMMITTED" if committed else "TEST_NOT_COMMITTED",
            "ledger_state":current.get("state", "NOT_FOUND"), "award_authorized":False,
        })


class Interop:
    """game save_dir is also Economy(save_dir); transport journal sits in a separate SQLite file."""
    def __init__(self, save_dir, *, query_economy=None):
        if query_economy is not None and query_economy.progression_path.parent != Path(save_dir).resolve():
            raise ValueError("QUERY_ECONOMY_DIRECTORY_MISMATCH")
        self.query_economy = query_economy
        self.root = Path(save_dir)
        self.root.mkdir(parents=True, exist_ok=True)
        self.journal = self.root / "synthetic-p12-journal.sqlite3"
        with closing(self._db()) as conn, conn:
            conn.execute("""CREATE TABLE IF NOT EXISTS deliveries(
                inbox_id TEXT PRIMARY KEY, raw BLOB NOT NULL, attempts INTEGER NOT NULL,
                confirmed_tx TEXT, confirmed_receipt_sha TEXT)""")

    def _db(self):
        conn = sqlite3.connect(self.journal, timeout=5)
        conn.execute("PRAGMA synchronous=FULL")
        return conn

    def _exchange(self, raw, *, drop_reply=False):
        # The receiver and sender are separate loopback socket endpoints. Secret is session-only.
        pairing = SimpleNamespace(secret=secrets.token_bytes(32))
        def lose_response(_request, _response):
            raise OSError("ISOLATED_REPLY_LOSS_AFTER_COMMIT")
        server = wire.LoopbackServer(Ingress(self.root, pairing, self.query_economy), timeout=5,
                                    before_send=lose_response if drop_reply else None)
        failure = []
        def serve():
            try:
                server.serve_one()
            except Exception as exc:
                failure.append(exc)
        worker = Thread(target=serve, daemon=True)
        worker.start()
        try:
            client = wire.LoopbackClient(server.address, pairing, timeout=5)
            reply = json.loads(client.exchange_raw(raw))
        finally:
            worker.join(6)
            server.close()
            if failure:
                raise RuntimeError("LOCAL_FIXTURE_RECEIVER_FAILED") from failure[0]
        if (reply.get("request_sha256") != protocol.byte_hash(raw) or reply.get("inbox_id") != INBOX
                or reply.get("version") != "YLTT-S05-TEST-READBACK/1"):
            raise ValueError("UNBOUND_RESPONSE")
        return reply

    def _confirm(self, reply):
        if not reply["durable"]:
            return
        tx, receipt_digest = proof(reply)
        with closing(self._db()) as conn, conn:
            conn.execute("BEGIN IMMEDIATE")
            old = conn.execute("SELECT confirmed_tx,confirmed_receipt_sha FROM deliveries WHERE inbox_id=?", (INBOX,)).fetchone()
            if old is None:
                return  # A read-only query must not invent an outbox submission.
            if old[0] is not None and old != (tx, receipt_digest):
                raise ValueError("RECOVERY_RECEIPT_CONFLICT")
            conn.execute("UPDATE deliveries SET confirmed_tx=?,confirmed_receipt_sha=? WHERE inbox_id=?", (tx,receipt_digest,INBOX))

    def _view(self, reply):
        with closing(self._db()) as conn:
            saved = conn.execute("SELECT attempts,confirmed_tx FROM deliveries WHERE inbox_id=?", (INBOX,)).fetchone()
        reply["transport"] = {"input_sha256":protocol.byte_hash(SUBMIT), "inbox_id":INBOX,
                              "attempts":saved[0] if saved else 0,
                              "confirmed":bool(saved and saved[1]), "wire":"P12_LOOPBACK_HMAC"}
        reply["p20"] = {"connection":"DISCONNECTED", "pending_count":0,
                        "query":{"state":reply["ledger_state"] if reply["durable"] else "NOT_FOUND",
                                 "evidence_scope":"ISOLATED_SYNTHETIC", "inbox_id":INBOX,
                                 "receipt":reply["receipt"]}}
        return reply

    def deliver_demo(self, *, drop_reply=False):
        with closing(self._db()) as conn, conn:
            conn.execute("BEGIN IMMEDIATE")
            conn.execute("INSERT OR IGNORE INTO deliveries VALUES(?,?,0,NULL,NULL)", (INBOX,SUBMIT))
            raw = conn.execute("SELECT raw FROM deliveries WHERE inbox_id=?", (INBOX,)).fetchone()[0]
            if raw != SUBMIT:
                raise ValueError("JOURNAL_BYTES_MISMATCH")
            conn.execute("UPDATE deliveries SET attempts=attempts+1 WHERE inbox_id=?", (INBOX,))
        reply = self._exchange(raw, drop_reply=drop_reply)
        self._confirm(reply)
        return self._view(reply)

    def query_demo(self):
        reply = self._exchange(QUERY)
        self._confirm(reply)
        return self._view(reply)

    def observe_probe(self, observation):
        """Retain only non-content telemetry. A reviewer hook cannot call the wallet."""
        if not isinstance(observation, dict) or observation.get("kind") not in (
                "reviewer_did_answer_card", "state_did_undo"):
            raise ValueError("UNSUPPORTED_PROBE_OBSERVATION")
        fields = ("kind","cid","ease","observed_identity","observed_target","lab_generation",
                  "phase","ordinal","at","native_version")
        kept = {k:observation[k] for k in fields if k in observation}
        raw = protocol.canonical(kept)
        if len(raw) > 8192:
            raise ValueError("OVERSIZE_PROBE_OBSERVATION")
        identity = protocol.byte_hash(raw)
        with closing(self._db()) as conn, conn:
            conn.execute("CREATE TABLE IF NOT EXISTS probe_observations (id TEXT PRIMARY KEY, metadata BLOB NOT NULL)")
            inserted = conn.execute("INSERT OR IGNORE INTO probe_observations VALUES(?,?)", (identity,raw)).rowcount
        return {"observation_id":identity,"state":"QUARANTINED","duplicate":not bool(inserted),
                "award_authorized":False,"p20":self._held_view()}

    @staticmethod
    def _held_view():
        return {"connection":"DISCONNECTED","pending_count":0,
                "query":{"state":"QUARANTINED","evidence_scope":"OBSERVATION_ONLY","receipt":None}}

    def list_probe(self):
        with closing(self._db()) as conn:
            if not conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='probe_observations'").fetchone():
                return []
            rows = conn.execute("SELECT id,metadata FROM probe_observations ORDER BY rowid").fetchall()
        return [{"observation_id":ident, "metadata":json.loads(raw),"state":"QUARANTINED",
                 "award_authorized":False,"p20":self._held_view()} for ident,raw in rows]


