"""W30 top-level App.state retry, with no real game data or graphical client."""
import time
from busy import Offline, wire, patch, journal, file_lock, tempfile, Path, errno
from launch import App

with tempfile.TemporaryDirectory() as d:
    app=App(Path(d))
    try:
        first=app.state()
        assert first['learning']['durable'] is False and not journal(app.transport)
        print('PASS first empty App.state',flush=True)
        for case in ('store','offline'):
            before=app.eco.status()
            manager=(file_lock(app.eco.store.lock_path) if case=='store' else
                     patch.object(wire,'LoopbackServer',Offline))
            start=time.monotonic()
            with manager:
                try:
                    app.state()
                except Exception as error:
                    if case=='store':
                        assert error.code=='E_BUSY' and error.retryable
                    else:
                        assert isinstance(error,ConnectionRefusedError) and error.errno==errno.ECONNREFUSED
                    print('EXPECTED',case,type(error).__name__,f'{time.monotonic()-start:.3f}s',flush=True)
                else:
                    raise AssertionError('unexpected successful query')
            start=time.monotonic()
            after=app.state()
            assert after['economy']==before and after['learning']==first['learning']
            assert not journal(app.transport)
            print('PASS App.state retry',case,f'{time.monotonic()-start:.3f}s','no transaction',flush=True)
    finally:
        app.close()
