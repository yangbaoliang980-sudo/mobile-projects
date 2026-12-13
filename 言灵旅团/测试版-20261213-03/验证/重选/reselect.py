"""W59. Reopen the same native demo collection, with no changes to its queue or answers."""
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import collections, json, os, random, sqlite3, sys

game, packages, *other=sys.argv[1:]
game=Path(game).resolve(strict=True)
backend=Path(other[0]).resolve(strict=True) if other else game/'Player/Backend'
sys.path.insert(0,str(backend))
os.environ.update(YL_CANDIDATE_DEMO_ONLY='1',YL_GAME_PYTHON=sys.executable,
  YL_ANKI_PYTHON=sys.executable,YL_ANKI_PACKAGES=str(Path(packages).resolve(strict=True)),
  YL_CONTENT_PACK=str(game/json.loads((game/'unity-build.json').read_text())['content_pack']),
  YL_CONTENT_HISTORY=str(game/'content-studio/releases'))
import study_adventure as api
import card_duel as rules
from launch import App
if sys.platform=='linux':
    import types,fcntl
    sys.modules['msvcrt']=types.SimpleNamespace(locking=lambda fd,mode,n:fcntl.flock(fd,mode),
        LK_NBLCK=fcntl.LOCK_EX|fcntl.LOCK_NB,LK_UNLCK=fcntl.LOCK_UN)

def test(root):
    orders=root/'card-duel'
    db=root/'study-adventure/demo/collection.anki2'
    def rows():
        with closing(sqlite3.connect(db.resolve(strict=True).as_uri()+'?mode=ro',uri=True)) as c:
            return c.execute('SELECT id,cid,ease FROM revlog WHERE ease>0 ORDER BY id').fetchall()
    app=App(root)
    def send(action,**body):
        return api.handle(app,dict(op='cardDuel',unity_view=True,action=action,**body))
    def reopen():
        nonlocal app
        app.close()
        app=App(root)
        return send('open')
    def rejected(action,**body):
        old=(orders/'state.json').read_bytes()
        try:send(action,**body)
        except ValueError:
            assert old==(orders/'state.json').read_bytes()
            return
        raise AssertionError('stale command accepted')
    answers={}
    calls=collections.Counter()
    def worker(app,name,python,script,req,env):
        value=original(app,name,python,script,req,env)
        if name=='native_worker':
            assert req['demo'] is True
            calls[req['op']]+=1
            if req['op']=='rate':
                proof=Path(req['proof'])
                assert proof.parent.resolve()==orders.resolve()
                assert calls['rate']==1
                proof.unlink()   # Only lose the JSON response. Preserve the durable intent and live review.
                raise InterruptedError('lost reply')
        return value
    original=api.reused_worker
    try:
        with patch.object(rules,'RNG',random.Random(6)),patch.object(api,'reused_worker',worker):
            begin=send('prepare',deck='逐潮突进',opponent='星墨研社')['match']
            board=send('opening',indices=[],revision=begin['revision'])['match']
            player=board['sides']['player']
            assert board['phase']=='battle' and player['hand'][2:4]==['dart','dart'] and player['pp']==1
            print('seed 6, revision',board['revision'],'PP',player['pp'],'same key in slots 2, 3')
            ids=set()
            def play(slot):
                result=send('play',index=slot,target='leader',revision=board['revision'])
                assert result['match']==board
                item=result['purchase']
                assert item['face'] is None and item['rating'] is None
                assert item['id'] not in ids
                ids.add(item['id'])
                card=item['card']
                answers.setdefault(card['id'],len(answers)+1)
                print('order',len(ids),'slot',slot,'word',answers[card['id']],card['summary'],flush=True)
                return item['id'],(card['id'],card['token'],card['note_id'],card['front_display'])
            target=None
            for k in range(4):
                key,word=play(2)
                if k==0:target=word
                assert word==target,'same hand slot changed native word'
                if k==0:
                    assert send('flip',request=key)['purchase']['face']
                elif k==1:
                    assert send('flip',request=key,swipe=1)['purchase']['face']
                    undo=send('undoFlip',request=key)['purchase']
                    assert undo['id']!=key and not undo['face'] and 'swipe' not in undo
                assert send('cancel',request=key)['match']==board
                rejected('rate',request=key,rating=1)
                assert rows()==[]
                if k==1:
                    alt,altword=play(3)
                    send('cancel',request=alt)
                    assert reopen()['match']==board
                    alt2,newword=play(3)
                    assert altword==newword
                    send('cancel',request=alt2)
            current,word=play(2)
            assert word==target and rows()==[]
            rejected('cancel',request=key)
            rejected('flip',request=key)
            rejected('rate',request=key,rating=3)
            print('PASS flip/undo/front cancel, duplicate slots, restart, stale requests, PP stable, revlog 0')
            assert send('flip',request=current)['purchase']['face']
            try:send('rate',request=current,rating=1)
            except InterruptedError:pass
            else:raise AssertionError('interruption not exercised')
            rejected('cancel',request=current)
            result=reopen()
            assert len(rows())==1
            assert 'purchase' not in result
            check=result['studyCommit']
            turn=result['match']
            assert check['request']==current and check['cardId']==word[0] and check['rating']==1
            assert turn['sides']['player']['pp']==0 and turn['revision']==board['revision']+1
            assert turn['sides']['ai']['hp']<board['sides']['ai']['hp']
            for repeat in range(3):
                again=send('rate',request=current,rating=1)
                assert again['studyCommit']==check and again['match']==turn
            rejected('rate',request=current,rating=3)
            rejected('cancel',request=current)
            assert calls['rate']==calls['check']==1
            review=[check['reviewId'],word[0],1]
            assert rows()==[tuple(review)]
            assert json.loads((orders/(current+'.json')).read_bytes())['review']==review
            assert json.loads((orders/(current+'.intent')).read_bytes())==review
            print('PASS interrupted Again, pending cancel refused, reopen PP 1 -> 0, enemy HP',
                  board['sides']['ai']['hp'],'->',turn['sides']['ai']['hp'])
            print('PASS 3 replays, 1 grade, 1 native check, 1 exact review = proof = intent')
    finally:app.close()

with TemporaryDirectory() as directory:
    test(Path(directory).resolve()/'app')
