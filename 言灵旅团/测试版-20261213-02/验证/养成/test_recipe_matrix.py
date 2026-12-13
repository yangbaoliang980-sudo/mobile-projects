"""Pure quote checks. python -B -X utf8 test_recipe_matrix.py BACKEND01 [UPDATED_BACKEND]"""
from pathlib import Path
from itertools import product
from collections import Counter
import sys
if not __debug__ or len(sys.argv) not in (2,3):raise SystemExit(__doc__)
sys.path[:0]=sys.argv[1:][::-1]
import equipment_system as eq
assert Path(eq.__file__).resolve().parent==Path(sys.argv[-1]).resolve()
total=0
longest=0
for base,item in eq.CATALOG.items():
    if item['rank']!=1:continue
    mid,high=base+'_r2',base+'_r3'
    for low,medium,held,shards in product(range(11),range(5),range(2),range(91)):
        stock={base:low,mid:medium,high:held}
        quote=eq._wear_quote(high,stock,shards)
        need=0 if held else max(0,9-3*medium-low)*10
        assert quote['auto_shards']==need and quote['can_equip']==(need<=shards)
        assert quote['auto_craft']==(not held and need<=shards)
        parts={r['item_id']:r['amount'] for r in quote['auto_materials']}
        assert parts.get(mid,0)==(0 if held else min(3,medium))
        assert parts.get(base,0)==(0 if held else min(low,max(0,9-3*medium)))
        assert len(quote['auto_note'])<=26
        longest=max(longest,len(quote['auto_note']))
        total+=1
print(sys.platform,sys.version.split()[0],'tier 3 quotes',total,'longest note',longest)
total=0
for mask,shards,stock in product(range(64),range(61),range(3)):
    occupied={s for i,s in enumerate(eq.SLOTS) if mask & (1<<i)}
    inventory=dict(items=[dict(it,available=(stock if it['item_id'] in ('travel_blade','healing_ring','guard_mail') else 0))
                          for it in eq.CATALOG.values()],
                   materials=[dict(name='装备合成碎片',amount=shards)],
                   loadouts=[dict(character_id='demo',slot=s) for s in occupied])
    rows=eq.empty_slot_plan(inventory,'demo')
    slots={r['slot'] for r in rows}
    assert len(slots)==len(rows) and not slots.intersection(occupied)
    unfilled=Counter(s.rstrip('2') for s in eq.SLOTS if s not in occupied)
    direct=sum(min(stock,k) for k in unfilled.values())
    forged=min(shards//10,len(eq.SLOTS)-len(occupied)-direct)
    assert sum(not r['auto_craft'] for r in rows)==direct
    assert sum(r['auto_craft'] for r in rows)==forged
    assert sum(r['auto_shards'] for r in rows)==10*forged
    assert all(eq.CATALOG[r['item_id']]['slot']==r['slot'].rstrip('2') and len(r['auto_note'])<=26 for r in rows)
    total+=1
print('fill plans',total,'no overspend, no occupied slot selected')
