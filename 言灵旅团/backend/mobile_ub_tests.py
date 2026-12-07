"""Reuse the desktop UB regression fixture with in-process workers only."""
import json,os,socket,subprocess,sys,uuid
from pathlib import Path
sys.path.insert(0,os.environ['YL_ANKI_PACKAGES'])
from mobile_runtime import EmbeddedWorkers
from launch import App
import test_ub_overlay as desktop_fixture
active=[]
attempts=[]
def forbidden(*args,**kwargs):
    attempts.append(str(args)[:100]);raise AssertionError('Network/subprocess forbidden')
def create(directory):
    if active:
        active[-1].embedded_workers.close();active[-1].close()
    app=App(directory);app.embedded_workers=EmbeddedWorkers(directory)
    active.append(app);return app
if __name__=='__main__':
    desktop_fixture.App=create
    subprocess.Popen=forbidden;socket.socket.connect=forbidden;socket.create_connection=forbidden
    directory=Path(__file__).resolve().parent/'mobile-tests'/('ub-'+uuid.uuid4().hex[:8])
    try:
        desktop_fixture.main(directory)
        report=json.loads((directory/'verification.json').read_text(encoding='utf8'))
        report.update(environment='Windows in-process native Anki',evidence_kind='Automated isolated low-attack fixture; not real user learning or iPhone',network_or_subprocess_attempts=attempts)
        assert not attempts
        (directory/'verification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
    finally:
        if active:active[-1].embedded_workers.close();active[-1].close()
