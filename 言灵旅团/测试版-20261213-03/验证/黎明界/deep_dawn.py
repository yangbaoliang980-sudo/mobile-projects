"""Windows test build only. Run Runtime/Python/python.exe -B -X utf8 deep_dawn.py GAME_DIR rush|guard [2|3|10|prepare].
Optional guard prepare runs the route to formation and leaves a fresh sample Save in an empty scratch folder.
Only optional difficulty creates a synthetic difficulty-unlock fixture inside the temporary profile.
No player profiles, fixed demo map, no artificial victory, bonus, clock or scheduler changes.
"""
import sys,os,json,random
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4
base=Path(sys.argv[1]).resolve(strict=True)
strategy=sys.argv[2]
difficulty=int(sys.argv[3]) if sys.argv[3:] and sys.argv[3].isdigit() else 1
prepare=sys.argv[3:]==['prepare'] and strategy=='guard'
backend=base/'Player/Backend'
sys.path.insert(0,str(backend))
os.environ.update(YL_CANDIDATE_DEMO_ONLY='1',YL_PAGE_STUDIO_SEED='20261213',
                  YL_GAME_PYTHON=str(base/'Runtime/Python/python.exe'),
                  YL_ANKI_PYTHON=str(base/'Runtime/Python/python.exe'),
                  YL_ANKI_PACKAGES=str(base/'Runtime/AnkiPackages'),
                  YL_CONTENT_PACK=str(base/json.loads((base/'unity-build.json').read_text())['content_pack']),
                  YL_CONTENT_HISTORY=str(base/'content-studio/releases'))
if os.name!="nt":
    packages=Path(os.environ["DAWN_ANKI_PACKAGES"]).resolve(strict=True)
    os.environ.update(YL_GAME_PYTHON=sys.executable,YL_ANKI_PYTHON=sys.executable,YL_ANKI_PACKAGES=str(packages))
from launch import App
from study_adventure import handle
if os.name!="nt":
    import fcntl,types
    sys.modules["msvcrt"]=types.SimpleNamespace(locking=lambda fd,mode,n:fcntl.flock(fd,mode),LK_NBLCK=fcntl.LOCK_EX|fcntl.LOCK_NB,LK_UNLCK=fcntl.LOCK_UN)
def log(*args):print(*args,flush=True)

