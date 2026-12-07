"""Replace rig textures in place while preserving timing and foot anchors."""
from base64 import b64decode, b64encode
from copy import deepcopy
from functools import lru_cache
from hashlib import sha256
from io import BytesIO

from PIL import Image, ImageChops

from studio_cinema_gizmo import update_derived
from studio_field_link import DEFAULTS, TRACK, idle_bones, project_clip, pullback_profile
from studio_field_proportions import remap
from studio_head_atlas import ACTIONS, action_sources, composite
from studio_ready_turn import frames_by_tick
from studio_reliable import revision
from studio_rig2d import encode, put
from ub_sequence import events_at_frames

PARTS = {
    "body": "胸甲", "near-arm": "近臂与护腕", "far-arm": "远臂与护腕", "waist-tail": "腰间双绳饰",
    "coat-hem": "衣摆", "near-thigh": "近侧裤腿", "far-thigh": "远侧裤腿", "weapon-tassel": "武器铃缨",
}
EQUIPMENT = {
    "weapon": "带缨枪原画", "near-shin": "近侧小腿与靴",
    "far-shin": "远侧小腿与靴", "weapon-bare": "分缨枪身",
}
KITS = {"costume": (PARTS, 4, "服装"), "equipment": (EQUIPMENT, 2, "枪与靴")}
LAYER_NAMES = PARTS.keys() | EQUIPMENT.keys()
WEAPON_ART = {"weapon","weapon-bare"}


def fitted(original, incoming, label, *, density=1):
    source_alpha = incoming.getchannel("A")
    target_alpha = original.getchannel("A")
    source_bounds = source_alpha.point(lambda a:255 if a>=128 else 0).getbbox()
    target_bounds = target_alpha.point(lambda a:255 if a>=128 else 0).getbbox()
    if not source_bounds or not target_bounds:
        raise ValueError(f"{label}需要有效的透明原画")
    if min(source_bounds[0],source_bounds[1],incoming.width-source_bounds[2],incoming.height-source_bounds[3])<4:
        raise ValueError(f"{label}跨过素材格，请留出至少四像素透明边")
    if density!=1:
        original=original.resize((original.width*density,original.height*density),Image.Resampling.LANCZOS)
        target_alpha=original.getchannel("A")
        target_bounds=tuple(value*density for value in target_bounds)
    x,y,r,b = target_bounds
    scale = incoming.crop(source_bounds).resize((r-x,b-y),Image.Resampling.LANCZOS)
    cover=Image.new("L",original.size)
    cover.paste(scale.getchannel("A"),(x,y))
    overlap=ImageChops.multiply(target_alpha,cover).histogram()
    original_opaque=sum(target_alpha.histogram()[128:])
    ratio=sum(overlap[128:])/original_opaque
    if ratio<.82:
        raise ValueError(f"{label}只对齐了原画的 {ratio:.0%}，请沿原姿势修正这一格")
    target=original.convert("RGB")
    target.paste(scale.convert("RGB"),(x,y),scale.getchannel("A"))
    target.putalpha(target_alpha)
    return target,round(ratio,4)


def layer_refs(motion):
    rig = motion["rig2d"]
    for part in (*rig["parts"],*rig.get("accessoryLayers",())):
        yield part["id"],part,"asset"
    actions=list(rig["actions"].values())
    if motion.get("footworkReturn"):
        actions.append(motion["footworkReturn"]["action"])
    for action in actions:
        for name in action.get("skins",{}):
            yield name,action["skins"],name
        for name,items in action.get("ranges",{}).items():
            for item in items:
                yield name,item,"asset"
        for name,items in action.get("canvasLayers",{}).items():
            for item in items.values():
                yield name,item,"asset"
    for scene in motion.get("ub_sequences",{}).values():
        for track in scene["tracks"]:
            if track.get("binding",{}).get("role")=="caster":
                for clip in track["clips"]:
                    for part in clip.get("parts",()):
                        parent=part.get("parent")
                        if parent in LAYER_NAMES and part["id"]==parent+"-ink" and part.get("outfitBase"):
                            yield parent,part,"outfitBase"
                        else:
                            yield part["id"],part,"asset"


