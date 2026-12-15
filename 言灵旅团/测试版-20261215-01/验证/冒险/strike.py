"""GAME PREVIOUS_VERIFICATION. Reuse the existing synthetic material scenario, sampling combat at each step."""
from pathlib import Path
import sys
v=Path(sys.argv.pop(2)).resolve()
sys.path.insert(0,str(v/'逆鳞'))
import pressure_routes as cases
from tempfile import TemporaryDirectory
def attack(app,cid,step):
    members=cases.party(app,2,0,())
    cases.eq.pin(app.ui_db,members)
    who=next(m['unit_id'] for m in members['members'] if m['character_id']==cid)
    adm=dict(battle_id='study.rank',stage_id='MOCK_P07_STAGE_002',enemy_id='MOCK_P06_ENEMY_003',
             profile_scope='study.local',party=members,seed=7)
    with TemporaryDirectory() as tmp:
        e=cases.Encounter(adm,Path(tmp))
        try:
            def frame():return e.core.snapshot(adm['battle_id']).value
            def enemy():return next(x['hp'] for x in frame()['units'] if x['side']=='ENEMY')
            before=enemy()
            cmd=dict(command_id='strike.1',expected_revision=frame()['revision'],kind='PLAY_CARD',
                     payload=dict(actor_id=who,target_ids=['enemy1'],card_instance_id='volley.normal.4'))
            reply=e.submit(cases.support.message("BattleCommand",battle_id=adm["battle_id"],**cmd).value)
            assert reply['result']=='COMMITTED'
            row=(e.foe.volley_attacks[who],before-enemy())
            print('STRIKE',step,row,flush=True)
            return row
        finally:e.journal.close()
script=(v/'养成/test_gear_api.py').read_text()
sys.argv[1]=str(cases.game/'Player/Backend')
script=script.replace("cid=app.eco.roster()[0]['character_id']", "cid=app.eco.party()['members'][0]['character_id']")
script=script.replace("        for op,expected in", """        hits=[attack(app,cid,'equipped')]
        for op,expected in""").replace("            current=next", """            hits.append(attack(app,cid,op))
            current=next""").replace('        assert state(read())==expected',"""        assert state(read())==expected
        assert hits[-1]==attack(app,cid,'reopened')
        assert hits[0][0]<hits[1][0]<hits[2][0] and hits[0][1]<hits[1][1]<hits[2][1]""")
exec(compile(script,'test_gear_api.py','exec'))
