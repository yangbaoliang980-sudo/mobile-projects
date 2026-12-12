"""Local portal. A separate child process hosts the original S03 packages."""
import argparse
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import threading
import queue
import tempfile
import sqlite3
from urllib.parse import urlsplit
from urllib.request import Request, urlopen
import webbrowser

ROOT=Path(__file__).resolve().parent
from economy.service import Economy
from p21_persistence.fs import file_lock
from interop.service import Interop, EVENT_ID
from interop.import_probe import ingest
from campaign import Campaign
import flow_service
from asset_server import asset_route
from study_adventure import StudySelectionConflict

def word_sources(history):
    undone={r["event_id"] for r in history["rows"] if r["kind"]=="UNDO"}
    return [r["event_id"] for r in history["rows"] if r.get("word_id")=="word.ja.mamoru"
            and r["kind"]=="ANSWER" and r["acknowledged"] and r["event_id"] not in undone]

from p21_persistence.model import SaveError

class BattleSession:
    READY_TIMEOUT=20
    def __init__(self, directory):
        self.directory=directory
        self.child=None
        self.admission=None
        self.url=None

    def close(self):
        if self.child is not None:
            if self.child.poll() is None:
                self.child.terminate()
            try:self.child.wait(timeout=3)
            except subprocess.TimeoutExpired:
                self.child.kill()
                self.child.wait(timeout=3)
            self.child.stdout.close()
            self.child=None
            self.admission=None
            self.url=None

    def open(self, admission):
        if self.child and self.child.poll() is None and self.admission["battle_id"]==admission["battle_id"]:
            return self.url
        self.close()
        folder=self.directory/"battle"/hashlib.sha256(admission["battle_id"].encode()).hexdigest()
        folder.mkdir(parents=True,exist_ok=True)
        self.secret=secrets.token_urlsafe(32)
        with (folder/"worker.log").open("a", encoding="utf-8") as log:
            self.child=subprocess.Popen([sys.executable,"-B","-X","utf8",str(ROOT/"battle_worker.py"),str(folder)],
                stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=log,encoding="utf-8",
                creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
        ready=queue.Queue(maxsize=1)
        def exchange(child):
            try:
                with child.stdin as channel:
                    channel.write(json.dumps({"admission":admission,"secret":self.secret})+"\n")
                ready.put(child.stdout.readline(4096))
            except (OSError,ValueError):
                ready.put('')
        try:
            threading.Thread(target=exchange,args=(self.child,),daemon=True).start()
            message=ready.get(timeout=self.READY_TIMEOUT)
            if not message:raise ValueError("战斗没有返回启动信息")
            self.url=json.loads(message)["url"]
        except queue.Empty:
            self.close()
            raise ValueError("战场启动超时。已保留本场进度，请在营地继续战斗。") from None
        except (OSError,ValueError,KeyError,TypeError) as exc:
            self.close()
            raise ValueError("战场未能就绪，请重试；详情见存档目录 battle/*/worker.log") from exc
        self.admission=admission
        return self.url

    def result(self):
        if self.child is None or self.child.poll() is not None:
            raise ValueError("请先打开或继续当前关卡。")
        with urlopen(Request(self.url+"/internal/result",headers={"X-Result-Key":self.secret}),timeout=8) as resp:
            return json.load(resp)

class App:
    def __init__(self, directory):
        directory.mkdir(parents=True,exist_ok=True)
        old=(directory/"save/store_marker.json").is_file()
        if not old and ((directory/'authority/head.json').exists() or (directory/'save').exists()):raise ValueError('存档标记缺失，无法载入进度。请打开「存档」查看备份。')
        self.eco=Economy(directory)
        self.transport=Interop(directory, query_economy=self.eco)
        self.campaign=Campaign(self.eco,directory)
        self.battle=BattleSession(directory)
        self.directory=directory
        self.lock=threading.RLock()
        flow_service.initialize(self,old)
        from managed_gameplay import configure_test
        configure_test(self)

    def close(self):
        self.battle.close()
        for name in ('native_worker','study_worker'):
            process=getattr(self,name,None)
            if process is not None:process.close()

    def party_view(self):
        from learning_view import growth_previews
        from economy.service import FrozenMessage
        def project(snapshot):
            meta=FrozenMessage(snapshot.records['meta'].payload)
            party=self.eco.planner.party_export(meta).value
            roster=self.eco.roster(meta.value)
            return dict(party=party,roster=roster,economy=self.eco._status(snapshot),
                        nav=dict(upgrades=flow_service.upgrade_view(meta.value,self.eco.meta_wallet.catalog,self.ui_db)),
                        learning_view=dict(previews=growth_previews(self,meta.value,{'members':roster})))
        result=self.eco.store.read_consistent(project)
        from equipment_system import project_roster
        project_roster(self.ui_db,result['roster'],result['party'])
        with sqlite3.connect(self.ui_db) as db:
            home=db.execute("SELECT member FROM home_display WHERE id=1").fetchone()
            import home_board
            slots=home_board.read(db)
            import party_library
            result["party_library"]=party_library.project(db)
            result.update(home_slots=slots,home_member=home[0] if home else None,
                          party_presets={str(slot):json.loads(raw) for slot,raw in db.execute("SELECT slot,members FROM party_presets")},
                          roster_pins=[row[0] for row in db.execute("SELECT member FROM roster_pins ORDER BY member")])
        return result

    def state(self):
        from native_delivery import history
        from learning_view import project
        native=history(self.directory)
        econ=self.eco.status()
        event=self.transport.query_demo()
        with sqlite3.connect(self.ui_db) as db:
            home=db.execute("SELECT member FROM home_display WHERE id=1").fetchone()
            import home_board
            slots=home_board.read(db)
            import party_library
            library=party_library.project(db)
            presets={str(slot):json.loads(raw) for slot, raw in db.execute("SELECT slot,members FROM party_presets")}
            pins=[row[0] for row in db.execute("SELECT member FROM roster_pins ORDER BY member")]
        from equipment_system import project_roster
        party=self.eco.party();roster=self.eco.roster()
        project_roster(self.ui_db,roster,party)
        return {"home_slots":slots,"party_library":library,"home_member":home[0] if home else None,"party_presets":presets,"roster_pins":pins,"nav":flow_service.navigation(self),"economy":econ,"learning":event,"party":party,"roster":roster,"chapter":self.campaign.status(),
                "native_history":native,"learning_view":project(self,native),"native_count":len(self.transport.list_probe()),"save":str(self.directory)}

    def recover_recap(self, battle_id):
        attempts=self.eco.store.snapshot().records["stage"].value["attempts"]
        attempt=next((a for a in attempts if a["battle_id"]==battle_id and a["terminal"]),None)
        if not attempt:
            raise ValueError("没有找到已结算的战斗。")
        folder=Path("battle")/hashlib.sha256(battle_id.encode()).hexdigest()
        journal=self.directory/folder/"battle-inputs.sqlite"
        if self.campaign._read_admission(attempt)["party"].get("study_mode"):
            journal=self.directory/"study-adventure"/battle_id/"battle-inputs.sqlite"
        if not journal.is_file():
            raise ValueError("此存档缺少原始出牌记录，无法确认回合与生还队员。")
        expected=attempt["terminal"]["result"]
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/folder).mkdir(parents=True)
            source=sqlite3.connect(journal.as_uri()+"?mode=ro",uri=True)
            target=sqlite3.connect(root/folder/journal.name)
            try:
                source.backup(target)
            finally:
                source.close()
                target.close()
            replay=BattleSession(root)
            try:
                replay.open(self.campaign._read_admission(attempt))
                recovered=replay.result()
            finally:
                replay.close()
        if recovered["result"]!=expected:
            raise ValueError("原始记录与已保存战果不一致，无法恢复回顾。")
        with sqlite3.connect(self.ui_db) as db:
            db.execute("INSERT OR REPLACE INTO recaps VALUES(?,?,?)",(battle_id,expected["final_snapshot_sha256"],json.dumps(recovered["recap"])))
        return {"recovered":True}

    def act(self, action, body):
        with self.lock, file_lock(self.directory/"portal-actions.lock", timeout=30):
            if action=='studyAdventure':
                from study_adventure import handle
                return handle(self,body)
            if action=="state":return self.state()
            if action=="partyView":return self.party_view()
            if action=="homeBoard":
                import home_board
                with sqlite3.connect(self.ui_db) as db:
                    return home_board.save(db,body.get("slots"),{m["character_id"] for m in self.eco.roster()})
            if action=="homeMember":
                member=body.get("member")
                if member not in {m["character_id"] for m in self.eco.roster()}:
                    raise ValueError("角色未加入旅团")
                with sqlite3.connect(self.ui_db) as db:
                    db.execute("INSERT OR REPLACE INTO home_display VALUES(1,?)",(member,))
                return {"member":member}
            if action=="partyLibrary":
                import party_library
                return party_library.mutate(self.ui_db,body,[m["character_id"] for m in self.eco.roster()])
            if action=="savePartyPreset":
                slot=body.get("slot")
                if type(slot) is not int or not 1<=slot<=3:
                    raise ValueError("无效的预设位置")
                party=self.eco.party()
                if body.get("revision")!=party["revision"]:
                    raise ValueError("编队已变更，请重新打开")
                members=[m["character_id"] for m in sorted(party["members"],key=lambda m:m["slot"])]
                with sqlite3.connect(self.ui_db) as db:
                    db.execute("INSERT OR REPLACE INTO party_presets VALUES(?,?)",(slot,json.dumps(members)))
                    db.execute("UPDATE party_library_meta SET value=CAST(value AS INTEGER)+1 WHERE key='revision'")
                return {"members":members}
            if action=="rosterPin":
                member=body.get("member");marked=body.get("marked")
                if type(marked) is not bool or member not in {m["character_id"] for m in self.eco.roster()}:
                    raise ValueError("无效的角色收藏")
                with sqlite3.connect(self.ui_db) as db:
                    if marked:db.execute("INSERT OR IGNORE INTO roster_pins VALUES (?)",(member,))
                    else:db.execute("DELETE FROM roster_pins WHERE member=?",(member,))
                return {"marked":marked}
            if action=="recoverRecap":return self.recover_recap(body["battle_id"])
            if action in ("backup","backupInfo","backupList","restore"):return flow_service.recovery(self,action,(body or {}).get("key"))
            if action=="wordChoice":
                if "expected_placement" not in body:raise ValueError("需要词页原位置")
                placement=body.get("placement")
                if placement not in ("guard","stored"):raise ValueError("未知词页位置")
                from native_delivery import history
                if not word_sources(history(self.directory)):raise ValueError("词页尚无有效复习来源")
                with sqlite3.connect(self.ui_db) as db:
                    db.execute("BEGIN IMMEDIATE")
                    current=db.execute("SELECT placement FROM word_choices WHERE word=?",("word.ja.mamoru",)).fetchone()
                    if "expected_placement" in body and body["expected_placement"]!=(current[0] if current else None):
                        raise ValueError("词页位置已变化，请重新读取后再选择")
                    db.execute("INSERT OR REPLACE INTO word_choices VALUES(?,?)",("word.ja.mamoru",placement))
                return {"saved":True}
            if action=="preferences":return flow_service.preferences(self,body)
            if action in ("pair","review"):return flow_service.reviewer(self,action=="pair")
            if action=="native":
                from native_delivery import collect
                before=self.state()["learning_view"]
                acknowledged={row["seq"] for row in before["events"] if row["acknowledged"]}
                transactions=collect(self.directory)
                after=self.state()["learning_view"]
                effective=sum(1 for row in after["events"] if row["seq"] not in acknowledged and row["acknowledged"]
                              and row["kind"]=="ANSWER" and (row["source_lot"] or {}).get("entitlement_status")=="ACTIVE")
                return {"transactions":transactions,"balance":self.eco.status()["balance"],
                        "summary":{"effective":effective,"credited":after["gross_credited"]-before["gross_credited"],
                                   "revoked":after["revoked_unspent"]-before["revoked_unspent"],"reconciliation":after["reconciliation"]}}
            if action=="deliver":return self.transport.deliver_demo()
            if action=="undo":return self.eco.undo(EVENT_ID)
            if action=="party":return self.eco.set_party(body["members"],body["request_id"],body["revision"])
            if action=="trainingPreview":
                from level_training import quote
                return quote(self.eco,body['character_id'],body['pack'],body.get('quantity',1))
            if action=="train" and 'pack' in body:
                from level_training import execute
                return execute(self.eco,body)
            if action=="train":
                if "level" not in body or body["level"] is None:raise ValueError("培养前等级必须是正整数")
                return self.eco.train(body["character_id"],body["request_id"],body.get("level"))
            if action=="probe":
                manifest=json.loads((ROOT/"anki_probe/evidence/probe-observations.json").read_text(encoding="utf-8-sig"))
                source=ROOT/"anki_probe/evidence/observed-native.jsonl"
                if hashlib.sha256(source.read_bytes()).hexdigest()!=manifest["evidence_sha256"]:
                    raise ValueError("探针源记录的 SHA-256 不匹配")
                return ingest(self.directory,source)
            if action=="enter":
                from native_delivery import history
                active=self.eco.store.snapshot().records["stage"].value["active_battle_id"]
                admission=self.campaign.admit(body.get("stage_id","MOCK_P07_STAGE_001"))
                if not active:
                    sources=word_sources(history(self.directory))
                    with sqlite3.connect(self.ui_db) as db:
                        placed=db.execute("SELECT placement FROM word_choices WHERE word=?",("word.ja.mamoru",)).fetchone()
                        if sources and placed==("guard",):
                            db.execute("INSERT OR IGNORE INTO departure_words VALUES(?,?)",(admission["battle_id"],json.dumps({"word":"word.ja.mamoru","sources":sources})))
                return {"url":self.battle.open(admission),"battle_id":admission["battle_id"]}
            if action=="settle":
                if not isinstance(body.get("battle_id"),str) or not body["battle_id"]:raise ValueError("需要明确的战斗身份")
                if "battle_id" in body:
                    bid=body["battle_id"]
                    committed=self.campaign.committed(bid)
                    if committed:return committed
                    nav=flow_service.navigation(self)
                    if bid in nav["completed"]:
                        tx=nav["completed"][bid]["transaction_id"]
                        proof=self.eco.store.lookup(tx)["proof"]["receipt"]
                        return dict(decision=nav["completed"][bid]["decision"],transaction_id=tx,receipt=proof,duplicate=True)
                    if nav["learning_active"]:raise ValueError("请在学习战斗中领取本场结算")
                    if bid!=nav["active"]:raise ValueError("战果身份不匹配")
                data=self.battle.result()
                if data["result"] is None:raise ValueError("本场尚未分出胜负")
                with sqlite3.connect(self.ui_db) as db:
                    db.execute("INSERT OR IGNORE INTO recaps VALUES(?,?,?)",(data["result"]["battle_id"],data["result"]["final_snapshot_sha256"],json.dumps(data["recap"])))
                return self.campaign.settle(self.battle.admission["battle_id"],data["snapshot"],data["result"])
            raise UnknownCommand("未知操作")

