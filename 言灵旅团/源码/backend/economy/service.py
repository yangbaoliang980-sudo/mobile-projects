"""Isolated P11 + P17 + P21 composition. No Anki hooks or production award API."""
from pathlib import Path
import json
import re
import sys
import uuid
import importlib.util

HERE = Path(__file__).resolve().parent
UP = HERE / "P21_LocalSave_V0.1"
sys.path[:0] = [str(HERE/"p21win/runtime/persistence"), str(UP/"sources/P11"),
                str(UP/"sources/P18"),str(HERE/"p17policy"),
                str(UP/"sources/P18/upstream/P13/runtime/framework")]
from p21_persistence import Store, Record, Request, Mutation, Update, digest, encode
from p21_persistence.fs import file_lock
from p21_persistence.adapters import P11AtomicAdapter
from ledger_runtime import StudyLedger
from ledger_runtime.types import Event, new_ledger
from character_party_runtime import MetaPlanner, command
from stage_runtime import Catalog, FrozenMessage, load_catalog, empty_state

# Reuse the original P17/P18 test-catalog loader and P11 fixture evidence.
spec = importlib.util.spec_from_file_location("p21_original_fixtures", UP/"tests/save_unit/support/fixtures.py")
fixture = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fixture)
_, p17, p11 = fixture.originals()
TOKEN = p17.TOKEN
UNIT = p11.UNIT
SCOPE = "ISOLATED_SYNTHETIC"
PROFILE = "fixture:player"
POLICY = "yl-study-flat-v1"

def checked_id(value):
    if type(value) is not str or not re.fullmatch(r"[A-Za-z0-9_.:-]{1,96}",value):
        raise ValueError("invalid synthetic operation identifier")
    return value

def review(event_id, rating="Good"):
    checked_id(event_id)
    if rating not in ("Again","Hard","Good","Easy"):
        raise ValueError("invalid rating")
    return p11.event(event_id, family_id="family-1" if event_id=="review-1" else "family."+digest(event_id),rating=rating)

class FlatPolicy(p11.FixturePolicy):
    def __init__(self):
        super().__init__()
        self.version = POLICY
        self.entitlement = {UNIT:4}
        self.source_sha = digest({"policy":POLICY,"review":{"Again":4,"Hard":4,"Good":4,"Easy":4},
                                  "isolated_conversion":{UNIT:TOKEN}})

