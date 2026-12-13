import time,json
from pathlib import Path
def info():return json.loads(Path("Game/Save/card-duel/state.json").read_text())
from datetime import datetime,timezone
last=None
while True:
 try:
  state=info(); m=state['match']
  if not m:time.sleep(.25);continue
  p=m['sides']['player'];a=m['sides']['ai']
  val=tuple([m['revision'],m['phase'],m['turn'],m.get('seconds',None),p['hp'],a['hp'],p['pp'],p['max_pp'],len(p['hand']),len(a['hand']),bool(state['purchase'])])
  if val!=last:
   print(datetime.now(timezone.utc).strftime('%H:%M:%S.%f')[:-3],*val,'|',m['log'][-1] if m['log'] else '-',flush=True)
   last=val
 except (ValueError,OSError):pass
 time.sleep(.20)
