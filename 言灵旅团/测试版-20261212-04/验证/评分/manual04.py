"""Check the real manual-v1 battle contract on a fresh disposable sample.
Use bundled Python: python.exe -B -X utf8 manual.py <path to game> full|scope|again
Do not use an existing profile or directory. No real player data enters this test.
"""
import os,sys,json,time,uuid
from pathlib import Path
from tempfile import TemporaryDirectory
root=Path(sys.argv[1]).resolve(strict=True)
mode=sys.argv[2]
assert mode in ('scope','full','again')
sys.path.insert(0,str(root/'Player/Backend'))
for key in ['YL_GAME_PYTHON','YL_ANKI_PYTHON']:os.environ[key]=str(root/'Runtime/Python/python.exe')
os.environ.update(YL_ANKI_PACKAGES=str(root/'Runtime/AnkiPackages'),
                  YL_CANDIDATE_DEMO_ONLY='1',
                  YL_CONTENT_PACK=str(root/json.loads((root/'unity-build.json').read_text())['content_pack']),
                  YL_CONTENT_HISTORY=str(root/'content-studio/releases'))
from launch import App
from study_adventure import handle
t0=time.monotonic()

def log(*args):print(f'{time.monotonic()-t0:.1f}s',*args,flush=True)
def play(d):
    app=App(d)
    key='CONTENT_STAGE_KILNWORK-DUEL.TARGET'
    def op(operation,**params):return handle(app,dict(op=operation,unity_view=True,**params))
    def status():return op('status')['session']
    def progress():
        detail=handle(app,dict(op='status'))['session']
        return len(detail['log']),len(detail['action_log'])
    def same(old,new):
        keys=['id','frame','action','hand','charge','last_rating_request','draw_issue']
        assert all(json.dumps(old.get(k),sort_keys=True)==json.dumps(new.get(k),sort_keys=True) for k in keys)
    def reopen(old):
        nonlocal app
        app.close();app=App(d)
        new=status()
        same(old,new)
        assert new['frame']['outcome']=='ONGOING' and not new.get('closed')
        return new
    def submit(s,rating=3):
        hand=s['hand']
        e=min((u for u in s['frame']['units'] if u['side']=='ENEMY' and u['hp']>0),key=lambda u:u['slot'])
        b=dict(battle=s['id'],token=hand[0]['token'],target=e['unit_id'],revision=s['frame']['revision'])
        b['request']=op('front',**b)['selected']['request']
        assert op('back',rating=0,**b)['back_display']
        new=op('rate',rating=rating,**b)['session']
        assert new['last_rating_request']==b['request']
        if len(hand)==1 and s['action']['required']<4:
            same(new,op('rate',rating=rating,**b)['session'])
        return new
    try:
        info=op('status')
        assert info['demo'] and not info['session']
        original=info['config']
        if mode in ('scope','again'):
            short=dict(original,decks=['旅团示例::山川'])
            op('config',cfg=short,counts_only=True)
        p=op('preflight')
        log('initial available',p['notes'],'first',p['first_group'])
        s=op('start',stage=key,request=uuid.uuid4().hex)['session']
        assert s['review_rules']=='manual-v1'
        first_card=s['hand'][0]['id']
        reviews=0
        for _ in range(350):
            f=s['frame']
            if f['outcome']!='ONGOING':break
            if s.get('timeline'):
                t=s['timeline']
                s=op('timelineStep',battle=s['id'],request=t['cast'],frame=t['duration'])['session']
                continue
            if any(s.get(k) for k in ('pending_action','pending_end','pending','overlay_exit','sentry_wait')):
                s=op('recover',battle=s['id'])['session'];continue
            if not s['hand']:break
            if mode=='again' and reviews==3:
                assert len(s['hand'])==1 and s['hand'][0]['id']==first_card
                log('same card returned by scheduler after an Again rating; restored original action')
            if mode=='again' and reviews>=4:break
            if not s['action']['ratings']:
                log('reviews',reviews,'turn',f['turn'],'deal',len(s['hand']),'required',s['action']['required'],'enemy hp',[u['hp'] for u in f['units'] if u['side']=='ENEMY'])
                assert s['action']['required']==len(s['hand'])
            s=submit(s,1 if mode=='again' and reviews==0 else 3);reviews+=1
            if mode=='again' and reviews==3:
                assert s.get('pending_action')
                s=reopen(s)
                log('reopened after third rating while first action pending')
        counts=progress()
        assert counts[0]==reviews
        log('actual ratings and actions',counts,'outcome',s['frame']['outcome'],'issue',s.get('draw_issue'))
        if mode=='again' and reviews>=4:
            assert counts==(4,2)
            log('PASS scheduler allowed follow-up, without changing date or profile')
            return
        if s['frame']['outcome']!='ONGOING':
            reward=op('settle',battle=s['id'])['session']['settlement']
            assert reward==op('settle',battle=s['id'])['session']['settlement']
            log('PASS terminal, duplicate settlement unchanged')
            return
        assert not s['hand'] and s.get('draw_issue')
        assert op('preflight',battle=s['id'])['notes']==0
        s=reopen(s)
        log('reopen: same id, frame, action, hand, charge, rating and hint')
        try:op('start',stage=key,request=uuid.uuid4().hex)
        except ValueError:pass
        else:raise AssertionError('active battle overwritten')
        resumed=op('recover',battle=s['id'])['session'];same(s,resumed)
        for _ in range(2):
            ref=op('refreshEmpty',battle=s['id'])
            assert ref['refresh_count']==0
            same(s,ref['session'])
        assert progress()==counts
        log('PASS repeated refresh no duplicate command or review')
        if mode in ('scope','again'):
            op('config',cfg=original,counts_only=True)
            free=op('preflight')['notes']
            pinned=op('preflight',battle=s['id'])
            ref=op('refreshEmpty',battle=s['id'])
            active=ref['session']
            log('wider deck: next battle',free,'saved battle',pinned['notes'],'dealt',len(active['hand']))
            log('pinned preflight',pinned['empty_reason'])
            log('saved battle',active['draw_issue'])
            assert free>0 and pinned['notes']==0 and not active['hand']
            assert pinned['decks']==short['decks'] and active['cfg']['decks']==short['decks']
            assert progress()==counts
            same(s,active)
            for message in [pinned['empty_reason'],active['draw_issue'],s['draw_issue']]:
                assert '可调整牌组或搜索条件后刷新' not in message, 'wrong advice for a pinned saved battle'
                assert '下一场' in message and '原范围' in message
            log('PASS saved scope unchanged, hints match actual behavior')
    finally:app.close()

if mode=="full":
    temp=Path.cwd()/"W16-fixture"; temp.mkdir(exist_ok=False); (temp/'sample-only.marker').write_text('manual04-full'); play(temp)
else:
    with TemporaryDirectory(dir=Path.cwd()) as tmp:play(Path(tmp))
