"""GAME PREVIOUS_VERIFICATION TOWER_DEMO. No deck access. Replay only, using a private temporary inventory."""
import json,sqlite3,sys,copy,shutil
from pathlib import Path
from contextlib import closing
from tempfile import TemporaryDirectory
d=Path(sys.argv.pop(3)).resolve(strict=True)
v=Path(sys.argv.pop(2)).resolve(strict=True)
assert __debug__ and (d/'isolated-tower-only').read_text()=='tower-old-forward'
sys.path.insert(0,str(v/'逆鳞'))
import pressure_routes as cases
def local(rel):
    f=(d/'Save'/rel).resolve(strict=True)
    assert f.is_relative_to(d)
    return sqlite3.connect(f.as_uri()+'?mode=ro',uri=True)
with closing(local('study-adventure/session.sqlite')) as db:
    s=json.loads(db.execute("select v from items where k='active'").fetchone()[0])
    assert s['source']['demo'] and s['admission']['stage_id']=='MOCK_P07_STAGE_005'
    party=s['admission']['party']
    assert all(m['slot'] in ('ex','stat5') for m in party['equipment_loadout'])
seed=s['admission']['seed']
from inspect import getsource
# Same enemy, party, and admission seed. Only change the copied inventory before a fresh encounter.
ns=vars(cases).copy()
ns['saved_seed']=seed
exec(getsource(cases.fight).replace('seed=7','seed=saved_seed'),ns)
with TemporaryDirectory() as t:
    root=Path(t)
    nav=root/'copy.db'
    with closing(local('navigation.sqlite3')) as db,closing(sqlite3.connect(nav)) as dest:
        db.backup(dest)
        print('sample',dest.execute('select * from equipment_inventory').fetchall(),dest.execute('select * from equipment_materials').fetchall())
        assert dest.execute('select count(*) from player_exp_receipts').fetchone()==(4,)
    ids=[m['character_id'] for m in party['members']]
    def fight(label,team):
        r=ns['fight'](root,team,5,0,'ready',label)
        print('result',label,r['outcome'],r['attacks'],'normal',r['ub'],'UB',r['enemy_left'],'left',flush=True)
    def develop(order):
        temp=root/(''.join(map(str,order))+'.db')
        shutil.copyfile(nav,temp)
        members=copy.deepcopy(party)
        for i in order:
            cid=ids[i]
            state=cases.eq.view(temp,set(ids))
            if state['fill_previews'][cid]:
                cases.eq.mutate(temp,dict(op='equipmentFillEmpty',character_id=cid,revision=state['revision'],request_id=f'budget.auto.{i}'),set(ids))
        cases.eq.pin(temp,members)
        print('equipped',sum(m['slot'] in cases.eq.SLOTS for m in members['equipment_loadout']),flush=True)
        fight(''.join(str(i+1) for i in order),members)
    develop([0,1,2,3,4])
    develop([2,0,1,4,3])
    fight('unmodified',party)
