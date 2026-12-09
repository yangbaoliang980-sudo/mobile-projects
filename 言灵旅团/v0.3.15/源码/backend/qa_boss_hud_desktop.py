"""Boss-battle HUD QA: plays the demo STAGE_001 to unlock STAGE_002, then captures the
real three-phase boss battle HUD (WAVE n/3) in a fully isolated demo save.

Usage: python qa_boss_hud_desktop.py <run-dir>
The run dir must not exist yet (a fresh demo save is created inside it).
"""
import json,os,sqlite3,subprocess,sys,time
from pathlib import Path

root=Path(__file__).resolve().parent
sys.path.insert(0,str(root))
from launch import App
from study_adventure import handle

run=Path(sys.argv[1]).resolve()
save=run/'desktop-save';capture=run/'desktop-capture'
if save.exists():raise ValueError('QA requires a fresh directory')
capture.mkdir(parents=True,exist_ok=True)
app=App(save)
s=handle(app,{'op':'start','stage':'MOCK_P07_STAGE_001'})['session']
with sqlite3.connect(save/'study-adventure/session.sqlite') as db:
    db.execute('update items set v=? where k=?',(json.dumps(s),'active'))
app.battle.close()
env=dict(os.environ,YL_NATIVE_PRESENTATION_QA='1',YL_BOSS_HUD_QA='1',YL_PRESENTATION_CAPTURE=str(capture))
game_python=env.get('YL_GAME_PYTHON',str(Path.home()/'.cache/codex-runtimes/codex-primary-runtime/dependencies/python/python.exe'))
service=subprocess.Popen([game_python,'-B','launch.py','--desktop','--save-dir',str(save)],cwd=root,env=env,
                         stdin=subprocess.PIPE,stdout=subprocess.PIPE,encoding='utf-8',creationflags=subprocess.CREATE_NO_WINDOW)
env['YL_UNITY_ENDPOINT']=json.loads(service.stdout.readline())['url']
player=root/json.loads((root/'unity-build.json').read_text(encoding='utf-8-sig'))['player']
if os.getenv('YL_QA_PLAYER'):player=Path(os.environ['YL_QA_PLAYER']).resolve(strict=True)
startup=subprocess.STARTUPINFO();startup.dwFlags=subprocess.STARTF_USESHOWWINDOW;startup.wShowWindow=1
p=subprocess.Popen([str(player),'-logFile',str(run/'desktop-player.log')],cwd=root,env=env,startupinfo=startup)
(run/'desktop-process.json').write_text(json.dumps(dict(pid=p.pid,player=str(player),save=str(save))),encoding='utf8')
try:
    p.wait()
finally:
    service.stdin.close();service.wait(timeout=15)
print(json.dumps(dict(exit=p.returncode,shots=sorted(p.name for p in capture.glob('*.png')))),ensure_ascii=False)
