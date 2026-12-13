"""Windows 月庭对决跨局请求检查。仅创建可自动清理的合成存档。"""
from copy import deepcopy
from pathlib import Path
import random
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(sys.argv.pop(1)).resolve(strict=True)))
import card_duel as game
from card_duel_study import dispatch
from content_runtime import atomic_json, read


class DuelRevisions(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.state = self.root / 'card-duel' / 'state.json'
        deterministic = patch.object(game, 'RNG', random.Random(42))
        deterministic.start()
        self.addCleanup(deterministic.stop)

    def call(self, action, **body):
        def no_review(*args, **kwargs):
            self.fail('unexpected native review')
        return dispatch(self.root, dict(action=action, **body), no_review, {},
                        dict(file='demo', demo=True), [])

    def prepare(self, deck='林灯守线'):
        match = self.call('prepare', deck=deck, opponent='星墨研社')['match']
        self.assertEqual(match['phase'], 'opening')
        self.assertEqual(match['sides']['player']['handCount'], 4)
        self.assertEqual(match['sides']['player']['marketCount'], 0)
        return match['revision']

    def start(self, rev):
        return self.call('opening', indices=[], revision=rev)['match']['revision']

    def reject(self, action, **body):
        before = self.state.read_bytes()
        with self.assertRaisesRegex(ValueError, '对局已变化'):
            self.call(action, **body)
        self.assertEqual(before, self.state.read_bytes())

    def test_replayed_leave_after_new_match(self):
        old = self.prepare()
        self.call('leave', revision=old)
        self.call('open')
        current = self.prepare('逐潮突进')
        self.reject('leave', revision=old)
        self.assertEqual(self.call('open')['match']['deck_name'], '逐潮突进')
        self.assertNotIn('match', self.call('leave', revision=current))

    def test_replayed_opening(self):
        old = self.prepare()
        self.call('leave', revision=old)
        self.prepare()
        self.reject('opening', revision=old, indices=[0, 1])

    def test_replayed_forfeit_on_rematch(self):
        old = self.start(self.prepare())
        self.assertEqual(self.call('forfeit', revision=old)['losses'], 1)
        new = self.start(self.prepare())
        self.reject('forfeit', revision=old)
        self.assertEqual(self.call('open')['losses'], 1)
        self.assertEqual(self.call('forfeit', revision=new)['losses'], 2)

    def test_revision_advanced_after_leave(self):
        first = self.start(self.prepare())
        result = self.call('forfeit', revision=first)['match']['revision']
        self.call('leave', revision=result)
        new = self.prepare()
        self.assertGreater(new, result)
        self.reject('leave', revision=result)

    def test_bool_is_not_a_revision(self):
        self.prepare()
        self.reject('opening', revision=False, indices=[])

    def test_legacy_market_resume_then_new_rules(self):
        self.prepare()
        state = read(self.state)
        match = state['match']
        match.update(rules=game.MARKET_RULES, revision=94)
        for seat in match['sides'].values():
            seat['market'], seat['hand'] = seat['hand'], []
        atomic_json(self.state, state)
        resumed = self.call('open')['match']
        self.assertEqual(resumed['sides']['player']['marketCount'], 4)
        self.assertEqual(resumed['rules'], game.MARKET_RULES)
        running = self.start(94)
        outcome = self.call('forfeit', revision=running)['match']
        self.assertEqual(outcome['rules'], game.MARKET_RULES)
        self.assertGreater(self.prepare(), outcome['revision'])
        self.assertEqual(self.call('open')['match']['rules'], game.HAND_RULES)

    def test_legacy_client_without_leave_revision(self):
        self.prepare()
        self.assertNotIn('match', self.call('leave'))
        self.assertEqual(self.call('open')['losses'], 0)

    def test_empty_pool_and_illegal_target(self):
        self.prepare()
        state = read(self.state)
        state['match'].update(first='player', phase='battle', seconds=30)
        state['match']['sides']['player'].update(turns=1, pp=1, max_pp=1, hand=['dart'])
        expected = deepcopy(state)
        atomic_json(self.state, state)
        with self.assertRaises(ValueError):
            self.call('play', index=0, target='missing-unit', revision=0)
        self.assertEqual(read(self.state), expected)
        def empty(op, **kw):
            self.assertEqual(op, 'duelPool')
            return {'scope': 'demo'}
        view = dispatch(self.root, dict(action='play', index=0, target='leader', revision=0),
                        empty, {}, dict(file='demo', demo=True), [])
        self.assertTrue(view['studyUnavailable'])
        self.assertEqual(read(self.state), expected)


if __name__ == '__main__':
    unittest.main(verbosity=2)