class UnknownCommand(ValueError):
    pass

def reject_json_constant(value):
    raise ValueError("无效 JSON 数字")

class DuplicateJsonKey(ValueError):
    pass

def unique_json_object(pairs):
    result={}
    for key,value in pairs:
        if key in result:raise DuplicateJsonKey()
        result[key]=value
    return result

class Handler(BaseHTTPRequestHandler):
    def send(self,code,data,mime="application/json; charset=utf-8"):
        raw=data if isinstance(data,bytes) else json.dumps(data,ensure_ascii=False).encode()
        static=code==200 and self.command in ("GET","HEAD") and isinstance(data,bytes)
        tag='"'+hashlib.sha256(raw).hexdigest()+'"' if static else None
        if tag:
            validators=self.headers.get("If-None-Match","").split(",")
            if any(v.strip().removeprefix("W/") in (tag,"*") for v in validators):
                code=304
        self.send_response(code)
        if tag:self.send_header("ETag",tag)
        self.send_header("Content-Type",mime)
        if code!=304:self.send_header("Content-Length",str(len(raw)))
        self.send_header("Cache-Control","private, no-cache" if static else "no-store")
        self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("Content-Security-Policy","default-src 'self'; frame-src 'self' about:; img-src 'self' data:; media-src 'self' data:; style-src 'self' 'unsafe-inline'; script-src 'self'; object-src 'none'; frame-ancestors 'none'" if urlsplit(self.path).path in ("/study","/word-battle") else "default-src 'self'; img-src 'self'; script-src 'self'; style-src 'self'; frame-ancestors 'none'; object-src 'none'")
        self.end_headers()
        if self.command=="HEAD" or code==304:return
        try:self.wfile.write(raw)
        except (ConnectionResetError,BrokenPipeError):pass

    def trusted(self,mutation=False):
        host=self.headers.get("Host")
        allowed={f"localhost:{self.server.server_port}",f"127.0.0.1:{self.server.server_port}"}
        tokens=self.headers.get_all("X-Portal-Token",[])
        return (host in allowed and self.headers.get("Origin") in (None,"http://"+host)
                and (not mutation or len(tokens)==1 and tokens[0].isascii() and secrets.compare_digest(tokens[0], self.server.token)))

    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        if not self.trusted():return self.send(403,{"error":"拒绝非本机来源"})
        path=urlsplit(self.path).path
        if asset_route(self,path):return
        routes={"/word-battle":("web/study.html","text/html; charset=utf-8"),"/study":("web/study.html","text/html; charset=utf-8"),"/":("web/portal.html","text/html; charset=utf-8"),"/app.mjs":("web/portal.mjs","text/javascript; charset=utf-8"),
                "/app.css":("web/portal.css","text/css; charset=utf-8"),"/avatar.png":("s03/art/candidate_a_avatar_512.png","image/png"),
                "/favicon.ico":("s03/web/mark.svg","image/svg+xml"),"/p20/model.mjs":("interop/vendor/P20/ui/meta/model.mjs","text/javascript; charset=utf-8")}
        if path in routes:
            filename,mime=routes[path]
            return self.send(200,(ROOT/filename).read_bytes(),mime)
        if path=="/api/bootstrap":return self.send(200,{"token":self.server.token})
        if path=="/api/state":return self.execute("state",{})
        return self.send(404,{"error":"未找到"})

    def execute(self,kind,body):
        try:data=self.server.game.act(kind,body)
        except UnknownCommand as e:return self.send(404,{"error":str(e)})
        except StudySelectionConflict as e:
            return self.send(409,{"code":"STUDY_SELECTION_CHANGED","error":str(e)})
        except (SaveError,RuntimeError,ValueError,KeyError,TypeError,OSError,subprocess.SubprocessError) as e:return self.send(409,{"error":str(e)})
        return self.send(200,data)

    def do_POST(self):
        if not self.trusted(True):return self.send(403,{"error":"请求无授权"})
        if self.headers.get_content_type()!="application/json":return self.send(415,{"error":"需要 JSON"})
        route=urlsplit(self.path).path
        command_limit=2048
        config_limit=128*1024
        try:
            if "Transfer-Encoding" in self.headers:return self.send(400,{"error":"不支持此传输编码"})
            lengths=self.headers.get_all("Content-Length",[])
            if len(lengths)!=1 or not lengths[0].isascii() or not lengths[0].isdigit():
                return self.send(400,{"error":"需要唯一的十进制正文长度"})
            size=int(lengths[0])
            if size<=0:raise ValueError()
            if size>config_limit and route=="/api/studyAdventure":
                return self.send(413,{"error":"学习请求超过 128 KiB，请缩短规则或减少条目后重试"})
            if size>command_limit and route!="/api/studyAdventure":
                return self.send(413,{"error":"操作请求超过 2 KiB"})
            payload=self.rfile.read(size)
            if len(payload)!=size:return self.send(400,{"error":"请求正文未接收完整"})
            data=json.loads(payload,object_pairs_hook=unique_json_object,parse_constant=reject_json_constant)
            if not isinstance(data,dict):raise ValueError()
        except DuplicateJsonKey:return self.send(400,{"error":"请求包含重名字段，请只提交一个明确的值"})
        except (ValueError,RecursionError):return self.send(400,{"error":"无效请求"})
        if size>command_limit and data.get("op") not in ("preview","config"):
            return self.send(413,{"error":"操作请求超过 2 KiB"})
        if not route.startswith("/api/"):return self.send(404,{"error":"未找到"})
        return self.execute(route[5:],data)

    def log_message(self,*args):pass


