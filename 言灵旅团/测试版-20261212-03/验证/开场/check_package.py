"""Final installed opening smoke checks, for Windows base 20261202-230324 only."""
from pathlib import Path
import hashlib
import sys

data = Path(sys.argv[1])/'Player/Brigade_Data'
config = bytearray((data/'globalgamemanagers').read_bytes())
assert hashlib.sha256(config).hexdigest()=='1745dd01e34e7e0fa896b626a4f60ee9f221b6216cdd1d70626e09dfecdaad09'
assert config[1368:1370] == bytes(2)
config[1368:1370] = bytes([1,1])
assert hashlib.sha256(config).hexdigest()=='3734a487163ff967744e18f649c40353b94db2158e06c995cd2f1beda95501f6'
print('PlayerSettings splash and logo both disabled, all other bytes identical')
dll=(data/'Managed/Assembly-CSharp.dll').read_bytes()
assert hashlib.sha256(dll).hexdigest()=='ff6b22bfd6eb068b1d2bda3f2a0b177d59d250b7d18b4a953e637b98bfac28c1'
assert b'StarOpening' in dll and b'PresentationGuard' in dll
for phrase in ('星绊物语','和伙伴一起出发','说好要一起去的','重试连接','关闭游戏','今天想先去哪儿呢','昨晚我又看了遍星图'):
    assert phrase.encode('utf-16-le') in dll,phrase
print('Final assembly, scene, home greetings, original fallback controls present')
image=(data/'StreamingAssets/starlight.png').read_bytes()
assert hashlib.sha256(image).hexdigest()=='998d6a1cae0ff4e2e77ee87a8bb78fe8235301d7508551000892351df25c2d5d'
print('Opening PNG verified')