def plan(local, doc, motion, body, *, owner):
    rig=motion.get("rig2d",{})
    slots,clips=motion.get("slots",{}),motion.get("clips",{})
    if rig.get("family")!="biped" or not all(slots.get(a) in clips for a in ACTIONS):
        raise ValueError("先绑定双足角色的待机、移动、普攻与受击")
    kit=body.get("kit","costume")
    if not isinstance(kit,str) or kit not in KITS:
        raise ValueError("请选择服装分件或枪与靴")
    parts,columns,category=KITS[kit]
    raw=b64decode(body["image"],validate=True)
    if len(raw)>20*1024*1024:
        raise ValueError("分件表最大 20 MiB")
    with Image.open(BytesIO(raw),formats=("PNG",)) as png:
        if "A" not in png.getbands() or not (400<=png.width<=4096 and 200<=png.height<=4096):
            raise ValueError(f"请选择 {columns} 列两行、400×200 至 4096×4096 的透明 PNG")
        atlas=png.convert("RGBA")
    selected=body.get("parts",list(parts))
    if not isinstance(selected,list) or not selected or any(part not in parts for part in selected):
        raise ValueError("请至少选择一个已绑定的分件")
    detail=body.get("detail",False)
    if type(detail) is not bool:
        raise ValueError("请选择是否在近景保留双倍画布")
    bound=[(name,entry,key,entry[key]) for name,entry,key in layer_refs(motion) if entry.get(key)]
    if kit=="equipment":
        base_weapon=next((p.get("asset") for p in rig["parts"] if p["id"]=="weapon"),None)
        bound=[
            ("weapon-bare" if name=="weapon" and base_weapon and asset!=base_weapon else name,entry,key,asset)
            for name,entry,key,asset in bound
        ]
    @lru_cache(maxsize=128)
    def load(asset):
        with Image.open(local.draft.parent/"blobs"/doc["assets"][asset]["file"]) as original:
            return original.convert("RGBA")

    replacements={}
    large={}
    logical_assets={}
    report={}
    for index,(name,label) in enumerate(parts.items()):
        if name not in selected:
            continue
        assets={asset for key,_,_,asset in bound if key==name}
        if len(assets)!=1:
            raise ValueError(f"{label}需要一个已绑定的统一原画，独立角度可在原轨分别替换")
        asset,=assets
        logical_assets[name]=asset
        if asset in replacements or any(row[0]!=name and row[3]==asset for row in bound):
            raise ValueError(f"{label}仍与其他部件共用同一张原画，请先拆开其绑定")
        x,y=index%columns,index//columns
        area=atlas.crop((x*atlas.width//columns,y*atlas.height//2,(x+1)*atlas.width//columns,(y+1)*atlas.height//2))
        replacements[asset],ratio=fitted(load(asset),area,label)
        if detail and (kit=="costume" or name in WEAPON_ART):
            large[asset],_=fitted(load(asset),area,label,density=2)
        report[name]=dict(label=label,coverage=ratio,canvas=list(load(asset).size),
                          closeupDensity=2 if asset in large else 1)
    token=revision(dict(owner=owner,motion=motion,kit=kit,parts=selected,image=sha256(raw).hexdigest(),detail=detail))
    result=dict(token=token,parts=report,contact=rig["contact"],slots=list(motion.get("ub_sequences",{})),
                closeupDensity=2 if large else 1)
    if not body.get("confirm"):
        previews=[]
        for action,tick in (("idle",0),("run",0),("attack",rig["contact"]),("hurt",0)):
            source=frames_by_tick(clips[slots[action]])[tick]
            before=load(source["asset"])
            after=composite(rig,action,tick,load,replacements)
            previews.append(dict(action=action,frame=tick,pivot=[source["pivotX"],source["pivotY"]],
                before=b64encode(encode(before)).decode(),after=b64encode(encode(after)).decode()))
        return dict(result,previews=previews)
    if body.get("token")!=token:
        raise ValueError("原画或动作有更新，请重新预览")

    def save(image, label):
        return put(local,doc,label+".png",encode(image),image.size)

    target={}
    for action in ACTIONS:
        target[slots[action]]=[
            dict(row,asset=save(composite(rig,action,pose,load,replacements),f"{category} · {action} F{at:03d}"))
            for row,at,pose in action_sources(rig,action,clips[slots[action]],load)
        ]
    retreat_id=rig.get("footwork",{}).get("retreatClip")
    if retreat_id:
        if retreat_id not in clips or not motion.get("footworkReturn"):
            raise ValueError("请先在撤步接续绑定撤步分件")
        linked=deepcopy(rig)
        linked["actions"]["run"]=motion["footworkReturn"]["action"]
        source=frames_by_tick(clips[retreat_id])
        ends={0:(slots["attack"],-1),len(source)-1:(slots["idle"],0)}
        target[retreat_id]=[]
        for at,row in enumerate(source):
            if at in ends:
                slot,edge=ends[at]
                if row["asset"]!=clips[slot]["frames"][edge]["asset"]:
                    raise ValueError("撤步首尾与已绑定的普攻、待机不一致")
                asset=target[slot][edge]["asset"]
            else:
                if composite(linked,"run",at,load,{}).tobytes()!=load(row["asset"]).tobytes():
                    raise ValueError(f"撤步 F{at} 原画与现有分件不同，请先在撤步接续核对")
                asset=save(composite(linked,"run",at,load,replacements),f"{category} · 后撤 F{at:03d}")
            target[retreat_id].append(dict(row,ticks=1,asset=asset))

    mapping={}
    for name,item,key,old in bound:
        if old in replacements:
            if old not in mapping:
                mapping[old]=save(replacements[old],"分件 · "+parts[name])
            item[key]=mapping[old]
    attack=slots["attack"]
    update_derived(motion,clips[attack]["frames"],target[attack],doc["assets"],preserve_event_art=False)
    for clip,frames in target.items():
        clips[clip]["frames"]=frames

    enlarged={mapping[old]:save(img,"近景 · "+doc["assets"][mapping[old]]["name"].removesuffix(".png"))
              for old,img in large.items()}
    normal={p["id"]:p["asset"] for p in (*rig["parts"],*rig.get("accessoryLayers",()))
            if p["id"] in PARTS and p.get("asset")}
    normal.update({name:mapping[asset] for name,asset in logical_assets.items() if name in PARTS})
    changed_assets=set(mapping.values())
    for scene in motion.get("ub_sequences",{}).values():
        locked=events_at_frames(scene)
        caster=next((track for track in scene["tracks"] if track.get("binding",{}).get("role")=="caster"),None)
        if not caster or any(not clip.get("parts") for clip in caster["clips"]):
            raise ValueError("施放者轨仍含独立整图。请先在分镜拆出对应服装，或在原轨单换整图")
        retained={}
        for clip in caster["clips"]:
            parts=clip["parts"]
            by_id={part["id"]:part for part in parts}
            for part in parts[:]:
                parent=part.get("parent")
                if (parent not in by_id or part["id"]!=parent+"-ink" or by_id[parent].get("asset") or
                        not part.get("outfitBase") or
                        part.get("keys")!=[dict(at=0,scale=50)]):
                    continue
                parts.remove(part)
                by_id[parent]["asset"]=normal.get(parent,part["outfitBase"])
                if by_id[parent]["asset"] not in changed_assets:
                    retained.setdefault(clip["id"],[]).append((by_id[parent],part))
        for lane in scene["tracks"]:
            if lane["id"]!=TRACK:
                continue
            for clip in lane["clips"]:
                if clip.get("parts"):
                    continue
                start,end=clip["start"],clip["end"]
                layers,neutral=idle_bones(rig,DEFAULTS,0)
                if rig.get("fieldProportions"):
                    neutral=remap(neutral,{part["id"]:part["parent"] for part in layers},
                        **{key:value/100 for key,value in rig["fieldProportions"].items()})
                edge=load(clip["images"][0]["asset"]).width
                blend=pullback_profile(scene,caster,start,end,neutral,rig,load)
                for adjust in (blend,None):
                    keys,images,_,measure,_=project_clip(scene,caster,start,end,(layers,neutral),load,
                        adjust_pose=adjust,edge=edge)
                    if keys==clip["keys"] and measure["finalPoseGap"]==0:
                        break
                else:
                    raise ValueError("回场保持不了原脚点，请先核对现有镜头和待机")
                clip["images"]=[dict(at=i,asset=put(local,doc,f"{category} · 回场 F{start+i:03d}.png",png,(edge,edge)))
                    for i,png in enumerate(images)]
        for clip in caster["clips"]:
            if clip.get("restParts"):
                continue
            parts=clip["parts"]
            visuals=retained.get(clip["id"],[])
            for part in parts:
                asset=enlarged.get(part.get("asset"))
                if asset:
                    visuals.append((part,dict(id=part["id"]+"-ink",parent=part["id"],asset=asset,
                        outfitBase=part["asset"],z=part.get("z",0),
                        pivotX=part.get("pivotX",50),pivotY=part.get("pivotY",50),keys=[dict(at=0,scale=50)])))
            if len(parts)+len(visuals)>32:
                raise ValueError("近景缩放需要额外图层。当前片段超过 32 层，请取消双倍画布后重试")
            occupied={part["id"] for part in parts}
            # Keep each bone's matrix and replace only its drawable child.
            for part,visual in visuals:
                identifier=visual["id"]
                if identifier in occupied or len(identifier)>48:
                    raise ValueError("近景原画层与当前分件重名")
                occupied.add(identifier)
                part.pop("asset")
                parts.insert(parts.index(part)+1,visual)
        if events_at_frames(scene)!=locked:
            raise ValueError("已确认的结算或音效帧有变动")
    actor=next(row for row in doc["characters"] if row["id"]==owner.split("/")[-1])
    actor["idle"]=clips[slots["idle"]]["frames"][0]["asset"]
    actor["attack"]=frames_by_tick(clips[slots["attack"]])[rig["contact"]]["asset"]
    return result
