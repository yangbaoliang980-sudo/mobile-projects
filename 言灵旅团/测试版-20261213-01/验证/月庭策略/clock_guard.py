"""Simulate stale turn-nine requests at timeout. No native adapter is allowed to run."""
from pathlib import Path
from tempfile import TemporaryDirectory
import ready as qa

if not __debug__:
    raise SystemExit('do not disable Python assertions')


def run(trigger, exhausted):
    m, own, foe = qa.board([qa.guard])
    if exhausted:
        foe['deck'].clear()
    u = qa.game.summon(m, 'player', 'bulwark')
    u.update(fresh=False, attacked=True)
    if trigger == 'attack':
        u.update(ready=True, attacked=False)
    payload = {
        'clock': {},
        'play': dict(index=0, target=u['id']),
        'attack': dict(unit=u['id'], target='leader'),
        'super': dict(unit=u['id']),
        'evolve': dict(unit=u['id']),
        'bonus': {},
    }[trigger]
    with TemporaryDirectory() as root:
        path = Path(root) / 'card-duel/state.json'
        qa.atomic_json(path, dict(qa.study.initial(), match=m))

        def send(action, **body):
            return qa.study.dispatch(Path(root), dict(action=action, tacticsV1=True, **body),
                                     None, {}, qa.source, [])

        for clock, expected in ((0.2, 0.2), (50, 0.2)):
            pre = send('clock', revision=141, clock=clock)
            assert pre['match']['seconds'] == expected and 'playContext' in pre
        post = send(trigger, revision=141, clock=0, **payload)
        assert post['turnExpired'] and post['match']['revision'] == 142
        assert not {'turnAdvice', 'turnCounts', 'playContext', 'purchase', 'studyCommit'} & post.keys()
        assert post['match']['sides']['player']['pp'] == 9
        assert post['match']['sides']['player']['hand'] == [qa.guard]
        assert post['match']['sides']['player']['board'] == [u]
        assert post['match']['sides']['ai']['hp'] == 18
        assert post['wins'] == int(exhausted)
        if exhausted:
            assert post['match']['phase'] == 'result'
            assert post['match']['resultReason'] == 'deck_out'
            assert post['match']['result'] == 'player'
        else:
            assert post['match']['phase'] == 'opponent'
            assert post['match']['sides']['ai']['handCount'] == 5
        saved = path.read_bytes()
        for _ in range(2):
            try:
                send(trigger, revision=141, clock=0, **payload)
            except ValueError:
                pass
            else:
                raise AssertionError('stale request went through')
            assert send('open')['match'] == post['match'] and path.read_bytes() == saved
        if exhausted:
            retry = send('prepare', deck='林灯守线', opponent='卫垒军阵')
            assert retry['match']['phase'] == 'opening' and retry['match']['revision'] == 143
            assert retry['wins'] == 1
        print(trigger, '0.2s -> 0s', post['match']['phase'], post['match'].get('resultReason'),
              'stale retries rejected twice', 'rematch' if exhausted else 'opponent draw')


for exhausted in (False, True):
    for trigger in ('play', 'attack', 'super', 'evolve', 'bonus', 'clock'):
        run(trigger, exhausted)
