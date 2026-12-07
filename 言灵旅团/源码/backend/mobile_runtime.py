"""In-process business adapter. Native iOS dependencies still require build validation.

Uses the exact desktop learning and combat implementations; never starts a server
or child process. One owner serializes collection/game operations. Only app-owned
collections may be opened. The host must call close before releasing Python.
"""
import json
import os
import sqlite3
import threading
import time
from contextlib import closing
from pathlib import Path

def embedded_transport(directory):
    """Keep synthetic receipt checks in-process; no legacy loopback listener."""
    from interop.service import Interop, Ingress, protocol, INBOX
    class EmbeddedInterop(Interop):
        def _exchange(self, raw, *, drop_reply=False):
            reply = json.loads(Ingress(self.root, None).handle(raw))
            if drop_reply:
                raise OSError('ISOLATED_REPLY_LOSS_AFTER_COMMIT')
            if (reply.get('request_sha256') != protocol.byte_hash(raw)
                    or reply.get('inbox_id') != INBOX
                    or reply.get('version') != 'YLTT-S05-TEST-READBACK/1'):
                raise ValueError('UNBOUND_RESPONSE')
            return reply
        def _view(self, reply):
            value = super()._view(reply)
            value['transport']['wire'] = 'EMBEDDED_PINNED_SYNTHETIC'
            return value
    return EmbeddedInterop(directory)

class EmbeddedWorkers:
    def __init__(self, directory):
        self.directory=directory.resolve()
        from anki_probe import study_queue
        import study_battle
        self.scheduler=study_queue
        self.combat=study_battle

    def _invoke(self, request):
        identity_file=self.directory/'mobile-identities.json'
        identity={}
        if identity_file.exists():
            identities=json.loads(identity_file.read_text(encoding='utf8'))
            relative=Path(request['file']).resolve().relative_to(self.directory).as_posix()
            identity=identities.get(relative,{})
        return self.scheduler.main(request,retain_review=True,
                                   collection_scope=identity.get('scope'),expected_crt=identity.get('crt'))

    def prepare_review(self,request,recovery=False):
        journal=Path(request['proof']).with_suffix('.request')
        if not journal.resolve().is_relative_to(self.directory):raise ValueError('Invalid review journal path')
        if journal.exists():
            prior=json.loads(journal.read_text(encoding='utf8'))
            # text_only describes rendering and may differ between the host's
            # original call and recovery; it never changes the review decision.
            comparable=lambda v:{k:x for k,x in v.items() if k!='text_only'}
            if comparable(prior)!=comparable(request):raise ValueError('同一评分请求对应了不同内容。')
        else:
            from p21_persistence.fs import atomic_bytes
            atomic_bytes(journal,json.dumps(request,ensure_ascii=False).encode('utf8'),new=True)

    def review(self, request):
        path=Path(request['file']).resolve()
        if not path.is_relative_to(self.directory):
            raise ValueError('移动端只能使用已导入应用存储的资料库。')
        if request['op']=='accountSync':
            from mobile_account import manager
            self.scheduler.release_review()
            return manager().sync(request)
        if 'proof' in request and not Path(request['proof']).resolve().is_relative_to(self.directory):
            raise ValueError('评分凭据必须保存在应用目录内。')
        if request['op']=='rate':
            self.prepare_review(request)
        if request['op']=='check':
            try:return self._invoke(request)
            except ValueError:
                proof=Path(request['proof']);journal=proof.with_suffix('.request')
                if not journal.exists():raise
                original=json.loads(journal.read_text(encoding='utf8'))
                if original['file']!=request['file'] or original['proof']!=request['proof']:
                    raise ValueError('待恢复评分的资料库或凭据不一致。')
                intent=proof.with_suffix('.intent')
                if intent.exists():
                    rid,cid,rating=json.loads(intent.read_text(encoding='utf8'))
                    with closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True)) as db:
                        row=db.execute('select id,cid,ease from revlog where id=?',(rid,)).fetchone()
                    if row is not None:
                        raise ValueError('原生评分存在但凭据无法核对，禁止再次评分。')
                    # Absence is established inside our exclusive collection owner.
                    # Keep evidence of the abandoned intent instead of deleting it.
                    archived=proof.with_suffix('.intent-before-retry')
                    os.replace(intent,archived)
                    from p21_persistence.fs import sync_dir
                    sync_dir(proof.parent)
                # The original token is revalidated by the native scheduler before
                # answering. Any changed card/queue fails closed; never guesses.
                return self._invoke(original)
        return self._invoke(request)

    def battle(self, request):
        return self.combat.run(request)

    def close(self):
        self.scheduler.release_review()

