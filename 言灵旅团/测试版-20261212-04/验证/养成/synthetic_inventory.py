"""Create only in a disposable, unstarted test install that has NO Save directory."""
from pathlib import Path
import sys
root=Path(sys.argv[1]).resolve()
if not (root/'Start-Yanling.cmd').is_file() or (root/'Save').exists():
    raise SystemExit('Use a new disposable test installation without Save')
sys.dont_write_bytecode=True
sys.path.insert(0,str(root/'Player/Backend'))
import equipment_system as eq
cid='MOCK_P04_CHAR_001'
root.joinpath('Save').mkdir(exist_ok=False)
dbfile=root/'Save'/'navigation.sqlite3'
eq.sync_expedition(dbfile,dict(inventory={'远征强化晶石':5,'装备合成碎片':20}))
for i in range(3):
    op='equipmentForge' if i<2 else 'equipmentFillEmpty'
    s=eq.view(dbfile,{cid})
    eq.mutate(dbfile,dict(op=op,item_id='travel_blade' if i<2 else None,character_id=cid,
        request_id='test.seed.%d'%i,revision=s['revision']),{cid})
s=eq.view(dbfile,{cid})
print(s['loadouts'])
assert len(s['loadouts'])==2 and {e['item_id'] for e in s['loadouts']}=={'travel_blade'}
