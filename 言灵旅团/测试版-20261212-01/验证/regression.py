"""Run against a supplied Windows backend with no personal saves."""
import sys
import unittest
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(sys.argv.pop(1)).resolve(strict=True)))
import card_duel as game
from card_duel_study import dispatch


class Duel(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def send(self, action, **kwargs):
        def no_native(*args, **kw):
            raise AssertionError("Unexpected review access")
        return dispatch(self.root, dict(action=action, **kwargs), no_native, {},
                        dict(file="demo", demo=True), [])

    def prepare(self):
        return self.send('prepare', deck='林灯守线')['match']

    def test_stale_leave(self):
        opening = self.prepare()
        playing = self.send('opening', indices=[], revision=opening['revision'])
        snapshot = (self.root / 'card-duel/state.json').read_bytes()
        with self.assertRaises(ValueError):
            self.send('leave', revision=opening['revision'])
        self.assertEqual(snapshot, (self.root / 'card-duel/state.json').read_bytes())
        self.assertEqual(self.send('open')['match'], playing['match'])
        self.assertEqual(self.send('open')['losses'], 0)

    def test_valid_leave(self):
        opening = self.prepare()
        self.assertIsNone(self.send('leave', revision=opening['revision']).get('match'))
        opening = self.prepare()
        playing = self.send('opening', indices=[], revision=opening['revision'])
        result = self.send('forfeit', revision=playing['match']['revision'])
        self.assertEqual(result['losses'], 1)
        self.assertEqual(self.send('leave', revision=result['match']['revision'])['losses'], 1)

    def preview(self, count, board=0, fallen=('bulwark','ford'), legacy=False):
        m = game.new_match('林灯守线',game.PRESETS['林灯守线'],0)
        side, foe = m['sides']['player'], m['sides']['ai']
        if legacy:
            m['rules'] = game.MARKET_RULES
        m.update(phase='battle', first='player')
        side.update(turns=8, pp=8, max_pp=8, hand=['duel_4_40'],
                    graveyard=['dart']*(count-len(fallen))+list(fallen), fallen=list(fallen))
        for _ in range(board):
            game.summon(m, 'player', 'bulwark')
        before = deepcopy(m)
        hint = game.play_context(side, game.CATALOG['duel_4_40'], foe=foe, rules=m['rules'])
        self.assertEqual(before, m)
        game.play(m,'player',0,None)
        self.assertEqual(foe['hp'], 18)
        self.assertEqual(side['pp'], 8 if legacy else 0)
        return hint, len(side['board'])-board

    def test_three(self):
        hint, actual = self.preview(3)
        self.assertEqual(actual, 1)
        self.assertIn('未满足', hint)

    def test_four(self):
        hint, actual = self.preview(4)
        self.assertEqual(actual, 2)
        self.assertIn('已满足', hint)

    def test_no_eligible(self):
        hint, actual = self.preview(3, fallen=())
        self.assertEqual(actual, 0)
        self.assertIn('无可召回', hint)

    def test_board_cap(self):
        hint, actual = self.preview(4, board=4)
        self.assertEqual(actual, 1)
        self.assertIn('无空位', hint)

    def test_market_rules(self):
        hint, actual = self.preview(3, legacy=True)
        self.assertEqual(actual, 2)
        self.assertIn('已满足', hint)


if __name__ == "__main__":
    unittest.main(verbosity=2)