class MobileRuntime:
    _owner_lock=threading.Lock()
    _active=False

    @classmethod
    def open_store(cls,store):
        """Hold the migration lock for the entire lifetime of an active save."""
        from economy.service import Store
        from p21_persistence.fs import file_lock
        from mobile_package import resolve_current
        guard=file_lock(Path(store)/'migration.lock',timeout=0)
        guard.__enter__()
        try:
            runtime=cls(resolve_current(store));runtime._store_guard=guard
            return runtime
        except BaseException:
            guard.__exit__(*__import__('sys').exc_info());raise

    def __init__(self, directory):
        with self._owner_lock:
            if MobileRuntime._active:raise RuntimeError('Only one embedded collection owner is supported')
            MobileRuntime._active=True
        self.lock=threading.RLock()
        self.closed=False
        try:
            from launch import App
            self.app=App(Path(directory).resolve())
            self.app.transport=embedded_transport(self.app.directory)
            self.app.embedded_workers=EmbeddedWorkers(self.app.directory)
        except BaseException:
            MobileRuntime._active=False
            raise

    def dispatch(self, action, body=None):
        with self.lock:
            if self.closed:raise RuntimeError('Runtime is closed')
            # These desktop operations launch other applications/processes.
            # Keep explicit failures until their mobile equivalents are integrated.
            if action in ('pair','review','enter','probe','deliver'):
                raise ValueError('此桌面入口的移动端等效流程尚未接通：'+action)
            if action=='studyAdventure' and (body or {}).get('op') in ('profiles','source','accountSync'):
                from mobile_account import manager
                manager()  # Fail closed unless the Android account provider is configured.
            return self.app.act(action,body or {})

    def dispatch_json(self, request):
        from launch import unique_json_object,reject_json_constant
        started=time.perf_counter()
        value={}
        try:
            value=json.loads(request,object_pairs_hook=unique_json_object,parse_constant=reject_json_constant)
            result=self.dispatch(value['action'],value.get('body'))
            return json.dumps({'ok':True,'value':result},ensure_ascii=False,allow_nan=False)
        except Exception as error:
            from launch import UnknownCommand
            return json.dumps({'ok':False,'error':str(error),'status_code':404 if isinstance(error,UnknownCommand) else 409},ensure_ascii=False)
        finally:
            # Timing only: never record card content, request bodies or credentials.
            try:
                body=value.get('body') or {}
                record=dict(action=value.get('action'),op=body.get('op'),elapsed_ms=round((time.perf_counter()-started)*1000,1))
                if body.get('op')=='cardDuel':
                    subaction=body.get('action')
                    if subaction in ('open','prepare','opening','buy','play','flip','rate','cancel','attack','end','opponentStep','clock','leave','saveDeck','bonus','cancelBonus','evolve','super'):
                        record['duel_action']=subaction
                path=self.app.directory/'mobile-timing.jsonl'
                if path.exists() and path.stat().st_size>65536:
                    os.replace(path,path.with_suffix('.previous.jsonl'))
                with path.open('a',encoding='utf8') as stream:stream.write(json.dumps(record)+'\n')
            except Exception:
                pass

    def suspend(self):
        # All operations commit synchronously. End the in-memory undo window on
        # suspension; durable interrupted-review reconciliation remains in saves.
        with self.lock:self.app.embedded_workers.close()

    def close(self):
        with self.lock:
            if self.closed:return
            try:
                self.app.embedded_workers.close()
                self.app.close()
            finally:
                self.closed=True
                with self._owner_lock:MobileRuntime._active=False
                guard=getattr(self,'_store_guard',None)
                if guard is not None:
                    self._store_guard=None;guard.__exit__(None,None,None)
