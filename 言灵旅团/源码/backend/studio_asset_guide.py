"""Preflight media in memory and commit only explicitly selected changes."""
from collections import OrderedDict
from io import BytesIO
from pathlib import Path, PurePosixPath
from secrets import token_hex
from zipfile import ZipFile, ZIP_DEFLATED
import base64
import hashlib
import json
import mimetypes
import os
import posixpath
import re
import shutil
import stat
import tempfile
import time

from PIL import Image, ImageOps, ImageDraw, UnidentifiedImageError

from content_runtime import ROOT, atomic_json, integer, key, name, read, validate
from studio_motion_import import archive
from studio_reliable import EditConflict, merge_edit, revision

MIB = 1024 * 1024
LIMIT = 20 * MIB
IMAGES = (".png", ".jpg", ".jpeg", ".webp", ".bmp")
MODEL_SUFFIX = (".json", ".moc3", *IMAGES, ".wav", ".mp3", ".cmo3", ".can3", ".txt")
SAMPLE = ROOT / "studio-ui/vendor/live2d-simple.zip"


def slot(label, purpose, width, height, *, required=True, alpha=True, aliases=()):
    return dict(label=label, purpose=purpose, size=[width, height], required=required, alpha=alpha, aliases=aliases)


SLOTS = {
    "characters": {
        "portrait": slot("全身立绘", "主页看板、角色详情与演出切入。人物全身放在安全线内。", 768, 1024, aliases=("portrait", "立绘", "全身立绘")),
        "icon": slot("角色头像", "角色列表、编队与战斗头像。脸部置于中央。", 256, 256, aliases=("icon", "avatar", "头像")),
        "idle": slot("战斗待机", "战斗舞台静止小人。双脚靠近底部中央，四周保留透明边。", 384, 384, aliases=("actor", "idle", "sprite", "待机", "2d小人")),
        "attack": slot("战斗攻击", "战斗攻击姿态。与待机使用同画布和脚底基准。", 384, 384, aliases=("attack", "攻击", "普攻")),
        "skill_icon": slot("技能图标", "技能列表中的图标。重要图形避开四周。", 128, 128, aliases=("skill_icon", "skill-icon", "技能图标")),
    },
    "bosses": {
        "art": slot("战斗小人", "冒险与黎明界的首领展示及战斗舞台。双脚靠近底部中央。", 512, 512, aliases=("art", "boss", "actor", "idle", "sprite", "boss立绘", "战斗素材", "待机")),
        "portrait": slot("首领立绘", "管理器内的首领立绘对照，可作为演出素材使用。", 768, 1024, required=False, aliases=("portrait", "立绘", "全身立绘")),
        "icon": slot("首领头像", "管理器内的首领头像对照，可绑定到支持该图片的模板位置。", 256, 256, required=False, aliases=("icon", "avatar", "头像")),
    },
}


def clean_member(value):
    if not isinstance(value, str) or not value or len(value) > 240:
        raise ValueError("文件名无效")
    value = value.replace("\\", "/")
    path = PurePosixPath(value)
    if path.is_absolute() or ":" in value or "\x00" in value or ".." in path.parts or not path.parts:
        raise ValueError("文件路径必须在导入包内")
    if any(part.endswith((".", " ")) or re.fullmatch(r"(?:con|prn|aux|nul|com[1-9]|lpt[1-9])(?:\..*)?", part, re.I)
           or re.search(r'[<>|?*"\x00-\x1f]',part) for part in path.parts):
        raise ValueError("导入包包含 Windows 无法保存的文件名")
    return path.as_posix()


def bundle_files(rows, *, local=False):
    if not isinstance(rows, list) or not 0 < len(rows) <= 500:
        raise ValueError("请选择 1 到 500 个文件")
    files, seen = {}, set()
    total = 0
    archive_limit = 128 * MIB if local else LIMIT
    total_limit = 256 * MIB if local else 64 * MIB
    file_limit = 96 * MIB if local else LIMIT

    def add(path, data):
        nonlocal total
        path = clean_member(path)
        if path.casefold() in seen:
            raise ValueError("包内存在同名文件 · " + path)
        seen.add(path.casefold())
        total += len(data)
        if len(seen) > 500 or total > total_limit:
            raise ValueError(f"解包后最多 500 个文件，合计不超过 {total_limit // MIB} MiB")
        files[path] = data

    for row in rows:
        path = clean_member(row["name"])
        data = row["raw"] if local else base64.b64decode(row["data"], validate=True)
        limit = archive_limit if Path(path).suffix.lower() == ".zip" else file_limit
        if not data or len(data) > limit:
            raise ValueError(f"{path} 为空或超过 {limit // MIB} MiB")
        if Path(path).suffix.lower() == ".zip":
            with ZipFile(BytesIO(data)) as package:
                for entry in package.infolist():
                    if not entry.is_dir():
                        if stat.S_ISLNK(entry.external_attr >> 16):
                            raise ValueError("ZIP 包含链接 · " + entry.filename)
                        if entry.file_size > file_limit or total + entry.file_size > total_limit:
                            raise ValueError(f"ZIP 展开后超出大小限制 · {entry.filename}")
                        add(entry.filename, package.read(entry))
        else:
            add(path, data)
    return files