def play(d):
    app=App(d)
    def op(name,**data):return handle(app,dict(unity_view=True,op=name,**data))
    def status():return op('labyrinth',action='status')
    maze=status()
    assert maze['environment']['demo']
    log(strategy,json.loads((backend/'backend-manifest.json').read_text()).get('release'))
    def step(name,**args):
        nonlocal maze
        req=dict(action=name,revision=maze['revision'],request=uuid4().hex,**args)
        maze=op('labyrinth',**req)
        if prepare:return
        duplicate=op('labyrinth',**req)
        for key in ('run','revision','tickets','score','coins','shards','inventory'):assert json.dumps(maze[key],sort_keys=True)==json.dumps(duplicate[key],sort_keys=True),key
    try:
        if not prepare:log('学卡池',op('preflight')['notes'])
        if difficulty>1:
            import sqlite3,labyrinth
            from contextlib import closing
            assert maze['run'] is None and not maze['history'] and maze['revision']==0
            log('隔离边界夹具，仅把空白远征难度开放到指定等级。初始角色无装备，不变更评分或战果。')
            with closing(sqlite3.connect(d/'study-adventure/session.sqlite')) as db,db:
                demo=dict(labyrinth.fresh(),difficulty_unlocked=difficulty)
                db.execute("insert or replace into items(k,v) values(?,?)",(labyrinth.KEY,json.dumps(demo)))
            maze=status()
        step('depart',guild='gourmet',difficulty=difficulty,practice=False)
        assert strategy in ('guard','rush')
        log('种子',maze['run']['seed'],'护照',maze['tickets'])
        assert maze['tickets']==98
        actors=maze['run']['initial_allowed'][1:4]
        log('首发',[maze['character_profiles'][c]['role'] for c in actors])
        step('initial',members=actors)
        def blocked(action,**args):
            rev=maze['revision']
            try:step(action,**args)
            except ValueError as e:
                assert status()['revision']==rev
                log('拦截',action,str(e));return
            raise AssertionError(action)
        total=0
        def fight(kind,r):
            nonlocal maze,total
            team=r['members'][:5]
            args=dict(labyrinth=r['id'],labyrinth_revision=maze['revision'],request=uuid4().hex,teams=[team,[],[]])
            random.seed(20261213)
            s=op('start',**args)['session']
            assert s['review_rules']=='manual-v1'
            def hp(side):
                return [u['hp'] for u in s['frame']['units'] if u['side']==side]
            log('战斗',kind,'我方',hp('PLAYER'),'敌方',hp('ENEMY'),'起手',len(s['hand']))
            n=0; ub=0; submitted=set(); last_rev=None
            for _ in range(700):
                f=s['frame']; params=dict(battle=s['id'])
                if s.get('timeline'):
                    t=s['timeline']
                    s=op('timelineStep',**params,request=t['cast'],frame=t['duration'])['session'];continue
                if f['outcome']!='ONGOING':break
                if any(s.get(k) for k in ('pending_action','pending_end','pending','overlay_exit','sentry_wait')) or any(v['state']=='queued' for v in s.get('ub_requests',())):
                    s=op('recover',**params)['session'];continue
                if last_rev!=f['revision']:
                    last_rev=f['revision']
                    log('回合',f['turn'],'已评',n,'敌方',hp('ENEMY'),'能量',list(s['charge'].values()))
                willing=[a for a,v in s['charge'].items() if v>=10 and a not in submitted and any(u['unit_id']==a and u['hp']>0 for u in f['units'])]
                if willing and (s.get('action') or {}).get('kind')=='normal':
                    actor=willing[0];submitted.add(actor)
                    req=dict(**params,actor=actor,request=uuid4().hex)
                    s=op('ub',**req)['session']
                    assert op('ub',**req)['session']['ub_requests']==s['ub_requests']
                    continue
                if not s['hand']:
                    assert s.get('draw_issue')
                    log('缺卡停留',s['draw_issue']);break
                e=min((u for u in f['units'] if u['side']=='ENEMY' and u['hp']>0),key=lambda u:u['slot'])
                req=dict(**params,revision=f['revision'],token=s['hand'][0]['token'],target=e['unit_id'])
                if n==0:
                    sel=op('front',**req)['selected']; assert not op('cancel',request=sel['request'],**params)['session'].get('selected')
                req['request']=op('front',**req)['selected']['request']
                assert op('back',rating=0,**req)['back_display']
                rating=1 if n==0 else 3
                ub+=int(s['action']['kind']=='ub')
                s=op('rate',rating=rating,**req)['session']
                assert s['last_rating_request']==req['request']
                if n==0:
                    assert op('rate',rating=rating,**req)['session']['last_rating_request']==req['request']
                n+=1
            detail=handle(app,dict(op='status'))['session']
            assert len(detail['log'])==n
            rows=[i['review']['review'] for i in detail['log']]
            assert len({x[0] for x in rows})==n and rows[0][2]==1 and all(row[2]==3 for row in rows[1:])
            audit=op('audit',id=s['id'])
            assert len(audit)==n and set(audit.values())=={'已核对'},str(len(audit))
            actions=[a['action'] for a in detail['action_log']]
            counts={k:sum(a['kind']==k for a in actions) for k in ('normal','ub')}
            total+=n
            log('战果',s['frame']['outcome'],'第',s['frame']['turn'],'回合','我方',hp('PLAYER'),'敌方',hp('ENEMY'),'实际评分',n,'含UB评分',ub,'行动',counts)
            if s.get('single_strike'):assert counts['normal']==n and not ub
            if s['frame']['outcome']=='ONGOING':
                maze=status()
                assert maze['run']['phase']=='battle' and s.get('draw_issue')
                return False
            old=op('settle',battle=s['id'])['session']['settlement']
            assert old==op('settle',battle=s['id'])['session']['settlement']
            maze=status()
            assert maze['run']['review_count']==total
            log('结算',maze['run']['receipt']['lines'][:3])
            return s['frame']['outcome']=='WIN'
        for i in range(160):
            r=maze['run']
            if not r:break
            phase=r['phase'];kind=r['resume']['node_kind']
            if phase=='map':
                options=[n for n in r['areas'][r['area']] if n['id'] in r['available']]
                preferred=['sign','event','shop','normal','extreme','hell','relic','boss'] if strategy=='guard' else ['shop','event','sign','normal','extreme','hell','relic','boss']
                n=min(options,key=lambda x:preferred.index(x['kind']))
                log('节点',n['id'],n['kind'],'余额',r['money'],'队员',len(r['members']))
                if not r['visited']:blocked('node',choice='2:5:0')
                step('node',choice=n['id'])
            elif phase=='encounter':
                if kind=='boss':blocked('pass')
                if kind=='boss' or (strategy=='rush' and not r['visited']):step('formation')
                else:step('pass')
            elif phase=='formation':
                if prepare:
                    assert kind=='boss'
                    log('到达首领编队。尚未开始学习战斗。');return
                if not fight(kind,r):break
            elif phase in ('join','receipt','area','collection','score','chests','summary'):
                if phase=='receipt' and r['receipt']['title']!='出发奖励':log(r['receipt']['title'],r['receipt']['lines'][:2])
                step('next',skip_join=True)
            elif phase in ('event','sign'):
                choice='0' if strategy=='guard' or r.get('event_variant') in ('tablet','arena') else ('2' if phase=='sign' else '1')
                step(phase,choice=choice)
            elif phase=='shop':
                goods=[x for x in r['stock'] if not x['sold'] and r['money']>=x['price'] and x.get('relic')]
                if goods:
                    def power(x):return x.get('normal',0)+x.get('attack',0)+x.get('hp',0)+x.get('shield',0)
                    best=max(goods,key=lambda x:power(maze['relic_catalog'][x['relic']]))
                    if power(maze['relic_catalog'][best['relic']]):step('buy',choice=best['id']);continue
                step('exit_shop')
            elif phase=='relic':
                priorities=['red_blade','gauntlet','war_crown','fist','war_banner','citadel','ring','robe','venom_crown']
                pick=min(r['choices'],key=lambda x:priorities.index(x) if x in priorities else 100)
                step('relic',choice=pick)
            elif phase=='recruit':step('recruit',choice=r['choices'][0])
            else:raise AssertionError(phase)
        app.close();app=App(d);check=status()
        assert check['run']==maze['run'] and check['revision']==maze['revision']
        assert check['tickets']==98
        log('重开一致','总评分',total,'积分',check['score'],'金币',check['coins'],'碎片',check['shards'],'开放难度',check['difficulty_unlocked'])
        if check['run'] is None:
            h=check['history'][0]
            assert h['wins']['boss']==1 and check['difficulty_unlocked']==min(10,difficulty+1)
            log('远征完成','路径',len(h['route']),'胜场',h['wins'],'遗物',h['relic_names'],'宝箱',h['chests'])
            for item in check['objectives']:
                if item['ready']:step('claim_objective',choice=item['id'])
            if maze['shards']>=500:step('alpha',choice='vitality')
            log('领取任务后','金币',maze['coins'],'碎片',maze['shards'],'强化',maze['alpha'])
        else:
            r=check['run']
            log('止于',r['phase_label'],'结算标题',(r.get('receipt') or {}).get('title') if r['phase']=='receipt' else '无')
            if r['phase']=='battle':
                resumed=handle(app,dict(op='status'))['session']
                assert len(resumed['log'])==total and resumed['frame']['outcome']=='ONGOING' and resumed.get('draw_issue')
                log('缺卡重开评分数及停留状态一致')
    finally:app.close()
if prepare:
    fresh=Path.cwd()/'Save'
    fresh.mkdir(exist_ok=False)
    play(fresh)
else:
    with TemporaryDirectory(dir=Path.cwd()) as tmp:play(Path(tmp))