def main():
    p=argparse.ArgumentParser()
    p.add_argument("--save-dir",type=Path,default=Path(os.getenv("LOCALAPPDATA",str(Path.home())))/"YanlingBrigade"/"learning-growth-test")
    p.add_argument("--port",type=int,default=0)
    p.add_argument("--open",action="store_true")
    p.add_argument('--desktop',action='store_true')
    args=p.parse_args()
    class Bootstrap:
        def __init__(self,directory):
            self.directory=directory
            self.instance=None
            self.lock=threading.RLock()
        def act(self,action,body):
            with self.lock:
                if action in ("backupInfo","backupList","restore"):
                    try:
                        if not self.instance:self.instance=App(self.directory)
                        self.instance.eco.store.snapshot()
                    except (SaveError,ValueError,OSError):
                        if self.instance:self.instance.close()
                        self.instance=None
                        return flow_service.damaged_backup(self.directory,action,(body or {}).get("key"))
                if not self.instance:self.instance=App(self.directory)
                return self.instance.act(action,body)
    game=Bootstrap(args.save_dir.resolve())
    with ThreadingHTTPServer(("127.0.0.1",args.port),Handler) as server:
        server.game=game
        server.token=secrets.token_urlsafe(32)
        url=f"http://127.0.0.1:{server.server_port}"
        print(json.dumps({"url":url,"save":str(game.directory)},ensure_ascii=False),flush=True)
        if args.open:webbrowser.open(url+"/study")
        if args.desktop:
            def monitor_window():
                sys.stdin.buffer.read()
                server.shutdown()
            threading.Thread(target=monitor_window,daemon=True).start()
            server.daemon_threads=False
        try:server.serve_forever()
        except KeyboardInterrupt:pass
        finally:
            if game.instance:game.instance.close()

if __name__=="__main__":main()




