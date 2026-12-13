"""python -B client_contract.py GAME_ROOT. Verify shipped Unity strings, not UI playback."""
import sys
from pathlib import Path
from hashlib import sha256
data=(Path(sys.argv[1])/'Player/Brigade_Data/Managed/Assembly-CSharp.dll').read_bytes()
print('Assembly-CSharp.dll sha256',sha256(data).hexdigest())
for label in [
    '已保存的战斗继续使用出发时的牌组。新的牌组和字段设置从下一场生效。',
    '请先保存并回营，再修改牌组、字段或账户。已有行动使用出发时的牌组。',
    '检查新到期词卡',
    'refreshEmpty',
]:
    pos=data.index(label.encode('utf-16-le'))
    print('offset',pos,label)
