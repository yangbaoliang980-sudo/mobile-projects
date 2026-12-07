"""Move the visual contact while leaving the combat event on its authored frame."""
from copy import deepcopy

from content_runtime import integer
from studio_cinema_closeup import active, channel
from studio_field_link import ease
from studio_reliable import revision
from ub_sequence import events_at_frames


def plan(scene, request):
    events=events_at_frames(scene)
    impacts=[row for row in events if row["kind"] in ("damage","native") and not row.get("contact")]
    hit=next((e for e in impacts if e["id"]==request.get("event")),None)
    if hit is None:
        raise ValueError("请选择一段需要调整画面位置的命中")
    track=next((t for t in scene["tracks"] if t["kind"]=="actor" and t.get("binding",{}).get("role")=="caster"),None)
    at=hit["frame"]
    shot=active(track,at) if track else None
    if shot is None:
        raise ValueError("该命中帧没有可见的施放者原画轨")
    prior=max((e["frame"] for e in impacts if e["frame"]<at),default=shot["start"])
    following=min((e["frame"] for e in impacts if e["frame"]>at),default=shot["end"]-1)
    begin=max(shot["start"],prior,at-9)
    end=min(shot["end"]-1,following,at+9)
    if not begin<at<end:
        raise ValueError("命中挨着切镜或相邻段，请先为这一段留出发力与收势帧")
    offset={axis:integer(request.get(axis,0),-144,144,"接触画面位移") for axis in ("x","y")}
    changed=deepcopy(scene)
    current=next(t for t in changed["tracks"] if t["id"]==track["id"])
    focus=active(current,at)
    origin=focus["start"]
    keys={row["at"]:row for row in focus.get("keys",())}
    before={axis:round(channel(shot,axis,at,default)) for axis,default in (("x",600),("y",208))}
    for frame in range(begin,end+1):
        inserted=keys.setdefault(frame-origin,dict(at=frame-origin))
        amount=ease((frame-begin)/(at-begin) if frame<=at else (end-frame)/(end-at))
        for axis,default in (("x",600),("y",208)):
            inserted[axis]=round(channel(shot,axis,frame,default)+offset[axis]*amount)
    focus["keys"]=sorted(keys.values(),key=lambda row:row["at"])
    cutouts=next((t for t in changed["tracks"] if t["id"]=="workbench-contact-layers"),None)
    for cutout in cutouts["clips"] if cutouts else ():
        for point in cutout["keys"]:
            frame=cutout["start"]+point["at"]
            if begin<=frame<=end:
                amount=ease((frame-begin)/(at-begin) if frame<=at else (end-frame)/(end-at))
                for axis,default in (("x",600),("y",208)):
                    point[axis]=round(point.get(axis,default)+offset[axis]*amount)
    after={axis:before[axis]+offset[axis] for axis in before}
    if events_at_frames(changed)!=events:
        raise ValueError("这次画面位移影响了结算，已保留原版")
    return dict(frame=at,window=[begin,end],before=before,after=after,token=revision(changed),
                track=track["id"],target=hit["target"]),changed
