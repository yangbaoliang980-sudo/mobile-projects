"""Only constructs a fresh, forced demo. Never consumes a user's Save.
DAWN_ANKI_PACKAGES=/path/to/linux/anki python -B native_03.py WINDOWS_ROOT
"""
from pressure_routes import *
from study_adventure import handle
from uuid import uuid4
import random,study_adventure
if args.candidate:raise ValueError('Run with an assembled backend, not an import overlay.')
os.environ['YL_PAGE_STUDIO_SEED']='20261213'
if os.name=='nt':
    p=game/'Runtime/Python/python.exe'
    os.environ.update(YL_GAME_PYTHON=str(p),YL_ANKI_PYTHON=str(p),YL_ANKI_PACKAGES=str(game/'Runtime/AnkiPackages'))
else:
    import fcntl,types
    packages=Path(os.environ['DAWN_ANKI_PACKAGES']).resolve(strict=True)
    os.environ.update(YL_GAME_PYTHON=sys.executable,YL_ANKI_PYTHON=sys.executable,YL_ANKI_PACKAGES=str(packages))
    sys.modules['msvcrt']=types.SimpleNamespace(locking=lambda fd,mode,n:fcntl.flock(fd,mode),LK_NBLCK=fcntl.LOCK_EX|fcntl.LOCK_NB,LK_UNLCK=fcntl.LOCK_UN)
def log(*a):print(*a,flush=True)

def run(d):
    app=App(d)
    def op(name,**k):return handle(app,dict(unity_view=True,op=name,**k))
    def check(dbname,sql):
        with closing(sqlite3.connect((d/'study-adventure'/dbname).as_uri()+'?mode=ro',uri=True)) as db:
            return db.execute(sql).fetchall()
    try:
        assert op('status')['demo']
        assert not op('status')['session']
        prepare_build(app,5,4,3,5,5)
        assert op('preflight')['first_group']==1
        ids=starters(5)
        state=labyrinth.dispatch(dict(labyrinth.fresh(),difficulty_unlocked=10),
                                  dict(action='depart',practice=True,revision=0,request='boss.native',guild='gourmet',difficulty=10),
                                  app.eco.roster(),None)
        maze=state['run']
        node=next(n['id'] for n in maze['areas'][2] if n['kind']=='boss')
        maze.update(phase='formation',members=ids,area=2,node=node)
        maze['relics']+=list(CRIT)
        with closing(sqlite3.connect(d/'study-adventure/session.sqlite')) as db,db:
            db.execute("insert or replace into items(k,v) values(?,?)",(labyrinth.KEY,json.dumps(state)))
        random.seed(20261213)
        s=op('start',labyrinth=maze['id'],labyrinth_revision=state['revision'],teams=[ids,[],[]],request=uuid4().hex)['session']
        def party_hp(side):return [u['hp'] for u in s['frame']['units'] if u['side']==side]
        def full():return handle(app,dict(op='status'))['session']
        def native():
            # Let the native worker close its connection before the independent read.
            if getattr(app,'native_worker',None):
                app.native_worker.close()
                app.native_worker=None
            return check('demo/collection.anki2','select id,cid,ease from revlog where ease>0 order by id')
        log('D10 crack initial' if args.cases=='counterplay' else 'D10 ready initial',party_hp('PLAYER'),party_hp('ENEMY'),'seed',full()['admission']['seed'])
        log([r['note'] for r in s['frame']['enemy_traits'] if r['tag']=='逆鳞'])
        assert s['single_strike']
        n=0;ub=0;restarted=False
        for _ in range(500):
            f=s['frame'];params=dict(battle=s['id'])
            if s.get('timeline'):
                t=s['timeline']
                s=op('timelineStep',**params,request=t['cast'],frame=t['duration'])['session'];continue
            if f['outcome']!='ONGOING' and not s.get('overlay_exit'):break
            if any(s.get(k) for k in ('pending_action','pending_end','pending','overlay_exit','sentry_wait')) or any(v['state']=='queued' for v in s.get('ub_requests',())):
                if s.get('overlay_exit'):
                    assert len(native())==n
                    log('UB',ub,'turn',f['turn'],'hp',party_hp('PLAYER'),'enemy',party_hp('ENEMY'),'native rows',n)
                    if not restarted:
                        before=copy.deepcopy(f)
                        app.close();app=App(d)
                        s=op('status')['session']
                        assert s.get('overlay_exit') and s['frame']==before
                        log('reopened after first UB, same frame')
                        restarted=True
                s=op('recover',**params)['session'];continue
            willing=[u for u in sorted(f['units'],key=lambda u:u['slot']) if u['side']=='PLAYER' and u['hp'] and s['charge'][u['unit_id']]>=10]
            if args.cases=='counterplay' and not f['boss_pressure']['fracture_bonus']:
                willing=[]
            if willing and s['action']['kind']=='normal':
                actor=willing[0]['unit_id']
                req=dict(**params,actor=actor,request=uuid4().hex)
                s=op('ub',**req)['session']
                assert op('ub',**req)['session']['ub_requests']==s['ub_requests']
                ub+=1
                continue
            assert s['action']['kind']=='normal' and len(s['hand'])==1
            req=dict(**params,revision=f['revision'],token=s['hand'][0]['token'],target='enemy1')
            req['request']=op('front',**req)['selected']['request']
            assert op('back',rating=0,**req)['back_display']
            rating=1 if n==0 else 3
            s=op('rate',rating=rating,**req)['session']
            assert s['last_rating_request']==req['request']
            if n==0:assert op('rate',rating=rating,**req)['session']['last_rating_request']==req['request']
            n+=1
        detail=full()
        assert s['frame']['outcome']=='WIN'
        rows=[tuple(i['review']['review']) for i in detail['log']]
        assert rows==native() and len(rows)==len(set(rows))==n and rows[0][2]==1 and all(r[2]==3 for r in rows[1:])
        audit=op('audit',id=s['id'])
        assert len(audit)==n and set(audit.values())=={'已核对'}
        actions=detail['action_log']
        assert sum(a['action']['kind']=='ub' for a in actions)==ub and len(actions)==ub+n
        assert all(len(a['action']['ratings'])==int(a['action']['kind']=='normal') for a in actions)
        hits=[ev['data'] for a in actions if a['action']['kind']=='ub' for ev in a['events']
              if ev['event_type']=='DAMAGE_APPLIED' and ev['data']['source_unit_id']=='enemy1']
        log('reaction raw after def, absorbed, lost',[(h['raw'],h['absorbed'],h['hp_loss']) for h in hits])
        # The fifth UB starts on turn 4 after END_TURN, outside the second fracture.
        if args.cases=='counterplay':
            assert not hits and sum(party_hp('PLAYER'))==10207 and n==17 and ub==4
        elif args.check:assert len(hits)==4 and party_hp('PLAYER')[0]<2032 and n==18 and ub==5
        else:assert not hits
        old=op('settle',battle=s['id'])['session']['settlement']
        assert old==op('settle',battle=s['id'])['session']['settlement']
        assert op('labyrinth',action='status')['run']['review_count']==n
        log('PASS',s['frame']['outcome'],'turn',s['frame']['turn'],'team HP',sum(party_hp('PLAYER')),'native log and receipts',n,'cardless UB',ub,'settlement stable')
    finally:app.close()
with TemporaryDirectory() as root:run(Path(root)/'demo')
