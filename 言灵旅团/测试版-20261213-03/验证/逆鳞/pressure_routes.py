"""Replay fixed party builds against the shipped campaign and Dawn bosses.
python -B -X utf8 pressure_routes.py WINDOWS_ROOT [--candidate PATH] [--check]
Calls only the combat worker in disposable demo profiles; never opens the study database.
"""
import argparse, copy, json, os, sqlite3, sys
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('game',type=Path)
parser.add_argument('--candidate',type=Path,help='Optional module overrides for iterative development')
parser.add_argument('--check',action='store_true',help='Assert the new bosses have a counterplay window')
parser.add_argument('--cases',choices=('core','timing','early','mid','late','long','stress','highstress','trigger','dot','medium','weak','story','challenge','gate','finale','under','focus','spike','counterplay'),default='core',
                    help='core = early + mid + late, timing = alternate UB timings, long = extra campaign probes')
args=parser.parse_args()
if not __debug__: raise SystemExit('Use Python without -O')
game=args.game.resolve(strict=True)
build=json.loads((game/'unity-build.json').read_text())
sys.path.insert(0,str(game/'Player/Backend'))
if args.candidate:
    from importlib.machinery import PathFinder
    override=args.candidate.resolve(strict=True)
    class Overlay:
        def find_spec(self,name,path,target=None):
            if not path and (override/(name+'.py')).is_file():
                return PathFinder.find_spec(name,[str(override)])
    sys.meta_path.insert(0,Overlay())
os.environ.update(YL_CANDIDATE_DEMO_ONLY='1',YL_CONTENT_PACK=str(game/build['content_pack']),
                  YL_CONTENT_HISTORY=str(game/'content-studio/releases'))
from launch import App
from battle_worker import Encounter,support
import frontier, labyrinth, equipment_system as eq
from motion_rules import pin_motion

def starters(size):
    return [f'MOCK_P04_CHAR_{i:03d}' for i in range(1,size+1)]

def prepare_build(app,size,rank,tier,ilevel,stars):
    ids=starters(size)
    app.eco.set_party(ids,'boss.party.setup',app.eco.party()['revision'])
    assert [m['character_id'] for m in app.eco.party()['members']]==ids
    if not tier:return
    pieces=[k for k,v in eq.CATALOG.items() if v['rank']==tier]
    assert len(pieces)==6
    # Pre-fund exactly six different items per hero per rank, plus upgrade resources.
    # No attack/defence/HP or growth row is patched. All growth uses real equipment operations.
    with closing(sqlite3.connect(app.ui_db)) as db,db:
        eq.schema(db)
        db.executemany('INSERT OR REPLACE INTO equipment_inventory VALUES(?,?)',[(item,size*rank) for item in pieces])
        db.executemany('INSERT OR REPLACE INTO equipment_materials VALUES(?,?)',[
            ('远征强化晶石',len(pieces)*sum(eq.equip_upgrade_cost(i)['远征强化晶石'] for i in range(1,ilevel))),
            ('角色记忆碎片',size*sum(eq.blossom_cost(i) for i in range(1,stars)))])
    state=eq.view(app.ui_db,ids)
    def op(kind,cid,**opts):
        nonlocal state
        rev=state['revision']
        state=eq.mutate(app.ui_db,dict(op=kind,character_id=cid,request_id='budget.step.'+str(rev),revision=rev,**opts),ids)
    for item in pieces:
        for _ in range(1,ilevel):op('equipmentUpgrade',ids[0],item_id=item)
    for cid in ids:
        for _ in range(1,stars):op('blossom',cid)
        for num in range(1,rank+1):
            for item in pieces:op('equipmentEquip',cid,item_id=item)
            if num<rank:op('equipmentRankUp',cid)
        assert state['growth'][cid]['rank']==rank and state['growth'][cid]['star']==stars
    assert len(state['loadouts'])==size*6

