"""W59 queue-boundary checks. Only the isolated, auto-created sample is used."""
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch
import os, sys, time

backend=Path(sys.argv[1]).resolve(strict=True)
sys.path.insert(0,str(backend))
os.environ.update(YL_CANDIDATE_DEMO_ONLY='1',YL_ANKI_PACKAGES=str(Path(sys.argv[2]).resolve(strict=True)))
import study_adventure as api
import card_duel as game
import card_duel_study as study
from anki_probe import study_queue as queue
from content_runtime import read

def exercise(root):
    source=dict(demo=True,file=str(root/'demo/collection.anki2'))
    cfg=dict(api.DEFAULT,sample_hand=False,due_only=True)
    def fetch(config=cfg,**kwargs):
        return queue.main(dict(source,op='duelPool',cfg=config,**kwargs))
    sample=fetch()
    card=sample['card']
    preferred=dict(prefer_card=card['id'],prefer_token=card['token'])
    picks=[]
    def choice(eligible):
        picks.append(True)
        return next(pair for pair in eligible if pair[1]!=card['id'])
    # Only instrument the adapter's fallback selection. Anki builds each real queue.
    mock=SimpleNamespace(SystemRandom=lambda:SimpleNamespace(choice=choice))
    with patch.object(queue,'random',mock):
        assert fetch(**preferred)==sample and not picks
        assert fetch(excluded_notes=[card['note_id']],**preferred)['card']['id']!=card['id']
        assert len(picks)==1
        assert fetch(**dict(preferred,prefer_token='old'))['card']['id']!=card['id']
        assert len(picks)==2
        assert fetch(config=dict(cfg,battle_search='cid:'+str(card['id'])),**preferred)==sample
        assert fetch(config=dict(cfg,battle_search='cid:'+str(card['id'])),excluded_notes=[card['note_id']],
                     **preferred)==dict(scope=sample['scope'])
        assert fetch(config=dict(cfg,decks=['missing']),**preferred)==dict(scope=sample['scope'])
        assert len(picks)==2
    print('PASS current queue, stale token, reserved note, single matching card, empty queue, changed deck')
    # Check only the published hint inputs. No real clock or collection metadata is changed.
    order=dict(revision=8,index=2,key='dart',source=source,config=cfg,card=card)
    match=dict(revision=8,rules=game.HAND_RULES)
    study._remember_cancel(match,order)
    def hint(index=2,key='dart',src=source,settings=cfg):
        return study._reselect(match,index,key,src,settings)
    assert hint()==preferred
    assert hint(index=3)==hint(key='other')==hint(src=dict(source,demo=False))==hint(settings={})=={}
    match['word_hints']['2']['at']=time.time()-91
    assert hint()=={}
    match['word_hints']['2']['at']=time.time()+60
    assert hint()=={}
    print('PASS distinct slot, key, source and config, expired or future-dated hint ignored')
    # Repeat through the command boundary using a record-only selection adapter.
    history=[]
    def select(op,**params):
        history.append(params)
        assert op=='duelPool'
        return sample
    def call(action,**kwargs):
        return study.dispatch(root,dict(action=action,**kwargs),select,cfg,source,[])
    import random
    with patch.object(game,'RNG',random.Random(6)):
        call('prepare',deck='逐潮突进',opponent='星墨研社')
        rev=call('opening',indices=[],revision=0)['match']['revision']
        def select_and_cancel():
            view=call('play',index=2,target='leader',revision=rev)
            key=view['purchase']['id']
            assert 'word_hints' not in view['match']
            assert 'word_hints' not in call('cancel',request=key)['match']
        select_and_cancel()
        assert 'prefer_card' not in history[-1]
        call('clock',revision=rev,clock=27)
        select_and_cancel()
        assert history[-1]['prefer_card']==card['id']
        assert call('play',index=2,target='leader',revision=rev,clock=0)['turnExpired']
        assert len(history)==2
        assert 'word_hints' not in read(root/'card-duel/state.json')['match']
        call('forfeit',revision=rev+1)
        call('prepare',deck='逐潮突进',opponent='星墨研社')
        assert 'word_hints' not in read(root/'card-duel/state.json')['match']
    print('PASS private hint, clock 27s, timeout invalidates without drawing, forfeit and rematch')

with TemporaryDirectory() as directory:
    exercise(Path(directory).resolve())
