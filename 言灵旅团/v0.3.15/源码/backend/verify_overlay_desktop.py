"""Verify the isolated visible player's persisted reviews, order and reward."""
import json,sys
from pathlib import Path
from launch import App
from study_adventure import handle

run=Path(sys.argv[1]).resolve()
visual=json.loads((run/'desktop-capture/native-complete.json').read_text())
assert visual['error']=='' and visual['inserted'] and visual['restored'] and visual['outcome']=='WIN',visual
app=App(run/'desktop-save');s=handle(app,{'op':'status'})['session']
assert s['source']['demo'] and len(s['log'])==20
log=s['log'];assert [r['kind'] for r in log[:8]]==['normal']*2+['ub']*4+['normal']*2
assert log[0]['action_id']==log[1]['action_id']==log[6]['action_id']==log[7]['action_id']
assert log[2]['action_id']!=log[0]['action_id']
assert [a['action']['kind'] for a in s['action_log']]==['ub']+['normal']*4
assert len(s['turn_log'])==1 and s['settlement']['credited']==3
assert not s.get('suspended') and not s.get('overlay_exit')
audit=handle(app,dict(op='audit',id=s['id']));assert len(audit)==20 and all(v=='已核对' for v in audit.values())
duplicate=handle(app,dict(op='settle',battle=s['id']))['session'];assert duplicate['settlement']==s['settlement']
assert not any('Exception' in line for line in (run/'desktop-player.log').read_text(encoding='utf8').splitlines())
report=dict(**visual,anki_receipts=len(audit),enemy_turns=len(s['turn_log']),normal_actions=4,ub_actions=1,credited=3,review_sequence='normal2 -> UB4 -> same normal2',reward_duplicate='PASS',fixture='demo only: attack=3, initial charge=8; release rules unchanged')
(run/'verification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
app.battle.close();print(json.dumps(report,ensure_ascii=False))
