"""Select an authored actor in an already-isolated progress copy using its own backend."""
import json
import os
from pathlib import Path
import sys
from uuid import uuid4


def select_member(backend, save, pack, character):
    backend=Path(backend).resolve(strict=True)
    save=Path(save).resolve(strict=True)
    pack=Path(pack).resolve(strict=True)
    if save.name!="save" or pack.parent.parent!=save.parent or save.parent.parent.name!="previews":
        raise ValueError("只允许编排本次工作台试玩副本")
    marker=save/"studio-seed.json"
    if not json.loads(marker.read_text(encoding="utf-8")).get("preserveProgress"):
        raise ValueError("缺少副本进度标记")
    if not json.loads((backend/"backend-manifest.json").read_text(encoding="utf-8-sig")).get("isolated_candidate"):
        raise ValueError("只允许使用隔离后端编队")
    os.environ.update(YL_CANDIDATE_DEMO_ONLY="1",YL_CONTENT_PACK=str(pack),YL_CONTENT_TEST="{}")
    sys.path.insert(0,str(backend))
    from economy.service import Economy
    eco=Economy(save)
    members=[x["character_id"] for x in eco.party()["members"]]
    if character not in {r["character_id"] for r in eco.roster()}:
        raise ValueError("隔离副本未能登记所选角色")
    team=[character]+[x for x in members if x!=character][:4]
    if team!=members:
        version=eco.store.snapshot().records["meta"].value["revision"]
        eco.set_party(team,"studio.workshop.party."+uuid4().hex,version)
    actual=[x["character_id"] for x in eco.party()["members"]]
    if actual!=team:raise ValueError("副本临时编队未按预期保存")
    print(json.dumps(dict(original=members,selected=character,actual=actual)))


if __name__=="__main__":
    select_member(*sys.argv[1:])