class WalletBinding:
    def __init__(self,native,event):
        self.native,self.event=native,event

    def project(self,record):
        meta=record.value
        sources={}
        lots={lot["source"]["source_key"]:lot for lot in meta["wallet"]["lots"] if lot["resource_id"]==TOKEN}
        for entry in meta["entitlements"]:
            grant=entry["grant"]
            if grant["source_kind"]!="STUDY":
                continue
            lot=lots[entry["key"]]
            if lot["reserved"]:
                raise ValueError("source reservation requires reconciliation")
            identity=grant["identity"]
            family=digest(["P11-family-v1",identity["source_id"],identity["collection_lineage"],PROFILE,identity["family_id"]])
            revoked=entry["status"]=="REVOKED"
            values=dict(G=lot["quantity"],R=lot["revoked"],S=lot["spent"],A=lot["available"],
                        T=0 if revoked else lot["quantity"],U=lot["spent"] if revoked else 0,K=0,M=0)
            sources[family]={"attribution_known":True,"units":{UNIT:values},"policy_sha256":grant["policy_sha256"]}
        balances={UNIT:sum(lot["available"] for lot in meta["wallet"]["lots"] if lot["resource_id"]==TOKEN)}
        return {"version":record.revision,"sources":sources,"balances":balances}

    def materialize(self,delta,before):
        wallet=self.project(before)
        e=self.event
        if (delta.family_key!=e.family_key or delta.expected_wallet_version!=wallet["version"]
                or delta.wallet_before_sha256!=digest(wallet) or set(delta.changes)!={UNIT}):
            raise ValueError("P11/P17 wallet fence mismatch")
        identity={"source_id":e.source_id,"collection_lineage":e.collection_lineage,"family_id":e.family_id}
        snapshot=FrozenMessage(before.payload)
        amount=delta.changes[UNIT]
        if amount>0:
            grant=FrozenMessage.from_value({"schema_version":"P17-GRANT-INPUT/0.1.0-proposal",
                "grant_ref":"study."+e.operation_key,"issuer":"P11","profile_id":PROFILE,
                "source_kind":"STUDY","identity":identity,"eligibility_ref":"p11."+delta.intent_sha256,
                "policy_version":POLICY,"policy_sha256":delta.policy_sha256,
                "resources":[{"resource_id":TOKEN,"amount":amount}],"characters":[],"xp":[],"equipment":[]})
            candidate=self.native.propose(grant,snapshot)
            self.native.validate(grant,candidate,snapshot)
        elif amount<=0 and e.kind=="UNDO":
            proof=FrozenMessage.from_value({"schema_version":"P17-REVERSAL-INPUT/0.1.0-proposal",
                "reversal_ref":"undo."+e.operation_key,"issuer":"P11","profile_id":PROFILE,
                "identity":identity,"eligibility_ref":"p11."+delta.intent_sha256,"policy_sha256":delta.policy_sha256})
            class Evidence:
                @staticmethod
                def resolve_reversal(ref):
                    return proof if ref==proof.value["reversal_ref"] else None
            planner=MetaPlanner(self.native.catalog,Evidence())
            req=command(snapshot,"p11.undo."+e.operation_key,"REVOKE_STUDY",{"reversal_ref":proof.value["reversal_ref"]})
            plan=planner.plan(req,snapshot)
            if plan.status!="CANDIDATE":
                raise ValueError(plan.reason)
            candidate=plan.candidate
            planner.validate_for_commit(candidate,snapshot)
        else:
            raise ValueError("unsupported zero-amount transition")
        data=candidate.value["after_state"]
        return Record.from_value("meta",data["revision"],data)

    def validate(self,delta,before,after):
        old,new=self.project(before),self.project(after)
        if (new["version"]!=old["version"]+1 or new["sources"].get(delta.family_key)!=delta.source_after
            or new["balances"].get(UNIT,0)-old["balances"].get(UNIT,0)!=delta.changes[UNIT]):
            raise ValueError("P17 after-state does not reproduce P11 source accounting")

