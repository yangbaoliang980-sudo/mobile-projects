"""Run against the installed Windows directory, fail on 03."""
from pathlib import Path
from hashlib import sha256
import sys
root=Path(sys.argv[1])/'Player'
dll=(root/'Brigade_Data/Managed/Assembly-CSharp.dll').read_bytes()
print(sha256(dll).hexdigest())
backend=root/'Backend'
ok=True
for label,check in [
 ('turn and mulligan options',all(w in (backend/'card_duel_study.py').read_bytes() for w in [b'openingCurve',b'turnCounts',b'turnAdvice'])),
 ('bind mulligan',b'DuelCompass' in dll and '留牌'.encode('utf16')[2:] in dll),
 ('player turn chip','可出'.encode('utf16')[2:] in dll and 'turnCounts'.encode('utf16')[2:] in dll),
 ('journal scene',b'journey_line' in dll and b'journey_line' in (backend/'study_adventure.py').read_bytes()),
 ('movement',b'FormationArc' in dll),
 ('prior story',b'JournalRules' in dll and b'ChargeTracker' in dll)]:
 print(label, 'OK' if check else 'MISSING')
 ok=ok and check
sys.exit(0 if ok else 1)
