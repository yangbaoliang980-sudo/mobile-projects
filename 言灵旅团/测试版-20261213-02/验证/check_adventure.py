"""Fail on the unpatched 02 client, even if it already has the story fix."""
import sys,hashlib
from pathlib import Path
p=Path(sys.argv[1])/'Player/Brigade_Data/Managed/Assembly-CSharp.dll'
code=p.read_bytes()
print('Client SHA256',hashlib.sha256(code).hexdigest())
checks={'Route guidance': b'AdventureGuide' in code,
        'Return to plaza': '重游中央广场'.encode('utf-16le') in code,
        'Tower clue': '把它带到观测塔'.encode('utf-16le') in code,
        'Action cue': b'ChargeDisplay' in code,
        'Rating state': b'ChargeTracker' in code,
        'Story gate kept': b'JournalRules' in code}
for k,v in checks.items():print(k,'OK' if v else 'MISSING')
assert all(checks.values())
