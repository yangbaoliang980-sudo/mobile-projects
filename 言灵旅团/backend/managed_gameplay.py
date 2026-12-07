"""Adapters from authored definitions to the existing authoritative gameplay ports."""
from copy import deepcopy
from dataclasses import replace
from functools import lru_cache
import json
import os

from content_runtime import records, boss_spec, runtime


def member_id(row):
    return "CONTENT_CHAR_" + row["id"].upper()


def battle_id(row):
    return member_id(row)


def stage_id(route, node):
    return "CONTENT_STAGE_" + route["id"].upper() + "." + node["id"].upper()


@lru_cache(maxsize=1)
def authored_characters():
    return {member_id(row): row for row in records("characters")}


def compatibility(table, doc=None):
    if doc is None:
        doc = runtime() or {}
    return doc.get("compatibility", {}).get(table, [])


def all_characters():
    return {**{member_id(row): row for row in compatibility("characters")}, **authored_characters()}


@lru_cache(maxsize=1)
def authored_stages():
    return {stage_id(route, node): (route, node) for route in records("adventure") for node in route["nodes"]}


def boss_rows():
    return {row["id"]: row for row in records("bosses")}


def route_catalog(routes, archived):
    result = {r["id"]: deepcopy(r) for r in archived}
    for route in routes:
        former = result.get(route["id"], {}).get("nodes", [])
        nodes = {node["id"]: node for node in (*former, *route["nodes"])}
        result[route["id"]] = dict(route, nodes=list(nodes.values()))
    return list(result.values())


def retired_stages():
    return {stage_id(route, node) for route in compatibility("adventure") for node in route["nodes"]} - authored_stages().keys()


