"""Run with the same arguments as pressure_routes.py. No collection or live profile is accessed."""
from pressure_routes import *
import dawn_encounters,boss_pressure,hashlib

def compare_vitals(app,counts,d):
    roster=app.eco.roster()
    ids=starters(counts)
    state=dict(labyrinth.fresh(),difficulty_unlocked=10)
    state=labyrinth.dispatch(state,dict(action='depart',practice=True,revision=0,request='preview.depart',
                            guild='gourmet',difficulty=d),roster,None)
    maze=state['run']
    node=next(n['id'] for n in maze['areas'][2] if n['kind']=='boss')
    maze.update(phase='formation',members=ids,area=2,node=node,teams=[ids,[],[]])
    maze['relics']+=list(CRIT)
    state_copy=copy.deepcopy(state)
    view=labyrinth.view(state,roster,eq.view(app.ui_db,[m['character_id'] for m in roster]))
    assert state==state_copy
    preview=view['run']['team_entry']['teams'][0]['entry']
    members=party(app,2,d,CRIT)
    assert view['run']['enemy_preview']['enemies']==members['encounter']['enemies']
    adm=dict(battle_id='study.preview',stage_id='MOCK_P07_STAGE_002',enemy_id='MOCK_P06_ENEMY_003',
             profile_scope='study.local',party=members,seed=7)
    with TemporaryDirectory() as folder:
        check=Encounter(adm,Path(folder))
        try:
            frame=check.core.snapshot(adm['battle_id']).value
            actual=dict(max_hp=0,attack=0,defense=0)
            mismatches=0
            for m in members['members']:
                unit=m['unit_id']
                row=next(u for u in frame['units'] if u['unit_id']==unit)
                expected=dict(max_hp=row['max_hp'],attack=check.foe.volley_attacks[unit],defense=check.foe.defenses[unit])
                observed=view['member_previews'][m['character_id']]['stats']
                if any(observed[k]['total']!=v for k,v in expected.items()):mismatches+=1
                for k,v in expected.items():actual[k]+=v
            print('D',d,'preview',preview,'combat',actual,'mismatch',mismatches)
            if args.check:assert not mismatches and preview==actual
        finally:check.journal.close()

def replay_and_threshold(app):
    members=party(app,2,3,CRIT)
    hashes=[]
    for legacy in (True,False):
        rules=copy.deepcopy(dawn_encounters.RULES)
        if legacy:rules.pop('boss_guard',None)
        profile=dawn_encounters.profile(dict(area=2,difficulty=3),'boss','pinned',rules)
        members['encounter']=profile
        adm=dict(battle_id='study.guard',stage_id='MOCK_P07_STAGE_002',enemy_id='MOCK_P06_ENEMY_003',
                 profile_scope='study.local',party=members,seed=7)
        with TemporaryDirectory() as folder:
            instance=Encounter(adm,Path(folder))
            try:
                for i,member in enumerate(members['members'][:3]):
                    snap=instance.core.snapshot(adm['battle_id']).value
                    cmd=support.message('BattleCommand',battle_id=adm['battle_id'],command_id=f'replay.{i}',
                            expected_revision=snap['revision'],kind='PLAY_CARD',payload=dict(actor_id=member['unit_id'],
                                target_ids=['enemy1'],card_instance_id='volley.normal.4')).value
                    assert instance.submit(cmd)['result']=='COMMITTED'
                before=instance.core.snapshot(adm['battle_id']).value
            finally: instance.journal.close()
            restored=Encounter(adm,Path(folder))
            try:
                after=restored.core.snapshot(adm['battle_id']).value
                assert before==after
                digest=hashlib.sha256(json.dumps(after,sort_keys=True).encode()).hexdigest()
                print('legacy' if legacy else 'current','D3 replay',digest)
                hashes.append(digest)
            finally: restored.journal.close()
    if not args.check:return
    assert hashes[0]!=hashes[1]
    assert "guard_threshold" in profile
    for stage in sorted(frontier.BOSS_IDS):
        n=int(stage[-3:])
        p=frontier.encounter(stage)
        assert ('guard_threshold' in p)==(n>=5)
        if n>=5:assert '裂解' in p['guide'] and p['fracture_bonus']==20
    from unittest.mock import patch
    sid='MOCK_P07_STAGE_025'
    with patch('builtin_content.current',return_value={sid:{'hp':777}}):
        assert 'guard_threshold' not in boss_pressure.campaign_profile(sid)
    print('campaign guards and authored override PASS')

def profiles():
    rules=dawn_encounters.RULES
    legacy=copy.deepcopy(rules);legacy.pop('boss_guard',None)
    hps=[]
    for d in range(1,11):
        seed=dict(area=2,difficulty=d)
        def profile(rule,**edits):
            return dawn_encounters.profile(dict(seed,**edits),'boss','preview',rule)
        old,now=profile(legacy),profile(rules)
        assert old['soft_cap_percent']==20 and 'guard_threshold' not in old
        assert old['hp']==now['hp']
        assert old['bonus']==now['bonus']
        assert profile(rules,boss_encounter=old)==old
        hps.append(now['hp'])
        if d<=2:assert old==now
        if args.check and d>2:
            assert now['guard_threshold']>0 and 'soft_cap_percent' not in now
            custom=profile(rules,rule_snapshot={'boss_overrides':{str(d):{'hp':3200}}})
            assert custom['hp']==3200 and 'guard_threshold' not in custom
            for phase in (2,3):
                resume=profile(rules,boss_encounter=now,remaining_hp=now['hp']*(60 if phase==2 else 30)//100)
                assert resume['initial_phase']==phase and resume['enemies'][0]['armour_percent']==now['restored_armour_percent']
                assert boss_pressure.armour_percent(resume,phase,True)==0
        for kind in ('normal','extreme','hell'):
            assert dawn_encounters.profile(seed,kind,'preview',legacy)==dawn_encounters.profile(seed,kind,'preview',rules)
    assert sorted(set(hps))==hps
    print('D1-D10 fixed HP',hps,'+ 30 normal profiles unchanged')
    if args.check:
        for threshold,excess in [(450,10),(540,25)]:
            curve=[boss_pressure.guarded_total(x,threshold,excess) for x in range(threshold*8)]
            assert curve[:threshold+1]==list(range(threshold+1))
            assert curve==sorted(curve) and curve[-1]>curve[2*threshold]
            assert boss_pressure.guarded_total(2*threshold,2*threshold,excess)>curve[2*threshold]
        print('soft-cap monotonicity, continued damage, fracture bonus, legacy, authored, replacement team PASS')

def main():
    with TemporaryDirectory() as base:
        app=App(Path(base)/'demo')
        try:
            prepare_build(app,5,2,1,3,3)
            compare_vitals(app,5,9)
            # Equip a unique weapon by the actual upgrade path after seeding its materials.
            with closing(sqlite3.connect(app.ui_db)) as db,db:
                db.executemany('INSERT OR REPLACE INTO equipment_materials VALUES(?,?)',[('属性原石',30),('角色记忆碎片',50)])
            ids=starters(5);state=eq.view(app.ui_db,ids)
            eq.mutate(app.ui_db,dict(op='unlockUnique',character_id=ids[0],request_id='preview.unique',revision=state['revision']),ids)
            compare_vitals(app,5,10)
            profiles()
            replay_and_threshold(app)
        finally:app.close()
    print('PASS')

if __name__=='__main__':main()
