"""Index the sources selected by the Unity actor and encounter renderers."""
from functools import lru_cache
import re

from content_runtime import ROOT, read
from studio_catalog import UNITY, LITERAL, find_line, game_records, source_inventory

RES = UNITY / "Resources"
ANIMATED = RES / "BattleAnimated"
LABELS = dict(idle="待机", run="移动", attack="普通攻击", hurt="受击", death="倒地", ub="UB")
PNG_FORMAT = "透明 PNG 序列或 PNG 精灵图集，也可导入 Spine／Live2D 工程"


def original(resource, label, **attributes):
    items, references, by_stem = source_inventory()
    ids = by_stem.get(resource, ())
    found = next((v for v in ids if v.rsplit(".", 1)[-1] in ("png", "jpg", "jpeg", "wav")), None)
    if found:
        return dict(id=found, label=label, path=items[found]["path"], resource=resource,
                    references=references.get(found,()), **attributes)
    return None


@lru_cache(maxsize=1)
def rig_index():
    result = {}
    for row in read(ANIMATED / "manifest.json")["rigs"]:
        clips = {}
        for clip in row["clips"]:
            folder = ANIMATED / row["key"] / clip["state"]
            frames = sorted(folder.glob("*.png"))
            if len(frames) != clip["count"]:
                raise ValueError(f"游戏动作帧数与清单不符：{row['key']}/{clip['state']}")
            clips[clip["state"]] = dict(id=clip["state"], label=LABELS.get(clip["state"], clip["state"]),
                width=clip["width"], height=clip["height"], pivotX=clip["pivotX"], pivotY=clip["pivotY"],
                peak=clip.get("peak",0),body_height=row["pixelsHigh"],
                frames=[dict(id="unity:" + p.relative_to(RES).as_posix(), path=str(p),
                    label=f"帧 {i+1}", offset=(clip.get("offsets") or [{}] * len(frames))[i]) for i,p in enumerate(frames)])
        result[row["key"]] = clips
    return result


def from_array(file, name):
    return LITERAL.findall(re.search(r'\b'+name+r'\s*=\s*\{([^}]+)', (UNITY/file).read_text(encoding="utf-8"))[1])


@lru_cache(maxsize=1)
def character_sources():
    from character_skills import PROFILES
    identity = (UNITY/"BrigadeIdentity.cs").read_text(encoding="utf-8")
    known = re.findall(r'new Skin\("([^"]+)","([^"]+)","([^"]+)","([^"]+)","([^"]+)"\)', identity)
    cards = from_array("BrigadeCultureStage.cs", "cultureCardIds")
    homes = from_array("BrigadeHomeBoard.cs", "homeUnits")
    bursts = from_array("BrigadeRoleSkills.cs", "BurstTitles")
    out = {}
    for index,(cid,battle,title,portrait,rig) in enumerate(known):
        profile = PROFILES[battle]
        out[cid] = dict(title=title, rig=rig, battle=battle, burst=bursts[index], index=index,
            art=[original(p,l) for p,l in ((portrait,"战斗备用人物图"),("HomeMotion/"+homes[index],"主页看板动作图集"))],
            portrait=original("Culture/"+cards[index],"立绘"),
            avatar=original("Culture/unit-"+cards[index],"头像"),
            skills=[dict(id="existing-"+str(i+1),name=n,base="attack",effect=profile[2] if i==0 else "strike",
                         source="角色技能与战斗演出", raw=False)
                    for i,n in enumerate(profile[:2])])
    return out