def party(app,stage,difficulty,perks):
    if difficulty:
        roster=app.eco.roster()
        ids=[m['character_id'] for m in app.eco.party()['members']]
        state=dict(labyrinth.fresh(),difficulty_unlocked=difficulty)
        state=labyrinth.dispatch(state,dict(action='depart',practice=True,revision=0,request='budget.depart',
            guild='gourmet',difficulty=difficulty),roster,None)
        run=state['run']
        node=next(n['id'] for n in run['areas'][2] if n['kind']=='boss')
        run.update(phase='formation',members=ids,area=2,node=node)
        run['relics']+=list(perks)
        members,_=labyrinth.prepare(state,dict(labyrinth=run['id'],labyrinth_revision=state['revision'],teams=[ids,[],[]]),
                                   roster, app.eco.party())
        members.update(study_mode='volley-v3',ub_percent=200,chapter_tactics='chapter-one-v1',normal_pressure='opening-v1')
        eq.pin(app.ui_db,members)
        stage=2
    else:
        members=copy.deepcopy(app.campaign.admit('MOCK_P07_STAGE_001',study=True,manual_study=True)['party'])
        members.update(first_lesson=False,encounter=frontier.encounter(f'MOCK_P07_STAGE_{stage:03d}'))
        pin_motion(members,f'MOCK_P07_STAGE_{stage:03d}')
    return members