class Economy:
    def __init__(self,save_dir):
        root=Path(save_dir).resolve()
        self.progression_path=root/"navigation.sqlite3"
        root.mkdir(parents=True,exist_ok=True)
        self.meta_wallet=p17.P17ContractPort()
        from player_level_rules import ProgressionCatalog
        from managed_gameplay import character_catalog, adventure_catalog, historical_adventures, extend_progress, grant_onboarding
        base_meta=ProgressionCatalog(self.meta_wallet.catalog)
        enhanced_meta=ProgressionCatalog(character_catalog(base_meta.base))
        self.meta_wallet.catalog=base_meta
        self.legacy_stage_catalog=load_catalog()
        chapter=self.legacy_stage_catalog.value
        boss=next(row for row in chapter["stages"] if row["stage_id"]=="MOCK_P07_STAGE_002")
        boss["first"]["xp_each"]=56
        chapter["scope"]="SYNTHETIC_TEST_ONLY"
        # P18 pins P07_REWARDS in the admission and P17 copies it to the grant receipt.
        reward_source=next(row for row in chapter["source_hashes"] if row["source_id"]=="P07_REWARDS")
        reward_source["sha256"]=digest([reward_source["sha256"],boss["stage_id"],"first",boss["first"]])
        self.previous_stage_catalog=Catalog(FrozenMessage.from_value(chapter))
        import copy
        from frontier import STAGES, LEGACY_STAGES, BOSS_IDS
        for index in range(3,6):
            row=copy.deepcopy(chapter["stages"][0] if index==3 else boss)
            sid=f"MOCK_P07_STAGE_{index:03d}"
            row.update(stage_id=sid,canonical_stage_id=sid,prerequisites=[f"MOCK_P07_STAGE_{index-1:03d}"])
            chapter["stages"].append(row)
        chapter["chapters"][0]["completion_stage_ids"]=[chapter["stages"][-1]["stage_id"]]
        for source in chapter["source_hashes"]:
            if source["source_id"] in ("P07_GRAPH","P07_REWARDS","P06_ENEMIES"):
                source["sha256"]=digest([source["sha256"],chapter["stages"],{k:list(v) for k,v in LEGACY_STAGES.items()}])
        self.five_stage_catalog=Catalog(FrozenMessage.from_value(chapter))
        for index in range(6,26):
            sid=f"MOCK_P07_STAGE_{index:03d}"
            row=copy.deepcopy(boss if sid in BOSS_IDS else chapter["stages"][0])
            row.update(stage_id=sid,canonical_stage_id=sid,prerequisites=[f"MOCK_P07_STAGE_{index-1:03d}"])
            chapter["stages"].append(row)
        chapter["chapters"][0]["completion_stage_ids"]=[chapter["stages"][-1]["stage_id"]]
        for source in chapter["source_hashes"]:
            if source["source_id"] in ("P07_GRAPH","P07_REWARDS","P06_ENEMIES"):
                source["sha256"]=digest([source["sha256"],chapter["stages"],{k:list(v) for k,v in STAGES.items()}])
        self.stage_catalog=Catalog(FrozenMessage.from_value(chapter))
        self.base_stage_catalog=self.stage_catalog
        enhanced_stage=adventure_catalog(self.stage_catalog)
        self.historical_stage_catalogs=(*historical_adventures(self.stage_catalog),self.stage_catalog,self.five_stage_catalog,self.previous_stage_catalog,self.legacy_stage_catalog)
        saved=root/"save"
        anchor=root/"authority"/"head.json"
        with file_lock(root/".initialize.lock",timeout=10):
            marker=saved/"store_marker.json"
            if marker.exists():
                instance=json.loads(marker.read_text(encoding="utf8"))["store_instance"]
                self.store=Store(saved,anchor,expected_store_instance=instance)
            else:
                anchor.parent.mkdir(exist_ok=True)
                instance="isolated."+uuid.uuid4().hex
                fence="continuity."+uuid.uuid4().hex
                meta=self.meta_wallet.bootstrap(PROFILE,instance,fence)
                starter=FrozenMessage.from_value({"schema_version":"P17-GRANT-INPUT/0.1.0-proposal",
                    "grant_ref":"fixture.training-xp","issuer":"P18","profile_id":PROFILE,
                    "source_kind":"STAGE_REPEAT","identity":{"campaign_id":"fixture.training","stage_id":"fixture.genesis","battle_id":"fixture.starter-xp"},
                    "eligibility_ref":"fixture.genesis-xp-only","policy_version":"test.starting-xp",
                    "policy_sha256":digest("isolated initial XP 10; currency 0"),"resources":[],"characters":[],
                    "xp":[{"character_id":cid,"amount":10} for cid in p17.CHARS],"equipment":[]})
                candidate=self.meta_wallet.propose(starter,meta)
                self.meta_wallet.validate(starter,candidate,meta)
                meta=candidate.value["after_state"]
                stage=empty_state(self.stage_catalog,player_save_scope_id=PROFILE,store_instance=instance,continuity_ref=fence)
                records=[Record.from_value("ledger",0,new_ledger()),Record.from_value("meta",meta["revision"],meta),
                         Record.from_value("stage",0,stage.value)]
                self.store=Store.create(saved,anchor,records,profile_id=PROFILE,store_instance=instance,continuity_ref=fence)
        self.planner=MetaPlanner(self.meta_wallet.catalog)
        from roster_expansion import ensure_roster, ensure_stages
        existing=self.store.snapshot().records
        meta_hash=existing['meta'].value['content_sha256']
        if meta_hash in (self.meta_wallet.catalog.sha256,):
            ensure_roster(self)
        else:
            from character_party_runtime.content import load_catalog as load_members
            if meta_hash==load_members(legacy=True).sha256:
                ensure_roster(self)
        if all(x["stage_id"].startswith("MOCK_P07_STAGE_") for x in existing["stage"].value["stages"]):
            ensure_stages(self)
        self.meta_wallet.catalog=enhanced_meta
        self.stage_catalog=enhanced_stage
        from content_runtime import runtime
        if runtime() or enhanced_meta.sha256!=base_meta.sha256 or enhanced_stage.sha256!=self.base_stage_catalog.sha256:
            extend_progress(self)
            grant_onboarding(self)
        self.planner=MetaPlanner(self.meta_wallet.catalog)

    def status(self):
        return self.store.read_consistent(self._status)

    def _status(self,snap):
        meta=FrozenMessage(snap.records["meta"].payload)
        balance=next((r["available"] for r in self.meta_wallet.balances(meta) if r["resource_id"]==TOKEN),0)
        return {"scope":SCOPE,"balance":balance,"sequence":snap.sequence,"state_sha256":snap.state_sha256,
                "resource_id":TOKEN,"store_instance":snap.store_instance,"policy_version":POLICY,
                "awards_per_review":4,"initial_fixture_xp":10}

    def party(self):
        return self.store.read_consistent(lambda s:self.planner.party_export(FrozenMessage(s.records["meta"].payload)).value)

    def roster(self, meta=None):
        from runtime.meta.party.projection import battle_export
        if meta is None:meta=self.store.snapshot().records['meta'].value
        members=[]
        for character in meta['characters']:
            projection={**meta,'party_slots':[character['character_id']]}
            member=battle_export(projection,self.meta_wallet.catalog).value['members'][0]
            member['slot']=meta['party_slots'].index(character['character_id']) if character['character_id'] in meta['party_slots'] else -1
            members.append(member)
        return members

    def query(self,event_id,rating="Good"):
        raw=review(event_id,rating)
        return self._query_raw(raw)

    def _query_raw(self,raw):
        event=Event.parse(encode(raw))
        tx="process:"+event.fingerprint
        # P21 holds its exclusive cross-process read lock during both projections.
        with self.store._session() as (db,snap):
            proof=self.store._lookup_row(db,tx)
            ledger=snap.records["ledger"].value
            inbox=ledger["inbox"].get(event.fingerprint,{})
            family=ledger["families"].get(inbox.get("family_key"),{}) if inbox.get("follow_family") else {}
            state=family.get("state",inbox.get("state","ABSENT"))
            return {**self._status(snap),"event_id":raw["event_id"],"transaction_id":tx,
                    "receipt":proof["receipt"] if proof else None,"proof":proof,
                    "lookup":"COMMITTED" if proof else "ABSENT","state":state,
                    "durable":bool(proof),"duplicate":False}

    def _deliver(self,raw):
        e=Event.parse(encode(raw))
        adapter=P11AtomicAdapter(self.store,WalletBinding(self.meta_wallet,e))
        ledger=StudyLedger(adapter,p11.FixtureWallet(),p11.FixtureEvidence(),FlatPolicy())
        result=ledger.handle(encode(raw))
        return {**self._query_raw(raw),"state":result.state,"reason":result.reason,"duplicate":result.duplicate}

    def deliver(self,event_id,rating="Good"):
        return self._deliver(review(event_id,rating))

    def undo(self,event_id,rating="Good"):
        origin=review(event_id,rating)
        return self._deliver(p11.control("UNDO","undo."+event_id,event_id,1,family_id=origin["family_id"]))

    def train(self,character_id,request_id,expected_level=None):
        if type(expected_level) is not int or expected_level<1:
            raise ValueError('培养前等级必须是正整数')
        checked_id(request_id)
        if character_id not in {c['character_id'] for c in self.meta_wallet.catalog.value['characters']}:
            raise ValueError("unknown training character")
        tx="train."+digest(request_id)
        head=self.store.snapshot()
        request=Request(tx,digest({"operation":"LEVEL_UP","character_id":character_id,"request_id":request_id,"expected_level":expected_level}),
                        "CHARACTER_WALLET",head.store_instance,head.continuity_ref)
        def decide(snapshot):
            record=snapshot.records["meta"]
            meta=FrozenMessage(record.payload)
            level=next(c["level"] for c in meta.value["characters"] if c["character_id"]==character_id)
            if expected_level is not None and expected_level!=level:raise ValueError('队员等级已变化，请刷新后重试。')
            from player_level_rules import require_upgrade
            require_upgrade(self,level)
            cmd=command(meta,tx,"LEVEL_UP",{"character_id":character_id,"from_rank":level,"to_rank":level+1})
            plan=self.planner.plan(cmd,meta)
            if plan.status!="CANDIDATE":
                raise ValueError(plan.reason)
            self.planner.validate_for_commit(plan.candidate,meta)
            value=plan.candidate.value["after_state"]
            update=Update(Record.from_value("meta",value["revision"],value),record.sha256)
            before_member=next(m for m in self.roster(meta.value) if m['character_id']==character_id)
            after_member=next(m for m in self.roster(value) if m['character_id']==character_id)
            growth=dict(character_id=character_id,from_level=level,to_level=level+1,
                        before_stats=before_member['stats'],after_stats=after_member['stats'],
                        party_revision=value['revision'],card_scaling=after_member['card_scaling'])
            from blade_growth import BLADE, EDGE, VERSION, edge_damage
            if character_id==BLADE:
                growth['signature']={'card_id':EDGE,'version':VERSION,
                       'before':edge_damage(before_member['stats']['attack']),
                       'after':edge_damage(after_member['stats']['attack'])}
            return Mutation((update,),result={"owner":"P17","candidate_sha256":plan.candidate.sha256,"growth":growth})
        result=self.store.execute_once(request,decide)
        return {**self.status(),"duplicate":result["duplicate"],"receipt":result["proof"]["receipt"],"party":self.party()}


    def set_party(self,ordered_character_ids,request_id,expected_revision):
        checked_id(request_id)
        if type(expected_revision) is not int or expected_revision<0:
            raise ValueError("INVALID_PARTY_REVISION")
        if type(ordered_character_ids) is not list or not 1<=len(ordered_character_ids)<=5:
            raise ValueError("请选择 1 至 5 名出战角色。")
        ids=[checked_id_value for checked_id_value in ordered_character_ids if isinstance(checked_id_value,str)]
        if len(set(ids))!=len(ordered_character_ids):
            raise ValueError("不能重复选择同一名角色。")
        tx="party."+digest(request_id)
        head=self.store.snapshot()
        request=Request(tx,digest(["SET_PARTY",ids,expected_revision,request_id]),"CHARACTER_WALLET",
                        head.store_instance,head.continuity_ref)
        def decide(snapshot):
            record=snapshot.records["meta"]
            if record.revision!=expected_revision:
                raise ValueError("STALE_PARTY_REVISION")
            meta=FrozenMessage(record.payload)
            cmd=command(meta,tx,"SET_PARTY",{"ordered_character_ids":ids})
            plan=self.planner.plan(cmd,meta)
            if plan.status!="CANDIDATE":
                raise ValueError(plan.reason)
            self.planner.validate_for_commit(plan.candidate,meta)
            value=plan.candidate.value["after_state"]
            update=Update(Record.from_value("meta",value["revision"],value),record.sha256)
            return Mutation((update,),result={"owner":"P17","candidate_sha256":plan.candidate.sha256})
        result=self.store.execute_once(request,decide)
        return {"party":self.party(),"duplicate":result["duplicate"],"receipt":result["proof"]["receipt"]}

