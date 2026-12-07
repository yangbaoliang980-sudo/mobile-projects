"""Copy an authored puppet pose and hierarchy to an independent UB clip."""
from copy import deepcopy

from rig2d_rules import FOOT, interpolate
from studio_actor_workflow import UB, compile_ub, new_recipe
from ub_sequence import validate


def snapshot(studio, doc, owner, body):
    entry=doc["motion"][owner]
    table,identifier=owner.split("/")
    rig=entry["rig2d"]
    slot=body.get("slot",UB)
    sequences=entry.setdefault("ub_sequences",{})
    original=deepcopy(sequences.get(slot))
    if original is None:
        if slot!=UB:
            raise ValueError("请先建立对应的 UB 时间轴")
        actor=next(row for row in doc[table] if row["id"]==identifier)
        recipe=new_recipe(table)["ub"]
        compile_ub(doc,table,actor,recipe,lambda *_:None)
    sequence=deepcopy(entry["ub_sequences"][slot])
    track=next(row for row in sequence["tracks"] if row["kind"]=="actor" and row["binding"]["role"]=="caster")
    mark=body.get("clip")
    clip=next((row for row in track["clips"] if row["id"]==mark),None) if mark else next(
        (row for row in track["clips"] if row.get("phase")=="impact"),track["clips"][0])
    if clip is None:
        raise ValueError("找不到施放者片段")
    move=rig["actions"]["attack"]
    length=clip["end"]-clip["start"]
    parts=[]
    for part in rig["parts"]:
        id=part["id"]
        asset=move["skins"].get(id,part["asset"])
        source=doc["assets"][asset]
        px,py=move.get("pivots",{}).get(id,(part["px"],part["py"]))
        pivot_x=max(0,min(100,round(100*px/source["width"])))
        pivot_y=max(0,min(100,round(100*py/source["height"])))
        x=part["x"]-(0 if part["parent"] else FOOT[0])+round(source["width"]*pivot_x/100)-px
        y=part["y"]-(0 if part["parent"] else FOOT[1])+round(source["height"]*pivot_y/100)-py
        keys=[]
        for at in range(length):
            stamp=at*max(1,move["duration"]-1)/max(1,length-1)
            angle,dx,dy=interpolate(move["keys"].get(id,[]),stamp)
            keys.append(dict(at=at,x=x+round(dx),y=y+round(dy),angle=round(angle),ease="linear"))
        parts.append(dict(id=id,parent=part["parent"],asset=asset,pivotX=pivot_x,pivotY=pivot_y,z=part["z"],keys=keys))
    if length>240:
        for part in parts:
            part["keys"]=[row for i,row in enumerate(part["keys"]) if i%8==0 or i==length-1]
    clip["parts"]=parts
    for field in ("asset","source","images"):
        clip.pop(field,None)
    validate(sequence,doc["assets"],native=False)
    studio.remember_ub(owner,slot,original,"复制独立小人骨架前")
    entry["ub_sequences"][slot]=sequence
    if rig.get("hiyoriStyle"):
        independent=rig["hiyoriStyle"].setdefault("independentUBs",[])
        if slot not in independent:independent.append(slot)
    return dict(document=studio.save(doc),slot=slot,clip=clip["id"],parts=len(parts))