def actor_details(address, doc):
    table, sep, identifier = address.partition("/")
    if not sep or table not in ("characters", "bosses"):
        raise ValueError("找不到对应角色或 Boss")
    actual = next((r for r in game_records()[table] if r["id"] == identifier),None)
    authored = next((r for r in doc[table] if r["id"] == identifier),None)
    if actual is None and authored is None:
        raise ValueError("找不到对应角色或 Boss")
    clips, art, skills, gaps = {}, [], [], []
    rig, battle, tile = "", "", -1
    primary = {"portrait": None, "avatar": None, "actor": None}
    poses = []
    burst = None
    cast_index = 0
    if actual and table=="characters":
        source=character_sources()[identifier]
        rig,battle=source["rig"],source["battle"]
        cast_index=source["index"]
        art+=source["art"];skills=source["skills"]
        primary.update(portrait=source["portrait"],avatar=source["avatar"])
        burst=dict(name=source["burst"], art=[
            source["portrait"],
            original("UbArt/ub-radial","UB 切入光效"),
            original("UbArt/skill-name-bar","UB 技能名条"),
            original("BattleAnimated/effect3","UB 命中特效图集",grid=[8,8],shared=True),
            original("BattleAudio/phase","UB 音效",shared=True),
        ])
        for row in skills:
            gaps.append(dict(action=row["name"],use="当前复用普通攻击或由程序绘制；可补独立技能动作",format=PNG_FORMAT))
        gaps.append(dict(action="胜利动作",use="角色胜利后的独立表演",format=PNG_FORMAT))
    if actual and table=="bosses":
        if identifier.startswith("dawn:"):
            tile=6 if int(identifier.split(":")[1])<8 else 7
            # Same normalized crop as BrigadeDawnMonsters.DrawDawnMonster.
            primary["actor"]=original("Dawn/monster-atlas-v1","2D 小人",
                crop=[tile%4*.25+.025, .1 if tile<4 else .6, .2, .3],shared=True,
                references_override=[find_line(UNITY/"BrigadeDawnMonsters.cs","GUI.DrawTextureWithTexCoords","战场图集裁片")])
            for pose in ("idle","attack","hurt","death"):
                poses.append(dict(id=pose,label=LABELS[pose]))
                gaps.append(dict(action=LABELS[pose],use="为当前的图集裁片与程序反馈补独立动作",format=PNG_FORMAT))
        else:
            rig,battle="mob200300","MOCK_P06_ENEMY_003"
        skills=boss_actions()
        gaps.append(dict(action="UB／首领独立技能",use="专属角色动作及命中特效",format=PNG_FORMAT))
    if rig:
        clips=rig_index()[rig]
        frame=clips["idle"]["frames"][0]
        primary["actor"]=dict(frame,label="2D 小人",
            references=[find_line(UNITY/"BrigadeAnimatedActors.cs","LoadAll<Texture2D>(folder)","战场待机帧")])
    if actual:
        art.extend([original("BattleAnimated/effect1","通用命中特效",grid=[8,8],shared=True),
                    original("BattleAudio/attack","出手命中音效",shared=True),
                    original("BattleAudio/phase","UB 与阶段演出音效",shared=True)])
    if authored:
        for field,label in (("portrait","立绘"),("icon","头像"),("idle","2D 小人"),("attack","攻击素材"),("skill_icon","技能图标"),("art","2D 小人")):
            asset=imported(doc, authored.get(field), label)
            if not asset:
                continue
            slot={"portrait":"portrait","icon":"avatar","idle":"actor","art":"actor"}.get(field)
            if slot:
                primary[slot]=asset
            else:
                art.append(asset)
        gaps.append(dict(action="逐帧动作与 UB",use="将导入的动作绑定到这个自建条目",format=PNG_FORMAT))
    return dict(id=address, name=(actual or authored)["name"], rig=rig,battle=battle,tile=tile,cast_index=cast_index,
                primary=primary, art=[item for item in art if item], clips=list(clips.values()),
                poses=poses, skills=skills, burst=burst, gaps=gaps)


def imported(doc, identifier, label):
    asset=doc["assets"].get(identifier)
    if asset:
        return dict(id=f"upload:{identifier}:{asset['file']}", label=label,path=asset.get("source_path"),authored=True)
    return None


@lru_cache(maxsize=1)
def boss_actions():
    from frontier import BOSS_GRAPH_FILE
    spec=read(BOSS_GRAPH_FILE.with_name("enemy_specs.json"))
    enemy=next(item for item in spec["enemies"] if item["enemy_id"]=="MOCK_P06_ENEMY_003")
    skill_ids={state["skill_id"] for state in enemy["states"]}
    return [dict(id=item["skill_id"],name=item["display_name"],base="attack" if item["hit_count"] else "idle",
                 effect=item["action_kind"].lower(),hits=item["hit_count"],damage=item["base_amount_per_hit"],
                 source="首领战斗配置", raw=bool(item["hit_count"]))
            for item in spec["skills"] if item["skill_id"] in skill_ids]
