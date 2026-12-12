"""Read-only projection tests. Run with python -B test_turn_hints.py <Player/Backend>."""
import sys, unittest, random
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(sys.argv.pop(1)).resolve(strict=True)))
import card_duel as game
import card_duel_study as study
from content_runtime import atomic_json

class Hints(unittest.TestCase):
    def setUp(self):
        self.state = study.initial()
        self.m = game.new_match('林灯守线', game.PRESETS['林灯守线'], 0)
        self.state['match'] = self.m
        self.m.update(first='ai',phase='battle',turn=1,revision=1,seconds=60)
        self.p = self.m['sides']['player']
        self.a = self.m['sides']['ai']
        self.p.update(turns=1, pp=1, max_pp=1, hand=['bulwark', 'duel_1_33', 'watchtower', 'duel_1_36'])

    def view(self, missing=False):
        with TemporaryDirectory() as tmp:
            path=Path(tmp)/'card-duel/state.json'
            atomic_json(path,self.state)
            snapshot=path.read_bytes()
            def observe(flags):
                request=dict(op='cardDuel',action='open',**flags)
                if missing:
                    request.update(action='play',index=0,target=None,revision=1)
                def native(op,**kw):
                    self.assertTrue(missing)
                    self.assertEqual(op,'duelPool')
                    return {}
                return study.dispatch(Path(tmp),request,native,{},dict(demo=True,file='demo'),[])
            legacy=observe({})
            v=observe(dict(tacticsV1=True))
            self.assertEqual(snapshot,path.read_bytes())
            self.assertEqual(legacy,{k:r for k,r in v.items() if k not in {'turnAdvice','turnCounts','openingCurve'}})
        if 'turnAdvice' in v:
            self.assertLessEqual(len(v['turnAdvice']),14)
            self.assertNotIn('\n', v['turnAdvice'])
        return v

    def check(self, cards, attackers, cue):
        v = self.view()
        self.assertEqual(v.get('turnCounts'),f'可出 {cards} 张   可攻 {attackers} 人')
        self.assertIn(cue,v['turnAdvice'])

    def test_explicit_version_flag(self):
        with TemporaryDirectory() as tmp:
            path=Path(tmp)/'card-duel/state.json'
            atomic_json(path,self.state)
            def send(extra):
                return study.dispatch(Path(tmp),dict(op='cardDuel',action='open',**extra),None,{},dict(demo=True),[])
            original=send({})
            for flag in (False,None,0,1,'true',{}):
                self.assertEqual(original,send(dict(tacticsV1=flag)))
            fresh=send(dict(tacticsV1=True))
            self.assertEqual(set(fresh)-set(original),{'turnCounts','turnAdvice'})
            self.assertEqual(fresh,dict(original,turnAdvice='加1PP多出 1 张可选',turnCounts='可出 1 张   可攻 0 人'))

    def test_first_and_second_empty_board(self):
        self.m['phase']='opening'
        self.assertEqual(self.view().get('openingCurve'), [1,0,2,0])
        self.m['first']='player'
        self.assertEqual(self.view().get('openingCurve'), [1,0,0,0])

    def test_mulligan_keep_once(self):
        for first in ['player','ai']:
            with patch.object(game,'RNG',random.Random(20261212)):
                m = game.new_match('林灯守线', game.PRESETS['林灯守线'],0)
                m['first']=first
                self.state['match']=m
                hand = m['sides']['player']['hand']
                keep = hand[2]
                self.assertEqual(len(self.view().get('openingCurve',())),4)
                game.confirm_opening(m, [0,1,3])
                self.assertEqual(hand[2],keep)
                self.assertNotIn('openingCurve',self.view())

    def test_no_hidden_information(self):
        self.m['phase']='opening'
        curve=self.view().get('openingCurve')
        self.assertIsNotNone(curve)
        self.a['hand']=['hidden']*4
        self.a['deck']=['hidden']*36
        self.p['deck']=['hidden']*36
        self.assertEqual(self.view()['openingCurve'],curve)
        self.m['phase']='battle'
        self.check(1,0,'多出 1 张')

    def test_all_preset_openings(self):
        for first in ('ai','player'):
            self.m['first']=first
            self.m['phase']='opening'
            for cards in game.PRESETS.values():
                for i in range(0,len(cards),4):
                    self.p['hand']=list(cards[i:i+4])
                    expected=[]
                    for key in self.p['hand']:
                        self.p['pp']=1
                        low=game.play_options(self.m,'player',key)
                        self.p['pp']=2
                        high=game.play_options(self.m,'player',key)
                        expected.append(1 if low else 2 if first=='ai' and high else 0)
                    self.p['pp']=0
                    self.assertEqual(self.view().get('openingCurve'),expected)

    def test_bonus_cancel_repeats(self):
        self.check(1,0,'多出 1 张')
        self.p['hand'].append('watchtower')
        self.check(1,0,'多出 2 张')
        game.bonus_pp(self.m,'player')
        self.check(3,0,'收回')
        game.cancel_bonus(self.m,'player')
        self.check(1,0,'多出 2 张')

    def test_evolution_turns_and_guard_priority(self):
        actor=game.summon(self.m,'player','lantern')
        self.p.update(hand=[],turns=4)
        self.check(0,0,'可进化')
        self.p['turns']=6
        self.check(0,0,'可超进化')
        self.p['evolved_this_turn']=True
        self.check(0,0,'结束回合')
        self.p['evolved_this_turn']=False
        actor.update(ready=True,fresh=False)
        game.summon(self.m,'ai','bulwark')
        self.check(0,1,'护卫')
        self.a['board'].clear()
        self.check(0,1,'可超进化')
        self.m['first']='player'
        self.check(0,1,'可进化')
        self.p['turns']=4
        self.check(0,1,'可攻击')

    def test_board_limit_and_empty_target(self):
        for _ in range(game.BOARD_LIMIT):
            game.summon(self.m,'player','lantern')
        self.p['hand']=['bulwark','watchtower']
        self.p['board'][0]['ready']=True
        self.check(0,0,'结束回合')
        self.p['hand'].append('duel_1_33')
        self.check(1,0,'')
        self.assertNotIn('多出',self.view()['turnAdvice'])

    def test_no_available_review(self):
        v=self.view(True)
        self.assertEqual(v.get('turnCounts'),'可出 0 张   可攻 0 人')
        self.assertIn('词卡',v['turnAdvice'])

    def test_legacy_and_inactive(self):
        for rule,phase in ((3,'battle'),(3,'opening'),(4,'result'),(4,'opponent')):
            self.m.update(rules=rule,phase=phase)
            self.assertTrue({'openingCurve','turnCounts','turnAdvice'}.isdisjoint(self.view()))

    def test_undo_and_cancel(self):
        with TemporaryDirectory() as directory:
            d=Path(directory)
            atomic_json(d/'card-duel/state.json',self.state)
            def native(op,**kwargs):
                if op=='duelPool':return dict(card=dict(id=123,token='demo',summary='例'),scope='b'*64)
                if op=='back':return dict(back_display='例')
                raise AssertionError(op)
            def send(action,**kwargs):
                legacy = study.dispatch(d,dict(action='open'),native,{},dict(demo=True,file='demo'),[])
                self.assertTrue({'openingCurve','turnCounts','turnAdvice'}.isdisjoint(legacy))
                return study.dispatch(d,dict(op='cardDuel',action=action,tacticsV1=True,**kwargs),native,{},dict(demo=True,file='demo'),[])
            initial=send('open')
            self.assertIn('turnCounts',initial)
            play=send('play',revision=1,index=0,target=None)
            request=play['purchase']['id']
            flip=send('flip',request=request,swipe=1)
            undo=send('undoFlip',request=request)
            for v in (play,flip,undo):
                self.assertTrue({'turnCounts','turnAdvice'}.isdisjoint(v))
            self.assertEqual(send('cancel',request=request),initial)

if __name__=='__main__':
    unittest.main(verbosity=2)
