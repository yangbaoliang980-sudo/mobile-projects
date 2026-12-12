"""月庭对决撤回及幂等回归。python -B duel_undo.py <Player/Backend> [--anki <Runtime/AnkiPackages>]
仅使用合成临时对局。默认模拟评分，加 --anki 则用指定运行时创建临时 Anki 示例库。
"""
import argparse
import json
import os
from contextlib import closing
from pathlib import Path
import sqlite3
import sys
from tempfile import TemporaryDirectory
import unittest

parser = argparse.ArgumentParser()
parser.add_argument('backend', type=Path)
parser.add_argument('--anki', type=Path)
args = parser.parse_args()
sys.dont_write_bytecode = True
sys.path.insert(0, str(args.backend.resolve(strict=True)))
import card_duel as game
import card_duel_study as study
from content_runtime import atomic_json, read
from study_adventure import DEFAULT
if args.anki:
    os.environ['YL_ANKI_PACKAGES'] = str(args.anki.resolve(strict=True))
    from anki_probe import study_queue


class DuelUndo(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.path = self.root / 'card-duel' / 'state.json'
        self.file = self.root / 'sample.anki2'
        self.source = dict(file=str(self.file), demo=True)
        self.cfg = DEFAULT
        self.writes = []
        self.fail_after_proof = False
        state = study.initial()
        m = game.new_match('林灯守线', game.PRESETS['林灯守线'], 0)
        m.update(phase='battle', first='player', turn=1, revision=1, seconds=60)
        m['sides']['player'].update(turns=1, pp=1, max_pp=1, hand=['dart'])
        state['match'] = m
        atomic_json(self.path, state)

    def native(self, op, **kwargs):
        source = kwargs.pop('source', self.source)
        self.assertEqual(source, self.source)
        self.assertIn(op, ('duelPool', 'back', 'rate', 'check', 'releaseReview'))
        if args.anki:
            result = study_queue.main(dict(op=op, **source, **kwargs))
        elif op == 'duelPool':
            result = {'scope': 'b'*64}
            if kwargs['cfg']['decks']:
                result['card'] = dict(id=123, token='demo', summary='例')
        elif op == 'back':
            result = dict(back_display='例')
        elif op == 'rate':
            result = dict(review=[1800000000000, 123, kwargs['rating']])
            atomic_json(Path(kwargs['proof']), result)
        else:
            result = {}
        if op == 'rate':
            self.writes.append(kwargs['rating'])
            if self.fail_after_proof:
                raise OSError('模拟原生凭据写入后响应中断')
        return result

    def grades(self):
        if args.anki:
            with closing(sqlite3.connect(self.file)) as conn:
                return [row[0] for row in conn.execute('SELECT ease FROM revlog WHERE ease BETWEEN 1 AND 4 ORDER BY id')]
        return self.writes

    def send(self, action, **kwargs):
        return study.dispatch(self.root, dict(action=action, **kwargs), self.native, self.cfg, self.source, [])

    def play(self):
        return self.send('play', index=0, target='leader', revision=1)['purchase']['id']

    def undo(self):
        request = self.play()
        face = self.send('flip', request=request, swipe=1)
        self.assertEqual(face['purchase']['swipe'], 1)
        self.assertIsNotNone(face['purchase']['face'])
        undone = self.send('undoFlip', request=request)
        self.assertEqual(self.send('open'), undone)
        self.assertIsNone(undone['purchase']['face'])
        self.assertNotIn('swipe', undone['purchase'])
        self.assertEqual(undone['match'], face['match'])
        self.assertEqual(undone['purchase']['card'], face['purchase']['card'])
        self.assert_state([])
        return request, undone['purchase']['id']

    def assert_state(self, expected):
        state = read(self.path)
        m = state['match']
        self.assertEqual(self.grades(), expected)
        self.assertEqual(self.writes, expected)
        self.assertEqual(len(state['completed']), len(expected))
        self.assertEqual(m['revision'], 1 + len(expected))
        self.assertEqual(m['sides']['player']['hand'], [] if expected else ['dart'])
        self.assertEqual(m['sides']['player']['pp'], 1 - len(expected))
        self.assertEqual(m['sides']['ai']['hp'], 20 - 2 * len(expected))

    def rejected(self, action, **kwargs):
        before = self.path.read_bytes()
        with self.assertRaises(ValueError):
            self.send(action, **kwargs)
        self.assertEqual(self.path.read_bytes(), before)

    def test_late_forgot(self):
        old, _ = self.undo()
        self.rejected('rate', request=old, rating=1)
        self.assert_state([])

    def test_late_flip(self):
        old, _ = self.undo()
        self.rejected('flip', request=old, swipe=1)
        self.assert_state([])

    def test_late_grade_after_new_flip(self):
        old, current = self.undo()
        self.send('flip', request=current)
        self.rejected('rate', request=old, rating=1)
        self.rejected('undoFlip', request=old)
        self.rejected('cancel', request=old)
        self.assert_state([])
        self.send('rate', request=current, rating=3)
        self.assert_state([3])

    def test_undo_retry_and_cancel(self):
        old, current = self.undo()
        repeated = self.send('undoFlip', request=old)
        self.assertEqual(repeated['purchase']['id'], current)
        self.send('cancel', request=old)
        self.rejected('rate', request=old, rating=1)
        self.assert_state([])

    def test_undo_then_forgot_and_retry(self):
        _, current = self.undo()
        self.send('flip', request=current, swipe=1)
        first = self.send('rate', request=current, rating=1)
        self.assertEqual(self.send('rate', request=current, rating=1), first)
        self.rejected('rate', request=current, rating=3)
        self.rejected('undoFlip', request=current)
        self.assert_state([1])

    def test_old_order_without_extra_fields(self):
        key = self.play()
        self.send('flip', request=key, swipe=3)
        self.assertEqual(self.send('open')['purchase']['id'], key)
        self.send('rate', request=key, rating=3)
        self.assert_state([3])

    def test_interrupted_proof_then_reopen(self):
        key = self.play()
        self.send('flip', request=key, swipe=1)
        self.fail_after_proof = True
        with self.assertRaises(OSError):
            self.send('rate', request=key, rating=1)
        self.rejected('undoFlip', request=key)
        self.rejected('cancel', request=key)
        self.send('open')
        self.send('rate', request=key, rating=1)
        self.assert_state([1])

    def test_empty(self):
        self.cfg = dict(DEFAULT, decks=[])
        view = self.send('play', index=0, target='leader', revision=1)
        self.assertTrue(view['studyUnavailable'])
        self.assertNotIn('purchase', view)
        self.assert_state([])


if __name__ == '__main__':
    print('mode:', 'Anki isolated demo' if args.anki else 'synthetic fixture', flush=True)
    unittest.main(argv=[sys.argv[0]], verbosity=2)
