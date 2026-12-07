"""Single-image creature authoring and protected pose-range edits for the workbench."""

from base64 import b64decode, b64encode
from copy import deepcopy
from io import BytesIO
import re
from threading import RLock

from PIL import Image, ImageOps, UnidentifiedImageError

from content_runtime import ROOT, atomic_json, initial, integer, read
from rig2d_rules import FOOT, PARTS, SIZE, TEMPLATES, default, interpolate
from studio_creature_bridges import ORDINARY, options, put_poses, timeline
from studio_creature_images import poll, start
from studio_history import import_blobs
from studio_reliable import asset_ids, revision
from studio_rig2d import bake, encode, materialize, put, render_pose
from studio_side_stance import LOCOMOTION, put_locomotion, side_rig
from ub_sequence import SETTLEMENT, events_at_frames, plan_contact, validate

EDITION = "2026.11.29-creature-transition"
LESSONS = ROOT / "studio-content/creature-turn"
COMBAT_FACING = ("战斗素材按朝画面右侧的敌人绘制。所有待机、蓄力、命中和归位姿势中，"
                 "后脑在左，鼻尖、下巴和视线朝右。可以转动肩胯和躯干，头部仍对准目标。"
                 "分件头部以右侧脸为准。正脸设定图单独保留。")
HUMANOID_FACING = ("使用适于小尺寸实战的双足人形比例，头顶到下巴约占站立身高的一半。"
                   "侧身朝右迎敌，从观众略偏前方看：待机时近眼完整，远眼缩窄但清楚可见，"
                   "鼻尖及目光朝敌。保留原设主动遮眼、眼罩和面具。远肩、远膝与近侧错开，"
                   "胸腔与骨盆各有转面，屈膝托住重量。发束归为几块轮廓，衣纹归入大的背光面，"
                   "两手与兵器在实际战斗尺寸仍能辨认。出击随肩线转头，回到同一备战角度。")
COMBAT_PAINT = ("按战斗画面中的小尺寸预检。使用细而分色的轮廓线，亮侧的线可由相邻色块交界代替。"
                "用清晰的亮面和成块的背光面表现形体。减少重复鳞片、压黑缝隙和针尖高光。"
                "保持透明边缘，避免一圈颜色相同的粗黑线。")
_lock = RLock()
TURN_POSES = [
    "朝右预备", "压低重心", "肩胯开始转动", "斜侧承重",
    "近侧出招", "远侧缩短", "侧面接触", "通过目标",
    "收势第一拍", "重新承重", "回到朝右架势", "朝右归位",
]
LOW_POSES = [
    "朝右稳住后脚","弯膝压肩，枪尖在腰下","前脚落地，枪尖继续下降","低位送枪前一拍",
    "低位擦过护甲","第一次对准肩甲下方","第二次命中胸腹","第三次命中低处并穿过目标",
    "回握时枪尖低于腰线","屈膝收住枪杆","起身收枪","恢复双手备战",
]
PART_CANVAS = {
    "biped": {"head": (104, 92), "body": (88, 86), "weapon": (154, 154)},
    "quadruped": {"head": (91, 80), "body": (126, 107), "tail": (83, 75)},
}


def transition_library(studio):
    local = studio.directory / "transition-delivery"
    return local if (local / "transition-accepted.json").is_file() else LESSONS


def serve_course(handler, relative, studio=None):
    from studio_creature_lessons import serve_file
    identity = re.fullmatch(r"transition-reference-identity\.(png|jpe?g|webp)", relative)
    if not identity and not re.fullmatch(r"(lingzhi|kilnbeast)/((single-image-and-parts|lock-and-fill|single-frame-and-ub|contact-and-unity|actions|complete)\.mp4|source-kit\.zip)|(side-combat|footwork-continuous|footwork-editor|combat-paint-before|combat-paint-after|footwork-published|transition-(?:before|after)-(?:action|original)|transition-editor(?:-boss)?|transition-reference)\.mp4", relative):
        raise ValueError("该跟做录像不存在")
    folder = transition_library(studio) if studio and relative.startswith("transition-") else LESSONS
    file = (folder / relative).resolve(strict=True)
    if not file.is_relative_to(folder.resolve()):
        raise ValueError("录像引用超出教程目录")
    serve_file(handler, file)


def png(data):
    try:
        with Image.open(BytesIO(data), formats=("PNG",)) as decoded:
            if decoded.width * decoded.height > 24_000_000:
                raise ValueError("PNG 不能超过 2400 万像素")
            return decoded.convert("RGBA")
    except (UnidentifiedImageError, OSError) as error:
        raise ValueError("请选择可读取的 PNG") from error


