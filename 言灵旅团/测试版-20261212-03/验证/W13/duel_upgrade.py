"""跨版本、离线、回执中断检查。与 duel_undo.py 放在同一目录。
python -B duel_upgrade.py <02 Player/Backend> <新 Player/Backend> <Runtime/AnkiPackages>
仅在临时示例库中使用本地 Anki 调度。模拟的同步接口不接受凭据、不连接网络。
"""
import argparse
from contextlib import closing
from importlib.util import module_from_spec, spec_from_file_location
import json
import os
from pathlib import Path
import sqlite3
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

if not __debug__:
    raise SystemExit('Use a non-optimized interpreter')
parser = argparse.ArgumentParser()
parser.add_argument('old', type=Path)
parser.add_argument('new', type=Path)
parser.add_argument('anki', type=Path)
args = parser.parse_args()
sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
with patch.object(sys, 'argv', [sys.argv[0], str(args.new), '--anki', str(args.anki)]):
    import duel_undo as check
import study_adventure as adventure
from anki_probe import study_queue

# Only the study adapter differs. Read the old module with the same card logic.
for module in ('card_duel.py', 'card_duel_ai.py', 'card_duel_effects.py'):
    if (args.old / module).read_bytes() != (args.new / module).read_bytes():
        raise SystemExit('This test requires a matching card ruleset')
spec = spec_from_file_location('previous', args.old / 'card_duel_study.py')
previous = module_from_spec(spec)
spec.loader.exec_module(previous)


class Upgrade(unittest.TestCase):
    setUp = check.DuelUndo.setUp
    native = check.DuelUndo.native
    send = check.DuelUndo.send
    play = check.DuelUndo.play
    grades = check.DuelUndo.grades
    assert_state = check.DuelUndo.assert_state
    rejected = check.DuelUndo.rejected

    def old(self, action, **body):
        return previous.dispatch(self.root, dict(action=action, **body), self.native,
                                 self.cfg, self.source, [])

    def old_waiting(self):
        key = self.old('play', index=0, target='leader', revision=1)['purchase']['id']
        waiting = self.old('flip', request=key, swipe=1)
        # No in-memory cache of prior answers when the new version starts.
        study_queue._issued_faces.clear()
        self.assertEqual(self.send('open'), waiting)
        return key

    def test_upgrade_undo_reject_and_rescore(self):
        old = self.old_waiting()
        new = self.send('undoFlip', request=old, revision=1)['purchase']['id']
        self.rejected('rate', request=old, rating=1, revision=1)
        self.assert_state([])
        self.send('flip', request=new, swipe=3, revision=1)
        self.send('rate', request=new, rating=3, revision=1)
        self.assert_state([3])

    def test_upgrade_intent_recovery(self):
        old = self.old_waiting()
        proof = self.path.parent / (old + '.json')
        replace = os.replace

        def interrupt(src, dst, **extra):
            if Path(dst) == proof:
                raise OSError('模拟原生复习写入后、回执落盘前中断')
            return replace(src, dst, **extra)

        with patch.object(os, 'replace', interrupt):
            with self.assertRaises(OSError):
                self.old('rate', request=old, rating=1)
        self.assertTrue(proof.with_suffix('.intent').exists())
        self.assertFalse(proof.exists())
        self.assertEqual(self.grades(), [1])
        self.assertFalse(self.writes)  # no successful 'rate' response
        self.send('open')
        self.assertTrue(proof.is_file())
        self.send('rate', request=old, rating=1)
        self.assertFalse(self.writes)
        self.assertEqual(self.grades(), [1])
        state = check.read(self.path)
        self.assertEqual(len(state['completed']), 1)
        self.assertEqual(state['match']['revision'], 2)
        self.assertEqual(state['match']['sides']['player']['pp'], 0)
        self.assertEqual(state['match']['sides']['ai']['hp'], 18)

    def test_upgrade_completed_retry_and_forfeit_rematch(self):
        old = self.old_waiting()
        first = self.old('rate', request=old, rating=1)
        self.assertEqual(first, self.send('rate', request=old, rating=1))
        self.assert_state([1])
        result = self.send('forfeit', revision=2)
        self.assertEqual(result['losses'], 1)
        self.rejected('forfeit', revision=2)
        fresh = self.send('prepare', deck='林灯守线', opponent='星墨研社')
        self.assertEqual(fresh['match']['sides']['player']['handCount'], 4)
        self.assertEqual(fresh['match']['sides']['player']['marketCount'], 0)
        self.assertEqual(fresh['match']['revision'], 4)
        self.rejected('forfeit', revision=2)
        self.send('rate', request=old, rating=1)
        self.assertEqual(fresh, self.send('open'))
        self.assertEqual(self.grades(), [1])

    def test_simulated_offline_resume(self):
        old = self.old_waiting()
        before = self.path.read_bytes()
        root = self.root / 'study-adventure'
        root.mkdir()
        db_file = root / 'session.sqlite'
        with closing(sqlite3.connect(db_file)) as db, db:
            db.execute('create table items(k text primary key,v text not null)')
            db.execute('insert into items values (?,?)', ('source', json.dumps(dict(self.source, profile='offline-demo'))))

        def offline(_auth):
            raise ConnectionError('isolated fake endpoint')

        def simulated_worker(app, name, python, script, request, env):
            self.assertEqual(request['op'], 'accountSync')
            self.assertTrue(request['demo'])
            return study_queue.sync_account_collection(SimpleNamespace(sync_status=offline), None, False, None)

        # Route the worker only to a fake demo object. No profile lookup, network or account.
        app = SimpleNamespace(directory=self.root)
        with patch.object(adventure, 'native_runtime', return_value=(None, None, None)), \
                patch.object(adventure, 'reused_worker', side_effect=simulated_worker) as worker:
            # The test launcher's demo-only gate must block before the fake
            # worker. Independently exercise the underlying offline handler
            # on our synthetic object, with both native entry points mocked.
            with patch.dict(os.environ, {'YL_CANDIDATE_DEMO_ONLY':'1'}):
                with self.assertRaisesRegex(ValueError, '隔离候选版使用示例牌组'):
                    adventure.locked(app, dict(op='accountSync'))
                worker.assert_not_called()
                self.assertEqual(self.path.read_bytes(), before)
            with patch.dict(os.environ, {'YL_CANDIDATE_DEMO_ONLY':'0'}), self.assertRaisesRegex(ValueError, '牌组与评分同步未确认'):
                adventure.locked(app, dict(op='accountSync'))
            worker.assert_called_once()
        self.assertEqual(self.path.read_bytes(), before)
        with closing(sqlite3.connect(db_file)) as db:
            self.assertEqual(db.execute("select count(*) from items where k like 'sync.%'").fetchone(), (0,))
        self.assertEqual(self.send('open')['purchase']['id'], old)
        self.assert_state([])
        self.send('rate', request=old, rating=1)
        self.assert_state([1])


if __name__ == '__main__':
    print('isolated demo / old adapter -> new adapter / simulated offline', flush=True)
    unittest.main(argv=[sys.argv[0]], verbosity=2)
