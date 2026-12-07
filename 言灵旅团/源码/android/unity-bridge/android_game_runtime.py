"""Serialized Android host for the existing in-process game backend."""
import os
os.environ['PROTOCOL_BUFFERS_PYTHON_IMPLEMENTATION'] = 'python'
import hashlib
import json
from contextlib import closing
from pathlib import Path
import sys
import zipfile

_runtime = None
_acceptance_host = False
_content_pack = None

def initialize(bundle, storage, package_name=''):
    global _runtime,_acceptance_host,_content_pack
    if _runtime is not None:
        return
    bundle = Path(bundle)
    storage = Path(storage)
    revision = hashlib.sha256(bundle.read_bytes()).hexdigest()
    code = storage / ('runtime-' + revision)
    code.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(bundle) as package:
        manifest = json.loads(package.read('mobile-probe-manifest.json'))
        for entry in manifest:
            destination = code / entry['path']
            if not destination.resolve().is_relative_to(code.resolve()):
                raise ValueError('Invalid packaged source path')
            data = package.read(entry['path'])
            if hashlib.sha256(data).hexdigest() != entry['sha256']:
                raise ValueError('Packaged source integrity failure')
            if not destination.exists() or hashlib.sha256(destination.read_bytes()).hexdigest() != entry['sha256']:
                destination.parent.mkdir(parents=True, exist_ok=True)
                destination.write_bytes(data)
    sys.path.insert(0, str(code))
    os.environ['YL_ANKI_PACKAGES'] = str(Path(__file__).parent)
    published = code / 'published-content/document.json'
    if published.is_file():
        _content_pack = str(published)
        os.environ['YL_CONTENT_PACK'] = _content_pack
    from mobile_runtime import MobileRuntime
    _runtime = MobileRuntime(storage / 'game-save')
    from java import jclass
    import mobile_account
    mobile_account.initialize(_runtime.app.directory, jclass('com.yanlingbrigade.mobile.AccountVault'))
    _acceptance_host = package_name == 'com.yanlingbrigade.gameacceptance'
    _queue_benchmark()
    _sync_request()


def _queue_benchmark():
    """One-shot local diagnostic, explicitly armed over ADB. Never rates cards."""
    import time
    directory=_runtime.app.directory
    trigger=directory/'queue-benchmark-request.json'
    if not trigger.exists():return
    try:
        relative=json.loads(trigger.read_text(encoding='utf8'))['journal']
        trigger.unlink()
        journal=(directory/relative).resolve()
        if not journal.is_relative_to(directory.resolve()) or journal.suffix!='.request':
            raise ValueError('Invalid diagnostic journal')
        original=json.loads(journal.read_text(encoding='utf8'))
        if not Path(original['file']).resolve().is_relative_to(directory.resolve()):
            raise ValueError('Invalid diagnostic collection')
        request={key:original[key] for key in ('file','demo','cfg')}
        request.update(op='pool',text_only=True)
        import mobile_queue
        project=mobile_queue.projected_entries
        result={}
        try:
            for name,decoder in [('prior_lazy',lambda wire:(mobile_queue.Entry(entry) for entry in mobile_queue._Queue.FromString(wire).entries)),('java_projection',project)]:
                mobile_queue.projected_entries=decoder
                start=time.perf_counter()
                value=_runtime.app.embedded_workers.scheduler.main(request,retain_review=True)
                result[name]=dict(elapsed_ms=round((time.perf_counter()-start)*1000,1),sample_size=len(value['cards']))
        finally:mobile_queue.projected_entries=project
        from anki.collection import Collection
        from anki import scheduler_pb2
        col=Collection(request['file']);old=col.decks.current()['id']
        try:
            decks=request['cfg'].get('decks') or []
            if decks:col.decks.select(col.decks.id(decks[0],create=False))
            sizes=col.sched.get_queued_cards(fetch_limit=1)
            query=scheduler_pb2.GetQueuedCardsRequest(fetch_limit=max(1,sizes.new_count+sizes.learning_count+sizes.review_count))
            wire=col._backend.get_queued_cards_raw(query.SerializeToString())
            expected=scheduler_pb2.QueuedCards.FromString(wire)
            actual=list(project(wire))
            assert len(actual)==len(expected.cards)
            for entry,reference in zip(actual,expected.cards):
                assert tuple(entry.card)==tuple(getattr(reference.card,key) for key in mobile_queue.CardSummary._fields)
                assert entry.states==reference.states
            result['exact_native_entries']=len(actual)
        finally:
            col.decks.select(old);col.close()
    except Exception as error:
        result={'error_type':type(error).__name__}
    (directory/'queue-benchmark.json').write_text(json.dumps(result),encoding='utf8')

