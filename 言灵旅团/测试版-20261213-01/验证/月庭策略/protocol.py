"""Hash legacy responses for direct comparison and test opt-in fields across phases."""
from copy import deepcopy
from hashlib import sha256
import json
import sys

if not __debug__:
    raise SystemExit('do not disable Python assertions')
import ready as qa

legacy_hash = sha256()
other_hash = sha256()
contexts = 0
samples = 0


def check(state, expected=None):
    global samples, contexts
    saved = deepcopy(state)
    normal = qa.study.present(state, qa.source)
    tactics = qa.study.present(state, qa.source, show_tactics=True)
    assert saved == state
    legacy_hash.update(json.dumps(normal, ensure_ascii=False, sort_keys=True).encode('utf-8'))
    texts = tactics.pop('playContext', None)
    if expected is not None:
        if texts != normal['playContext']:
            assert texts[0].endswith(expected) and texts[1].endswith(expected)
            assert texts[2].endswith('1 名可再攻主战者') and texts[3:] == normal['playContext'][3:]
            contexts += 1
    else:
        assert texts is None and 'playContext' not in normal
    other_hash.update(json.dumps(tactics, ensure_ascii=False, sort_keys=True).encode('utf-8'))
    samples += 1


for count in range(1, 6):
    m, own, _ = qa.board([*qa.cards, 'dart', 'watchtower'])
    own['played_count'] = 2
    for i in range(count):
        qa.game.summon(m, 'player', 'bulwark').update(fresh=False, attacked=True)
    s = dict(qa.study.initial(), match=m)
    check(s, '1 名可再攻主战者' if count == 1 else f'可再攻主战者 · {count} 选 1')
    s['purchase'] = dict(id='demo', key=qa.guard, card={}, face=None, rating=None,
                         practice=True, demo=True, word_category=None)
    check(s)
    s['purchase'] = None
    m.update(phase='opponent')
    check(s)
    m.update(phase='result', result='ai')
    check(s)

m = qa.game.new_match('林灯守线', qa.game.PRESETS['林灯守线'], 0)
check(dict(qa.study.initial(), match=m))
check(qa.study.initial())
if len(sys.argv) > 2:
    assert contexts == int(sys.argv[2])
print('public views', samples)
print('all legacy views', legacy_hash.hexdigest())
print('all tacticsV1 fields except playContext', other_hash.hexdigest())
print('updated playContext views', contexts)