def character_catalog(catalog):
    from character_party_runtime.content import Catalog
    from economy.service import FrozenMessage
    character_rows = all_characters()
    from builtin_content import STATS, current
    edits = current("characters")
    if not character_rows and not edits:
        return catalog
    doc = catalog.value
    templates = list(doc["characters"])
    costs = list(doc["costs"])
    for row in doc["characters"]:
        change = edits.get(row["character_id"], {})
        for phase in ("base", "growth"):
            for stat in STATS:
                field = f"{phase}_{stat}"
                if field in change:
                    row[phase][stat] = change[field]
    for cid, row in character_rows.items():
        template = templates[2] if row["affinity"] == "magic" else templates[0]
        built = deepcopy(template)
        built.update(character_id=cid, p03_character_id=battle_id(row), skill_id="SKILL_" + cid,
                     signature_card_id="CARD_" + cid,
                     role={"front": "ATTACK", "middle": "GUARD", "back": "SUPPORT"}[row["position"]])
        built["base"] = dict(max_hp=row["hp"], attack=row["attack_power"],
                             defense=row["defense"], support=row["speed"])
        built["growth"] = dict(max_hp=row["growth"], attack=max(1, row["growth"] // 4),
                               defense=max(1, row["growth"] // 5), support=max(1, row["growth"] // 6))
        doc["characters"].append(built)
        doc["costs"].extend(dict(deepcopy(cost), character_id=cid) for cost in costs
                            if cost["character_id"] == template["character_id"])
    return Catalog(FrozenMessage.from_value(doc))


def adventure_catalog(base, routes=None, edits=None):
    from stage_runtime import Catalog
    from economy.service import FrozenMessage
    if routes is None:
        routes=route_catalog(records("adventure"), compatibility("adventure"))
    if edits is None:
        from builtin_content import current
        edits=current("adventure")
    if not routes and not edits:
        return base
    doc = base.value
    for stage in doc["stages"]:
        edits_for_stage = edits.get(stage["stage_id"], {})
        for kind in ("first", "repeat"):
            if kind + "_tokens" in edits_for_stage:
                stage[kind]["tokens"] = edits_for_stage[kind + "_tokens"]
    templates = {"normal": doc["stages"][0], "boss": doc["stages"][1]}
    for route in routes:
        chapter = "CONTENT_CHAPTER_" + route["id"].upper()
        linked = {dst for n in route["nodes"] for dst in n["next"]}
        doc["chapters"].append(dict(chapter_id=chapter, next_chapter_id=None,
            entry_stage_ids=[stage_id(route,n) for n in route["nodes"] if n["id"] not in linked],
            completion_stage_ids=[stage_id(route,n) for n in route["nodes"] if not n["next"]]))
        for node in route["nodes"]:
            row = deepcopy(templates["boss" if node["kind"] == "boss" else "normal"])
            sid = stage_id(route,node)
            row.update(stage_id=sid,canonical_stage_id=sid,chapter_id=chapter,
                first_reward_id="FIRST_" + sid,repeat_reward_id="REPEAT_" + sid,
                prerequisites=[stage_id(route,n) for n in route["nodes"] if node["id"] in n["next"]])
            row["first"]["tokens"] = node["reward"]
            row["repeat"]["tokens"] = node["reward"]
            row["repeat_enabled"] = True
            doc["stages"].append(row)
    return Catalog(FrozenMessage.from_value(doc))


def historical_adventures(base):
    from pathlib import Path
    from content_runtime import read
    root=os.getenv("YL_CONTENT_HISTORY")
    if not root:
        return ()
    history={}
    for path in sorted(Path(root).glob("*/document.json")):
        doc=read(path)
        if doc.get("revision")!=path.parent.name:
            continue
        routes=route_catalog(doc["adventure"], compatibility("adventure", doc))
        catalog=adventure_catalog(base,routes,doc.get("builtin", {}).get("adventure", {}))
        history[catalog.sha256]=catalog
    return tuple(history.values())


def extend_progress(economy):
    from economy.service import FrozenMessage, Record, Request, Mutation, Update, digest
    from stage_runtime.state import validate_state as stage_validate
    from character_party_runtime.state import validate_state as char_validate

    def commit(domain, owner, value, semantic):
        head = economy.store.snapshot()
        old = head.records[domain]
        transaction = "content." + domain + "." + digest([old.sha256, semantic])
        request = Request(transaction, digest(semantic), owner, head.store_instance, head.continuity_ref)
        value["revision"] += 1
        value["operations"].append(dict(request_id=transaction, request_sha256=digest(semantic),
                                        committed_revision=value["revision"]))
        validator = char_validate if domain == "meta" else stage_validate
        catalog = economy.meta_wallet.catalog if domain == "meta" else economy.stage_catalog
        validator(FrozenMessage.from_value(value), catalog)
        economy.store.execute_once(request, lambda _: Mutation(
            (Update(Record.from_value(domain,value["revision"],value),old.sha256),),
            result={"catalog": catalog.sha256}))

    snap = economy.store.snapshot()
    meta = snap.records["meta"].value
    stages = snap.records["stage"].value
    current = economy.meta_wallet.catalog.sha256
    if meta["content_sha256"] != current:
        meta["content_sha256"] = current
        commit("meta", "CHARACTER_WALLET", meta, current)
    added = {row["stage_id"] for row in economy.stage_catalog.value["stages"]} - {row["stage_id"] for row in stages["stages"]}
    if added:
        stages["stages"].extend(dict(stage_id=sid,confirmed_win_battles=[],review_required=False) for sid in sorted(added))
        commit("stage","STAGE_PROGRESS_WALLET",stages,sorted(added))


def grant_members(economy, characters, cause, *, tokens=0, xp=0):
    if not characters and not tokens and not xp:
        return
    from economy.service import FrozenMessage, Record, Request, Mutation, Update, digest, TOKEN
    head = economy.store.snapshot()
    transaction = "content.grant." + digest(cause)
    semantic = digest([cause, sorted(characters), tokens, xp])
    request = Request(transaction, semantic, "CHARACTER_WALLET", head.store_instance, head.continuity_ref)
    def grant(snapshot):
        record = snapshot.records["meta"]
        meta = FrozenMessage(record.payload)
        owned = [row["character_id"] for row in meta.value["characters"]]
        data = FrozenMessage.from_value(dict(schema_version="P17-GRANT-INPUT/0.1.0-proposal",
            grant_ref=transaction,issuer="P18",profile_id=meta.value["profile_id"],source_kind="STAGE_REPEAT",
            identity=dict(campaign_id="content-studio",stage_id="content",battle_id=transaction),
            eligibility_ref="content-studio",policy_version="content-studio-v1",policy_sha256=semantic,
            resources=[{"resource_id": TOKEN, "amount": tokens}] if tokens else [],
            characters=[c for c in characters if c not in owned],xp=[{"character_id":c,"amount":xp} for c in owned] if xp else [],
            equipment=[]))
        proposal = economy.meta_wallet.propose(data,meta)
        economy.meta_wallet.validate(data,proposal,meta)
        new = proposal.value["after_state"]
        return Mutation((Update(Record.from_value("meta",new["revision"],new),record.sha256),),result={"cause":cause})
    economy.store.execute_once(request,grant)


def grant_onboarding(economy, stage_state=None):
    for cid,row in authored_characters().items():
        unlock = row["unlock"]
        if unlock != "onboarding":
            if stage_state is None:
                stage_state = economy.store.snapshot().records["stage"].value
            terminal = {stage_id(r,n) for r,n in authored_stages().values() if r["id"] == unlock and not n["next"]}
            wins = {st["stage_id"] for st in stage_state["stages"] if st["confirmed_win_battles"]}
            if not terminal & wins:
                continue
        grant_members(economy, [cid], "acquire:" + cid)


def configure_party(party):
    definitions = all_characters()
    custom = {m["p03_link"]["character_id"]: deepcopy(definitions[m["character_id"]]) for m in party["members"]
              if m["character_id"] in definitions}
    if custom:
        party["managed_characters"] = custom


def configure_combat_catalog(catalog, definitions):
    for cid, row in definitions.items():
        template = deepcopy(catalog["fixture_only_character_slots"][0])
        template.update(character_id=cid, signature_card_id="CARD_" + cid)
        catalog["fixture_only_character_slots"].append(template)
        card = deepcopy(next(c for c in catalog["cards"] if c["card_id"] == "MOCK_P03_CARD_A_EDGE"))
        card.update(card_id=template["signature_card_id"], owner_character_id=cid, display_name=row["skill"])
        catalog["cards"].append(card)


def stage_encounter(sid):
    route, node = authored_stages()[sid]
    result = encounter(node, node.get("difficulty", 1))
    result.update(name=node["name"], stage_id=sid, route_name=route["name"], route_id=route["id"], art_asset=node.get("art") or route.get("art"))
    return result


def encounter(node, difficulty, boss=None):
    art = node.get("art") or ""
    base = dict(guide=node.get("text") or "", fixed_stats=True, late_bonus=0, phase_bonus=0, bonus=0,
                wave_total=0, phase_total=0, enemy=node["name"])
    if node["kind"] == "boss":
        spec = boss_spec(boss or boss_rows()[node["boss"]],difficulty)
        filename = spec["art"].removeprefix("content:")
        unit = dict(id="enemy1", name=spec["name"], art=6, art_asset=filename, max_hp=spec["hp"], hp=spec["hp"],
                    attack=spec["attack"], armour_percent=spec["armour"], phase_bonus=spec["phase_bonus"],
                    enrage_turn=spec["enrage_turn"], traits=[])
        return dict(base, hp=spec["hp"], enemy=spec["name"], base_attack=spec["attack"], phase_total=3,
                    phase_bonus=spec["phase_bonus"], pressure_version="boss-pressure-v3", armour_percent=spec["armour"],
                    enrage_turn=spec["enrage_turn"], enrage_step=15,enrage_cap=160,
                    authored_rules=spec["rules"], enemies=[unit])
    waves=[]
    for w,definition in enumerate([node,*node.get("waves",[])]):
        count=definition.get("count",1)
        hp,attack=definition.get("hp",24),definition.get("attack",4)
        cid=f"wave-{w+1}-enemy" if w else "enemy"
        waves.append([dict(id=f"{cid}{i+1}",name=definition["name"]+(f" {i+1}" if count>1 else ""),
            art=0,art_asset=definition.get("art") or art,max_hp=hp,hp=hp,attack=attack,
            armour_percent=0,role="普通魔物",traits=[]) for i in range(count)])
    result=dict(base,hp=sum(unit["hp"] for unit in waves[0]),enemies=[unit for wave in waves for unit in wave])
    if len(waves)>1:
        result.update(wave_total=len(waves),authored_waves=waves)
    return result


def setup_dawn(run, route_id):
    choices = records("dawn")
    if not choices:
        return
    route = next((row for row in choices if row["id"] == route_id), None)
    if route_id and route is None:
        raise ValueError("当前内容包没有这条黎明界路线")
    if route is None:
        return
    run["authored_route"] = deepcopy(route)
    selected_bosses = {node["boss"] for node in route["nodes"] if node["kind"] == "boss"}
    run["authored_bosses"] = {id: deepcopy(row) for id,row in boss_rows().items() if id in selected_bosses}
    run["map_plan_version"] = "studio-route-v1"


def dawn_map(run):
    route = run["authored_route"]
    depth = max(x.get("area",0) for x in route["nodes"])+1
    result = [[] for _ in range(depth)]
    for node in route["nodes"]:
        area,column = node.get("area",0),node["column"]
        height = max(n["row"] for n in route["nodes"] if n.get("area",0)==area and n["column"]==column)+1
        result[area].append(dict(id=node["id"], area=area,col=column,row=node["row"],rows=height,
                                 kind=node["kind"],status="open",next=list(node["next"]),managed=deepcopy(node)))
    return result


def dawn_encounter(run,kind,node_id):
    nodes = run["authored_route"]["nodes"]
    node = next((n for n in nodes if n["id"]==node_id),None)
    if node is None and kind == "boss":
        node = next(n for n in nodes if n["kind"]=="boss")
    if node is None or node["kind"]!=kind:
        return None
    spec = encounter(node,run["difficulty"],run["authored_bosses"].get(node.get("boss")))
    if kind == "boss" and run.get("remaining_hp") is not None:
        hp = min(spec["hp"],run["remaining_hp"])
        spec.update(initial_hp=hp,initial_phase=3 if hp*100<=spec["hp"]*30 else 2 if hp*100<=spec["hp"]*60 else 1)
        spec["enemies"][0]["hp"]=hp
    return spec


def test_options():
    return json.loads(os.getenv("YL_CONTENT_TEST","{}")) if os.getenv("YL_CANDIDATE_DEMO_ONLY")=="1" else {}


def fixture_boss_start(profile):
    from content_runtime import integer
    option=test_options().get("bossHp")
    if option is None or "base_attack" not in profile:
        return profile
    percent=integer(option,1,100,"首领初始生命百分比")
    hp=max(1,profile["hp"]*percent//100)
    return dict(profile,initial_hp=hp,initial_phase=3 if percent<=30 else 2 if percent<=60 else 1)


def configure_test(app):
    seed = test_options()
    marker=app.directory/"studio-seed.json"
    if not seed or marker.exists():
        return
    from contextlib import closing
    import sqlite3
    from content_runtime import integer
    import labyrinth
    from character_party_runtime import state as char_state
    from economy.service import FrozenMessage, Record, Request, Mutation, Update, digest

    level = integer(seed.get("level",1),1,500,"玩家等级")
    difficulty = integer(seed.get("difficulty",1),1,len(labyrinth.DIFFICULTIES),"黎明界难度")
    tokens = integer(seed.get("tokens",0),0,100000,"训练代币")
    with closing(sqlite3.connect(app.ui_db)) as db, db:
        from equipment_system import schema
        schema(db)
        db.execute("UPDATE player_profile SET player_level=? WHERE id=1",(level,))
    team = seed.get("team",[])
    owned={row["character_id"] for row in app.eco.roster()}
    gear=seed.get("gear",[])
    from equipment_system import CATALOG
    seen=set()
    if not isinstance(gear,list) or len(gear)>30:
        raise ValueError("测试装备格式不符")
    with closing(sqlite3.connect(app.ui_db)) as db, db:
        for row in gear:
            cid,item=row["character"],row["item"]
            if cid not in owned or item not in CATALOG:
                raise ValueError("测试装备需要已拥有角色与有效的装备 ID")
            slot=CATALOG[item]["slot"]
            if (cid,slot) in seen:
                slot+="2"
            if (cid,slot) in seen:
                raise ValueError("同一角色装备类型至多两件")
            seen.add((cid,slot))
            db.execute("INSERT OR REPLACE INTO equipment_loadout VALUES(?,?,?)",(cid,slot,item))
            db.execute("INSERT OR IGNORE INTO equipment_inventory VALUES(?,0)",(item,))
    grant_members(app.eco, [], "studio-fixture", tokens=tokens,xp=level*20)
    if team:
        snap = app.eco.store.snapshot()
        meta = snap.records["meta"]
        value = meta.value
        owned = {row["character_id"] for row in value["characters"]}
        if len(team)>5 or len(set(team))!=len(team) or not set(team)<=owned:
            raise ValueError("测试队伍需填写不重复的已拥有成员 ID，最多五人")
        token = digest(team)
        transaction = "studio.party."+token
        request = Request(transaction,token,"CHARACTER_WALLET",snap.store_instance,snap.continuity_ref)
        value["party_slots"] = team
        value["revision"]+=1
        value["operations"].append(dict(request_id=transaction,request_sha256=token,committed_revision=value["revision"]))
        char_state.validate_state(FrozenMessage.from_value(value),app.eco.meta_wallet.catalog)
        app.eco.store.execute_once(request,lambda _: Mutation((Update(Record.from_value("meta",value["revision"],value),meta.sha256),),result={"members":team}))
    root = app.directory/"study-adventure"
    root.mkdir(exist_ok=True)
    with closing(sqlite3.connect(root/"session.sqlite")) as db, db:
        db.execute("CREATE TABLE IF NOT EXISTS items(k TEXT PRIMARY KEY,v TEXT NOT NULL)")
        state = labyrinth.fresh()
        state.update(difficulty_unlocked=difficulty,tickets=100)
        db.execute("INSERT OR IGNORE INTO items VALUES(?,?)",(labyrinth.KEY,json.dumps(state)))
    from content_runtime import atomic_json
    atomic_json(marker,{"configured":True})

