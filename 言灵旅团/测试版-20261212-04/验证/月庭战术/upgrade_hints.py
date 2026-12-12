"""Explicit UI retry after an unmodified 03 rating. Requires the 03 W13 harness and Anki."""
import sys, unittest
from pathlib import Path

directory = Path(sys.argv.pop(1)).resolve(strict=True)
sys.path.insert(0,str(directory))
import duel_upgrade as original

class UiRetry(original.Upgrade):
    def test_ui_retry_after_upgrade(self):
        request=self.old_waiting()
        first=self.old('rate',request=request,rating=1)
        self.assert_state([1])
        recorded=self.path.read_bytes()
        for _ in range(2):
            expanded=self.send('rate',op='cardDuel',request=request,rating=1,tacticsV1=True)
            self.assertEqual(expanded,dict(first,turnCounts='可出 0 张   可攻 0 人',turnAdvice='可结束回合'))
            self.assertEqual(first,self.send('rate',op='cardDuel',request=request,rating=1))
            self.assert_state([1])
            self.assertEqual(recorded,self.path.read_bytes())

if __name__=='__main__':
    unittest.main(argv=[sys.argv[0]],verbosity=2)
