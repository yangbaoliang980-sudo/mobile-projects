"""Exercise visible receipt wording on disposable combat result fixtures, no reward/grade database."""
from pressure_routes import *
def main():
    with TemporaryDirectory() as base:
        app=App(Path(base)/'demo')
        try:
            roster=app.eco.roster()
            template=labyrinth.dispatch(labyrinth.fresh(),dict(action='depart',practice=True,revision=0,
                request='summary.preview',guild='gourmet',difficulty=1),roster,None)
            for kind,outcome,next_team,retired in [('boss','LOSS',False,False),('normal','LOSS',False,False),
                    ('boss','LOSS',True,False),('boss','WIN',False,False),('normal','WIN',False,False),
                    ('boss','DRAW',False,False),('boss','ABORTED',False,True)]:
                state=copy.deepcopy(template)
                maze=state['run']
                node=next(n for area in maze['areas'] for n in area if n['kind']==kind)
                ids=starters(5)
                maze.update(area=node['area'],node=node['id'],phase='battle',battle='receipt.battle',
                            money=1300,members=ids,teams=[ids[:3],ids[3:] if next_team else [],[]])
                battle=dict(labyrinth=maze['id'],id=maze['battle'],frame=dict(outcome=outcome,turn=4,units=[
                    dict(side='PLAYER',hp=0 if outcome=='LOSS' else 15),
                    dict(side='ENEMY',hp=0 if outcome=='WIN' else 33)]))
                result=labyrinth.settled(state,battle,roster,retired=retired)
                frozen=copy.deepcopy(result)
                display=labyrinth.view(result,roster)['run']
                assert result==frozen
                title=display['receipt']['title']
                assert title==('下一队出战' if next_team else {'WIN':'获得战利品','LOSS':'挑战未成功','DRAW':'达到回合上限','ABORTED':'已放弃本场'}[outcome])
                if next_team:assert display['remaining_hp']==33 and display['team_index']==1
                print(kind,outcome,'title',title,'shown',display['phase_label'],flush=True)
                if outcome=='LOSS' and not next_team:
                    print('advice',display['receipt']['lines'][-2],flush=True)
                if not args.check:continue
                assert display['phase_label']==display['resume']['label']==title
                assert '可以先去商店' not in str(display['receipt'])
                if outcome=='LOSS' and not next_team:
                    assert '下次远征' in str(display['receipt'])
                    saved=result['run']['receipt']['lines']
                    saved[-2]='本局仍有 1300 金币，可以先去商店或事件补充生命与护盾。'
                    restored=labyrinth.view(result,roster)['run']['receipt']['lines']
                    assert '下次远征' in restored[-2] and '可以先去商店' in saved[-2]
            print('PASS 7 receipt fixtures')
        finally:app.close()
if __name__=='__main__':main()