def login(username, password):
    if _runtime is None:
        raise RuntimeError('Android runtime is not initialized')
    from mobile_account import LoginError, manager
    import sqlite3
    try:
        battle_profile = None
        state = _runtime.app.directory / 'study-adventure/session.sqlite'
        if state.exists():
            with closing(sqlite3.connect(state)) as db:
                row = db.execute("select v from items where k='active'").fetchone()
            active = json.loads(row[0]) if row else None
            if active and not (active.get('settlement') or active.get('closed')):
                battle_profile = (active.get('source') or {}).get('profile')
                if not battle_profile:
                    raise LoginError('当前战斗使用离线牌组。请先结算，再关联 AnkiWeb 账户。')
        value = manager().login(username, password, battle_profile=battle_profile)
        return json.dumps({'ok': True, 'value': value}, ensure_ascii=False)
    except LoginError as error:
        return json.dumps({'ok': False, 'error': str(error)}, ensure_ascii=False)

def _sync_request():
    """One-shot AnkiWeb sync probe, explicitly armed over ADB. Never stores credentials.

    Writes sync-result.json next to sync-progress.json so a full download can be
    verified without blind taps. Removed by deleting the trigger file.
    """
    directory = _runtime.app.directory
    trigger = directory / 'sync-request.json'
    if not trigger.exists():
        return
    def run():
        result = {}
        try:
            request = json.loads(trigger.read_text(encoding='utf8'))
            trigger.unlink()
            from mobile_account import manager, sanitize_message
            account = manager()
            profile = account.profiles()[0]['name']
            origin = account.source(profile)
            first = account.sync(dict(origin))
            result['first'] = first
            direction = request.get('direction')
            if direction and first.get('state') == 'full':
                result['second'] = account.sync(dict(origin, direction=direction,
                                                     confirmation=first['confirmation']))
        except Exception as error:
            result['error_type'] = type(error).__name__
            try:
                result['error'] = sanitize_message(error, 400)
            except Exception:
                result['error'] = 'unavailable'
        try:
            (directory / 'sync-result.json').write_text(
                json.dumps(result, ensure_ascii=False, default=str), encoding='utf8')
        except Exception:
            pass
    import threading
    threading.Thread(target=run, daemon=True).start()

def request(route, body):
    if _runtime is None:
        raise RuntimeError('Android runtime is not initialized')
    if route == 'bootstrap':
        return json.dumps({'ok': True, 'value': {'token': 'local-in-process', 'content_pack': _content_pack}})
    if route == 'acceptance':
        if not _acceptance_host:raise ValueError('Acceptance operations are unavailable in the player app')
        import mobile_acceptance
        return json.dumps({'ok':True,'value':mobile_acceptance.handle(_runtime,json.loads(body or '{}'))},ensure_ascii=False)
    response = _runtime.dispatch_json(json.dumps({'action': route, 'body': json.loads(body) if body else {}}))
    if _acceptance_host and route == 'state':
        (_runtime.app.directory.parent/'acceptance-startup-response.json').write_text(response,encoding='utf8')
    return response


def suspend():
    if _runtime is not None:_runtime.suspend()
