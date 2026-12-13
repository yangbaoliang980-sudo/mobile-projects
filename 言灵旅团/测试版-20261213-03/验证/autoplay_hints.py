"""Run unchanged 03 autoplay with the PC UI's tactics flag in every request."""
from pathlib import Path
import sys, runpy
from unittest.mock import patch

harness, backend = sys.argv[1:]
sys.path.insert(0, str(Path(backend).resolve(strict=True)))
import card_duel_study as study
dispatch = study.dispatch

def ui_dispatch(root, body, *args, **kwargs):
    view = dispatch(root, dict(body, op='cardDuel', tacticsV1=True), *args, **kwargs)
    m = view.get('match')
    if m and m.get('rules') == 4:
        if m['phase']=='opening':
            assert len(view['openingCurve'])==len(m['sides']['player']['hand'])
        elif m['phase']=='battle' and not view.get('purchase'):
            plays = sum(map(bool, view['legalPlay']))
            attacks = sum(bool(x['targets']) for x in view['legalAttack'])
            assert view['turnCounts']==f'可出 {plays} 张   可攻 {attacks} 人'
            assert len(view['turnAdvice'])<=14
        else:
            assert {'openingCurve','turnCounts','turnAdvice'}.isdisjoint(view)
    return view

if not __debug__:
    raise SystemExit('Use Python without -O')
with patch.object(sys, 'argv', [harness, backend]), patch.object(study,'dispatch',ui_dispatch):
    runpy.run_path(harness,run_name='__main__')
