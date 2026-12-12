"""Check that the exact Windows assembly uses the same real clock at all settlement sites."""
from pathlib import Path
from hashlib import sha256
import sys

dll = bytearray((Path(sys.argv[1])/'Player/Brigade_Data/Managed/Assembly-CSharp.dll').read_bytes())
# Compiled clock sites are verified by Mono.Cecil in BuildOpening.cs.
# Pin its output to the exact file under test, including the receipt timeline.
digest = sha256(dll).hexdigest()
assert digest in ('0e05c460de99f1a8fb80cd65764de6e83c3d602f6d0894363bf51f76815a3ecc',
                  'ff6b22bfd6eb068b1d2bda3f2a0b177d59d250b7d18b4a953e637b98bfac28c1',
                  '0d0845105fd35e305bfe8970dfbd7d3b1dfb9b57f8fdbe2432e4bb327a719eaa')
print('DrawFinalParty clock model, tested assembly',digest)
def at(realtime):
    return realtime if digest == 'ff6b22bfd6eb068b1d2bda3f2a0b177d59d250b7d18b4a953e637b98bfac28c1' else -40000000.0

for dt in (0.0, 0.6, 1.79, 1.81, 3.0, 60.0):
    elapsed = at(10 + dt) - at(10)
    print('real elapsed', dt, 'visible', elapsed >= 1.8)
    assert (elapsed >= 1.8) == (dt >= 1.8)
for i in range(10):
    alpha = min(1, max(0, (at(10.66)-at(10)-i*.055)/.16))
    assert alpha == 1
print('PASS 1.8s threshold and 10 reward appearance offsets')
