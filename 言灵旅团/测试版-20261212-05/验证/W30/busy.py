"""W30 regression. Linux only. All requests use the game's isolated demo event."""
import errno, hashlib, os, sqlite3, sys, tempfile, time
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

if sys.platform != 'linux' or not sys.flags.dont_write_bytecode or not __debug__:
    raise SystemExit('Use Linux python -B, with assertions enabled.')
backend = Path(sys.argv[1]).resolve(strict=True)
sys.path.insert(0, str(backend))
os.environ['YL_CANDIDATE_DEMO_ONLY'] = '1'
from economy.service import Economy
from interop.service import Interop, wire
from p21_persistence.fs import file_lock

class Offline(wire.LoopbackServer):
    """Make our own local endpoint unavailable just before the client connects."""
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.close()

def journal(transport):
    with closing(sqlite3.connect(transport.journal.as_uri()+'?mode=ro', uri=True)) as conn:
        return conn.execute('SELECT attempts,confirmed_tx,confirmed_receipt_sha FROM deliveries').fetchall()

def failure(query, case):
    start = time.monotonic()
    try:
        query()
    except RuntimeError as error:
        assert case == 'P21' and str(error) == 'LOCAL_FIXTURE_RECEIVER_FAILED'
        assert error.__cause__.code == 'E_BUSY' and error.__cause__.retryable
        code = 'LOCAL_FIXTURE_RECEIVER_FAILED / E_BUSY / retryable'
    except ConnectionRefusedError as error:
        assert case == 'offline' and error.errno == errno.ECONNREFUSED
        code = 'ECONNREFUSED'
    except sqlite3.OperationalError as error:
        assert case == 'journal' and error.sqlite_errorcode == sqlite3.SQLITE_BUSY
        code = 'SQLITE_BUSY'
    else:
        raise AssertionError('A blocked query incorrectly reported success')
    print('EXPECTED', code, f'{time.monotonic()-start:.3f}s', flush=True)

def phase(transport, economy, expected):
    history = journal(transport)
    snapshot = economy.status()
    assert len(history) == int(expected['durable'])
    assert not expected['award_authorized']
    for case in ('P21','offline','journal'):
        if case == 'P21':
            # Actual exclusive file lock. The receiver opens this file independently.
            with file_lock(economy.store.lock_path):
                failure(transport.query_demo,case)
        elif case == 'offline':
            with patch.object(wire, 'LoopbackServer', Offline):
                failure(transport.query_demo,case)
        else:
            with closing(sqlite3.connect(transport.journal)) as other:
                other.execute('BEGIN EXCLUSIVE')
                try:failure(transport.query_demo,case)
                finally:other.rollback()
        assert journal(transport) == history and economy.status() == snapshot
        start = time.monotonic()
        actual = transport.query_demo()
        assert actual == expected and journal(transport) == history and economy.status() == snapshot
        print('PASS', case, 'same-instance retry', f'{time.monotonic()-start:.3f}s',
              'durable',actual['durable'],'attempts',actual['transport']['attempts'],
              'outbox',len(history),'snapshot unchanged', flush=True)

def test(root):
    economy=Economy(root)
    transport=Interop(root,query_economy=economy)
    first=transport.query_demo()
    assert not first['durable'] and first['receipt'] is None and first['transport']['attempts']==0
    phase(transport,economy,first)
    submitted=transport.deliver_demo()
    final=transport.query_demo()
    assert submitted['durable'] and submitted['receipt']==final['receipt']
    assert not submitted['duplicate'] and not submitted['award_authorized']
    assert final['transport']['attempts']==1 and final['transport']['confirmed']
    assert final['balance']==first['balance']+4
    print('PASS one intentional local fixture submission, balance delta',final['balance']-first['balance'],flush=True)
    phase(transport,economy,final)
    reopened=Interop(root,query_economy=Economy(root))
    assert reopened.query_demo()==final and journal(reopened)==journal(transport)
    print('PASS reopened; 1 receipt, 1 attempt, no repeated credit, no online award',flush=True)
if __name__=="__main__":
    print('Linux Python',sys.version.split()[0])
    for name in ('interop/service.py','economy/service.py','launch.py'):
        print(name,hashlib.sha256((backend/name).read_bytes()).hexdigest())
    with tempfile.TemporaryDirectory() as d:
        test(Path(d))