def fight(folder,members,stage,difficulty,strategy,tag):
    with TemporaryDirectory(dir=folder) as sandbox:
        adm=dict(battle_id='study.budget',stage_id=f'MOCK_P07_STAGE_{stage:03d}',enemy_id='MOCK_P06_ENEMY_003',
                 profile_scope='study.local',party=members,seed=7)
        instance=Encounter(adm,Path(sandbox))
        def frame():
            data=instance.core.snapshot(adm['battle_id']).value
            phase=int(data['boss_states'][0]['current_phase_id'][-1])
            return dict(data,turn=data['turn_number'],boss_pressure=dict(phase=phase))
        f=frame()
        def living(side):
            return sorted((u for u in f['units'] if u['side']==side and u['hp']>0),key=lambda u:u['slot'])
        boss=living('ENEMY')[0]; hp=boss['hp']
        profile=members['encounter']
        assert hp==profile['hp']
        charge={u['unit_id']:profile.get('opening_charge',6 if stage==4 else 0) for u in living('PLAYER')}
        turns=0; attacks=0; ubs=0; hits=0
        trace=True
        ledger=dict(incoming=0,absorbed=0,hp_loss=0,healed=0,shields=0)
        phases={1}; peak=0
        power=list(instance.foe.volley_attacks.values())
        vita=sum(u['max_hp'] for u in living('PLAYER'))
        if trace:
            names={m['unit_id']:'slot'+str(m['slot']+1) for m in living('PLAYER')}
            print('full HP/attack/defense',[(m['max_hp'],instance.foe.volley_attacks[m['unit_id']],instance.foe.defenses[m['unit_id']]) for m in living('PLAYER')],flush=True)
        def issue(actor=None,ability=None):
            nonlocal f,peak,hits
            cmd=dict(command_id=f'check.{f["revision"]}',expected_revision=f['revision'],kind='END_TURN',payload={})
            if actor:
                cmd.update(kind='PLAY_CARD',payload=dict(actor_id=actor,target_ids=['enemy1'],card_instance_id=f'volley.{ability}.4'))
            before=living('ENEMY')[0]['hp']
            if trace and actor and args.cases in ('trigger','challenge'):
                print('hero',names[actor],ability,'opening',instance.foe.committed().get('entry_wait_pending'),before,'shields',[x['shield'] for x in living('PLAYER')],flush=True)
            if trace and not actor:
                print('turn',turns,instance.foe.preview(instance.core.snapshot(adm['battle_id']))['kind'],'bossHP',before,flush=True)
            offset=len(instance.history)
            answer=instance.submit(support.message("BattleCommand",battle_id=adm["battle_id"],**cmd).value)
            assert answer['result']=='COMMITTED'
            events=[ev for h in instance.history[offset:] for ev in (h['reply'].get('commit') or {}).get('events',[])]
            if trace:
                for ev in events:
                    d=ev['data'];kind=ev['event_type']
                    if d.get('target_unit_id')=='enemy1':continue
                    if kind=='DAMAGE_APPLIED':
                        ledger['incoming']+=d['raw'];ledger['absorbed']+=d['absorbed'];ledger['hp_loss']+=d['hp_loss']
                        print('hit',names[d['target_unit_id']],'postDefense',d['raw'],'absorbed',d['absorbed'],'hpLoss',d['hp_loss'],flush=True)
                    elif kind=='HEAL_APPLIED' and d['amount']:
                        ledger['healed']+=d['amount']
                        print('heal',turns,names[d['source_unit_id']],'to',names[d['target_unit_id']],d['amount'],flush=True)
                    elif kind=='SHIELD_CHANGED' and d['delta']>0:ledger['shields']+=d['delta']
            f=frame()
            phases.add(f['boss_pressure']['phase'])
            if actor:
                peak=max(peak,before-sum(u['hp'] for u in living('ENEMY')))
            elif any(ev['event_type']=='DAMAGE_APPLIED' and ev['data']['source_unit_id']=='enemy1' for ev in events):
                hits+=1
        while f['outcome']=='ONGOING':
            turns=f['turn']
            assert turns<=80
            for u in living('PLAYER'):
                actor=u['unit_id']
                issue(actor,'normal');attacks+=1;charge[actor]+=4
                if f['outcome']!='ONGOING':break
                if strategy!='none':
                    for who in charge:
                        if charge[who]<10 or who not in [u['unit_id'] for u in living('PLAYER')]:continue
                        if strategy=='crack' and not instance.foe.committed().get('entry_wait_pending'):continue
                        if strategy=='break' and not instance.foe.committed().get('entry_wait_pending'):
                            if f['boss_pressure']['phase']<3:continue
                        issue(who,'ub');charge[who]-=10;ubs+=1
                        if f['outcome']!='ONGOING':break
                if f['outcome']!='ONGOING':break
            if f['outcome']=='ONGOING':issue()
        assert instance.core.result() is not None
        instance.journal.close()
        result=dict(build=tag,stage=('D'+str(difficulty) if difficulty else 'A'+str(stage)),strategy=strategy,
            team_atk=sum(power),hp=hp,enemy_left=sum(u['hp'] for u in living('ENEMY')),turn=turns,attacks=attacks,ub=ubs,
            counter=hits,phases=len(phases),peak_pct=round(100*peak/hp,1),alive=len(living('PLAYER')),
            team_left=sum(u['hp'] for u in living('PLAYER')),team_max=vita,outcome=f['outcome'])
        if trace:
            print('totals',ledger,flush=True)
            assert ledger['hp_loss']-ledger['healed']==vita-result['team_left']
        print(' '.join(map(str,result.values())),flush=True)
        return result

