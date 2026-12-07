"""Field-level merges for content drafts and portable recipes."""
import hashlib
import json

MISSING = object()


def revision(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


class EditConflict(ValueError):
    def __init__(self, entries):
        super().__init__("存在并行编辑冲突，草稿输入已保留")
        self.entries = entries


def merge_edit(base, mine, latest, decisions=None):
    """Merge independently addressed fields and identify concurrent edits."""
    conflicts = []
    decisions = decisions or {}

    def keyed(rows):
        if isinstance(rows, list) and all(isinstance(row, dict) and isinstance(row.get("id"), str) for row in rows):
            result = {row["id"]: row for row in rows}
            if len(result) == len(rows):
                return result

    def walk(a, b, c, path):
        if a == b:
            return c
        if a == c or b == c:
            return b
        if a is MISSING and isinstance(b, dict) and isinstance(c, dict):
            a = {}
        if all(isinstance(value, dict) for value in (a, b, c)):
            out = {}
            for key in dict.fromkeys([*c, *b, *a]):
                result = walk(a.get(key, MISSING), b.get(key, MISSING), c.get(key, MISSING), (*path, key))
                if result is not MISSING:
                    out[key] = result
            return out
        lists = [keyed(value) for value in (a, b, c)]
        if a is MISSING and lists[1] is not None and lists[2] is not None:
            lists[0] = {}
        if all(value is not None for value in lists):
            first, local, remote = lists
            # Compare only the relative order of entries retained in each edit.
            shared = first.keys() & local.keys() & remote.keys()
            orders = [[key for key in value if key in shared] for value in lists]
            order = walk(*orders, (*path, "顺序"))
            values = walk(first, local, remote, path)
            return [values[key] for key in dict.fromkeys([*order, *remote, *local]) if key in values]
        location = json.dumps(path, ensure_ascii=False)
        receipt = revision([c is MISSING, None if c is MISSING else c])
        decision = decisions.get(location, {})
        if decision.get("currentRevision") == receipt:
            if decision.get("keep") == "mine":
                return b
            if decision.get("keep") == "current":
                return c
        conflicts.append({"path": list(path), "key": location, "currentRevision": receipt,
                          "current": None if c is MISSING else c, "mine": None if b is MISSING else b,
                          "currentMissing": c is MISSING, "mineMissing": b is MISSING})
        return c

    value = walk(base, mine, latest, ())
    if conflicts:
        raise EditConflict(conflicts)
    return value


