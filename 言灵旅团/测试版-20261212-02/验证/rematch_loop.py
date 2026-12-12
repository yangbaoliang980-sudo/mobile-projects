"""Windows 月庭对决，连续 120 局的起手、换牌、弃权与再战测试。"""
from pathlib import Path
import random
import sys
from tempfile import TemporaryDirectory

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(sys.argv[1]).resolve(strict=True)))
import card_duel as game
from card_duel_study import dispatch


def replay(root):
    def no_review(*args, **kwargs):
        raise AssertionError('unexpected review')

    def call(action, **body):
        return dispatch(root, dict(action=action, **body), no_review, {}, dict(file='test', demo=True), [])

    previous = -1
    for i in range(120):
        start = call('prepare', deck=list(game.PRESETS)[i % 12])['match']
        assert start['revision'] == previous + 1
        assert start['sides']['player']['handCount'] == 4
        hand = start['sides']['player']['hand']
        battle = call('opening', indices=[0, 3], revision=start['revision'])['match']
        assert battle['revision'] == start['revision'] + 1
        assert battle['sides']['player']['hand'][1:3] == hand[1:3]
        assert battle['draw']['placed'] == 1 and battle['draw']['revision'] == battle['revision']
        if previous >= 0:
            try:
                call('forfeit', revision=previous - 1)
            except ValueError as err:
                assert '对局已变化' in str(err)
            else:
                raise AssertionError('stale forfeit accepted')
        result = call('forfeit', revision=battle['revision'])
        previous = result['match']['revision']
        assert previous == battle['revision'] + 1 and result['losses'] == i + 1
        if i % 2 == 1:
            call('leave', revision=previous)
    assert call('open')['losses'] == 120
    print('120 openings, 120 swaps, 120 valid forfeits, 119 stale forfeits rejected, final revision', previous)


if __name__ == '__main__':
    game.RNG = random.Random(0)
    with TemporaryDirectory() as tmp:
        replay(Path(tmp))