CRIT=('gauntlet','red_blade','war_crown')
def main():
    rows=[]
    slow=('poison_blade','curse_staff','venom_crown')
    plans={
        'finale':[('r4',(5,4,1,2,3),[25],CRIT)],
        'under':[('zero',(5,1,0,1,1),[-10],CRIT)],
        'focus':[('r4',(5,4,1,2,3),[-10,-8],CRIT),('r2',(5,2,1,1,2),[-10],CRIT)],
        'spike':[('r4plus',(5,4,3,5,5),[-10,-7,-8,-9],slow)],
        'counterplay':[('r4plus',(5,4,3,5,5),[-10,-7,-8,-9],CRIT)],
        'trigger':[('r4plus',(5,4,3,5,5),[-10,-7,-8,-9],CRIT)],
        'dot':[('r4plus',(5,4,3,5,5),[-10,-7,-8,-9],slow),('r4',(5,4,1,2,3),[-10],slow),('r2',(5,2,1,1,2),[-10],slow)],
        'medium':[('r2',(5,2,1,1,2),[-10,-7,-8,-9],CRIT),('r4',(5,4,1,2,3),[-10,-7,-8,-9],CRIT)],
        'weak':[('zero',(5,1,0,1,1),[-10,-7,-8,-9],CRIT)],
        'story':[('r4',(5,4,1,2,3),[24,20],CRIT),('r4plus',(5,4,3,5,5),[25],CRIT)],
        'challenge':[('r4plus',(5,4,3,5,5),[-10],CRIT)],
        'gate':[('r4plus',(5,4,3,5,5),[-10,-7,-8,-9],CRIT)],
        'early':[('new',(3,1,0,1,1),[2,4,-1,-2],()),('r2',(5,2,1,1,2),[4,5,-3,-4],CRIT)],
        'mid':[('r4',(5,4,1,2,3),[-5,-6],CRIT)],
        'late':[('r4plus',(5,4,3,5,5),[-7,-8,-9,-10,15,24,25],CRIT)],
        'stress':[('r2',(5,2,1,1,2),[-10],CRIT),('r4',(5,4,1,2,3),[-10],CRIT)],
        'highstress':[('r4plus',(5,4,3,5,5),[-10],CRIT)],
        'timing':[('r4plus',(5,4,3,5,5),[-10],CRIT)],
        'long':[('r4',(5,4,1,2,3),[14,15,19,20,24,25],CRIT)],
    }
    builds=plans['early']+plans['mid']+plans['late'] if args.cases=='core' else plans[args.cases]
    import boss_pressure,dawn_encounters,volley_tactics
    if args.candidate:
        assert all(Path(module.__file__).parent==override for module in (boss_pressure,dawn_encounters,volley_tactics))
    print('platform',sys.platform,sys.version.split()[0],'content',build['content_revision'],flush=True)
    print('build encounter style ATK bossHP bossLeft turns normals UB enemyAttacks phases maxLoss% alive HP maxHP outcome',flush=True)
    for tag,values,stages,perks in builds:
        with TemporaryDirectory() as base:
            root=Path(base)
            app=App(root/'demo')
            try:
                prepare_build(app,*values)
                for sid in stages:
                    stage=max(2,sid);difficulty=max(0,-sid)
                    members=party(app,stage,difficulty,perks)
                    for strat in (['crack'] if args.cases=='counterplay' else ['ready','break','none'] if args.cases in ('challenge','timing') else ['ready']):
                        rows.append(fight(root,members,stage,difficulty,strat,tag))
            finally:app.close()
    if args.check:
        assert rows
        assert all(r['counter']>=1 and r['phases']==3 for r in rows if r['build']=='r4plus' and r['stage'] in ('D7','D8','D9','D10'))
        if args.cases not in ('long','stress','under','weak','dot'):assert all(r['outcome']=='WIN' for r in rows)
        if args.cases=='trigger':
            ready=sorted(rows,key=lambda r:int(r['stage'][1:]))
            assert [r['team_max']-r['team_left'] for r in ready]==[32,77,110,154]
            assert [r['attacks'] for r in ready]==[13,15,16,17]
        if args.cases=='counterplay':assert all(r['team_max']==r['team_left'] for r in rows)
        if args.cases=='finale':assert rows[0]['attacks']==72 and rows[0]['turn']==15
        if args.cases in ('weak','under'):
            assert rows[0]['stage']=='D10' and rows[0]['outcome']=='LOSS' and rows[0]['turn']==15
        if args.cases=='challenge':
            assert rows[0]['team_left']<rows[1]['team_left']==rows[1]['team_max']
            assert rows[0]['attacks']==rows[1]['attacks']<rows[2]['attacks']

        if args.cases=='timing':assert rows[0]['attacks']<rows[2]['attacks']
    print('PASS',len(rows),'battles')

if __name__=='__main__':main()
