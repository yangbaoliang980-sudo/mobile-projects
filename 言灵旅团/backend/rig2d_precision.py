"""Keep editor subpixels lossless on the integer-only battle persistence wire."""

FIELDS = ("canvasContacts","groupPoseOffsets","canvasSpans","canvasGroup")
# Coordinates from the contact solver have seven decimals.
SCALE = 10000000


def _pack(node):
    extra = {}
    items = node.items() if isinstance(node,dict) else enumerate(node)
    for key,value in items:
        if isinstance(value,(dict,list)):
            child = _pack(value)
            if child:
                extra[str(key)] = child
        elif type(value) is float:
            whole = round(value)
            fraction = round((value-whole)*SCALE)
            node[key] = whole
            if fraction:
                extra[str(key)] = fraction
    return extra


def exact(value,extra):
    if not extra:
        return value
    if type(extra) is int:
        if type(value) is not int or abs(extra)>SCALE//2:
            raise ValueError("分件位置的小数精度无效")
        return value+extra/SCALE
    if not isinstance(extra,dict) or not isinstance(value,(list,dict)):
        raise ValueError("分件小数精度数据与姿势结构不一致")
    out = value.copy()
    for key,child in extra.items():
        index = key
        if isinstance(out,list):
            if not isinstance(key,str) or not key.isascii() or not key.isdecimal() or int(key)>=len(out):
                raise ValueError("分件小数精度数据中有失效的索引")
            index = int(key)
        elif index not in out:
            raise ValueError("分件小数精度数据中有失效的字段")
        out[index] = exact(value[index],child)
    return out


def unpack(action):
    """Materialize a mutable work copy before editing or reordering geometry keys."""
    stored = action.pop("canvasSubpixels",{})
    if not isinstance(stored,dict) or any(field not in FIELDS or field not in action for field in stored):
        raise ValueError("分件小数精度数据不能对应到当前动作")
    for field,extra in stored.items():
        action[field] = exact(action[field],extra)


def pack(action):
    """Keep old readers' whole-pixel/degree values and reversible integer residuals."""
    if action.get("canvasSubpixels"):
        unpack(action)
    stored = {}
    for field in FIELDS:
        if field in action:
            extra = _pack(action[field])
            if extra:
                stored[field] = extra
    if stored:
        action["canvasSubpixels"] = stored


def pack_document(document):
    for motion in document.get("motion",{}).values():
        for action in motion.get("rig2d",{}).get("actions",{}).values():
            pack(action)