def part_divisions(projection,count):
    """Prefer the nearby clear gutter if paint crossed a nominal grid line."""
    length=len(projection)
    divisions=[0]
    for i in range(1,count):
        expected=i*length//count
        if not any(projection[expected-3:expected+3]):
            divisions.append(expected)
            continue
        reach=max(6,length//(count*5))
        start,end=expected-reach,expected+reach
        gaps=[]
        while start<end:
            if projection[start]:
                start+=1
                continue
            stop=start+1
            while stop<end and not projection[stop]:stop+=1
            if stop-start>=6:
                middle=(start+stop)//2
                gaps.append((abs(expected-middle),middle))
            start=stop
        divisions.append(min(gaps)[1] if gaps else expected)
    return [*divisions,length]


def cells(source, count):
    """Read a 4 × 3 atlas, adjusting cut lines only into nearby clear gutters."""
    if source.width < 400 or source.height < 300:
        raise ValueError("4 列 × 3 行原画表至少需要 400×300 像素")
    occupancy=source.getchannel("A").point(lambda alpha:255 if alpha>=12 else 0)
    rows=part_divisions(occupancy.getprojection()[1],3)
    columns=[
        part_divisions(occupancy.crop((0,top,source.width,bottom)).getprojection()[0],4)
        for top,bottom in zip(rows,rows[1:])
    ]
    pictures = []
    for index in range(count):
        y, x = divmod(index, 4)
        box = (columns[y][x],rows[y],columns[y][x+1],rows[y+1])
        picture = source.crop(box)
        alpha = picture.getchannel("A")
        alpha = alpha.point([0 if value < 12 else value for value in range(256)])
        picture.putalpha(alpha)
        bounds = alpha.getbbox()
        if bounds is None or alpha.getextrema()[0] == 255:
            raise ValueError(f"第 {index + 1} 格需要独立的透明 PNG 图形")
        edge = bounds[0] < 2 or bounds[1] < 2 or bounds[2] > picture.width - 2 or bounds[3] > picture.height - 2
        pictures.append((picture, edge))
    return pictures


def direction(group, labels, request, family=None):
    rows = ["、".join(labels[i:i + 4]) for i in range(0, len(labels), 4)]
    common = ("依据唯一的设定图生成原创游戏小人。严格使用 4 列 × 3 行等宽等高的素材表，"
              "每格留透明边距。整张均为真实透明背景。按从左到右、从上到下排列，"
              "保持颜色、图案、服饰和武器一致，无文字、格线、背景、拖尾、震动或火光。")
    if group == "parts":
        content = "每格只放一个分件。按近侧与远侧分别绘制，不可用整个人像。关节延长约两成供拼接。"
    elif group == "low":
        content = ("这里的目标是一只更矮的四足兽。演员右手推枪、左手导枪。"
                   "所有格子都画清武器和前后脚，低位命中格的枪尖只高出脚底约全身高度的五分之一。"
                   "通过弯前膝、肩胯下沉和双手压低枪杆来实现。保留两脚的地面高度与持枪的前后顺序。")
    elif group == "locomotion":
        content = ("每格绘制同一个侧身全身小人，所有支撑足落在同一条基准线上。"
                   "近侧和远侧肩胯、脚有前后错位。首尾回到同样的架势。迈步明确换承重足，"
                   "武器用手握牢并朝右，四足的头和下颌朝着右侧的目标。")
    else:
        content = ("每格放完整小人，采用相同角度基准和脚底高度。关节、躯干和武器随转身确实改变透视。"
                   "头尾的脚底落点衔接，近侧与远侧肢体随角度自然遮挡。")
    facing = HUMANOID_FACING if family == "biped" else COMBAT_FACING
    return common + content + "\n" + "\n".join(f"第 {i + 1} 行 {row}" for i, row in enumerate(rows)) + "\n" + request[:1800] + "\n" + facing + COMBAT_PAINT


def frame_sprite(picture):
    """Align a whole grid cell to the common stand contact without stretching it."""
    # Keep the horizontal position of the sprite within its original cell. Cropping
    # to each contour would turn a thrust into a jump as the weapon extends.
    alpha = picture.getchannel("A").getbbox()
    fitted = ImageOps.contain(picture, (SIZE - 10, SIZE - 46), Image.Resampling.LANCZOS)
    floor = round(alpha[3] * fitted.height / picture.height)
    canvas = Image.new("RGBA", (SIZE, SIZE))
    canvas.alpha_composite(fitted, ((SIZE - fitted.width) // 2, FOOT[1] - floor))
    return canvas


def save_picture(local, doc, label, picture):
    return put(local, doc, label, encode(picture), picture.size)


def head_and_jaw(head, jaw, angle=0, dx=0, dy=0):
    scale = head.width * .63 / jaw.width
    jaw = jaw.resize((round(jaw.width * scale), round(jaw.height * scale)), Image.Resampling.LANCZOS)
    canvas = Image.new("RGBA", (head.width, round(head.height * 1.22)))
    jaw = jaw.rotate(-angle, Image.Resampling.BICUBIC, center=(jaw.width * .15, jaw.height * .18))
    canvas.alpha_composite(jaw, (round(head.width * .35+dx), round(head.height * .61+dy)))
    canvas.alpha_composite(head)
    return canvas


def cards(state, group, labels):
    existing = state.get("cards", {}).get(group, {})
    return [dict(index=i, label=label, **existing.get(str(i), {})) for i, label in enumerate(labels)]


def commit(workshop, local, meta, doc, note):
    workshop.checkpoint(local, local.draft_doc(), note)
    local.save(doc)
    return workshop.finish(local, meta)


def save_card_grid(local, doc, state, group, labels, raw):
    pictures = cells(png(raw), len(labels))
    results = state.setdefault("cards", {}).setdefault(group, {})
    for index, (picture, edge) in enumerate(pictures):
        order = str(index)
        if results.get(order, {}).get("approved"):
            continue
        if group in ("poses", "locomotion", "low"):
            picture = frame_sprite(picture)
        else:
            picture = picture.crop(picture.getchannel("A").getbbox())
        asset = save_picture(local, doc, labels[index] + ".png", picture)
        results[order] = dict(asset=asset, approved=False, touchesCell=edge)


def apply_rig(workshop, local, meta, doc, state, family, part_ids, polearm=False):
    if doc.get("motion", {}).get(meta["owner"], {}).get("rig2d"):
        raise ValueError("骨架已建立，请在分件编辑器里单项更换素材")
    parts = state.get("cards", {}).get("parts", {})
    if any(not parts.get(str(index), {}).get("approved") for index in range(len(part_ids))):
        raise ValueError("先确认全部骨架分件")
    images = {}
    for index, part_id in enumerate(part_ids):
        asset = parts[str(index)]["asset"]
        piece = png(workshop.media(meta["id"], asset).read_bytes())
        if part_id == "head" and family == "quadruped":
            jaw = png(workshop.media(meta["id"], parts[str(len(part_ids))]["asset"]).read_bytes())
            piece = head_and_jaw(piece,jaw)
        images[part_id] = piece
    motion = doc.setdefault("motion", {}).setdefault(meta["owner"], dict(clips={}, skills=[]))
    if polearm:
        if family!="biped":raise ValueError("双手长柄装配需要双足人形")
        from studio_hiyori_atlas import fit_approved_polearm
        from studio_hiyori_workshop import bind
        rig, anchors=fit_approved_polearm(local,doc,images)
        bind(local,doc,meta["owner"],rig,anchors,initialize=True)
    else:
        rig = side_rig(family) if state.get("sideTemplate") else default(family)
        rig["clock"] = "authored60"
        if family == "biped":
            rig["returnToGuard"] = True
        files = {part_id:encode(ImageOps.contain(piece, PART_CANVAS[family].get(part_id, (58, 60)), Image.Resampling.LANCZOS))
                 for part_id,piece in images.items()}
        materialize(local, doc, rig, "trim", files)
        clips = bake(local, doc, rig)
        motion["clips"].update(clips)
        motion["rig2d"] = rig
        motion.setdefault("slots", {}).update({action: "rig2d-" + action for action in ORDINARY})
    motion.pop("cinemaActionOverrides", None)
    motion.pop("cinemaContact", None)
    row = doc[meta["table"]][0]
    idle = motion["clips"][motion["slots"]["idle"]]["frames"][0]["asset"]
    seed = state["input"]
    row.update(portrait=seed, icon=row.get("icon") or seed)
    if meta["table"] == "bosses":
        row["art"] = idle
    else:
        attack=row.get("attack") if polearm else idle
        row.update(idle=idle, attack=attack or idle, skill_icon=row.get("skill_icon") or seed)
    return commit(workshop, local, meta, doc, "单图分件套入骨架前")


def apply_side_stance(workshop, local, meta, doc, state):
    motion = doc.get("motion", {}).get(meta["owner"], {})
    if not motion.get("rig2d"):
        raise ValueError("先建立分件骨架，再绑定侧身全身原画")
    if motion["rig2d"].get("footwork"):
        raise ValueError("已绑定逐帧步法。请从步法编辑器调整实战动作")
    put_locomotion(motion, cards(state, "locomotion", LOCOMOTION))
    motion["rig2d"]["returnToGuard"] = True
    idle = motion["clips"][motion["slots"]["idle"]]["frames"][0]["asset"]
    row = doc[meta["table"]][0]
    row["art" if meta["table"] == "bosses" else "idle"] = idle
    return commit(workshop, local, meta, doc, "绑定侧身待机、移动、受击前")


def field_art(workshop, local, meta, doc, state, body):
    from studio_footwork import STRIDE, action_with
    from studio_creature_cinema import action_clip

    motion=doc.get("motion",{}).get(meta["owner"],{})
    rig=motion.get("rig2d",{})
    path=rig.get("footwork")
    if not path or not motion.get("ub_sequences"):
        raise ValueError("先建立分件动作和首版连播")
    original=deepcopy(motion)
    old_idle=action_clip(motion,"idle")[1]["frames"][0]["asset"]
    deck=cards(state,"locomotion",LOCOMOTION)
    put_locomotion(motion,deck)
    guard=deck[0]["asset"]
    _,attack=action_clip(motion,"attack")
    for index in (0,-1):
        if attack["frames"][index]["asset"]==old_idle:
            attack["frames"][index]["asset"]=guard
    for sequence in motion["ub_sequences"].values():
        for lane in sequence["tracks"]:
            if lane["kind"]!="actor" or lane.get("binding",{}).get("role")!="caster":
                continue
            for shot in lane["clips"]:
                if shot.get("asset")==old_idle:
                    shot["asset"]=guard
                for row in shot.get("images",[]):
                    if row["asset"]==old_idle:
                        row["asset"]=guard
        validate(sequence,doc["assets"])
    for action,source in (("run","advance"),("retreat","retreat")):
        poses=[dict(at=at,asset=deck[which]["asset"],pivotX=FOOT[0],pivotY=FOOT[1])
               for at,which in STRIDE[source]]
        if action=="retreat":
            terminal=attack["frames"][-1]
            poses[0].update(asset=terminal["asset"],pivotX=terminal.get("pivotX",FOOT[0]),
                            pivotY=terminal.get("pivotY",FOOT[1]))
        clip=motion["slots"]["run"] if action=="run" else path["retreatClip"]
        motion["clips"][clip]=action_with(poses,36)
    names=("idle","run","hurt")
    identity=revision(dict(source=original,applied=motion))
    if not body.get("confirm"):
        return dict(token=identity,old=old_idle,new=guard,slots={k:motion["slots"][k] for k in names},
                    contact=motion.get("cinemaContact",rig["contact"]))
    if body.get("token")!=identity:
        raise ValueError("站姿素材或动作已有更新，请重新核对前后画面")
    # Any lock referring to the replaced guard keeps its time and follows the new pose.
    for keys in state.get("ranges",{}).values():
        for end in ("leftPose","rightPose"):
            if keys.get(end,{}).get("asset")==old_idle:
                keys[end]["asset"]=guard
    row=doc[meta["table"]][0]
    row["idle" if meta["table"]=="characters" else "art"]=guard
    return dict(work=commit(workshop,local,meta,doc,"改用确认的战斗全身姿势前"))


def align_fixture_return(scene, actual_idle, boss):
    # Match the feet of the workbench trial's lead (first player or sole enemy).
    # The camera track stays exactly the same as in the comparison scene.
    cinema = scene["cinema"]
    at = cinema.get("fieldAt",cinema["returnAt"])-1
    tracks = {track["id"]:track for track in scene["tracks"]}
    caster = tracks["caster"]["clips"][-1]
    for clip, end_x, foot_y, height in (
        (caster,270 if boss else 568,460 if boss else 468,183.68 if boss else 170.82),
        (tracks["target"]["clips"][-1],632 if boss else 930,468 if boss else 460,170.82 if boss else 183.68),
    ):
        end = at-clip["start"]
        keys = [k for k in clip["keys"] if k["at"]<min(end,18)]
        keys[-1]["ease"]="smooth"
        end_scale = round(height/2.5)
        # Authored caster textures hold the foot at 276/320 of the canvas.
        # Bound native targets anchor directly at their foot.
        offset = height*(1-FOOT[1]/SIZE) if clip is caster else 0
        keys.append(dict(at=end,x=end_x,y=round(foot_y-192.5+offset),scale=end_scale,opacity=100))
        clip["keys"] = keys
    caster["images"][-1] = dict(at=caster["end"]-caster["start"]-1,asset=actual_idle)
    terminal = at-caster["start"]-3
    caster["images"].insert(len(caster["images"])-1,dict(at=terminal,asset=actual_idle))


def align_spray_contact(scene):
    from studio_bridge_seams import channel
    travel = next(track for track in scene["tracks"] if track["id"]=="stage-travel")
    hits = [event for event in events_at_frames(scene) if event["kind"]=="damage"]
    for clip, hit in zip(travel["clips"],hits):
        elapsed = hit["frame"]-clip["start"]
        if not 0 < elapsed < clip["end"]-clip["start"]:
            continue
        # The muzzle ember can lead. The broad flame touching the target cannot.
        past = dict(at=0)
        for field, fallback in (("x",600),("y",208),("scale",100),("opacity",100),("angle",0)):
            past[field]=channel(clip,field,elapsed,fallback)
        clip["keys"]=[past]+[dict(k,at=k["at"]-elapsed) for k in clip["keys"] if k["at"]>elapsed]
        images=clip.get("images",[])
        if images:
            visible=next(p for p in reversed(images) if p["at"]<=elapsed)
            clip["images"]=[dict(visible,at=0)]+[dict(p,at=p["at"]-elapsed) for p in images if p["at"]>elapsed]
        clip["start"]=hit["frame"]
        clip["contact"]=hit["id"]


def prepare_motion(workshop, local, meta, doc, state, inherit_rules=False, fill_candidates=False):
    """Use the same director's camera and mechanics, with the approved new actor art."""
    motion = doc.get("motion", {}).get(meta["owner"], {})
    if not motion.get("rig2d"):
        raise ValueError("先套入确认好的分件并保存骨架")
    if state.get("prepared") or motion.get("ub_sequences"):
        raise ValueError("已存在动作制作稿，请选择对应轨道编辑")
    cards = state.get("cards", {}).get("poses", {})
    if any(not cards.get(str(index), {}).get("approved") for index in (0, 4, 8, 11)):
        raise ValueError("请确认朝右预备、近侧出招、收势第一拍和朝右归位的姿势")
    first, last = [cards[str(index)]["asset"] for index in (0,11)]
    guard = motion["clips"].get(motion["slots"]["idle"] if fill_candidates else "side-idle")
    if guard:
        first = last = guard["frames"][0]["asset"]
    folder = workshop.library / meta["example"] / "pack"
    reference = read(folder / "document.json")
    model = reference["motion"][meta["table"] + "/" + meta["example"]]
    scene = deepcopy(model["ub_sequences"]["workflow-ub"])
    scene["tracks"] = [t for t in scene["tracks"] if t["id"] not in ("atmosphere", "angle-exposures", "key-art", "handoff-stroke")]
    for track in scene["tracks"]:
        if track["id"] != "caster":
            continue
        for clip in track["clips"]:
            clip.pop("parts", None)
            identifier = clip["id"]
            begin = 0 if identifier == "gather" else 4 if identifier == "strike-1" else 8
            end = 4 if identifier == "gather" else 11 if identifier == "regain" else 8
            clip["asset"] = first if identifier == "gather" else cards[str(begin)]["asset"]
            clip["images"] = [dict(at=0, asset=clip["asset"]),
                              dict(at=clip["end"]-clip["start"]-1, asset=last if identifier == "regain" else cards[str(end)]["asset"])]
            if identifier == "gather":
                # V3 hid this actor because an opaque illustration occupied the entire opening.
                # The new transparent actor is the subject of the shot from the first frame.
                for keyframe in clip["keys"]:
                    keyframe["opacity"] = 100
                peaks = clip["keys"][:2]
                a = dict(peaks[0], at=min(24, peaks[1]["at"] - 2), scale=218, ease="smooth")
                b = dict(peaks[0], at=min(53, peaks[1]["at"] - 1), scale=210, ease="smooth")
                if 0 < a["at"] < b["at"] < peaks[1]["at"]:
                    clip["keys"][1:1] = [a, b]
    using = set(asset_ids(scene, reference["assets"]))
    assets = {asset: reference["assets"][asset] for asset in using}
    resources = initial()
    resources["assets"] = assets
    import_blobs(resources, folder, local.draft.parent)
    doc["assets"].update(assets)
    motion["ub_sequences"] = {"workflow-ub": scene}
    motion["skills"] = deepcopy(model["skills"])
    for skill in motion["skills"]:
        skill["clip"] = "rig2d-attack"
    rig = motion["rig2d"]
    clock_fields=("clock","strikePin","hurtPin") if inherit_rules else ("clock",)
    for field in clock_fields:
        if field in model["rig2d"]:
            rig[field] = model["rig2d"][field]
    rig["contact"] = model.get("cinemaContact", model["rig2d"]["contact"])
    attack = timeline(motion, "attack")
    put_poses(motion, "attack", [dict(at=0,asset=first,pivotX=FOOT[0],pivotY=FOOT[1]),
               dict(at=attack["duration"]-1,asset=last,pivotX=FOOT[0],pivotY=FOOT[1])], attack["duration"])
    if "attack" not in motion.setdefault("cinemaActionOverrides", []):
        motion["cinemaActionOverrides"].append("attack")
    row = doc[meta["table"]][0]
    if inherit_rules:
        for field in ("hp", "attack_power", "defense", "speed", "growth", "skill_power",
                      "affinity", "position", "skill", "levels", "rules"):
            if field in reference[meta["table"]][0]:
                row[field] = deepcopy(reference[meta["table"]][0][field])
        idle = motion["clips"][motion["slots"]["idle"]]["frames"][0]["asset"]
        align_fixture_return(scene,idle,meta["table"]=="bosses")
    if meta["table"]=="bosses":
        align_spray_contact(scene)
    if fill_candidates:
        assemble_confirmed_poses(local,doc,motion,state,meta["table"]=="bosses",inherit_rules)
    validate(scene, doc["assets"])
    state["prepared"] = True
    return commit(workshop, local, meta, doc, "建立同机位的两端姿势前")


def assemble_confirmed_poses(local, doc, motion, state, boss, inherit_rules):
    """Build a first playback from the approved drawings and keep its endpoints."""
    contact_pose=7 if boss else 6
    candidates=cards(state,"poses",TURN_POSES)
    if not all(row.get("approved") for row in candidates):
        raise ValueError("首版连播需要先确认姿势表中的 12 张图")
    keys=["attack",*(row["key"] for row in options(motion) if row["key"].startswith("workflow-ub/caster/"))]
    result={}
    for key in keys:
        section=timeline(motion,key)
        left,right=section["poses"][0],section["poses"][-1]
        locks=dict(left=left["at"],right=right["at"],leftPose=left,rightPose=right)
        suggested=suggested_poses(section,locks,candidates,contact_pose)
        exposures={row["at"]:row for row in section["poses"]}
        for drawing in suggested:
            at=drawing["at"]
            exposures[at]=dict(left,at=at,asset=drawing["asset"])
        put_poses(motion,key,[exposures[at] for at in sorted(exposures)],section["duration"])
        marks=sorted(drawing["at"] for drawing in suggested)
        state.setdefault("ranges",{})[key]=dict(locks,confirmed=marks)
        result[key]=marks
    if not inherit_rules:
        # The imported figure may use different body proportions or weapon length.
        from studio_hiyori_atlas import landmark
        section=timeline(motion,"attack")
        hit=section["marks"][0]["frame"]
        drawing=next(row for row in reversed(section["poses"]) if row["at"]<=hit)
        source=(local.draft.parent/"blobs"/doc["assets"][drawing["asset"]]["file"]).read_bytes()
        image=png(source)
        x,y=landmark(image,.985,vertical=True)
        motion["rig2d"]["strikePin"]={"x":round(x/image.width,6),"y":round(y/image.height,6)}
    state["firstPlayback"]=result


def suggested_poses(section, limits, candidates, contact_pose):
    if "left" not in limits or "right" not in limits:
        return []
    left, right = limits["left"], limits["right"]
    exists = {pose["at"] for pose in section["poses"]}
    cards_by_order = {row["index"]: row for row in candidates if row.get("approved")}
    key = section["key"]
    clip = key.split("/")[-1]
    order = list(range(1, 11))
    if clip == "gather":
        order = list(range(1, 4))
    elif clip == "regain":
        order = [9, 10]
    elif clip.startswith("strike-"):
        order = [5, 6, 7] if clip == "strike-1" else [9, 4, 5, 6, 7]
    hit = next((m["frame"] - section["start"] for m in section["marks"]
                if m.get("kind", "damage") == "damage"), None)
    previous = left
    proposals = []
    contact_index = order.index(contact_pose) if contact_pose in order and hit is not None and left < hit < right else None
    for i, index in enumerate(order):
        if index not in cards_by_order:
            continue
        at = left + round((i + 1) * (right - left) / (len(order) + 1))
        if contact_index is not None:
            if i <= contact_index:
                at = left + round((i + 1) * (hit - left) / (contact_index + 1))
            else:
                at = hit + round((i - contact_index) * (right - hit) / (len(order) - contact_index))
        if at in exists or at <= previous or at >= right:
            continue
        proposals.append(dict(at=at, **cards_by_order[index]))
        previous = at
    return proposals


def low_strike(workshop,local,meta,doc,state,body):
    motion=doc.get("motion",{}).get(meta["owner"],{})
    scene=motion.get("ub_sequences",{}).get(body.get("slot","workflow-ub"))
    if not scene or motion.get("rig2d",{}).get("family")!="biped":
        raise ValueError("请先建立双足角色的 UB")
    before_events=events_at_frames(scene)
    hit=next((e for e in before_events if e["id"]==body.get("event") and e["kind"]=="damage"),None)
    if not hit:
        raise ValueError("请选择一个已有的扣血段")
    caster=next(t for t in scene["tracks"] if t["kind"]=="actor" and t.get("binding",{}).get("role")=="caster")
    clip=next((s for s in caster["clips"] if s["start"]<hit["frame"]<s["end"]-1 and s.get("images") and not s.get("parts")),None)
    if not clip:
        raise ValueError("当前命中需要包含前后过渡的可修改原画段")
    current={i:row for i,row in enumerate(cards(state,"low",LOW_POSES)) if row.get("approved")}
    indices=[integer(body.get(name),0,len(LOW_POSES)-1,"低位姿势") for name in ("lead","strike","follow")]
    if any(i not in current for i in indices):
        raise ValueError("先逐张确认需要的低位出招图")
    frames=[]
    at=hit["frame"]-clip["start"]
    duration=clip["end"]-clip["start"]
    lead=max(1,at-4)
    follow=min(duration-2,at+3)
    end=min(duration-1,at+7)
    if not lead<at<follow<end:
        raise ValueError("这一段的接触离切镜太近，无法在内部放入三张姿势")
    keys={p["at"]:dict(p) for p in clip["images"]}
    restore=next(p for p in reversed(clip["images"]) if p["at"]<=end)
    limit=state.get("ranges",{}).get(body.get("slot","workflow-ub")+"/"+caster["id"]+"/"+clip["id"],{})
    if any(lead<=point<end for point in (limit.get("left",0),limit.get("right",duration-1))):
        raise ValueError("区间内有锁定的两端，请保留原画或先在时间轴调整范围")
    for tick,index in zip((lead,at,follow),indices):
        old=next(p for p in reversed(clip["images"]) if p["at"]<=tick)
        frames.append(dict(frame=clip["start"]+tick,before=old["asset"],after=current[index]["asset"]))
    revised={i:p for i,p in keys.items() if i<lead or i>=end}
    for frame in frames:
        tick=frame["frame"]-clip["start"]
        revised[tick]=dict(at=tick,asset=frame["after"])
    revised.setdefault(end,dict(restore,at=end))
    resulting=[revised[i] for i in sorted(revised)]
    token=revision(dict(scene=scene,result=resulting))
    report=dict(token=token,frame=hit["frame"],poses=frames,window=[clip["start"]+lead,clip["start"]+end])
    if not body.get("confirm"):
        return report
    if body.get("token")!=token:
        raise ValueError("分镜或候选图已有改动，请重新核对")
    clip["images"]=resulting
    assert events_at_frames(scene)==before_events
    validate(scene,doc["assets"])
    return dict(work=commit(workshop,local,meta,doc,"替换低位接触前后的三张姿势前"))


def diagnostic_projection(doc, owner):
    """Freeze an isolated diagnostic copy with only authored action and camera posing."""
    result = deepcopy(doc)
    for sequence in result.get("motion", {}).get(owner, {}).get("ub_sequences", {}).values():
        legacy_plates = any(track["id"] == "angle-exposures" for track in sequence["tracks"])
        for track in sequence["tracks"]:
            for clip in track["clips"]:
                if track["kind"] == "effect" or legacy_plates and track["id"] == "atmosphere":
                    clip["muted"] = True
                if track["kind"] == "camera":
                    for keyframe in clip.get("keys", ()):
                        keyframe.pop("strength", None)
                if legacy_plates and track.get("binding", {}).get("role") == "caster":
                    # In V3 an opaque effect plate covered the actor for much of the
                    # opening. Make the actual underlying poses visible for diagnosis.
                    for keyframe in clip.get("keys", ()):
                        if "opacity" in keyframe:
                            keyframe["opacity"] = 100
    return result


def contact_preview(doc, owner, body):
    motion = doc["motion"][owner]
    slot = body.get("slot", "workflow-ub")
    scene = motion["ub_sequences"][slot]
    events = events_at_frames(scene)
    choices = [e for e in events if e["kind"] in SETTLEMENT and not e.get("contact")]
    if body.get("lead") is None:
        return {"events": choices, "duration": scene["duration"]}
    primary = next((e for e in choices if e["id"] == body["lead"]), None)
    if primary is None:
        raise ValueError("请选择一个可独立调整的结算点")
    before = primary["frame"]
    after = integer(body["at"], 0, scene["duration"] - 1, "建议接触帧")
    sounds = [e["id"] for e in events if e["kind"] == "sound" and e.get("contact") == primary["id"]]
    related = [clip["id"] for track in scene["tracks"] for clip in track["clips"]
               if (track["kind"] in ("actor","effect") and clip.get("contact") == primary["id"]) or
               (track["kind"]=="actor" and clip.get("pose")=="hurt" and not clip.get("contact") and clip["start"]==before)]
    result = plan_contact(scene, doc["assets"], native=slot == "native", lead=primary["id"],
                          frame=after, linked_events=sounds, linked_clips=related)
    caster = next((track for track in scene["tracks"] if track.get("binding", {}).get("role") == "caster"), None)
    def art_at(at):
        active = next((c for c in (caster or {}).get("clips", []) if c["start"] <= at < c["end"]), None)
        if active:
            return next((p["asset"] for p in reversed(active.get("images", ()))
                         if p["at"] <= at - active["start"]), active.get("asset"))
        return None
    return dict(result, before=before, after=after, beforeArt=art_at(before), afterArt=art_at(after),
                fingerprint=revision(dict(scene=scene, proposed=result["sequence"])))


def put_pose_range(workshop, local, meta, doc, state, body):
    motion = doc["motion"][meta["owner"]]
    key = body["key"]
    section = timeline(motion, key)
    if body.get("poseRevision") != revision(section["poses"]):
        raise ValueError("时间轴已变化，请先重新核对要保存的帧")
    points = {p["at"]: p for p in section["poses"]}
    limits = state.setdefault("ranges", {}).setdefault(key, {})
    op = body["op"]
    if op == "lock":
        left = integer(body["left"], 0, section["duration"] - 2, "起止位置")
        right = integer(body["right"], left + 1, section["duration"] - 1, "结束位置")
        if left not in points or right not in points:
            raise ValueError("请选择已有曝光作为两端")
        if (left, right, points[left], points[right]) != (limits.get("left"), limits.get("right"),
                                                          limits.get("leftPose"), limits.get("rightPose")):
            limits.pop("job", None)
            limits.pop("candidates", None)
        limits.update(left=left, right=right, leftPose=points[left], rightPose=points[right])
        return None
    left, right = limits.get("left"), limits.get("right")
    if left not in points or right not in points:
        raise ValueError("请先锁定当前时间轴上的起止姿势")
    if (points[left], points[right]) != (limits.get("leftPose"), limits.get("rightPose")):
        raise ValueError("起止姿势已被其他编辑修改，请重新核对后锁定")
    changes = body["changes"]
    if not isinstance(changes, list) or not 1 <= len(changes) <= 24 or op == "single" and len(changes) != 1:
        raise ValueError("逐帧编辑只能确认一个位置，补中间姿势最多一次确认 24 个位置")
    confirmed = set(limits.get("confirmed", []))
    updated = set()
    for change in changes:
        at = integer(change["at"], left + 1, right - 1, "中间帧")
        if at in updated:
            raise ValueError("同一帧只能放一张原画")
        if op == "fill" and (at in points or at in confirmed):
            raise ValueError("批量补帧只能补空位。已选原画可在单帧中单独调整。")
        asset = change["asset"]
        if not doc["assets"].get(asset, {}).get("file", "").endswith(".png"):
            raise ValueError("请选择这份稿中的 PNG")
        previous = max((p for p in points if p <= at), default=left)
        current_pose = points[previous]
        if op == "single" and at + 1 < right and at + 1 not in points:
            # A one-tick edit only changes that tick, even inside a held exposure.
            points[at + 1] = dict(current_pose, at=at + 1)
        points[at] = dict(current_pose, at=at, asset=asset)
        updated.add(at)
    limits["confirmed"] = sorted(confirmed | updated)
    put_poses(motion, key, [points[at] for at in sorted(points)], section["duration"])
    if key in ORDINARY:
        overrides = motion.setdefault("cinemaActionOverrides", [])
        if key not in overrides:
            overrides.append(key)
    else:
        slot = key.split("/")[0]
        validate(motion["ub_sequences"][slot], doc["assets"], native=slot == "native")
    return commit(workshop, local, meta, doc, "确认中间姿势前")


def generate_range(workshop, local, meta, doc, state, body):
    key = body["key"]
    section = timeline(doc["motion"][meta["owner"]], key)
    poses = {p["at"]: p for p in section["poses"]}
    state_row = state.get("ranges", {}).get(key, {})
    left, right = state_row.get("left"), state_row.get("right")
    if (left not in poses or right not in poses or
            poses[left] != state_row.get("leftPose") or poses[right] != state_row.get("rightPose")):
        raise ValueError("请先确认并锁定两个有效的起止姿势")
    if body["op"] == "range-generate":
        free = [at for at in range(left + 1, right) if at not in poses]
        if not free:
            raise ValueError("这个区间没有可补的空位")
        amount = min(len(free), 4)
        ticks = [free[(2 * i + 1) * len(free) // (2 * amount)] for i in range(amount)]
        references = Image.new("RGBA", (800,400))
        for i, exposure in enumerate((poses[left], poses[right])):
            picture = ImageOps.contain(png(workshop.media(meta["id"], exposure["asset"]).read_bytes()),
                                       (390,392), Image.Resampling.LANCZOS)
            references.alpha_composite(picture, (i * 400 + (400-picture.width)//2, (400-picture.height)//2))
        prompt = ("左图是锁定的起势，右图是锁定的结束姿势。只画中间的新姿势。"
                  f"输出4列×3行等分透明PNG，按先后在第一行从左到右的前{amount}格。"
                  "脚底基线、造型、颜色、机位要接得上，近侧与远侧肢体透视逐张变化。"
                  "每格独立完整小人，除第一行指定格位置外全透明。"
                  "无拖尾、火光、文字、格线或额外角色。局部调整说明：" + str(body.get("notes",""))[:1500]
                  + "\n" + (HUMANOID_FACING if meta["table"] == "characters" else COMBAT_FACING))
        job = start(local.directory, prompt, "turn-range", encode(references))
        state_row["job"] = dict(id=job["job"], frames=ticks, left=poses[left], right=poses[right])
        return job, None
    job = state_row.get("job")
    if not job or (job["left"], job["right"]) != (poses[left], poses[right]):
        raise ValueError("这次生成的结果属于另一组起止姿势")
    result = poll(local.directory, job["id"])
    if result["status"] != "ready":
        return result, None
    pictures = cells(png(b64decode(result.pop("data"))), len(job["frames"]))
    candidates = []
    for at, (picture, edge) in zip(job["frames"], pictures):
        if at in poses or at in state_row.get("confirmed", ()):
            continue
        asset = save_picture(local, doc, f"区间过渡 F{section['start']+at}.png", frame_sprite(picture))
        candidates.append(dict(at=at,asset=asset,label="从锁定两端生成",touchesCell=edge))
    state_row["candidates"] = candidates
    return result, commit(workshop, local, meta, doc, "取回区间过渡原画前")


def joint_frame(workshop, local, meta, doc, state, body):
    key, part = body["key"], body["part"]
    motion = doc["motion"][meta["owner"]]
    section = timeline(motion,key)
    at = integer(body["at"], 0, section["duration"] - 1, "片段内帧号")
    rig = deepcopy(motion["rig2d"])
    action = key if key in ORDINARY else "attack"
    curve = rig["actions"][action]
    pose_at = min(curve["duration"]-1, round(at*(curve["duration"]-1)/max(section["duration"]-1,1)))
    rotation = integer(body["rotation"], -120, 120, "角度改变量")
    dx = integer(body["x"], -120, 120, "横向改变量")
    dy = integer(body["y"], -120, 120, "纵向改变量")
    overlays = {}
    if part == "jaw":
        parts = state.get("cards",{}).get("parts",{})
        if rig["family"] != "quadruped" or not parts.get("10") or not parts.get("11"):
            raise ValueError("须先确认四足的上颌和下颌分件")
        head, jaw = (png(workshop.media(meta["id"], parts[index]["asset"]).read_bytes()) for index in ("10","11"))
        altered = head_and_jaw(head, jaw, rotation, dx*3, dy*3)
        original = next(v for v in rig["parts"] if v["id"]=="head")
        size = doc["assets"][original["asset"]]
        overlays["head"] = altered.resize((size["width"],size["height"]),Image.Resampling.LANCZOS)
    else:
        if part not in {p["id"] for p in rig["parts"]}:
            raise ValueError("请选择该骨架的关节")
        lines = curve["keys"].setdefault(part,[])
        old_r, old_x, old_y = interpolate(lines, pose_at)
        lines[:] = [line for line in lines if line["at"]!=pose_at]
        lines.append(dict(at=pose_at,r=old_r+rotation,dx=old_x+dx,dy=old_y+dy))
        lines.sort(key=lambda point:point["at"])
    image, points = render_pose(local,doc,rig,action,pose_at,image_overrides=overlays)
    data = encode(image)
    snapshot = revision(dict(base=revision(section["poses"]),rig=motion["rig2d"],at=at,part=part,
                             rotation=rotation,x=dx,y=dy))
    if body["op"]=="joint-preview":
        return {"image":b64encode(data).decode(),"joints":points,"fingerprint":snapshot}
    if body.get("fingerprint")!=snapshot:
        raise ValueError("先确认这次单帧关节预览")
    asset = put(local,doc,f"关节修正 F{section['start']+at}.png",data,image.size)
    view = put_pose_range(workshop,local,meta,doc,state,
                          dict(body,op="single",changes=[dict(at=at,asset=asset)]))
    return {"work":view}


def handle(workshop, body):
    with _lock:
        if body.get("op") == "example":
            return copy_example(workshop, body)
        return _handle(workshop, body)


def copy_example(workshop, body):
    from studio_creature_workshop import TYPES, swap_owner
    example = body.get("example")
    if example not in TYPES:
        raise ValueError("请选择示例角色或 Boss")
    leaf = "transition" if body.get("variant") == "transition" else "example"
    library = transition_library(workshop.studio) if leaf == "transition" else LESSONS
    folder = library / example / leaf
    if not (folder / "document.json").is_file():
        raise ValueError("此示例还在隔离验收")
    recipe = read(folder / "recipe.json")
    document = read(folder / "document.json")
    blank = workshop.create(dict(example=example, name=recipe["name"]))
    local, meta, _, _ = workshop.context({"project":blank["project"]["id"]})
    copy = swap_owner(document, recipe["actor"], meta["actor"], meta["table"])
    import_blobs(copy, folder, local.draft.parent)
    local.save(copy)
    atomic_json(local.directory / "turn-authoring.json", read(folder / "turn-authoring.json"))
    return {"work":workshop.finish(local, meta)}


def _handle(workshop, body):
    op = body.get("op", "read")
    local, meta, doc, _ = workshop.context(body, check=op not in
        ("read", "poll", "contact-preview", "joint-preview", "footwork-read", "footwork-preview", "paint-preview",
         "transition-read", "transition-preview"))
    path = local.directory / "turn-authoring.json"
    state = read(path) if path.is_file() else {}
    # A portable puppet retains its original design image inside the bound rig.
    if not state.get("input"):
        source=doc.get("motion",{}).get(meta["owner"],{}).get("rig2d",{}).get("hiyoriStyle",{}).get("source")
        if source and source in doc["assets"]:
            state["input"]=source
    family = "biped" if meta["table"] == "characters" else "quadruped"
    part_ids = [row[0] for row in TEMPLATES[family]]
    groups = {"poses": TURN_POSES, "parts": [PARTS[key] for key in part_ids]}
    if state.get("sideTemplate"):
        groups["locomotion"] = LOCOMOTION
        if family=="biped":
            groups["low"] = LOW_POSES
    if family == "quadruped":
        groups["parts"].append("下颌（用于头部组装）")
    view = None
    if op.startswith("transition-"):
        from studio_creature_transition import PRESETS, apply_presets, edit, frame_view
        motion=doc.get("motion",{}).get(meta["owner"],{})
        if op == "transition-setup":
            if not motion.get("rig2d",{}).get("footwork"):
                raise ValueError("先绑定左右站姿和支撑脚模板")
            available={row["key"] for row in options(motion)}
            if not set(PRESETS[family])<=available:
                raise ValueError("此示例缺少普通攻击或 UB 演员区间")
            count=apply_presets(local,doc,motion,family,state)
            if not count:
                raise ValueError("这些过渡帧已存在，可选中单独调整")
            view=commit(workshop,local,meta,doc,"套入转身与收招的中间姿势前")
            atomic_json(path,state)
            return dict(work=view,frames=count)
        key=body.get("key","")
        if key != "attack" and not key.startswith("workflow-ub/caster/"):
            raise ValueError("请选择普攻或 UB 施放者的原画轨")
        if op == "transition-read":
            return frame_view(motion,family,state,key,body.get("at",0))
        if op == "transition-preview":
            return edit(local,doc,motion,family,state,body)
        if op == "transition-save":
            edit(local,doc,motion,family,state,body)
            view=commit(workshop,local,meta,doc,"单独调整过渡帧前")
            atomic_json(path,state)
            return dict(work=view)
        raise ValueError("未知的过渡姿势操作")
    if op == "read":
        motion = doc.get("motion", {}).get(meta["owner"], {})
        sections = options(motion)
        key = body.get("key")
        current = timeline(motion, key) if key and any(row["key"] == key for row in sections) else None
        if current:
            current["poseRevision"] = revision(current["poses"])
            limits = state.get("ranges", {}).get(key, {})
            if "candidates" in limits:
                existing = {p["at"] for p in current["poses"]}
                current["suggestions"] = [p for p in limits["candidates"] if p["at"] not in existing]
            else:
                contact_pose = 7 if family == "quadruped" else 6
                current["suggestions"] = suggested_poses(current, limits, cards(state, "poses", TURN_POSES),contact_pose)
            current["rangeJob"] = limits.get("job", {}).get("id")
        return dict(input=state.get("input"), sideTemplate=bool(state.get("sideTemplate")),
                    sideBound=motion.get("slots", {}).get("idle")=="side-idle",
                    footwork=bool(motion.get("rig2d",{}).get("footwork")),
                    transition=motion.get("rig2d",{}).get("family") in ("biped","quadruped"),
                    transitionTutorial=(transition_library(workshop.studio)/
                        ("transition-editor-boss.mp4" if family=="quadruped" else "transition-editor.mp4")).is_file(),
                    combatPaint=len(state.get("combatPaint",{}).get("map",{})),
                    jobs=state.get("jobs", {}), ranges=state.get("ranges", {}),
                    groups={key: cards(state, key, labels) for key, labels in groups.items()},
                    sections=sections, current=current)
    if op=="field-art":
        view=field_art(workshop,local,meta,doc,state,body)
        if body.get("confirm"):
            atomic_json(path,state)
        return view
    if op=="low-strike":
        return low_strike(workshop,local,meta,doc,state,body)
    if op in ("paint-preview","paint-apply"):
        import studio_combat_paint as paint
        if op=="paint-preview":
            return paint.sample(local,doc,meta,state)
        count=paint.apply(local,doc,meta,state)
        view=commit(workshop,local,meta,doc,"整套战斗原画统一着色前")
        atomic_json(path,state)
        return dict(work=view,frames=count)
    if op.startswith("footwork-"):
        import studio_footwork as feet
        motion=doc.get("motion",{}).get(meta["owner"],{})
        if op=="footwork-setup":
            feet.setup(workshop,local,meta,doc,state)
            return dict(work=commit(workshop,local,meta,doc,"套入支撑足、换重与收势模板前"))
        if not motion.get("rig2d",{}).get("footwork"):
            raise ValueError("请先套入逐帧步法模板")
        track=body.get("track","run")
        if track not in feet.TRACKS or track=="ub" and not feet.recovery(motion):
            raise ValueError("请选择已有的动作轨道")
        if op=="footwork-read":
            return feet.view(motion,track,body.get("at",0))
        if op=="footwork-preview":
            return feet.edit(workshop,local,meta,doc,body)
        if op=="footwork-save":
            feet.edit(workshop,local,meta,doc,body)
            return dict(work=commit(workshop,local,meta,doc,"单帧移动支撑足与肩胯前"))
        raise ValueError("未知步法编辑操作")
    if op in ("contact-preview", "contact-confirm"):
        result = contact_preview(doc, meta["owner"], body)
        if op == "contact-preview":
            result.pop("sequence", None)
            return result
        if body.get("fingerprint") != result["fingerprint"]:
            raise ValueError("先核对这次原命中帧及建议帧的对照")
        doc["motion"][meta["owner"]]["ub_sequences"][body.get("slot", "workflow-ub")] = result["sequence"]
        return dict(work=commit(workshop, local, meta, doc, "确认移动受击、音效与扣血前"))
    if op in ("joint-preview","joint-confirm"):
        response=joint_frame(workshop,local,meta,doc,state,body)
        if op=="joint-confirm":
            atomic_json(path,state)
        return response
    if op == "source":
        asset = body["asset"]
        if not doc["assets"].get(asset, {}).get("file", "").endswith(".png"):
            raise ValueError("先导入一张设定 PNG")
        state["input"] = asset
    elif op == "side-template":
        state["sideTemplate"] = True
    elif op == "side-bind":
        if not state.get("sideTemplate"):
            raise ValueError("先启用侧身战斗模板")
        view = apply_side_stance(workshop, local, meta, doc, state)
    elif op in ("lock", "single", "fill"):
        view = put_pose_range(workshop, local, meta, doc, state, body)
    elif op in ("range-generate", "range-receive"):
        result, view = generate_range(workshop, local, meta, doc, state, body)
        atomic_json(path, state)
        return dict(result, work=view)
    elif op in ("rig","rig-polearm"):
        if family=="quadruped" and not state.get("cards",{}).get("parts",{}).get(str(len(part_ids)),{}).get("approved"):
            raise ValueError("请确认下颌图后再组装四足骨架")
        view = apply_rig(workshop, local, meta, doc, state, family, part_ids,polearm=op=="rig-polearm")
    elif op == "prepare":
        view = prepare_motion(workshop,local,meta,doc,state,body.get("inheritRules") is True,
                              body.get("fillCandidates") is True)
    else:
        group = body.get("group")
        if group not in groups:
            raise ValueError("请选择姿势表或分件表")
        labels = groups[group]
        if op == "generate":
            if not state.get("input"):
                raise ValueError("先确认唯一的设定图")
            seed = workshop.media(meta["id"], state["input"]).read_bytes()
            job = start(local.directory, direction(group, labels, str(body.get("notes", "")), family), "turn-" + group, seed)
            state.setdefault("jobs", {})[group] = job["job"]
            atomic_json(path, state)
            return job
        if op == "poll":
            return poll(local.directory, state["jobs"][group])
        if op in ("atlas", "use-generated"):
            if op == "use-generated":
                result = poll(local.directory, state["jobs"][group])
                if result["status"] != "ready":
                    raise ValueError("等待生成结果后再拆格")
                data = result["data"]
            else:
                data = body["image"]
            save_card_grid(local, doc, state, group, labels, b64decode(data, validate=True))
            view = commit(workshop, local, meta, doc, "暂存候选分件和姿势前")
        elif op in ("approve", "replace"):
            index = integer(body["index"], 0, len(labels) - 1, "素材位置")
            target = state.setdefault("cards", {}).setdefault(group, {})
            if op == "approve":
                row = target.get(str(index))
                if row is None:
                    raise ValueError("当前槽位还没有图片")
                row["approved"] = bool(body.get("approved", True))
            else:
                picture = png(b64decode(body["image"], validate=True))
                bounds = picture.getchannel("A").getbbox()
                if bounds is None:
                    raise ValueError("不能使用全透明图")
                if group == "parts":
                    picture = picture.crop(bounds)
                elif group == "locomotion" and picture.size != (SIZE, SIZE):
                    picture = frame_sprite(picture)
                asset = save_picture(local, doc, labels[index] + ".png", picture)
                target[str(index)] = dict(asset=asset, approved=False, touchesCell=False)
                view = commit(workshop, local, meta, doc, "替换单项候选原画前")
        else:
            raise ValueError("未知的转身制作操作")
    atomic_json(path, state)
    return dict(work=view, state=state)
