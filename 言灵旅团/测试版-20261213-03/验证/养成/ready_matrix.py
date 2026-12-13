"""Run python -B ready_matrix.py BACKEND [UPDATED_MODULES]. Isolated SQLite only."""
import itertools, sqlite3, sys
from pathlib import Path
from contextlib import closing
if not __debug__ or len(sys.argv) not in (2,3):raise SystemExit(__doc__)
sys.path[:0]=sys.argv[1:][::-1]
import equipment_system as eq
assert Path(eq.__file__).resolve().parent==Path(sys.argv[-1]).resolve()
A,B='MOCK_P04_CHAR_001','MOCK_P04_CHAR_005'
goods=[next(k for k,r in eq.CATALOG.items() if r['slot']==s.rstrip('2')) for s in eq.SLOTS]
totals=[0]*3
errors=[]
with closing(sqlite3.connect(':memory:')) as db:
    eq.schema(db)
    eq.ensure_character_meta(db,[A,B])
    db.executemany('INSERT INTO equipment_inventory VALUES(?,?)',[(k,4) for k in set(goods)])
    for rank,mask,second,crystals,shards in itertools.product(range(1,5),range(64),(False,True),(4,5,10),(19,20,40)):
        db.execute('DELETE FROM equipment_loadout')
        db.execute('INSERT OR REPLACE INTO equipment_growth(character_id,rank,hp,attack,defense) VALUES(?,?,0,0,0)',(A,rank))
        for cid,bitmap in [(A,mask),(B,63 if second else 0)]:
            db.executemany('INSERT INTO equipment_loadout VALUES(?,?,?)',[(cid,slot,key) for i,(slot,key) in enumerate(zip(eq.SLOTS,goods)) if bitmap&(1<<i)])
        db.executemany('INSERT OR REPLACE INTO equipment_materials VALUES(?,?)',[('远征强化晶石',crystals),('角色记忆碎片',shards)])
        promotions=int(mask==63 and rank<4)+int(second)
        expected=min(2,promotions+crystals//5+shards//20)
        start=db.total_changes
        actual=eq.growth_ready(db)
        assert start==db.total_changes
        if actual!=expected:errors.append((rank,mask,second,crystals,shards,actual,expected))
        totals[actual]+=1
print('Rank 1..4, all 64 masks, second hero 0/6 slots, crystal 4/5/10, memory 19/20/40')
print('cases',sum(totals),'0 / 1 / 2 ready heroes',totals,'mismatches',len(errors))
if errors:
    print('first mismatch (Rank, mask, second ready, crystal, memory, got, expected)',errors[0])
    raise SystemExit(1)
print('PASS no writes, free promotion before spending, max Rank excluded, unique count')
