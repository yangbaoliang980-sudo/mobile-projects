"""Exercise independent Dawn outcome fixtures. Run with GAME_ROOT [override-directory]."""
import copy,json,os,sys
from pathlib import Path
from tempfile import TemporaryDirectory
base=Path(sys.argv[1]).resolve(strict=True)
backend=base/'Player/Backend'
sys.path.insert(0,str(backend))
if len(sys.argv)>2:sys.path.insert(0,str(Path(sys.argv[2]).resolve(strict=True)))
os.environ.update(YL_CANDIDATE_DEMO_ONLY='1',YL_PAGE_STUDIO_SEED='20261213',
                  YL_CONTENT_PACK=str(base/json.loads((base/'unity-build.json').read_text())['content_pack']),
                  YL_CONTENT_HISTORY=str(base/'content-studio/releases'))
import labyrinth as lab
from launch import App
if len(sys.argv)>2:assert Path(lab.__file__).parent==Path(sys.argv[2]).resolve()
def depart(level,practice=False):
    s=dict(lab.fresh(),difficulty_unlocked=level)
    s=lab.dispatch(s,dict(action='depart',revision=0,request='fixture.new',difficulty=level,practice=practice,guild='gourmet'),roster,None)
    ids=lab.initial_pool(s['run'],roster)[:3]
    s=lab.dispatch(s,dict(action='initial',revision=1,request='fixture.party',members=ids),roster,None)
    s['run'].pop('joined',None)
    return s
def combat(s,area=0,kind='normal',outcome='WIN'):
    s=copy.deepcopy(s);r=s['run'];n=r['areas'][area][0];n['kind']=kind
    r.update(area=area,node=n['id'],phase='battle',battle='unit.test')
    battle=dict(labyrinth=r['id'],id=r['battle'],frame=dict(outcome=outcome,turn=3,units=[
        dict(side='PLAYER',hp=0 if outcome=='LOSS' else 15),dict(side='ENEMY',hp=0 if outcome=='WIN' else 33)]))
    result=lab.settled(s,battle,roster)
    try:lab.settled(result,battle,roster)
    except ValueError:pass
    else:raise AssertionError('duplicate award')
    return result
def score(s):return lab.score_run(s['run'])['parts']
def verify():
    t=depart(1);x=combat(t);x['alpha']=['bounty']
    preview=lab.view(x,roster)['run']['return_preview']
    out=lab.dispatch(x,dict(action='return',revision=x['revision'],request='fixture.cash'),roster,None)
    actual=out['history'][0]['rewards']
    print('1 chest + bounty. preview',preview,'return',actual)
    print('1st victory',score(x),x['run']['receipt']['lines'][:2])
    problems=[]
    if score(x)['normal']!=700:problems.append('W61 first victory expected 700')
    if preview['coins']!=actual['coins']:problems.append('W62 preview should include 10%')
    assert not problems,problems
    for level in range(1,11):
        for practice in (True,False):
            t=depart(level,practice)
            bonus=600 if not practice and level<=3 else 0
            old=copy.deepcopy(t);old['run']['rule_snapshot'].pop('first_clear_points',None)
            assert score(combat(old))['normal']==100
            assert score(combat(t,kind='boss'))['boss']==1500
            assert score(combat(t,outcome='LOSS'))['normal']==0
            a=combat(t)
            assert score(a)['normal']==100+bonus
            b=combat(a,kind='extreme')
            assert score(b)['extreme']==1000
            assert score(combat(b,1,'extreme'))['extreme']==2000+bonus
            c=combat(combat(b,1,'hell'),2,'normal')
            assert score(c)['hell']==2000+bonus and score(c)['normal']==200+bonus*2
            assert score(combat(c,1,'hell'))['hell']==4000+bonus
            for extra in (False,True):
                d=copy.deepcopy(c)
                if extra:d['alpha']=['bounty']
                p=lab.view(d,roster)['run']['return_preview']
                lab.finish_run(d,d['run'],True);first=copy.deepcopy(d)
                lab.finish_run(d,d['run'],True)
                assert first==d
                assert d['history'][0]['rewards']=={k:p[k] for k in ['score','coins','shards']}
                assert p['chests']==d['history'][0]['chests']
                if practice:assert sum(p.values())==0
            print('tier',level,'practice',practice,'bonus per area',bonus,'score',p['score'])
    print('PASS 20 reward/practice profiles, first clear per area, repeated battles, old snapshot, loss, boss, preview and payout.')
    for level in (1,2,3):
        s=depart(level)
        win=combat(s)
        for state in [s,win]:
            r=state['run']
            r['members']=['ally'+str(i) for i in range(7 if state is win else 8)]
            r['relics']=['princess_force','princess_enchant','gauntlet','red_blade','red_blade'] + (['robe'] if state is win else [])
            r['visited']=16
            r['wins']['boss']=1
            r['chests']=4 if state is win else 3
            old=copy.deepcopy(r)
            old['rule_snapshot'].pop('first_clear_points',None)
            points=lab.score_run(old)['total']
            lab.finish_run(state,r)
            assert r['score']['total']==round((7300 if state is win else 6500)*r['score_multiplier'])
            assert r["score"]["total"]-points==(round(600*r["score_multiplier"]) if state is win else 0)
            print('sensitivity only, tier',level,'rush' if state is win else 'guard','old',points,'new',state['score'])
            for n in [5000,10000,25000]:
                ident=f'score-{n}'
                reward=next((i for i in lab.objectives(state) if i['id']==ident),None)
                if not reward:continue
                assert reward['ready']==(n<=state['score'])
                if points<n<=state['score']:
                    req=dict(action='claim_objective',request='fixture.once',revision=state['revision'],choice=ident)
                    before=state['coins'],state['shards']
                    done=lab.dispatch(state,req,roster,None)
                    assert done['coins']==before[0]+reward['coins'] and done['shards']==before[1]+reward['shards']
                    assert lab.dispatch(done,req,roster,None)==done
                    assert not next(i for i in lab.objectives(done) if i['id']==ident)['ready']
                    print(ident,'once only',reward['coins'],reward['shards'])
with TemporaryDirectory() as d:
    app=App(Path(d)/'demo')
    try:
        roster=app.eco.roster()
        verify()
    finally:app.close()
