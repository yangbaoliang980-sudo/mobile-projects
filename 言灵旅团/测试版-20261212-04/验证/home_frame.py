"""Confirm the shipped DrawHomeMotion change and reproduce signed CIL remainder bounds."""
from pathlib import Path
import hashlib
import sys

base = Path(sys.argv[1]).resolve(strict=True)
dll = base / 'Player/Brigade_Data/Managed/Assembly-CSharp.dll'
assembly = dll.read_bytes()
original = '0d0845105fd35e305bfe8970dfbd7d3b1dfb9b57f8fdbe2432e4bb327a719eaa'
updated = 'cd753bab7198580408fc55ac69061869f1feb1ff9b32031ac107826fc4b921f0'
digest = hashlib.sha256(assembly).hexdigest()
assert digest in (original, updated)
# The final linker moves PE file positions and metadata tokens. Check the
# CIL signature rather than reusing offsets from the unlinked build.
import re
items = re.findall(rb'\x22\x00\x00\xf0\x41\x5a\x28.{4}\x08\x6f.{4}([\x5d\x5e])\x6f.{4}\x28.{4}',assembly,re.S)
assert len(items)==1
opcode = items[0][0]
assert opcode in (0x5D, 0x5E)
print('DrawHomeMotion', digest, 'rem' if opcode == 0x5D else 'rem.un')
cases = 0
for count in (4, 1, 2, 3, 7, 30, 59, 90, 120, 251):
    for frame in (-1, -2**31, -301, -90, -2, 0, 1, 4, 59, 999, 2**31 - 1):
        if opcode == 0x5D:
            index = (abs(frame) % count) * (-1 if frame < 0 else 1)
        else:
            index = (frame & 0xffffffff) % count
        assert 0 <= index < count, (frame, count, index)
        if frame >= 0:
            assert index == frame % count
        cases += 1
print('PASS', cases, 'nonempty clip cases. Valid positive frames identical.')