def load_image(raw):
    try:
        with Image.open(BytesIO(raw), formats=("PNG", "JPEG", "WEBP", "BMP")) as image:
            if max(image.size) > 4096:
                raise ValueError("图片宽和高分别须在 4096 像素以内")
            return ImageOps.exif_transpose(image).convert("RGBA"), image.format
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as error:
        raise ValueError("无法读取图片。支持 PNG、JPEG、WebP、BMP") from error


def png(image):
    output = BytesIO()
    image.save(output, format="PNG")
    return output.getvalue()


def image_dimensions(value):
    if (not isinstance(value, list) or len(value) != 2 or
            any(type(number) is not int or not 1 <= number <= 4096 for number in value)):
        raise ValueError("宽和高须为 1 到 4096 的整数")
    return tuple(value)


def inspect_image(raw, transform=None):
    image, source_format = load_image(raw)
    if transform:
        width, height = image_dimensions(transform["size"])
        mode = transform["mode"]
        if mode == "contain":
            canvas = Image.new("RGBA", (width, height))
            scaled = ImageOps.contain(image, (width, height), Image.Resampling.LANCZOS)
            canvas.paste(scaled, ((width - scaled.width) // 2, (height - scaled.height) // 2))
            image = canvas
        elif mode == "cover":
            position = transform.get("center", [.5, .5])
            if len(position) != 2 or not all(type(p) in (float, int) and 0 <= p <= 1 for p in position):
                raise ValueError("裁切锚点须在 0 到 1 之间")
            image = ImageOps.fit(image, (width, height), Image.Resampling.LANCZOS, centering=tuple(position))
        else:
            raise ValueError("请选择等比缩放或裁切")
    alpha = image.getchannel("A")
    box = alpha.getbbox()
    if box is None:
        raise ValueError("图片完全透明")
    report = dict(size=list(image.size), format="PNG" if transform else source_format,
                  transparent=alpha.getextrema()[0] < 255,
                  margins=[box[0], box[1], image.width - box[2], image.height - box[3]])
    return image, report


def sample_image(size, label):
    width, height = image_dimensions(size)
    sample = Image.new("RGBA", (width, height))
    draw = ImageDraw.Draw(sample)
    pad = max(1, round(min(size) * .1))
    draw.rounded_rectangle((pad, pad, max(pad, width-pad-1), max(pad, height-pad-1)),
                           radius=pad, fill="#729cc6", outline="#204779", width=max(1, pad//10))
    draw.ellipse((width*.33, height*.24, width*.67, height*.58), fill="#d7eafb")
    draw.line((width*.15, height*.82, width*.85, height*.82), fill="#fcf2c8", width=max(1, pad//9))
    if min(size) >= 70:
        draw.text((width//2, int(height*.69)), label[:40].encode("ascii", "replace").decode(), fill="white", anchor="mm")
    return png(sample)


def model_report(files, entry):
    """Resolve references relative to the entry and propose unambiguous repairs."""
    if entry not in files or not entry.lower().endswith(".model3.json"):
        raise ValueError("请选择 .model3.json 入口")
    try:
        model = json.loads(files[entry].decode("utf-8-sig"))
        refs = model["FileReferences"]
        if model.get("Version") != 3 or not isinstance(refs, dict):
            raise ValueError
    except (KeyError, TypeError, ValueError) as error:
        raise ValueError("无法读取模型入口 · " + entry) from error
    parent = posixpath.dirname(entry)
    listed, missing, repairs = [], [], []
    motion, expression = [], []

    def link(container, index, label, suffixes, repair=False):
        raw = container.get(index) if isinstance(container, dict) else container[index]
        if not isinstance(raw, str) or not raw or raw.startswith(("/", "\\")) or ":" in raw:
            missing.append({"type": label, "path": str(raw or index)})
            return None
        relative = posixpath.normpath(posixpath.join(parent, raw.replace("\\", "/")))
        if relative == ".." or relative.startswith("../") or not relative.lower().endswith(suffixes):
            missing.append({"type": label, "path": raw})
            return None
        if relative not in files:
            same = [path for path in files if Path(path).name.casefold() == Path(relative).name.casefold() and path.lower().endswith(suffixes)]
            if repair and len(same) == 1:
                selected = same[0]
                replacement = posixpath.relpath(selected, parent or ".")
                repairs.append({"from": relative, "to": selected, "reference": replacement})
                container[index] = replacement
                relative = selected
            else:
                missing.append({"type": label, "path": relative})
                return None
        listed.append({"type": label, "path": relative, "reference": container[index]})
        return relative

    moc = link(refs, "Moc", "运行模型", (".moc3",))
    if moc and files[moc][:4] != b"MOC3":
        missing.append({"type": "无效的运行模型", "path": moc})
    textures = refs.get("Textures", [])
    if not isinstance(textures, list) or not textures:
        missing.append({"type": "贴图", "path": "FileReferences.Textures"})
    else:
        for index in range(len(textures)):
            linked = link(textures, index, "贴图", IMAGES, repair=True)
            if linked:
                try:
                    load_image(files[linked])
                except ValueError:
                    missing.append({"type": "无效的贴图", "path": linked})
    for field, suffix in {"Physics":".physics3.json", "Pose":".pose3.json", "DisplayInfo":".cdi3.json",
                          "UserData":".userdata3.json", "MotionSync":".motionsync3.json"}.items():
        if field in refs:
            link(refs, field, field, (suffix,))
    motions = refs.get("Motions", {})
    expressions = refs.get("Expressions", [])
    if not isinstance(motions, dict) or not isinstance(expressions, list):
        raise ValueError("Motions 或 Expressions 的结构无效")
    for label, rows in motions.items():
        if not isinstance(rows, list):
            raise ValueError("动作分组须为列表")
        for index, row in enumerate(rows):
            if not isinstance(row, dict):
                raise ValueError("动作条目须包含 File")
            linked = link(row, "File", "动作", (".motion3.json",))
            if linked:
                motion.append({"label": f"{label} · {index + 1} · {Path(linked).name}", "path": linked})
            if "Sound" in row:
                link(row, "Sound", "动作音效", (".wav", ".mp3"))
    for row in expressions:
        if not isinstance(row, dict):
            raise ValueError("表情条目须包含 File")
        linked = link(row, "File", "表情", (".exp3.json",))
        if linked:
            expression.append({"label": str(row.get("Name") or Path(linked).name), "path": linked})
    return {"entry": entry, "files": listed, "missing": missing, "repairs": repairs,
            "valid": not missing, "motions": motion, "expressions": expression,
            "layout": model.get("Layout"), "model": model}


class AssetGuide:
    def __init__(self, studio):
        self.studio = studio
        self.staged = OrderedDict()
        self.bindings = studio.directory / "asset-guide-models.json"
        self.staging = studio.directory / "guide-staging"
        self.transaction = studio.directory / "guide-transaction.json"

    def recover(self):
        if not self.transaction.is_file():
            return
        before = read(self.transaction)
        for path in (self.studio.draft, self.bindings, self.workflow.path):
            value = before[path.name]
            if value is None:
                path.unlink(missing_ok=True)
            else:
                atomic_json(path, value)
        self.transaction.unlink()

    def checkpoints(self, body):
        table = body["table"]
        if table not in SLOTS:
            raise ValueError("请选择角色或 Boss")
        actor = key(body["actor"], "向导条目") if body.get("actor") else "new"
        folder = self.studio.directory / "guide-checkpoints" / table / actor
        identifier = body.get("id")
        if identifier is None:
            rows = (read(path) for path in folder.glob("*.json"))
            return sorted(rows, key=lambda row: row["updated"], reverse=True)
        if not re.fullmatch("[a-f0-9-]{36}", identifier):
            raise ValueError("向导草稿编号无效")
        path = folder / (identifier + ".json")
        if body.get("discard"):
            path.unlink(missing_ok=True)
            return {"discarded": True}
        value = body["value"]
        if not isinstance(value, dict) or len(json.dumps(value)) > 4*MIB:
            raise ValueError("向导检查点无效或过大")
        payload = {"id":identifier, "updated":time.time(), "value":value}
        atomic_json(path,payload)
        return payload

    def get_stage(self, identifier):
        found = self.staged.get(identifier)
        if found is None and self.studio.reliable and re.fullmatch(r"[0-9a-f]{32}", identifier or ""):
            folder = self.staging / identifier
            manifest = folder / "manifest.json"
            if manifest.is_file():
                index = read(manifest)
                return {name:self.stage_path(folder,index,offset).read_bytes() for offset,name in enumerate(index["files"])}
        if found is None or time.monotonic() - found[0] > 7200:
            if found is not None and self.studio.reliable:
                self.staged.pop(identifier)
                return self.get_stage(identifier)
            raise ValueError("导入预览已失效，请重新选择文件")
        return found[1]

    def staged_file(self, identifier, name):
        if self.studio.reliable and re.fullmatch(r"[0-9a-f]{32}", identifier or ""):
            folder = self.staging / identifier
            index = read(folder / "manifest.json")
            if name not in index["files"]:
                raise ValueError("预检记录中没有该素材 · " + name)
            return self.stage_path(folder,index,index["files"].index(name)).read_bytes()
        return self.get_stage(identifier)[name]

    def stage_path(self, folder, index, offset):
        if not index.get("blobs"):
            return folder / str(offset)
        digest = index["blobs"][offset]
        if not re.fullmatch(r"[a-f0-9]{64}",digest):
            raise ValueError("导入记录的素材校验值无效")
        return self.staging / "_blobs" / digest

    def persist_stage(self, identifier, files, source):
        blobs = self.staging / "_blobs"
        blobs.mkdir(parents=True, exist_ok=True)
        hashes = [hashlib.sha256(raw).hexdigest() for raw in files.values()]
        pending = {value:raw for value,raw in zip(hashes,files.values()) if not (blobs/value).is_file()}
        needed = sum(map(len,pending.values()))
        if needed >= shutil.disk_usage(blobs).free:
            raise ValueError(f"素材库磁盘空间不足，需要为预检素材释放约 {(needed+MIB-1)//MIB} MiB。原引用仍可用。")
        for digest, data in pending.items():
            fd, temporary = tempfile.mkstemp(prefix=digest, suffix=".tmp",dir=blobs)
            try:
                with os.fdopen(fd,"wb") as file:
                    file.write(data)
                os.replace(temporary,blobs/digest)
            finally:
                Path(temporary).unlink(missing_ok=True)
        atomic_json(self.staging/identifier/"manifest.json",{"files":list(files),"blobs":hashes,"source":source})

    def upload(self, body):
        return self.stage(bundle_files(body["files"]), body.get("table"))

    def upload_path(self, body):
        source = Path(body.get("path", ""))
        if not source.is_absolute() or not source.exists():
            raise ValueError("请输入本机 ZIP 或文件夹的完整路径")
        source = source.resolve()
        members = [source] if source.is_file() else source.rglob("*")
        files, total = [], 0
        for item in members:
            if not item.is_file():
                continue
            if item.is_symlink() or not item.resolve().is_relative_to(source if source.is_dir() else source.parent):
                raise ValueError("不读取包目录以外的文件 · " + item.name)
            path = item.relative_to(source).as_posix() if source.is_dir() else item.name
            limit = (128 if item.suffix.lower() == ".zip" else 96) * MIB
            total += item.stat().st_size
            if len(files) >= 500 or item.stat().st_size > limit or total > 256 * MIB:
                raise ValueError("超过本机导入限制（500 个文件，共 256 MiB）· " + path)
            with item.open("rb") as stream:
                raw = stream.read(limit + 1)
            files.append({"name": path, "raw": raw})
        bundle = bundle_files(files, local=True)
        return self.stage(bundle, body.get("table"), str(source))

    def stage(self, files, table, source=None):
        while self.staged and (len(self.staged) >= 24 or
                sum(len(raw) for _, old in self.staged.values() for raw in old.values()) +
                sum(map(len,files.values())) > 128 * MIB):
            self.staged.popitem(last=False)
        identifier = token_hex(16)
        if self.studio.reliable:
            self.persist_stage(identifier,files,source)
        else:
            self.staged[identifier] = (time.monotonic(), files)
        models = []
        excluded = set()
        for path in files:
            if path.lower().endswith(".model3.json"):
                try:
                    report = model_report(files, path)
                except ValueError as error:
                    models.append({"entry":path,"missing":[{"type":"入口","path":str(error)}],"repairs":[],"valid":False})
                else:
                    models.append({k:v for k,v in report.items() if k != "model"})
                    excluded.update(row["path"] for row in report["files"])
        images = [path for path in files if path.lower().endswith(IMAGES) and path not in excluded]
        slots = SLOTS.get(table, {})
        candidates = {field:[path for path in images if Path(path).stem.casefold() in spec["aliases"]]
                      for field,spec in slots.items()}
        return {"stage":identifier,"images":images,"models":models,"nameMatches":candidates,"files":list(files),
                "source":source}

    def inspect(self, body):
        raw = self.staged_file(body["stage"],body["file"])
        image, result = inspect_image(raw, body.get("transform"))
        image.thumbnail((700,700), Image.Resampling.LANCZOS)
        return {**result,"preview":"data:image/png;base64,"+base64.b64encode(png(image)).decode("ascii")}

    def load_asset(self, doc, selection, *, audio=False):
        file = selection["file"]
        raw = self.staged_file(selection["stage"],file)
        transform = selection.get("transform")
        identifier = "guided-" + token_hex(12)
        filename = Path(file).name
        if audio:
            if not filename.lower().endswith(".wav") or transform:
                raise ValueError("音效须使用 WAV")
        else:
            image, _ = inspect_image(raw, transform)
            if transform:
                raw = png(image)
                filename = Path(filename).stem + ".png"
        if len(raw) > LIMIT:
            raise ValueError("处理后文件超出导入大小上限，请缩小目标尺寸")
        self.studio.image(dict(id=identifier,name=filename,image=base64.b64encode(raw).decode("ascii")),doc)
        doc["assets"][identifier]["import_path"] = file
        manifest = self.staging / selection["stage"] / "manifest.json"
        if self.studio.reliable and manifest.is_file():
            source = read(manifest).get("source")
            if source:
                doc["assets"][identifier]["source_path"] = str(Path(source) / file) if Path(source).is_dir() else source
        return identifier

    def import_image(self, body):
        doc = self.studio.draft_doc()
        asset = self.load_asset(doc, body)
        if self.studio.reliable and (binding := body.get("binding")):
            table, identifier, field = (binding[key] for key in ("table", "id", "field"))
            if table not in SLOTS or field not in {*SLOTS[table], "art_asset"}:
                raise ValueError("素材绑定的位置无效")
            owner = next((row for row in doc[table] if row["id"] == identifier), None)
            if owner is None:
                from studio_motions import actor_details
                actor_details(table+"/"+identifier, doc)
                owner = doc["builtin"].setdefault(table, {}).setdefault(identifier, {})
            merged = merge_edit({field:binding.get("base")}, {field:asset}, {field:owner.get(field)}, body.get("decisions"))
            if merged[field] == asset:
                owner[field] = asset
            else:
                doc["assets"].pop(asset)
                asset = merged[field]
        return {"asset":asset,"draft":self.studio.save(doc)}

    def save_actor(self, body):
        table, actor = body["table"], dict(body["actor"])
        if table not in SLOTS:
            raise ValueError("请选择角色或 Boss")
        identifier = key(actor["id"], "条目 ID")
        name(actor["name"], "条目名称")
        doc = self.studio.draft_doc()
        existing = next((i for i,row in enumerate(doc[table]) if row["id"] == identifier), None)
        selected = body.get("slots", {})
        if not set(selected) <= set(SLOTS[table]):
            raise ValueError("找不到指定素材位")
        model = body.get("model")
        if model:
            prepared = self.model_files(model)
        for field, selection in selected.items():
            actor[field] = self.load_asset(doc, selection)
        if body.get("complete") is True:
            for field, spec in SLOTS[table].items():
                if spec["required"] and (actor.get(field) not in doc["assets"]
                        or doc["assets"][actor[field]]["file"].endswith(".wav")):
                    raise ValueError("请先补齐 " + spec["label"])
            if table == "characters":
                for field, label in (("hp","生命"),("attack_power","攻击"),("defense","防御"),("speed","支援值"),("growth","成长")):
                    integer(actor.get(field),1,99999,label)
                name(actor.get("skill"),"初始技能名称")
                integer(actor.get("skill_power"),1,1000,"初始技能倍率")
            else:
                for level in actor["levels"]:
                    for field, low, high, label in (("hp",1,10000000,"生命"),("attack",1,1000000,"攻击"),
                            ("armour",0,90,"护甲减伤"),("phase_bonus",0,1000000,"阶段增伤"),("enrage_turn",1,300,"狂暴回合")):
                        integer(level.get(field),low,high,label)
        if existing is None:
            doc[table].append(actor)
        else:
            doc[table][existing] = actor
        owner=table+"/"+identifier
        if self.studio.reliable and "base" in body:
            current = self.studio.draft_doc()
            other = next((row for row in current[table] if row["id"] == identifier), None)
            actor = merge_edit(body["base"], actor, other, body.get("decisions"))
            doc[table][existing if existing is not None else -1] = actor
            workflow = body.get("workflow")
            if workflow is not None:
                current_recipe = self.workflow.all().get(owner)
                from studio_actor_workflow import new_recipe
                original = body.get("baseWorkflow") or new_recipe(table)
                proposed = {field:value for field,value in workflow.items() if field != "generate"}
                merged = merge_edit(original, proposed, current_recipe or new_recipe(table), body.get("decisions"))
                workflow = dict(merged, generate=bool(workflow.get("generate"))) if merged != current_recipe or workflow.get("generate") else None
                body = dict(body, workflow=workflow)
            checks = ((bool(body.get("appearances") or body.get("actionKit") or
                           (workflow or {}).get("generate")), "动作与 UB", current.get("motion", {}).get(owner), "baseMotion"),
                      (bool(model), "Live2D", self.bound().get(owner), "baseModel"))
            for applies, label, value, base_key in checks:
                if applies and body.get(base_key) != value:
                    desired = model if base_key=="baseModel" else {"动作":body.get("actionKit"),"演出":body.get("appearances"),
                                                                    "UB":(workflow or {}).get("ub")}
                    merged = merge_edit({label:body.get(base_key)}, {label:desired}, {label:value}, body.get("decisions"))
                    if merged[label] == value:
                        if base_key == "baseModel":
                            model = None
                        else:
                            body = dict(body, actionKit=None, appearances={})
                            if workflow:
                                body["workflow"] = dict(workflow, generate=False, ub=(self.workflow.all().get(owner) or new_recipe(table))["ub"])
        self.save_appearances(doc,owner,body.get("appearances",{}))
        if body.get("actionKit") and getattr(self,"production",None):
            from studio_production_kits import apply_actions
            apply_actions(self,doc,owner,body["actionKit"])
        recipe=None
        if body.get("workflow") is not None and hasattr(self,"workflow"):
            from studio_actor_workflow import UB
            from copy import deepcopy
            previous = deepcopy(doc.get("motion",{}).get(owner,{}).get("ub_sequences",{}).get(UB))
            recipe=self.workflow.prepare(doc,table,actor,body["workflow"])
            generated = doc.get("motion",{}).get(owner,{}).get("ub_sequences",{}).get(UB)
            if self.studio.reliable and previous is not None and generated != previous:
                receipt = revision([previous, body["workflow"], selected])
                if body.get("replaceUb") != receipt:
                    return {"ubReplacement": {
                        "receipt":receipt,
                        "previous":previous,
                        "proposed":generated,
                    }}
                self.studio.remember_ub(owner,UB,previous,"向导重建 UB 前")
        validate(doc,self.studio.draft.parent,complete=False)
        if recipe is not None or body.get("actionKit") and getattr(self,"production",None):
            from motion_rules import validate_motion
            validate_motion(doc.get("motion",{}),doc["assets"])
        journal = self.studio.reliable and (model or recipe is not None)
        if journal:
            atomic_json(self.transaction, {path.name: read(path) if path.is_file() else None
                                          for path in (self.studio.draft,self.bindings,self.workflow.path)})
        try:
            if model:
                self.store_model(owner,model,prepared)
            result=self.studio.save(doc)
            if recipe is not None:
                self.workflow.record(owner,recipe)
        except (ValueError, OSError, KeyError, TypeError):
            if journal:
                self.recover()
            raise
        if journal:
            self.transaction.unlink()
        return result

    def duplicate(self, body):
        from copy import deepcopy
        from studio_actor_workflow import new_recipe
        table = body["table"]
        if table not in SLOTS:
            raise ValueError("请选择自建角色或 Boss")
        doc = self.studio.draft_doc()
        source = next((row for row in doc[table] if row["id"] == body["id"]), None)
        if source is None:
            raise ValueError("只能复制已保存的自建条目")
        identifier = key(body["newId"], "新条目 ID")
        if any(row["id"] == identifier for row in doc[table]):
            raise ValueError("新 ID 已存在")
        components = set(body.get("components", []))
        if not components <= {"stats","art","motion","ub","dialogue","layout"}:
            raise ValueError("未知复制范围")
        old_owner, new_owner = table+"/"+source["id"], table+"/"+identifier
        actor = deepcopy(source)
        if "stats" not in components:
            actor = deepcopy(body["defaults"])
        actor.update(id=identifier, name=body["name"])
        for slot in SLOTS[table]:
            actor[slot] = source.get(slot, "") if "art" in components else ""
        if table == "characters":
            actor["unlock"] = "onboarding"
        doc[table].append(actor)
        old = doc.get("motion", {}).get(old_owner, {})
        if old and components & {"motion", "ub"}:
            motion = deepcopy(old)
            motion["skills"] = [skill for skill in motion.get("skills", [])
                                if ("ub" if skill["kind"] == "ub" else "motion") in components]
            if "ub" not in components:
                motion.pop("ub_sequences", None)
                if "slots" in motion:
                    motion["slots"].pop("ub",None)
            if "motion" not in components:
                motion.pop("slots",None)
                clips = {skill["clip"] for skill in motion["skills"]}
                motion["clips"] = {key:value for key,value in motion["clips"].items() if key in clips}
            old_identity = "CONTENT_CHAR_"+source["id"].upper() if table=="characters" else old_owner
            new_identity = "CONTENT_CHAR_"+identifier.upper() if table=="characters" else new_owner
            for sequence in motion.get("ub_sequences",{}).values():
                for track in sequence["tracks"]:
                    for field in ("binding","fallback"):
                        binding = track.get(field)
                        if binding and binding.get("unit") == old_identity:
                            binding["unit"] = new_identity
            doc.setdefault("motion", {})[new_owner] = motion
        recipe = new_recipe(table)
        previous = self.workflow.all().get(old_owner) or recipe
        if "dialogue" in components:
            recipe["interaction"] = deepcopy(previous["interaction"])
        if "ub" in components:
            recipe["ub"] = deepcopy(previous["ub"])
        model = self.bound().get(old_owner) if "layout" in components else None
        validate(doc,self.studio.draft.parent,complete=False)
        atomic_json(self.transaction, {path.name: read(path) if path.is_file() else None
                                      for path in (self.studio.draft,self.bindings,self.workflow.path)})
        try:
            if model:
                from studio_motion_import import imports_for
                from shutil import copytree
                source_record = next((row for row in imports_for(self.studio.directory, old_owner) if row["id"] == model["id"]), None)
                if source_record is None:
                    raise ValueError("原条目的骨骼工程归档缺失")
                copied = dict(source_record, id=token_hex(16), owner=new_owner)
                folder = self.studio.directory / "motion-imports" / copied["id"]
                for phase in ("source","runtime"):
                    if phase in copied:
                        target = folder / phase
                        copytree(copied[phase]["directory"], target)
                        copied[phase] = dict(copied[phase], directory=str(target))
                atomic_json(folder / "package.json", copied)
                self.bind(new_owner, copied["id"], model["entry"], model["placement"])
            result = self.studio.save(doc)
            self.workflow.record(new_owner,recipe)
        except (ValueError, OSError, KeyError, TypeError):
            self.recover()
            raise
        self.transaction.unlink()
        return {"draft":result,"id":identifier}

    def save_appearances(self, doc, owner, appearances):
        if not set(appearances) <= {"skill","ub"}:
            raise ValueError("请选择普通技能或 UB")
        for kind, selection in appearances.items():
            action = self.load_asset(doc,selection["image"])
            duration = integer(selection.get("ticks"),1,600,"姿势保持时长")
            title = name(selection.get("title"),"演出名称")
            moment = integer(selection.get("hit"),0,duration,"结算帧")
            power = integer(selection.get("power"),1,1000,"伤害倍率")
            data = doc.setdefault("motion",{}).setdefault(owner,{"clips":{},"skills":[]})
            track = "guide-" + kind
            data["clips"][track] = {"frames": [{"asset":action,"ticks":duration}]}
            skill = {"id":track,"kind":kind,"name":title,"clip":track,"duration":duration,
                     "trigger":{"type":"order","at":3 if kind=="ub" else 2,"priority":0,"once":False},
                     "events":[{"frame":moment,"kind":"damage","target":"front","value":power}]}
            data["skills"] = [row for row in data["skills"] if row["id"] != track] + [skill]

    def model_files(self, body):
        files = self.get_stage(body["stage"])
        report = model_report(files, body["entry"])
        if not report["valid"]:
            raise ValueError("先补齐运行文件")
        if report["repairs"] and body.get("repair") is not True:
            raise ValueError("确认贴图重连后才能应用")
        entry = report["entry"]
        chosen = {entry: files[entry]}
        chosen.update({row["path"]:files[row["path"]] for row in report["files"]})
        if report["repairs"]:
            chosen[entry] = json.dumps(report["model"], ensure_ascii=False, indent=2).encode()
        return report, chosen

    def store_model(self, owner, body, prepared=None):
        report, files = prepared or self.model_files(body)
        with tempfile.TemporaryDirectory(dir=self.studio.directory) as scratch:
            options={"mode":"runtime","family":"live2d","display":report["entry"]}
            if getattr(self,"production",None):
                staged=self.get_stage(body["stage"])
                source={path:raw for path,raw in staged.items()
                        if Path(path).suffix.lower() in (".cmo3",".can3",".psd")}
                if any(Path(path).suffix.lower() in (".cmo3",".can3") for path in source):
                    original=Path(scratch)/"cubism-source.zip"
                    with ZipFile(original,"w",compression=ZIP_DEFLATED) as package:
                        for path,raw in source.items():
                            package.writestr(path,raw)
                    recorded=archive(self.studio.directory,owner,dict(path=str(original),mode="source",
                                        family="live2d",display="同一导入包中的 Cubism 源工程"))
                    options["id"]=recorded["id"]
            target = Path(scratch) / "model.zip"
            with ZipFile(target,"w",compression=ZIP_DEFLATED) as package:
                for path,raw in files.items():
                    package.writestr(path,raw)
            result = archive(self.studio.directory,owner,dict(path=str(target),**options))
        return self.bind(owner,result["id"],report["entry"],body.get("placement"))

    def bound(self):
        return read(self.bindings) if self.bindings.is_file() else {}

    def bind(self, owner, identifier, entry, placement):
        placement = placement or {"scale":1,"x":0,"y":0}
        for k, low, high in (("scale",.1,5),("x", -100,100),("y",-100,100)):
            value = placement.get(k)
            if type(value) not in (int,float) or not low <= value <= high:
                raise ValueError("模型预览的位置或缩放无效")
        bindings = self.bound()
        value = {"id":identifier,"entry":entry,"placement":placement}
        bindings[owner] = value
        atomic_json(self.bindings,bindings)
        return value

    def existing_model(self, owner, identifier):
        from studio_motion_import import imports_for
        result = next((row for row in imports_for(self.studio.directory,owner)
                       if row["id"] == identifier and row["family"] == "live2d" and row.get("runtime")),None)
        if result is None:
            raise ValueError("该条目没有这个运行包")
        folder = Path(result["runtime"]["directory"])
        from studio_motion_import import safe_member
        return {path:safe_member(folder, path).read_bytes() for path in result["runtime"]["files"]
                if path.lower().endswith(MODEL_SUFFIX)}

    def status(self, body):
        if body.get("stage"):
            files = self.get_stage(body["stage"])
        else:
            files = self.existing_model(body["owner"],body["id"])
        result = model_report(files,body["entry"])
        return {key:value for key,value in result.items() if key != "model"}

    def stored(self, body):
        owner = body["owner"]
        from studio_motions import actor_details
        actor_details(owner,self.studio.draft_doc())
        if "base" in body and self.studio.reliable:
            other = self.bound().get(owner)
            chosen = merge_edit({"Live2D":body["base"]}, {"Live2D":body.get("entry")}, {"Live2D":other}, body.get("decisions"))
            if chosen["Live2D"] == other:
                return other or {}
        return self.store_model(owner,body)

    def update_model(self, body):
        owner = body["owner"]
        selected = self.bound().get(owner)
        if self.studio.reliable and "base" in body and selected != body["base"]:
            previous = body["base"]
            if selected and previous and "placement" in body and all(selected[key] == previous[key] for key in ("id","entry")):
                placement = merge_edit(previous["placement"], body["placement"], selected["placement"], body.get("decisions"))
                return self.bind(owner,selected["id"],selected["entry"],placement)
            incoming = body.get("restore", body.get("placement"))
            desired = merge_edit({"Live2D":body["base"]}, {"Live2D":incoming}, {"Live2D":selected}, body.get("decisions"))
            if desired["Live2D"] == selected:
                return selected or {}
        if body.get("detach") is True:
            bindings = self.bound()
            bindings.pop(owner, None)
            atomic_json(self.bindings, bindings)
            return {}
        if body.get("restore"):
            request = body["restore"]
            files = self.existing_model(owner,request["id"])
            details = model_report(files,request["entry"])
            if not details["valid"] or details["repairs"]:
                raise ValueError("该运行包需要重新检查")
            return self.bind(owner,request["id"],request["entry"],request.get("placement"))
        if not selected:
            raise ValueError("先选择已导入的 Live2D 模型")
        return self.bind(owner,selected["id"],selected["entry"],body["placement"])

    def media(self, query):
        if query.get("stage"):
            files = self.get_stage(query["stage"])
        else:
            files = self.existing_model(query["owner"],query["id"])
        entry, file = query["entry"], query["file"]
        result = model_report(files,entry)
        if not result["valid"] or (result["repairs"] and query.get("repair") != "1"):
            raise ValueError("模型有待处理的文件")
        if file == entry:
            return json.dumps(result["model"], ensure_ascii=False).encode(), "application/json"
        if file not in {row["path"] for row in result["files"]}:
            raise ValueError("文件不属于所选模型")
        return files[file], mimetypes.guess_type(file)[0] or "application/octet-stream"
