"""P18/P17/P21 chapter gate for trusted compositor use with a real isolated P14 battle."""
from contextlib import closing
import json
from pathlib import Path
import secrets
from blade_growth import VERSION
import sqlite3
from uuid import uuid4

from economy.service import FrozenMessage, digest, encode
from p21_persistence.adapters import P18CommitAdapter, StoreFenceAuthority
from stage_runtime import StagePlanner, command, prepare_atomic, progress_view

RULES = "P02-BATTLE-0.1.0-draft"
CONTENT = "P06-ENEMY-0.1.0-proposal"

BOSS_RUNTIME_VERIFIED = True

class Evidence:
    def __init__(self):
        self.entry = self.battle = None
    def resolve_entry(self, key):
        return self.entry if self.entry and self.entry.value["entry_ref"] == key else None
    def resolve_battle(self, key):
        return self.battle if self.battle and self.battle.value["battle_id"] == key else None
    def resolve_control(self, _key):
        return None


class Campaign:
    def __init__(self, econ, save_dir):
        self.econ, self.catalog = econ, econ.stage_catalog
        # Content-addressed evidence is immutable. Visibility comes only from committed P21 state.
        self.path = Path(save_dir) / "isolated-party-admissions.sqlite3"
        with closing(self._db()) as db, db:
            db.execute("CREATE TABLE IF NOT EXISTS exports(ref TEXT PRIMARY KEY, party BLOB NOT NULL)")
    def _db(self):
        db = sqlite3.connect(self.path,timeout=5)
        db.execute("PRAGMA synchronous=FULL")
        return db

    def _commit(self, snapshot, evidence, kind, payload, request_id):
        def planner_for(s):
            return StagePlanner(self.catalog, StoreFenceAuthority(s,evidence), historical=self.econ.historical_stage_catalogs)
        planner = planner_for(snapshot)
        stage, meta = (FrozenMessage(snapshot.records[k].payload) for k in ("stage","meta"))
        cmd = command(stage,self.catalog,request_id,kind,payload)
        plan = planner.plan(cmd,stage)
        if plan.status != "CANDIDATE":
            raise ValueError(plan.reason)
        bundle = prepare_atomic(planner,plan.candidate,stage,meta,self.econ.meta_wallet)
        adapter = P18CommitAdapter(self.econ.store,planner_for,lambda _s:self.econ.meta_wallet)
        return adapter.submit(bundle)

    def status(self):
        snap = self.econ.store.snapshot()
        state = FrozenMessage(snap.records["stage"].payload)
        view = progress_view(state,self.catalog).value
        from managed_gameplay import retired_stages
        retired = retired_stages()
        view["stages"] = [r for r in view["stages"] if r["stage_id"] not in retired]
        for row in view["stages"]:
            config = self.catalog.stage(row["stage_id"])
            from managed_gameplay import authored_stages, stage_encounter
            if row["stage_id"] in authored_stages():
                row.update(stage_encounter(row["stage_id"]))
            row["first_tokens"]=config["first"]["tokens"]
            row["repeat_tokens"]=config["repeat"]["tokens"] if config["repeat_enabled"] else 0
            row["boss_gate"] = "PENDING_LOCAL_RUNTIME_VERIFICATION" if config["boss_graph_id"] and not BOSS_RUNTIME_VERIFIED else None
            from frontier import STAGES, encounter
            if row["stage_id"] in STAGES:row.update(encounter(row["stage_id"]))
            if row["stage_id"]=="MOCK_P07_STAGE_001":
                from builtin_content import FIRST_VIEW, campaign_encounter
                row.update(campaign_encounter(dict(FIRST_VIEW), row["stage_id"]))
        from equipment_drops import possible_drops
        drops=possible_drops()
        for row in view["stages"]:
            row["possible_drops"]=drops
        # B1：敌方属性。与 character_affinity 用同一套原创派生规则，按关卡 id 稳定派生，
        # 前端据此显示真实敌方属性提示（伤害倍率本身仍由 feature_flags.affinity_enabled 控制）。
        from equipment_system import stage_affinity_of
        for row in view["stages"]:
            row["enemy_affinity"]=stage_affinity_of(row["stage_id"])
        return view

    def _read_admission(self, attempt):
        admission = attempt["admission"]
        battle = admission["battle_id"]
        with closing(self._db()) as db:
            row = db.execute("SELECT party FROM exports WHERE ref=?", (admission["entry_ref"],)).fetchone()
        if row is None:
            raise ValueError("MISSING_PINNED_PARTY")
        party = json.loads(row[0])
        if admission["entry_ref"] != "entry."+digest([battle,party]):
            raise ValueError("PINNED_PARTY_HASH_MISMATCH")
        catalog=next((cat for cat in (self.catalog,*self.econ.historical_stage_catalogs)
                      if cat.sha256==admission["catalog_sha256"]),None)
        if catalog is None:
            # Earlier official releases stored admissions before content bundles
            # existed. Their canonical enemies still come from the built-in catalog.
            if not admission["stage_id"].startswith("MOCK_P07_STAGE_"):
                raise ValueError("进行中的冒险缺少原关卡版本")
            catalog=self.econ.base_stage_catalog
        enemies = catalog.stage(admission["stage_id"])["enemy_refs"]
        return {"battle_id":battle,"stage_id":admission["stage_id"],"profile_scope":admission["player_save_scope_id"],
                "seed":admission["seed"],"rules_version":admission["battle_rules_version"],
                "content_version":admission["battle_content_version"],"party":party,
                "party_snapshot":admission["party_snapshot"],"admission_sha256":attempt["admission_sha256"],
                "enemy_refs":enemies,"enemy_id":enemies[0]["enemy_id"]}

    def admit(self,stage_id="MOCK_P07_STAGE_001", *, study=False, manual_study=False, companion=False):
        snap = self.econ.store.snapshot()
        state = snap.records["stage"].value
        active = state["active_battle_id"]
        if active:
            attempt = next(a for a in state["attempts"] if a["battle_id"] == active)
            if attempt["admission"]["stage_id"] != stage_id:
                raise ValueError("ANOTHER_STAGE_ACTIVE")
            existing=self._read_admission(attempt)
            if bool(existing["party"].get("study_mode"))!=study:raise ValueError("请先继续已开始的战斗")
            return existing
        from managed_gameplay import retired_stages
        if stage_id in retired_stages():
            raise ValueError("这条路线已回退，不能开始新的挑战")
        config = self.catalog.stage(stage_id)
        if config["boss_graph_id"] and not BOSS_RUNTIME_VERIFIED:
            raise ValueError("PENDING_LOCAL_RUNTIME_VERIFICATION")
        battle = "campaign."+uuid4().hex
        meta = FrozenMessage(snap.records["meta"].payload)
        party = self.econ.planner.party_export(meta).value
        party["signature_growth_version"] = VERSION
        party["roster_version"] = "seven-v1"
        party["chapter_tactics"] = "chapter-one-v1"
        if study:party.update(study_mode="volley-v3",ub_percent=200,character_skills="learning-skills-v1")
        from frontier import STAGES, encounter
        if study and stage_id in STAGES:party["encounter"]=encounter(stage_id)
        if study and stage_id=="MOCK_P07_STAGE_001":
            from builtin_content import FIRST_VIEW, campaign_encounter, current
            if stage_id in current("adventure"):
                party["encounter"]=campaign_encounter(dict(FIRST_VIEW), stage_id)
        from managed_gameplay import authored_stages, stage_encounter, configure_party
        configure_party(party)
        if study:
            from motion_rules import pin_motion
            from managed_gameplay import boss_rows
            configured = authored_stages().get(stage_id)
            boss_id = configured[1].get("boss") if configured else stage_id
            pin_motion(party, boss_id)
        if study and stage_id in authored_stages():
            from managed_gameplay import fixture_boss_start
            party["encounter"]=fixture_boss_start(stage_encounter(stage_id))
            if "base_attack" not in party["encounter"]:
                party["enemy_group_version"]="labyrinth-group-v1"
        if study and manual_study and stage_id=="MOCK_P07_STAGE_003":
            party["encounter"]["sentry"]={"trigger":3,"damage":54,"charge":6}
        if study and manual_study and companion:
            party["companion"]={"id":"yandeng","shield":12}
        party["normal_pressure"] = "opening-v1"
        first_lesson = stage_id == "MOCK_P07_STAGE_001" and not any(a.get("terminal") and a["terminal"].get("decision") == "FIRST_CLEAR" for a in state["attempts"])
        party["first_lesson"] = first_lesson
        # Only a completed training receipt with the same deployed HP can be shown.
        seen = set()
        earlier_hp = {}
        history_available = True
        for attempt in state["attempts"]:
            try:
                previous = self._read_admission(attempt)["party"]
            except ValueError as exc:
                if str(exc) != "MISSING_PINNED_PARTY":
                    raise
                history_available = False
                break
            seen.update(item["receipt"] for item in previous.get("training_at_departure", []))
            for member in previous.get("members", []):
                earlier_hp.setdefault(member["character_id"], set()).add(member.get("stats", {}).get("max_hp"))
        trained = {}
        for spend in reversed(meta.value["wallet"]["consumptions"]):
            receipt = spend["request_id"]
            proof = self.econ.store.lookup(receipt).get("proof") or {}
            growth = proof.get("receipt", {}).get("result", {}).get("growth") or {}
            if growth.get("character_id"):
                trained.setdefault(growth["character_id"], (receipt, growth))
        party["training_at_departure"] = []
        for member in party["members"]:
            cid = member["character_id"]
            if not history_available or cid not in trained:
                continue
            receipt, growth = trained[cid]
            before_hp = (growth.get("before_stats") or {}).get("max_hp")
            after_hp = (growth.get("after_stats") or {}).get("max_hp")
            if before_hp is None or after_hp != member["stats"]["max_hp"]:
                continue
            if receipt in seen or after_hp in earlier_hp.get(cid, set()):
                continue
            party["training_at_departure"].append({
                "unit": member["unit_id"], "receipt": receipt, "gain": after_hp - before_hp,
            })
        if study:
            from equipment_system import pin
            pin(self.path.parent/"navigation.sqlite3",party)
        ref = "entry."+digest([battle,party])
        with closing(self._db()) as db, db:
            db.execute("INSERT INTO exports VALUES(?,?)", (ref,encode(party)))
        evidence = Evidence()
        evidence.entry = FrozenMessage.from_value({
            "schema_version":"P18-ENTRY-EVIDENCE/0.1.0-proposal","entry_ref":ref,
            **{k:state[k] for k in ("player_save_scope_id","store_instance","continuity_ref")},
            "stage_id":stage_id,"battle_id":battle,"catalog_sha256":self.catalog.sha256,
            "party_snapshot":self.econ.meta_wallet.party(meta).value,"party_source_sha256":meta.sha256,
            "battle_rules_version":RULES,"battle_content_version":CONTENT,
            "battle_content_sha256":self.catalog.source_hash("P06_ENEMIES")})
        previous = next((a for a in reversed(state["attempts"]) if a["admission"]["stage_id"] == stage_id), None)
        seed = previous["admission"]["seed"] if previous and (previous.get("terminal") or {}).get("decision") == "NO_CLEAR" else (7 if first_lesson else secrets.randbelow(2**32-1)+1)
        self._commit(snap,evidence,"ENTER",{"battle_id":battle,"stage_id":stage_id,
                     "seed":seed,"entry_ref":ref},"enter."+battle)
        stored = self.econ.store.snapshot().records["stage"].value
        return self._read_admission(next(a for a in stored["attempts"] if a["battle_id"]==battle))

    def committed(self,battle_id):
        """Resolve a durable settlement without restarting the battle worker."""
        state=self.econ.store.snapshot().records['stage'].value
        attempt=next((a for a in state['attempts'] if a['battle_id']==battle_id),None)
        if not attempt or not attempt['terminal']:return None
        tx='p18.tx.'+digest([state['player_save_scope_id'],'settle.'+battle_id])
        proof=self.econ.store.lookup(tx)
        if proof['status']!='COMMITTED':raise ValueError('TERMINAL_RECEIPT_NOT_FOUND')
        return dict(decision=attempt['terminal']['decision'],transaction_id=tx,
                    receipt=proof['proof']['receipt'],duplicate=True)

    def retire_study(self,battle_id,snapshot):
        snap=self.econ.store.snapshot()
        attempt=next(a for a in snap.records['stage'].value['attempts'] if a['battle_id']==battle_id)
        if attempt['status']=='ABORTED':return
        if snapshot['battle_id']!=battle_id or snapshot['phase']!='ABORTED':raise ValueError('无有效撤退记录')
        evidence=Evidence()
        evidence.battle=FrozenMessage.from_value({'schema_version':'P18-BATTLE-EVIDENCE/0.1.0-proposal',
            'battle_id':battle_id,'admission_sha256':attempt['admission_sha256'],'snapshot':snapshot,'result':None})
        self._commit(snap,evidence,'CLOSE',{'battle_id':battle_id},'leave.'+battle_id)

    def settle(self,battle_id,snapshot,result):
        """Trusted battle worker output only. Never accept terminal evidence from a browser POST."""
        snap = self.econ.store.snapshot()
        state = snap.records["stage"].value
        attempt = next((a for a in state["attempts"] if a["battle_id"] == battle_id),None)
        if not attempt or snapshot["battle_id"] != battle_id or result["battle_id"] != battle_id:
            raise ValueError("UNKNOWN_BATTLE")
        if digest(snapshot) != result["final_snapshot_sha256"]:
            raise ValueError("RESULT_SNAPSHOT_MISMATCH")
        request_id = "settle."+battle_id
        tx = "p18.tx."+digest([state["player_save_scope_id"],request_id])
        if attempt["terminal"]:
            if digest(result) != attempt["terminal"]["result_sha256"]:
                raise ValueError("CONFLICTING_TERMINAL")
            receipt = self.econ.store.lookup(tx)
            if receipt["status"] != "COMMITTED":
                raise ValueError("TERMINAL_RECEIPT_NOT_FOUND")
            return {"decision":attempt["terminal"]["decision"],"duplicate":True,
                    "transaction_id":tx,"receipt":receipt["proof"]["receipt"]}
        evidence = Evidence()
        evidence.battle = FrozenMessage.from_value({"schema_version":"P18-BATTLE-EVIDENCE/0.1.0-proposal",
            "battle_id":battle_id,"admission_sha256":attempt["admission_sha256"],"snapshot":snapshot,"result":result})
        committed = self._commit(snap,evidence,"SETTLE",{"result":result},request_id)
        new = self.econ.store.snapshot().records["stage"].value
        terminal = next(a for a in new["attempts"] if a["battle_id"]==battle_id)["terminal"]
        if result["outcome"]=="WIN":
            from managed_gameplay import grant_onboarding
            grant_onboarding(self.econ,new)
        return {"decision":terminal["decision"],"duplicate":committed["duplicate"],"transaction_id":tx,
                "receipt":committed["proof"]["receipt"]}

