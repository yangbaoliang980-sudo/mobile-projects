"""Counterplay acceptance tests. Use pressure_routes.py arguments."""
from pressure_routes import *
import boss_pressure as bp, dawn_encounters as dawn, hashlib

def profile(d,rules,**overrides):
    return dawn.profile(dict(area=2,difficulty=d,**overrides),'boss','probe',rules)

def digest(p):
    return hashlib.sha256(json.dumps(p,sort_keys=True,ensure_ascii=True).encode()).hexdigest()

def main():
    rules=dawn.RULES
    locked=copy.deepcopy(rules)
    locked['boss_guard'].pop('recoil',None)
    baseline=[profile(d,locked) for d in range(1,11)]
    print('previous run profiles D1-10',digest(baseline))
    print('new run profiles D1-10',digest([profile(d,rules) for d in range(1,11)]))
    assert all(profile(d,rules)==baseline[d-1] for d in range(1,7))
    assert all(profile(d,rules,boss_encounter=baseline[d-1])==baseline[d-1] for d in range(1,11))
    assert profile(10,rules).get('recoil'), 'D10 burst remains completely healable, no response to an armoured UB'
    for d in range(7,11):
        p=profile(d,rules)
        assert p['hp']==baseline[d-1]['hp']
        assert p.get('recoil') and '逆鳞' in p['counterplay']
        custom=profile(d,rules,rule_snapshot={'boss_overrides':{str(d):{'hp':4500}}})
        assert not custom.get('recoil')
        for kind in ('normal','extreme','hell'):
            assert dawn.profile(dict(difficulty=d,area=2),kind,'probe',rules)==dawn.profile(dict(difficulty=d,area=2),kind,'probe',locked)
        cap=p['hp']*p['guard_threshold']//100
        check=lambda damage,kind='ub',opening=False:bp.recoil_amount(p,damage,2000,kind,opening)
        assert check(3*cap)==0 and check(3*cap+1)==2
        assert not check(10*cap,'normal') and not check(10*cap,opening=True)
        assert check(100*cap)==20*(35,40,75,80)[d-7] and bp.recoil_amount(baseline[d-1],10*cap,2000,'ub',False)==0
        print('D',d,'trigger >',3*cap,'max reflected base for 2000 hp',check(100*cap))
    for n in (2,4,5,9,10,14,15,19,20,24,25):
        stage=f'MOCK_P07_STAGE_{n:03d}'
        p=frontier.encounter(stage)
        assert bool(p.get('counter_enrage'))==(n>=20)
        assert bp.ub_retaliation_percent(p,7,'ub')==100
        assert bp.ub_retaliation_percent(p,9,'normal')==100
        assert bp.ub_retaliation_percent(p,40,'ub')==(p['enrage_cap'] if n>=20 else 100)
        prior=copy.deepcopy(p);prior.pop('counter_enrage',None)
        assert bp.ub_retaliation_percent(prior,40,'ub')==100
    print('PASS snapshot gates, mixed difficulty, authored, non-boss, normal, fracture, enrage and caps')
if __name__=='__main__':main()
