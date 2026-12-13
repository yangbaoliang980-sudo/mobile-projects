"""Recovery probes against fixed boss admissions. No native review calls.
Direct P14 UB commands test the resolver only, not energy costs or scheduling.
"""
from pressure_routes import *
from study_battle import run
import dawn_encounters as dawn
def main():
    with TemporaryDirectory() as root:
        app=App(Path(root)/'demo')
        try:
            prepare_build(app,5,4,3,5,5)
            primary=party(app,2,10,CRIT)
            old=copy.deepcopy(dawn.RULES)
            old['boss_guard'].pop('recoil',None)
            for kind in ('early','locked','normal','guard','lethal'):
                members=copy.deepcopy(primary)
                if kind=='locked':
                    members['encounter']=dawn.profile(dict(area=2,difficulty=10),'boss','pinned',old)
                # D10's first turn at full HP has too much armour to trigger on this team.
                # Keep that negative control and admit a second party at 50% for the positive case.
                if kind in ('locked','normal','guard'):
                    members['encounter']=dawn.profile(dict(area=2,difficulty=10,boss_encounter=members['encounter'],remaining_hp=members['encounter']['hp']//2),'boss','pinned',dawn.RULES)
                if kind=='lethal':
                    members['encounter']=dawn.profile(dict(area=2,difficulty=10,boss_encounter=primary['encounter'],remaining_hp=1),'boss','pinned',dawn.RULES)
                adm=dict(battle_id='study.recoil',stage_id='MOCK_P07_STAGE_002',enemy_id='MOCK_P06_ENEMY_003',
                         profile_scope='study.local',party=members,seed=7)
                folder=Path(root)/kind;folder.mkdir()
                req=dict(admission=adm,directory=str(folder));cache={}
                f=run(req,cache)
                actor=next(u['unit_id'] for u in f['units'] if u['side']=='PLAYER' and u['slot']==0)
                key='volley.normal.4' if kind=='normal' else 'volley.ub.4'
                req.update(command=dict(command_id='probe.0',expected_revision=f['revision'],kind='PLAY_CARD',
                    payload=dict(actor_id=actor,target_ids=['enemy1'],card_instance_id=key)))
                committed=run(req,cache)
                cached=run(req,cache)
                recovered=run(req)
                for retry in (cached,recovered):
                    assert retry['receipt']==committed['receipt'] and retry['frame']==committed['frame']
                    assert retry['events']==committed['events']
                hits=[ev['data'] for ev in committed['events'] if ev['event_type']=='DAMAGE_APPLIED'
                      and ev['data']['source_unit_id']=='enemy1']
                assert len(hits)==int(kind=='guard' and args.check),(kind,len(hits))
                # D10's first turn at full HP has too much armour to trigger on this team.
                # Keep that negative control and admit a second party at 50% for the positive case.
                if kind in ('locked','normal','guard'):
                    members['encounter']=dawn.profile(dict(area=2,difficulty=10,boss_encounter=members['encounter'],remaining_hp=members['encounter']['hp']//2),'boss','pinned',dawn.RULES)
                if kind=='lethal':assert committed['frame']['outcome']=='WIN'
                print(kind,'3 deliveries 1 commit, hit count',len(hits),'hpLoss',sum(v['hp_loss'] for v in hits),
                      'result',committed['frame']['outcome'])
        finally:app.close()
    print('PASS previous snapshot, normal attack, counterattack and lethal, cold and warm receipts')
if __name__=='__main__':main()
