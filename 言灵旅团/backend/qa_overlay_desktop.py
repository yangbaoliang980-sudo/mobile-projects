"""Opt-in visible player QA, using a fresh demo save and test-only stats."""
import json,os,sqlite3,subprocess,sys,time
from pathlib import Path
from launch import App
from study_adventure import handle

root=Path(__file__).resolve().parent
run=Path(sys.argv[1]).resolve()
save=run/'desktop-save';capture=run/'desktop-capture'
if save.exists():raise ValueError('QA requires a fresh directory')
capture.mkdir(parents=True,exist_ok=True)
app=App(save)
if os.getenv('YL_QA_ROLE') is not None:
    roster=sorted(app.eco.roster(),key=lambda m:m['character_id'])
    lead=roster[int(os.environ['YL_QA_ROLE'])]['character_id']
    ids=[lead]+[m['character_id'] for m in roster if m['character_id']!=lead][:2]
    party=app.eco.party();app.eco.set_party(ids,'roles.qa.party',party['revision'])
if os.getenv('YL_IDENTITY_QA')=='1':
    party=app.eco.party()
    members=sorted(party['members'],key=lambda m:m['slot'])
    ids=[m['character_id'] for m in members]
    order={'kokkoro':(1,2,0),'pecorine':(0,2,1),'kyaru':(2,1,0)}[os.getenv('YL_QA_LEAD','kokkoro')]
    app.eco.set_party([ids[i] for i in order],'identity.qa.reorder',party['revision'])
s=handle(app,{'op':'start','stage':'MOCK_P07_STAGE_001'})['session']
for m in s['admission']['party']['members']:
    m['stats']['attack']=3
    # The combat worker reads the physical/magical sum when those fields exist.
    # This is only the explicitly isolated QA admission, never release balance.
    m['stats']['atk_phys']=3;m['stats']['atk_magic']=0
s['charge'][s['action']['actor']]=8
s['qa_fixture']='UB-overlay-isolated-v1'
with sqlite3.connect(save/'study-adventure/session.sqlite') as db:db.execute('update items set v=? where k=?',(json.dumps(s),'active'))
app.battle.close()
env=dict(os.environ,YL_NATIVE_PRESENTATION_QA='1',YL_OVERLAY_QA='1',YL_PRESENTATION_CAPTURE=str(capture))
service=subprocess.Popen([sys.executable,'-B','launch.py','--desktop','--save-dir',str(save)],cwd=root,env=env,stdin=subprocess.PIPE,stdout=subprocess.PIPE,encoding='utf8',creationflags=subprocess.CREATE_NO_WINDOW)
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
