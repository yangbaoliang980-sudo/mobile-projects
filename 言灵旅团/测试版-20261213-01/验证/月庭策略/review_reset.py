"""Play through a temporary sample collection with the W13 Anki harness."""
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

if not __debug__:
    raise SystemExit('do not disable Python assertions')
w13, backend, anki = (Path(arg).resolve(strict=True) for arg in sys.argv[1:])
sys.path.insert(0, str(w13))
with patch.object(sys, 'argv', [sys.argv[0], str(backend), '--anki', str(anki)]):
    import duel_undo as harness
with patch.object(sys, 'argv', [sys.argv[0], str(backend)]):
    import ready


class Reset(unittest.TestCase):
    setUp = harness.DuelUndo.setUp
    native = harness.DuelUndo.native
    grades = harness.DuelUndo.grades
    rejected = harness.DuelUndo.rejected

    def send(self, action, **payload):
        return harness.DuelUndo.send(self, action, tacticsV1=True, **payload)

    def start(self, match):
        harness.atomic_json(self.path, dict(harness.study.initial(), match=match))
        self.view = self.send('open')

    def move(self, action, **payload):
        self.view = self.send(action, revision=self.view['match']['revision'], **payload)
        return self.view

    def purchase(self, index, target, grade, fault=False):
        old_pp = self.view['match']['sides']['player']['pp']
        order = self.move('play', index=index, target=target)['purchase']['id']
        self.assertNotIn('playContext', self.view)
        self.send('flip', request=order, swipe=grade)
        if fault:
            self.fail_after_proof = True
            with self.assertRaises(OSError):
                self.send('rate', request=order, rating=grade)
            self.fail_after_proof = False
            self.view = self.send('open')
        else:
            self.view = self.send('rate', request=order, rating=grade)
        self.assertEqual(self.view['match']['sides']['player']['pp'], old_pp - 2)
        self.assertEqual(self.view, self.send('rate', request=order, rating=grade))
        self.assertEqual(self.view['match'], self.send('open')['match'])
        self.rejected('rate', request=order, rating=4-grade)

    def run_turn(self, late):
        m, leaders = ready.turn9()
        self.start(m)
        hints = []

        def strike():
            for c in leaders:
                self.move('attack', unit=c['id'], target='leader')

        if late:
            strike()
        self.purchase(2, None, 3)
        for i, c in enumerate(leaders):
            hints.append(self.view['playContext'][0])
            self.purchase(0, c['id'], [1, 3][i], fault=(i == 0))
        self.assertEqual(self.grades(), [3, 1, 3])
        self.assertEqual(self.writes, [3, 1, 3])
        strike()
        m = self.view['match']
        self.assertEqual(m['sides']['player']['pp'], 3)
        self.assertEqual(m['sides']['ai']['hp'], 0 if late else 8)
        self.assertEqual(m['result'], 'player' if late else None)
        self.assertEqual(self.view['wins'], int(late))
        self.assertEqual(len(harness.read(self.path)['completed']), 3)
        self.assertEqual(self.send('open'), self.view)
        if not late:
            for c in leaders:
                self.rejected('attack', revision=m['revision'], unit=c['id'], target='leader')
        print('late' if late else 'early', hints, 'revlog', self.grades(), 'PP', 3,
              'opponent HP', m['sides']['ai']['hp'], 'wins', self.view['wins'], flush=True)

    def test_before_attacks(self):
        self.run_turn(False)

    def test_after_attacks(self):
        self.run_turn(True)

    def test_super_and_lost_guard(self):
        m, own, foe = ready.board([ready.guard])
        guard = harness.game.summon(m, 'player', 'bulwark')
        guard.update(fresh=False, ready=True)
        a = harness.game.summon(m, 'player', 'lampcaptain')
        a.update(fresh=False, ready=True)
        b = harness.game.summon(m, 'ai', 'bulwark')
        self.start(m)
        self.move('super', unit=a['id'])
        self.assertEqual(self.view['match']['sides']['player']['sep'], 1)
        rev = self.view['match']['revision']
        self.rejected('super', revision=rev, unit=guard['id'])
        self.rejected('attack', revision=rev, unit=a['id'], target='leader')
        self.move('attack', unit=a['id'], target=b['id'])
        self.assertEqual(self.view['match']['sides']['ai']['hp'], 17)
        self.assertEqual(self.view['match']['sides']['ai']['board'], [])
        self.rejected('attack', revision=rev, unit=guard['id'], target=b['id'])
        self.rejected('attack', revision=rev+1, unit=guard['id'], target=b['id'])
        self.rejected('play', revision=rev+1, index=0, target=b['id'])
        self.assertEqual(self.view, self.send('open'))
        hint = self.view['playContext'][0]
        self.purchase(0, a['id'], 3)
        self.move('attack', unit=a['id'], target='leader')
        self.assertEqual(self.view['match']['sides']['ai']['hp'], 12)
        self.assertEqual(self.grades(), [3])
        print('super + guard removed', repr(hint), 'revlog', self.grades(), 'opponent HP 18 -> 17 -> 12', flush=True)


if __name__ == '__main__':
    unittest.main(argv=[sys.argv[0]], verbosity=2)
