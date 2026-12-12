"""重放 W13。与 duel_undo.py 放同目录。
python -B duel_replay.py <Player/Backend> --anki <Runtime/AnkiPackages>"""
import json
from pathlib import Path
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import duel_undo as check


def snapshot(case):
    view = case.send('open')
    sides = view['match']['sides']
    return dict(pp=sides['player']['pp'], hand=sides['player']['handCount'],
                hp=sides['ai']['hp'], revlog=case.grades(),
                revision=view['match']['revision'])


def replay(grade, reflip):
    case = check.DuelUndo()
    try:
        case.setUp()
        old = case.play()
        case.send('flip', request=old, swipe=grade, revision=1)
        undone = case.send('undoFlip', request=old, revision=1)
        new = undone['purchase']['id']
        if reflip:
            case.send('flip', request=new, revision=1)
        before = snapshot(case)
        try:
            case.send('rate', request=old, rating=grade, revision=1)
        except ValueError as exc:
            rejection = str(exc)
        else:
            rejection = ''
        return dict(grade=grade, reflip=reflip, id_changed=old != new, before=before,
                    after=snapshot(case), rejection=rejection)
    finally:
        case.doCleanups()


if __name__ == '__main__':
    if not check.args.anki:
        raise SystemExit('Specify --anki <Runtime/AnkiPackages> for an isolated demo collection')
    rows = [replay(grade, reflip) for grade in (1, 3) for reflip in (False, True)]
    passed = sum(bool(r['rejection']) and r['after'] == r['before'] for r in rows)
    print(json.dumps(dict(cases=rows, protected=passed), ensure_ascii=False, indent=2))
    raise SystemExit(0 if passed == len(rows) else 1)
