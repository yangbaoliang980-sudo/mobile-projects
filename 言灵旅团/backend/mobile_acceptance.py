"""Evidence helpers available only in the separately identified acceptance APK."""
import hashlib
import json
from pathlib import Path
import sqlite3
import uuid


def dawn_start(runtime):
    def op(name, **body):
        return runtime.dispatch('studyAdventure', dict(op=name, **body))
    if op('status').get('demo') is not True:
        raise ValueError('Dawn acceptance requires example cards')
    state = op('labyrinth', action='status')
    def action(name, **body):
        nonlocal state
        request = dict(action=name, revision=state['revision'], request=uuid.uuid4().hex, **body)
        state = op('labyrinth', **request)
        again = op('labyrinth', **request)
        assert json.dumps(again, sort_keys=True) == json.dumps(state, sort_keys=True), 'Dawn operation retry changed state'
    if state.get('run'):
        raise ValueError('An existing isolated expedition must be finished before a new test')
    action('depart', guild=state['guilds'][0]['id'], difficulty=1, practice=True)
    action('initial', members=state['run']['initial_allowed'][:3])
    for _ in range(6):
        if state['run']['phase'] == 'map':
            break
        action('next', skip_join=True)
    assert state['run']['phase'] == 'map'
    run = state['run']
    nodes = [node for node in run['areas'][run['area']] if node['id'] in run['available']]
    node = next(node for node in nodes if node['kind'] == 'normal')
    action('node', choice=node['id'])
    action('formation')
    run = state['run']
    result = op('start', labyrinth=run['id'], labyrinth_revision=state['revision'],
                teams=[run['members'][:5], [], []], request=uuid.uuid4().hex)
    (runtime.app.directory.parent / 'acceptance-dawn-start.json').write_text(json.dumps({
        'phase': state['run']['phase'], 'baseline': state['environment']['build'],
        'demo': True, 'practice': True, 'route_retry_idempotent': True,
        'battle': result['session']['id']}, ensure_ascii=False), encoding='utf8')
    return result


def snapshot(runtime):
    runtime.suspend()
    result = {}
    for path in sorted(runtime.app.directory.rglob('*')):
        if not path.is_file() or path.suffix not in ('.sqlite', '.sqlite3', '.anki2', '.db'):
            continue
        if path.suffix == '.anki2':
            # Integrity verification must use Anki's actual unicase collation.
            from anki.collection import Collection
            collection = Collection(str(path))
            try:
                assert collection.db.scalar('pragma integrity_check') == 'ok'
                tables = {}
                for (name,) in collection.db.all("select name from sqlite_master where type='table' and name not like 'sqlite_%' order by name"):
                    quoted = '"' + name.replace('"', '""') + '"'
                    rows = sorted(repr(tuple(row)) for row in collection.db.all('select * from ' + quoted))
                    tables[name] = {'rows': len(rows), 'sha256': hashlib.sha256('\n'.join(rows).encode()).hexdigest()}
                result[str(path.relative_to(runtime.app.directory))] = tables
            finally:
                collection.close()
            continue
        with sqlite3.connect(path.as_uri() + '?mode=ro', uri=True) as db:
            if path.suffix != '.anki2':
                assert db.execute('pragma integrity_check').fetchone()[0] == 'ok'
            tables = {}
            for (name,) in db.execute("select name from sqlite_master where type='table' and name not like 'sqlite_%' order by name"):
                quoted = '"' + name.replace('"', '""') + '"'
                rows = sorted(repr(row) for row in db.execute('select * from ' + quoted))
                tables[name] = {'rows': len(rows), 'sha256': hashlib.sha256('\n'.join(rows).encode()).hexdigest()}
        result[str(path.relative_to(runtime.app.directory))] = tables
    result['economy_records'] = {key: hashlib.sha256(json.dumps(record.value,
        ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode()).hexdigest()
        for key, record in runtime.app.eco.store.snapshot().records.items()}
    return result


def handle(runtime, body):
    op = body.get('op')
    if op == 'snapshot':
        return snapshot(runtime)
    if op == 'dawnStart':
        return dawn_start(runtime)
    if op == 'verifyDemo':
        status = runtime.dispatch('studyAdventure', {'op': 'status'})
        if status.get('demo') is not True:
            raise ValueError('Automated reviews require the isolated example collection')
        import io
        import tempfile
        import unittest
        suite = unittest.defaultTestLoader.loadTestsFromNames([
            'test_auto_growth', 'test_party_library', 'test_adventure_player_rules'])
        output = io.StringIO()
        previous_temp = tempfile.tempdir
        test_temp = runtime.app.directory.parent / 'acceptance-temp'
        test_temp.mkdir(exist_ok=True)
        try:
            tempfile.tempdir = str(test_temp.resolve())
            result = unittest.TextTestRunner(stream=output, verbosity=2).run(suite)
        finally:
            tempfile.tempdir = previous_temp
        report = {'tests': result.testsRun, 'success': result.wasSuccessful(), 'log': output.getvalue()}
        (runtime.app.directory.parent / 'acceptance-rules.json').write_text(json.dumps(report, ensure_ascii=False), encoding='utf8')
        if not result.wasSuccessful():
            raise AssertionError('On-device growth/formation/adventure regression failed; see acceptance-rules.json')
        release = Path(__file__).with_name('mobile-release.json')
        return {'demo': True, 'baseline': json.loads(release.read_text(encoding='utf8'))['baseline']}
    raise ValueError('Unknown acceptance operation')
