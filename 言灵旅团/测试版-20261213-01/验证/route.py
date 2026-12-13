"""Synthetic route, one paid ticket and no real saves. Replay-safe nodes and relays."""
import sys,os,json
from pathlib import Path
from tempfile import TemporaryDirectory
from copy import deepcopy
root=Path(sys.argv[1]).resolve(strict=True)
sys.path.insert(0,str(root/'Player/Backend'))
if len(sys.argv)>2:sys.path.insert(0,str(Path(sys.argv[2]).resolve(strict=True)))
os.environ.update(YL_CANDIDATE_DEMO_ONLY='1',YL_PAGE_STUDIO_SEED='20261212')
import dawn_encounters
if len(sys.argv)>2:assert Path(dawn_encounters.__file__).parent==Path(sys.argv[2]).resolve(strict=True)
from launch import App
import labyrinth as lab

def exercise(d):
    app=App(d)
    try:
        roster=app.eco.roster()
        team=app.eco.party()
    finally:app.close()
    state=lab.fresh()
    def view():return lab.view(state,roster)
    def step(action,**kw):
        nonlocal state
        b=dict(action=action,revision=state['revision'],request=f"route-{state['revision']:05d}",**kw)
        state=lab.dispatch(state,b,roster,None)
        old=deepcopy(state)
        assert lab.dispatch(state,b,roster,None)==old
    def blocked(action,**kw):
        old=deepcopy(state)
        try:step(action,**kw)
        except ValueError as e:
            assert state==old
            print('blocked',action,str(e))
        else:raise AssertionError(action)
    start=state['tickets']
    step('depart',guild=view()['guilds'][0]['id'],difficulty=1,practice=False)
    assert state['tickets']==start-1
    step('initial',members=view()['run']['initial_allowed'][:3])
    for i in range(100):
        r=state['run']
        phase=r['phase']
        if phase=='map':
            choices=lab.available(r)
            n=next(n for n in r['areas'][r['area']] if n['id'] in choices)
            print('node',r['area']+1,n['kind'],n['id'])
            step('node',choice=n['id'])
        elif phase=='encounter':
            if lab.current(r)['kind']=='boss':
                blocked('pass')
                step('formation')
                break
            step('pass')
        elif phase in ('join','receipt','area'):step('next',skip_join=True)
        elif phase=='shop':step('exit_shop')
        elif phase in ('event','sign'):step(phase,choice='0')
        elif phase=='relic':step('relic',choice=r['choices'][0])
        else:raise AssertionError(phase)
    r=state['run']
    assert lab.current(r)['kind']=='boss'
    teams=[[m] for m in r['members'][:3]]
    step('save_formation',teams=teams)
    for i,hp in enumerate((336,168,0)):
        supplied=lab.prepare(state,dict(labyrinth=r['id'],labyrinth_revision=state['revision'],teams=teams),roster,team)[0]
        preview=view()['run']['enemy_preview']['enemies'][0]
        print('team',i+1,'hp',preview['hp'],'attack',preview['attack'],'armour',preview['armour_percent'])
        assert (preview['hp'],preview['attack'],preview['armour_percent'])==((560,32,12),(336,38,0),(168,44,0))[i]
        assert supplied['encounter'].get('initial_phase',1)==i+1
        battle=dict(id='synthetic-'+str(i),labyrinth=r['id'],admission={'party':supplied},
                    frame={'outcome':'LOSS' if hp else 'WIN','units':[dict(side='ENEMY',hp=hp)]})
        state=lab.entered(state,battle,teams)
        state=lab.settled(state,battle,roster)
        try:lab.settled(state,battle,roster)
        except ValueError:pass
        else:raise AssertionError('duplicate settlement')
        step('next')
        if hp:
            blocked('save_formation',teams=teams[::-1])
    assert state['run']['wins']['boss']==1
    print('PASS: one synthetic boss clear, three teams')
with TemporaryDirectory(dir=Path.cwd()) as d:exercise(Path(d))
