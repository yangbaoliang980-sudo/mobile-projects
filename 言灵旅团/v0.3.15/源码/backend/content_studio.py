"""Local content editor, isolated preview launcher and explicit publication gate."""
import argparse
import base64
from contextlib import closing
import hashlib
from functools import lru_cache
from http.client import HTTPConnection, HTTPException
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import mimetypes
import os
from pathlib import Path
import re
import secrets
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import threading
from time import sleep
from urllib.parse import urlsplit
import wave
import webbrowser
import zipfile

from PIL import Image, ImageOps
from io import BytesIO
from backend_snapshot import validate_backend
from content_runtime import ROOT, atomic_json, freeze, initial, read, validate, ACTIONS, key, integer
from economy.service import file_lock
from p21_persistence.model import SaveError
from studio_catalog import assets_view, game_records, source_inventory
from studio_history import (changed_items, delete_record, document, event, preserve_saved_ids,
                            public_history, release_manifest, restore_item, timeline, version_document)
from studio_motions import actor_details
from studio_motion_import import archive as import_motion_project, imports_for, open_source
from studio_reliable import EditConflict, asset_ids, clean_doc, merge_edit, release_check, revision, scoped_document
from studio_ub import choreograph, original_take, empty_take, staged
import studio_pages
import studio_templates
import studio_template_runtime
import studio_cinema_release
from ub_sequence import attach_files, has_transition, plan_contact, uses_cinema_runtime, uses_phase_runtime, validate as validate_ub
import studio_ub_library
import studio_ub_media

STUDIO = ROOT / "content-studio"
SOURCE = ROOT / "studio-ui"
FORMAL = Path(os.getenv("LOCALAPPDATA", str(Path.home()))) / "YanlingBrigade" / "learning-growth-test"
BUILD = ROOT / "unity-build.json"


def player_for(path, isolated):
    p = Path(path).resolve()
    staged=(FORMAL.parent / "UnityReleases").resolve()
    if (p.name != "Brigade.exe" or p.parent.parent not in ((ROOT / "UnityReleases").resolve(), staged)
            or not p.is_file() or not (p.parent / "Brigade_Data/Managed/Assembly-CSharp.dll").is_file()):
        raise ValueError("找不到已经构建的内容管理版")
    backend = validate_backend(p)
    manifest = read(backend / "backend-manifest.json")
    capability = manifest.get("content_runtime")
    if manifest.get("isolated_candidate") is not isolated or capability not in (1, 2, 3, 4, 5, 6):
        raise ValueError("客户端内容能力或存档隔离标记不匹配")
    return p


def studio_path(path):
    p = Path(path).resolve()
    allowed=[STUDIO.resolve()]
    if os.environ.get("YL_CREATURE_BRIDGE_ACCEPTANCE")=="1":
        # Only the opt-in V3 managed-preview rehearsal can use these dedicated data directories.
        qa=(FORMAL.parent/"Acceptance/creature-cinema-v3").resolve()
        allowed.extend((qa/"managers",qa/"native"))
    if any(p.is_relative_to(root) for root in allowed):
        return p
    from studio_creature_bridges import user_library
    workshop = (user_library() / "creature-cinema-v3-drafts").resolve()
    if p.is_relative_to(workshop):
        parts = p.relative_to(workshop).parts
        if (len(parts) >= 4 and re.fullmatch("[0-9a-f]{16}", parts[0])
                and parts[1] == "previews" and re.fullmatch("[0-9a-f]{20}", parts[2])
                and parts[3:] in (("session.json",), ("save",), ("pack", "document.json"))):
            return p
    raise ValueError("内容路径超出管理器工作区")


def copy_progress(destination):
    source = FORMAL.resolve()
    if not (source / "save/store_marker.json").is_file() or not (source / "authority/head.json").is_file():
        raise ValueError("未找到可用的正式进度，请先从游戏正常保存")

    def files():
        result = {}
        for root, dirs, names in os.walk(source,followlinks=False):
            here=Path(root)
            def eligible(n):
                p=here/n
                return not getattr(p.lstat(),"st_file_attributes",0)&1024 and n not in ("backups","demo") and not n.endswith((".lock",".log","-shm"))
            dirs[:]=[name for name in dirs if eligible(name)]
            for name in names:
                if eligible(name):
                    path=here/name
                    with path.open("rb") as stream:
                        result[path.relative_to(source)]=hashlib.file_digest(stream,"sha256").hexdigest()
        return result

    # Read the databases and WALs as bytes, then verify the source is stable.
    before=files()
    for relative, expected in before.items():
        output=destination/relative
        output.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(source/relative,output)
        with output.open("rb") as stream:
            if hashlib.file_digest(stream,"sha256").hexdigest()!=expected:
                raise ValueError("复制时正式进度有变化，请等待游戏空闲后重试")
    if before!=files():
        raise ValueError("复制时正式进度有变化，请等待游戏空闲后重试")
    change_preview_anki(destination)


def change_preview_anki(directory):
    session = directory / "study-adventure/session.sqlite"
    if not session.is_file():
        return
    with closing(sqlite3.connect(session)) as db, db:
        # Avoid any absolute paths to personal collections in the copied session.
        row=db.execute("select v from items where k='active'").fetchone()
        if row and not json.loads(row[0]).get("closed"):
            raise ValueError("正式进度有正在进行的学习战斗。请先完成该场，再复制进度。")
        db.execute("delete from items where k in ('source','active','config') or k like 'sync.%' or k like 'profile.%'")
        # Active sessions contain scheduler tokens belonging to the personal deck.
        # Preserve all other progression and use the demonstration collection for new battles.


class Studio:
    template_publication = False
    reliable = False
    tutorial_position = None
    offline_exercise = False
    authoring_preview = False

    def __init__(self, directory=STUDIO, manifest=BUILD):
        self.directory = Path(directory).resolve()
        self.manifest = Path(manifest)
        self.draft = self.directory / "draft/document.json"
        self.preview = self.directory / "previews"
        self.launches = {}
        self.lock = threading.RLock()
        if not self.draft.exists():
            current = read(self.manifest).get("content_pack")
            doc = read(current) if current else initial()
            if current:
                here = self.draft.parent / "blobs"
                here.mkdir(parents=True, exist_ok=True)
                for asset in doc["assets"].values():
                    blob = asset["file"]
                    shutil.copy2(Path(current).parent / "blobs" / blob, here / blob)
            atomic_json(self.draft, doc)

    @lru_cache(maxsize=1)
    def resources(self):
        folder=ROOT/"UnityProject/Assets/Resources"
        results={}
        for p in folder.rglob("*"):
            if p.suffix.lower() in (".png",".jpg",".jpeg") and p.is_file() and p.resolve().is_relative_to(folder.resolve()):
                results[p.relative_to(folder).with_suffix("").as_posix()]=p
        return results

    def state(self):
        build = read(self.manifest)
        release = read(build["content_pack"]).get("revision") if build.get("content_pack") else None
        from labyrinth import RELICS
        doc = self.draft_doc()
        return {"draft": doc, "released": release, "runtime": self.ready(False), "motionStudio": True,
                "pageStudio": self.has_page_player(), "ubExamples": (studio_ub_library.SEED / "document.json").is_file(),
                "templateStudio": self.has_template_player(),
                "catalog": game_records(), "history": public_history(build),
                "shopItems": {k: v["name"] for k,v in RELICS.items() if v["price"]>0},
                "previewReady": self.ready(True), "actions": ACTIONS,"resources":sorted(self.resources()),
                "previews": {p: proc.poll() for p,proc in self.launches.items()}}

    def draft_doc(self):
        return document({"content_pack": self.draft})

    def inventory(self, manager=None, guide=None):
        build = read(self.manifest)
        draft = self.draft_doc()
        history = []
        for file in sorted((self.directory / "releases").glob("*/document.json")):
            history.append((file, read(file)))
        if build.get("content_pack") and not any(str(p) == build["content_pack"] for p, _ in history):
            history.append((Path(build["content_pack"]), document(build)))
        if manager is not None:
            from studio_reliable import inventory_view
            return inventory_view(self, manager, guide, draft, document(build), history)
        return assets_view(dict(draft, _folder=self.draft.parent), document(build), history)

    def media(self, identifier):
        source = source_inventory()[0].get(identifier)
        if source:
            return Path(source["path"]), source["kind"]
        if identifier.startswith("upload:"):
            match = re.fullmatch(r"upload:[a-z][a-z0-9_.-]{0,43}:([0-9a-f]{64}\.(?:png|jpg|wav))", identifier)
            if match:
                filename = match[1]
                candidates = [self.draft.parent / "blobs" / filename,
                              *(self.directory / "releases").glob(f"*/blobs/{filename}")]
                for path in candidates:
                    if path.is_file():
                        return path, "音频" if path.suffix == ".wav" else "图片"
        return None, None

    def ready(self, isolation):
        pair = self.verified_template_runtime()
        if pair:
            return pair["preview" if isolation else "formal"]["player"]
        receipt = self.directory / "runtimes.json"
        if receipt.is_file():
            player=read(receipt).get("preview" if isolation else "formal")
            if player and (manifest := Path(player).parent / "Backend/backend-manifest.json").is_file():
                if read(manifest).get("content_runtime") in (3, 4, 5, 6):
                    return player

    def verified_template_runtime(self):
        return studio_template_runtime.installed(self.directory) if self.template_publication else None

    def ub_player(self, isolated=True):
        receipt = self.directory / "verified-ub-runtime.json"
        try:
            entry = read(receipt)
            preview, formal = entry["preview"], entry["formal"]
            if (preview["assembly"] == formal["assembly"] and preview["backend"] == formal["backend"]
                    and preview["identity"] != formal["identity"]):
                recorded = preview if isolated else formal
                if recorded == studio_template_runtime.describe_player(recorded["player"], isolated):
                    candidate = Path(recorded["player"])
                    if read(candidate.parent / "Backend/backend-manifest.json").get("ub_phases"):
                        return str(candidate)
        except (OSError, ValueError, KeyError, TypeError):
            pass
        return self.ready(isolated)

    def has_page_player(self, isolated=True):
        player = self.ready(isolated)
        return bool(player and read(Path(player).parent / "Backend/backend-manifest.json")["content_runtime"] >= 5)

    def has_template_player(self, isolated=True):
        player = self.ready(isolated)
        return bool(player and read(Path(player).parent / "Backend/backend-manifest.json")["content_runtime"] >= 6)

    def save(self, doc):
        if self.reliable and "base" in doc and "value" in doc:
            return self.save(merge_edit(clean_doc(doc["base"]), clean_doc(doc["value"]),
                                       clean_doc(self.draft_doc()), doc.get("decisions")))
        doc = clean_doc(doc)
        validate(doc, self.draft.parent, complete=False)
        doc["home_override"]=doc["home"]!=initial()["home"]
        atomic_json(self.draft, doc)
        return doc

    def image(self, body, doc=None):
        standalone = doc is None
        identifier = key(body["id"], "素材 ID")
        source_path = body.get("sourcePath")
        if source_path:
            source = Path(source_path)
            if not source.is_absolute() or not source.is_file():
                raise ValueError("请提供本机文件的绝对路径")
            if source.stat().st_size > 20 * 1024 * 1024:
                raise ValueError("单个导入文件须小于 20 MiB")
            filename, raw = source.name, source.read_bytes()
        else:
            filename, raw = body["name"], base64.b64decode(body["image"], validate=True)
        if not raw or len(raw) > 20 * 1024 * 1024:
            raise ValueError("单个导入文件须小于 20 MiB")
        output = BytesIO()
        if Path(filename).suffix.lower() == ".wav":
            try:
                with wave.open(BytesIO(raw), "rb") as reader:
                    channels, rate, samples = reader.getnchannels(), reader.getframerate(), reader.getnframes()
                    if not 1 <= channels <= 2 or reader.getsampwidth() != 2 or not 8000 <= rate <= 96000 or not samples:
                        raise ValueError("请使用 16 位 PCM WAV，单声道或双声道，采样率 8–96 kHz")
                    with wave.open(output, "wb") as writer:
                        writer.setparams((channels, 2, rate, 0, "NONE", "not compressed"))
                        writer.writeframes(reader.readframes(samples))
            except (wave.Error, EOFError) as error:
                raise ValueError("无效的 WAV 文件") from error
            ext = "wav"
            data_info = dict(duration=samples / rate, channels=channels, sample_rate=rate)
        else:
            with Image.open(BytesIO(raw), formats=("PNG", "JPEG", "WEBP", "BMP")) as image:
                if image.width > 4096 or image.height > 4096:
                    raise ValueError("图片尺寸上限为 4096 × 4096")
                fixed = ImageOps.exif_transpose(image).convert("RGBA")
            fixed.save(output, format="PNG")
            ext = "png"
            data_info = dict(width=fixed.width, height=fixed.height)
        data = output.getvalue()
        path = self.draft.parent / "blobs" / (hashlib.sha256(data).hexdigest() + "." + ext)
        path.parent.mkdir(parents=True, exist_ok=True)
        if not path.exists():
            stage = path.with_suffix(".tmp")
            stage.write_bytes(data)
            os.replace(stage, path)
        if standalone:
            doc = self.draft_doc()
        doc["assets"][identifier] = dict(name=filename, file=path.name, **data_info)
        if source_path:
            doc["assets"][identifier]["source_path"] = str(source.resolve())
        return self.save(doc) if standalone else doc

    def motion_info(self, owner):
        doc = self.draft_doc()
        return dict(actor_details(owner, doc), imports=imports_for(self.directory, owner))

    def ub_info(self, owner, slot, *, document=None):
        doc = self.draft_doc() if document is None else document
        actor = actor_details(owner, doc)
        entry = doc.get("motion", {}).get(owner, {})
        original = original_take(actor) if slot == "native" else None
        skill = next((row for row in entry.get("skills", []) if row["id"] == slot and row["kind"] == "ub"), None)
        if slot != "native" and not skill:
            raise ValueError("请选择已创建的 UB")
        if slot == "native" and original is None:
            raise ValueError("此条目没有可拆轨的内置演出，请先创建 UB")
        saved = entry.get("ub_sequences", {}).get(slot)
        if original is None:
            original = empty_take(skill["name"], skill["duration"])
            original["events"] = [dict(event, id=f"event-{i}") for i,event in enumerate(skill["events"])
                                  if event["kind"] != "effect"]
            original["tracks"] = [
                dict(id="caster", label="施放者", kind="actor", binding=dict(role="caster"),
                     clips=[dict(id="caster-action", start=0, end=skill["duration"],
                                 pose="ub" if actor["burst"] else "attack",
                                 keys=[dict(at=0,x=495,y=367)])])
            ]
            if skill["clip"] in entry.get("clips", {}):
                at = 0
                images = []
                for pose in entry["clips"][skill["clip"]]["frames"]:
                    if at >= skill["duration"]:
                        break
                    images.append(dict(at=at,asset=pose["asset"]))
                    at += pose["ticks"]
                original["tracks"][0]["clips"][0]["images"] = images[:180]
            for index,event in enumerate(skill["events"]):
                if event["kind"]=="effect" and event["frame"]<skill["duration"]:
                    original["tracks"].append(dict(id=f"effect-{index}", label="导入的技能特效", kind="effect", clips=[
                        dict(id=f"effect-clip-{index}", start=event["frame"], end=min(skill["duration"],
                             event["frame"]+event.get("ticks",20)),asset=event["asset"],keys=[dict(at=0,x=850,y=200)])
                    ]))
        if getattr(self, "example_library", False):
            original = studio_ub_library.original(owner, slot)
        result = dict(actor={k:actor[k] for k in ("id","name","rig","battle","tile")}, original=original, saved=saved,
                      continuity=True, phaseEditor=True)
        if self.reliable:
            folder = self.directory / "ub-history" / revision([owner,slot])
            result["history"] = [read(path) for path in sorted(folder.glob("*.json"),key=lambda path:path.stat().st_mtime,reverse=True)]
        return result

    def remember_ub(self, owner, slot, sequence, description):
        if not self.reliable or sequence is None:
            return
        from datetime import datetime, timezone
        folder = self.directory / "ub-history" / revision([owner,slot])
        atomic_json(folder / (revision(sequence)[:20]+".json"),
                    {"sequence":sequence,"description":description,"time":datetime.now(timezone.utc).isoformat()})

    def ub_save(self, body):
        owner, slot = body["owner"], body["slot"]
        self.ub_info(owner, slot)
        doc = self.draft_doc()
        entry = doc.setdefault("motion", {}).setdefault(owner, dict(clips={},skills=[]))
        sequences = entry.setdefault("ub_sequences", {})
        sequence = body["sequence"]
        if self.reliable and "base" in body:
            sequence = merge_edit(body["base"], sequence, sequences.get(slot), body.get("decisions"))
        validate_ub(sequence, doc["assets"], native=slot == "native")
        if sequences.get(slot) != sequence:
            self.remember_ub(owner,slot,sequences.get(slot),"保存详细时间轴前")
        sequences[slot] = sequence
        return {"document":self.save(doc)}

    def ub_contact_plan(self, body):
        owner, slot = body["owner"], body["slot"]
        self.ub_info(owner, slot)
        assets = self.draft_doc()["assets"]
        sequence = body["sequence"]
        native = slot == "native"
        validate_ub(sequence, assets, native=native)
        return plan_contact(sequence, assets, native=native, lead=body["lead"], frame=body["frame"],
                            linked_events=body["events"], linked_clips=body["clips"])

    def ub_choreography(self, body):
        owner, slot = body["owner"], body["slot"]
        take = self.ub_info(owner, slot)
        assets = self.draft_doc()["assets"]
        native = slot == "native"
        validate_ub(body["sequence"], assets, native=native)
        edit = staged if body.get("phases") is True else choreograph
        return edit(body["sequence"], take["actor"], assets, body["style"], native=native)

    def ub_render(self, body):
        owner, slot = body["owner"], body["slot"]
        take = self.ub_info(owner, slot)
        sequence = body["sequence"]
        validate_ub(sequence, self.draft_doc()["assets"], native=slot == "native")
        frame = integer(body.get("frame"),0,sequence["duration"]-1,"预览帧")
        roster = self.preview_roster(body.get("roster", {}))
        process = self.launches.get("ub-edit")
        if not process or process.poll() is not None:
            scoped = scoped_document(self.draft_doc(), [owner, *(row["id"] for team in roster.values() for row in team)],
                                     sequence={"current": sequence, "original": take["original"]}) if self.reliable else None
            started = self.start_preview(dict(mode="ub-edit", owner=owner, slot=slot, sequence=sequence, roster=body.get("roster",{})),
                                         document_override=scoped)
            self.ub_session = started["id"]
            self.ub_render_supports_phases = started["ubPhases"]
        if has_transition(sequence) and not self.ub_render_supports_phases:
            raise ValueError("此预览运行器尚未支持分段过渡轨道")
        stamp = secrets.token_hex(8)
        payload = dict(stamp=stamp, frame=frame, sequence=attach_files(sequence, self.draft_doc()["assets"]),
                       actor=take["actor"], roster=roster)
        if body.get("bake"):
            clip = next((c for track in sequence["tracks"] if track["kind"]=="effect"
                         for c in track["clips"] if c["id"]==body["bake"]), None)
            if not clip or clip.get("program") not in ("flash","trail") or clip["end"]-clip["start"]>180:
                raise ValueError("仅支持烘焙最多 180 帧的闪光和拖尾片段")
            payload["bake"] = clip
        command = self.preview / self.ub_session / "command.json"
        for attempt in range(6):
            try:
                atomic_json(command, payload)
                break
            except PermissionError as error:
                # On Windows the Unity reader can briefly hold the previous command open.
                if getattr(error, "winerror", None) not in (5, 32, 33) or attempt == 5:
                    raise
                sleep(0.02)
        return {"session": self.ub_session, "stamp": stamp}

    def preview_roster(self, roster):
        if not isinstance(roster, dict) or set(roster) - {"allies","enemies"}:
            raise ValueError("预览阵容无效")
        for entries in roster.values():
            if not isinstance(entries,list) or len(entries)>5:
                raise ValueError("每侧最多选择五个预览人物")
        document = self.draft_doc()
        return {team:[{k:actor[k] for k in ("id","name","rig","battle","tile")}
                       for actor in (actor_details(item,document) for item in entries)]
                  for team,entries in roster.items()}

    def ub_baked(self, body):
        stamp = body["stamp"]
        if body["session"] != getattr(self, "ub_session", None) or not re.fullmatch("[0-9a-f]{16}",stamp):
            raise ValueError("烘焙会话已变化")
        folder = self.preview / self.ub_session / ("bake-" + stamp)
        marker = folder / "ready.json"
        if not marker.is_file():
            return {"pending": True}
        count = integer(read(marker)["frames"],1,180,"烘焙帧数")
        doc = self.draft_doc()
        images = []
        for index in range(count):
            identifier="baked-"+stamp+"-"+str(index)
            self.image(dict(id=identifier,sourcePath=str(folder/f"{index:03}.png")),doc)
            images.append(dict(at=index,asset=identifier))
        self.save(doc)
        return {"images":images, "assets":doc["assets"]}

    def motion_project(self, body):
        owner = body.get("owner","")
        actor_details(owner,self.draft_doc())
        uploads=body.get("files")
        if uploads:
            if not isinstance(uploads,list) or len(uploads)>160:
                raise ValueError("请用本机目录导入较大的工程")
            with tempfile.TemporaryDirectory(dir=self.directory) as scratch:
                target=Path(scratch)/"uploaded.zip"
                if len(uploads)==1 and uploads[0]["name"].lower().endswith(".zip"):
                    target.write_bytes(base64.b64decode(uploads[0]["data"],validate=True))
                else:
                    with zipfile.ZipFile(target,"w") as package:
                        for row in uploads:
                            filename=row["name"]
                            parts=Path(filename).parts
                            if Path(filename).is_absolute() or ".." in parts or not parts:
                                raise ValueError("上传文件路径无效")
                            package.writestr(filename,base64.b64decode(row["data"],validate=True))
                return import_motion_project(self.directory,owner,dict(body,path=str(target),
                    display="浏览器导入 · "+uploads[0]["name"]))
        return import_motion_project(self.directory,owner,body)

    def motion_open(self, body):
        open_source(self.directory,body["owner"],body["id"],body["file"])
        return {"opened": True}

    def motion_sequence(self, body):
        owner, clip_id = body["owner"], key(body["clip"],"动作 ID")
        meta=self.motion_info(owner)
        doc=self.draft_doc()
        from content_runtime import integer
        ticks=integer(body.get("ticks",4),1,600,"每帧时长")
        frames=[]

        def add_frame(path=None, image=None, filename=None, pivot=None):
            identifier="motion-"+secrets.token_hex(11)
            args=dict(id=identifier,sourcePath=str(path)) if path else dict(id=identifier,name=filename,image=base64.b64encode(image).decode("ascii"))
            self.image(args,doc)
            frame=dict(asset=identifier,ticks=ticks)
            if pivot:frame.update(pivotX=pivot[0],pivotY=pivot[1])
            frames.append(frame)

        if "original" in body:
            clip=next((c for c in meta["clips"] if c["id"]==body["original"]),None)
            if not clip:raise ValueError("找不到对应的原动作帧")
            for row in clip["frames"]:
                offset=row["offset"] or {}
                add_frame(Path(row["path"]),pivot=(clip["pivotX"]-offset.get("x",0),clip["pivotY"]-offset.get("y",0)))
        else:
            source=Path(body.get("path",""))
            if not source.is_absolute() or not source.exists():
                raise ValueError("请填写 PNG 序列目录或图集的绝对路径")
            if source.is_dir():
                paths=sorted(source.glob("*.png"),key=lambda p:[(0,int(part)) if part.isdigit() else (1,part.lower()) for part in re.split(r"(\d+)",p.name)])
                if not 1<=len(paths)<=900:raise ValueError("序列目录须包含 1 到 900 张 PNG")
                for path in paths:
                    add_frame(path)
            else:
                cols=integer(body.get("columns"),1,40,"图集列数")
                rows=integer(body.get("rows"),1,40,"图集行数")
                if cols*rows>900:raise ValueError("图集最多 900 帧")
                with Image.open(source,formats=("PNG",)) as sheet:
                    if sheet.width%cols or sheet.height%rows:
                        raise ValueError("图集尺寸须能均分为指定行列")
                    width,height=sheet.width//cols,sheet.height//rows
                    for index in range(cols*rows):
                        x,y=index%cols*width,index//cols*height
                        frame=sheet.crop((x,y,x+width,y+height))
                        out=BytesIO();frame.save(out,format="PNG")
                        add_frame(image=out.getvalue(),filename=f"{source.stem}-{index+1:03d}.png")
        entry=doc.setdefault("motion",{}).setdefault(owner,dict(clips={},skills=[]))
        entry["clips"][clip_id]=dict(frames=frames)
        return self.save(doc)

    def bundle(self, doc, directory, source=None):
        source = source or self.draft.parent
        frozen = freeze(doc, source)
        path = directory / "document.json"
        if path.exists():
            if read(path) != frozen:
                raise ValueError("内容版本碰撞")
            validate(frozen, directory, hashes=True)
            return path
        blobs = directory / "blobs"
        blobs.mkdir(parents=True, exist_ok=True)
        for item in frozen["assets"].values():
            name = item["file"]
            shutil.copy2(source / "blobs" / name, blobs / name)
        validate(frozen, directory, hashes=True)
        atomic_json(path, frozen)
        return path

    def formal_draft(self, draft, excluded):
        live = document(read(self.manifest))
        result = dict(draft)
        result.pop("assembly",None)
        if getattr(self,"role_workflow",False):
            from studio_role_workflow import draft_only_roles
            held={identifier for identifier,_,_ in draft_only_roles(draft)}
            if held:
                result["characters"]=[row for row in draft["characters"] if row["id"] not in held]
                result["characters"].extend(row for row in live["characters"] if row["id"] in held)
                result["motion"]={k:v for k,v in draft.get("motion",{}).items() if k.removeprefix("characters/") not in held or not k.startswith("characters/")}
                result["motion"].update({k:v for k,v in live.get("motion",{}).items()
                                         if k.startswith("characters/") and k.removeprefix("characters/") in held})
        retained = {}
        if self.verified_template_runtime():
            from copy import deepcopy
            for field in ("templates", "template_flows"):
                result.pop(field, None)
                if field in live:
                    retained[field] = deepcopy(live[field])
        elif excluded:
            result["templates"] = {key: value for key, value in draft.get("templates", {}).items() if key not in excluded}
            result["templates"].update({key: value for key, value in live.get("templates", {}).items() if key in excluded})
        assets = draft["assets"]
        used = set(asset_ids({key:value for key,value in result.items() if key != "assets"}, assets))
        result["assets"] = {**live["assets"], **{key:assets[key] for key in sorted(used)}}
        if retained:
            from studio_history import pin_dependencies
            pin_dependencies(result, live, retained)
            result.update(retained)
        return result

    def legacy_check(self):
        doc=self.draft_doc()
        if studio_cinema_release.needs(doc):
            raise ValueError("本次分镜与动作需要在新版桌面管理器中核对并确认正式运行器")
        return {"revision":freeze(doc,self.draft.parent)["revision"]}

    def publish(self, confirmation, revision, *, manager=None, guide=None, cinema_receipt=None):
        if confirmation != "publish":
            raise ValueError("请从管理器的发布确认按钮提交")
        with file_lock(self.directory / "publish.lock", timeout=10):
            current = read(self.manifest)
            doc = self.draft_doc()
            if manager is None and studio_cinema_release.needs(doc):
                raise ValueError("本次分镜与动作需要在新版桌面管理器中核对并确认正式运行器")
            if manager is not None:
                from studio_manager_templates import unsupported_changes
                checked = release_check(self, manager, guide)
                if checked["error"] or checked["revision"] != revision:
                    raise ValueError(checked["error"] or "草稿已变化，请重新检查发布范围")
                if checked.get("cinemaReceipt") and checked["cinemaReceipt"] != cinema_receipt:
                    raise ValueError("请重新检查并确认这次分镜与动作将使用的正式运行器")
                doc = self.formal_draft(doc, set(unsupported_changes(doc, manager.supported())))
            expected = studio_cinema_release.target(self.directory,doc,self.ready(False))
            if not expected:
                raise ValueError("正式运行器尚未通过验收。已发布版本保持不变。")
            player = player_for(expected, False)
            frozen = freeze(doc, self.draft.parent)
            runtime = read(player.parent/"Backend/backend-manifest.json")["content_runtime"]
            if frozen.get("ui_edits") and runtime < 5:
                raise ValueError("发布运行器尚未通过页面编辑验收")
            if (frozen.get("templates") or frozen.get("template_flows")) and runtime < 6:
                raise ValueError("发布运行器尚未通过模板验收")
            if revision != frozen["revision"]:
                raise ValueError("草稿已变化。重新检查并确认要发布的内容。")
            return self.activate(current, frozen, player, "publish")

    def activate(self, build, doc, player, action, **options):
        from studio_actor_runtime import select
        # A full rollback restores the player already recorded with the historical pack.
        # A scoped rollback combines drafts and must qualify the resulting content again.
        origin = options.get("origin")
        historical_player = (event(build, origin).get("player")
                             if action == "rollback" and origin and not options.get("scope") else None)
        if not historical_player or Path(historical_player).resolve() != Path(player).resolve():
            player = studio_cinema_release.target(self.directory, doc, player)
        player = player_for(player, False)
        if uses_phase_runtime(doc) or uses_cinema_runtime(doc):
            capability_key = "ub_cinema" if uses_cinema_runtime(doc) else "ub_phases"
            if not read(player.parent / "Backend/backend-manifest.json").get(capability_key):
                candidate = self.ub_player(False)
                if not candidate or not read(Path(candidate).parent / "Backend/backend-manifest.json").get(capability_key):
                    raise ValueError("正式运行器尚未支持此 UB 能力，演出已保留在草稿")
                player = player_for(candidate, False)
        player = player_for(select(self.directory,str(player),doc,"formal"),False)
        prior = document(build)
        if build.get("content_pack"):
            from studio_history import import_blobs
            import_blobs(prior, Path(build["content_pack"]).parent, self.draft.parent)
        document_to_release = preserve_saved_ids(doc, prior)
        capability = read(player.parent/"Backend/backend-manifest.json")["content_runtime"]
        if capability >= 6 and not self.template_publication:
            document_to_release["templates"] = studio_templates.all_templates(document_to_release)
        frozen = freeze(document_to_release, self.draft.parent)
        path = self.bundle(frozen, self.directory / "releases" / frozen["revision"])
        next_build = release_manifest(build, path, player, action, **options)
        atomic_json(self.manifest, next_build)
        return {"revision": frozen["revision"], "history": public_history(next_build)}

    def compare(self, identifier):
        build = read(self.manifest)
        target = event(build, identifier)
        return changed_items(document(build), document({"content_pack": target["pack"]}))

    def rollback_check(self, body):
        build = read(self.manifest)
        prior = event(build, body["id"])
        current = document(build)
        older = document({"content_pack":prior.get("pack")})
        changes = changed_items(current, older)
        scope = body.get("scope")
        if scope:
            changes = [change for change in changes if change["key"] == scope]
            result = restore_item(current,older,scope)
        else:
            result = older
        return {"id":prior["id"],"revision":prior["revision"],"changes":changes,
                "dependencies":[dict(id=identifier,file=asset["file"]) for identifier,asset in result["assets"].items()
                                if asset != current["assets"].get(identifier)]}

    def rollback(self, body):
        if body.get("confirmation") != "rollback":
            raise ValueError("请确认回退范围")
        with file_lock(self.directory / "publish.lock", timeout=10):
            build = read(self.manifest)
            history = public_history(build)
            if history["active"] != body.get("from"):
                raise ValueError("已生效版本发生变化，请重新确认")
            identifier = history["previous"] if body.get("previous") else body.get("id")
            if not identifier or identifier == history["active"]:
                raise ValueError("所选版本不能作为回退目标")
            target = version_document(build, identifier, self.draft.parent)
            scope = body.get("scope")
            player = build.get("player") if scope else event(build, identifier).get("player")
            player = player_for(player or self.ready(False), False)
            next_doc = restore_item(document(build), target, scope) if scope else target
            return self.activate(build, next_doc, player, "rollback", origin=identifier, scope=scope)

    def delete_release(self, body):
        if body.get("confirmation") != "delete":
            raise ValueError("请确认删除历史记录")
        with file_lock(self.directory / "publish.lock", timeout=10):
            build = delete_record(read(self.manifest), body["id"])
            atomic_json(self.manifest, build)
        return public_history(build)

    def template_release(self, body, *, source=None, allowed=None):
        from studio_history import active_event
        if not self.has_template_player(False):
            raise ValueError("模板发布运行器尚未通过验收")
        with file_lock(self.directory / "publish.lock", timeout=10):
            build = read(self.manifest)
            active = document(build)
            origin = body.get("origin")
            scopes = body.get("scopes")
            if allowed is not None:
                if not isinstance(scopes, list) or not scopes or not all(isinstance(item, str) for item in scopes):
                    raise ValueError("请选择模板范围")
                blocked = {scope.split("/", 1)[0] for scope in scopes} - allowed
                if blocked:
                    return {"blocked": sorted(blocked), "changes": []}
            source = (version_document(build, origin, self.draft.parent) if origin else
                      self.draft_doc() if source is None else source)
            proposed, changes = studio_templates.scoped_document(active, source, scopes)
            verified = None
            if allowed is not None:
                from studio_manager_templates import contains_authoring_only
                selected = {scope.split("/", 1)[0] for scope in scopes}
                changed = {key for key,value in proposed["templates"].items()
                           if value != active.get("templates", {}).get(key)}
                blocked = (changed - allowed) | {key for key in changed | selected
                            if contains_authoring_only(proposed["templates"].get(key))}
                if blocked:
                    return {"blocked": sorted(blocked), "changes": changes}
                verified = self.verified_template_runtime()
                if not verified:
                    raise ValueError("模板运行器已变化，请重新检查")
                for change in changes:
                    identifier, _, variant = change["scope"].partition("/")
                    selected = proposed["templates"].get(identifier, {})
                    if variant:
                        category, key = variant.split("/", 1)
                        selected = studio_templates.lookup_variant(selected, category, key)
                    for asset in sorted(set(asset_ids(selected, proposed["assets"]))):
                        value = proposed["assets"][asset]
                        change["dependencies"].append({"kind":"asset", "id":asset, "label":value["name"]})
            frozen = freeze(proposed, self.draft.parent)
            player = studio_cinema_release.target(self.directory, proposed, verified["formal"]["player"] if verified else self.ready(False))
            head = (active_event(build), verified["formal"]) if verified else active_event(build)
            if studio_cinema_release.needs(proposed):head=(head,str(player))
            token = studio_templates.receipt(frozen, head, changes)
            if body.get("confirmation") is None:
                response = {"receipt": token, "changes": changes}
                if allowed is not None:
                    response.update(blocked=[], player=Path(player).parent.name, activePlayer=Path(build["player"]).parent.name)
                return response
            if body["confirmation"] != token:
                raise ValueError("发布内容或当前版本已变化，请重新确认")
            player = player_for(player, False)
            return self.activate(build, frozen, player, "rollback" if origin else "publish",
                                 origin=origin, scope="、".join(body["scopes"]))

    def target_preview(self, body):
        doc = self.draft_doc()
        target = body.get("target")
        if target == "copy":
            return self.start_preview({"mode": "copy", "view":body.get("view","release"), "formalCopy":True})
        table, identifier = body["table"], body["id"]
        selected_boss = identifier if table == "bosses" else None
        if selected_boss:
            if identifier.startswith("dawn:"):
                identifier = identifier.replace("dawn:", "difficulty:", 1)
                table = "dawn"
            else:
                table = "adventure"
        seed = {"level": integer(body.get("level", 10), 1, 200, "试玩等级"), "tokens": 0}
        requested_team = body.get("team", [])
        if (not isinstance(requested_team, list) or len(requested_team) > 5
                or not all(isinstance(value,str) for value in requested_team)
                or len(set(requested_team)) != len(requested_team)):
            raise ValueError("试玩队伍最多五位角色，且不可重复")
        team_ids = {row["id"] for row in doc["characters"]}
        known_ids = team_ids | {row["id"] for row in game_records()["characters"]}
        if set(requested_team) - known_ids:
            raise ValueError("找不到试玩队伍中的角色 ID · " + "、".join(sorted(set(requested_team)-known_ids)))
        seed["team"] = ["CONTENT_CHAR_" + value.upper() if value in team_ids else value for value in requested_team]
        owners = ["characters/" + value for value in requested_team]
        options = {"mode": "custom", "seed": seed}
        route = None
        if table == "adventure":
            stored = next((row for row in doc[table] if row["id"] == identifier), None)
            if stored:
                node = next((row for row in stored["nodes"] if row["id"] == body.get("node")), None)
                if not node:
                    raise ValueError("请先选中要试玩的关卡")
                seed["stage"] = f"CONTENT_STAGE_{identifier.upper()}.{node['id'].upper()}"
                route = (table, stored)
            else:
                if not any(row["id"] == identifier for row in game_records()[table]):
                    raise ValueError("没有对应的冒险关卡")
                seed["stage"] = identifier
                owners.append("adventure/" + identifier)
                owners.append("bosses/" + identifier)
        elif table == "dawn":
            if not any(row["id"] == identifier for row in game_records()[table] if row["id"].startswith("difficulty:")):
                raise ValueError("请选择已声明可解锁的黎明界难度")
            seed["difficulty"] = integer(int(identifier.split(":")[1]), 1, 10, "黎明界难度")
            if self.has_template_player():
                options.update(templateEditor=True, entry="dawn")
            owners.append("dawn/" + identifier)
            owners.append("bosses/" + identifier.replace("difficulty:", "dawn:", 1))
        else:
            raise ValueError("请选择冒险关卡或黎明界难度")
        scoped = scoped_document(doc, owners, route)
        return self.start_preview(options, document_override=scoped)

    def start_preview(self, body, *, document_override=None, player_override=None, copy_seed=False, source_override=None, workshop=None):
        mode = body.get("mode")
        if mode not in ("layout", "custom", "copy", "animation", "ub-edit", "ub-play"):
            raise ValueError("未知试玩方式")
        active = self.launches.get(mode)
        if active and active.poll() is None:
            raise ValueError("请先正常退出上一次同类预览")
        preferred = self.ub_player() if mode in ("ub-edit", "ub-play") else self.ready(True)
        if not player_override and not preferred:
            raise ValueError("隔离预览运行器还未构建")
        player = player_for(player_override or preferred, True)
        page_editor = body.get("pageEditor") is True
        template_editor = body.get("templateEditor") is True
        view = body.get("view", "draft")
        if template_editor and (mode not in ("custom", "copy") or view not in ("draft", "release")
                                or not self.has_template_player()):
            raise ValueError("模板试玩运行器尚未通过验收")
        if page_editor and (mode not in ("custom", "copy") or view not in ("draft", "release")
                            or not self.has_page_player()):
            raise ValueError("页面编辑试玩运行器尚未验收")
        pack_source = source_override
        roster = self.preview_roster(body.get("roster",{})) if self.reliable and mode in ("ub-edit","ub-play") else {}
        if document_override is not None:
            doc = document_override
        elif self.reliable and mode=="copy" and body.get("formalCopy") and view=="release":
            build = read(self.manifest)
            doc = document(build)
            if build.get("content_pack"):
                pack_source = Path(build["content_pack"]).parent
        elif (page_editor or template_editor) and view == "release":
            build = read(self.manifest)
            doc = document(build)
            if build.get("content_pack"):
                from studio_history import import_blobs
                import_blobs(doc, Path(build["content_pack"]).parent, self.draft.parent)
        else:
            doc = self.draft_doc()
        if self.reliable and document_override is None and mode in ("animation", "ub-play"):
            take = None
            if mode == "ub-play":
                info = self.ub_info(body["owner"], body["slot"])
                take = {"current": body.get("sequence") or info["saved"] or info["original"], "original": info["original"]}
            doc = scoped_document(doc, [body["owner"], *(row["id"] for team in roster.values() for row in team)], sequence=take)
        animation = None
        live_ub = None
        ub_phases = False
        if mode in ("ub-edit","ub-play"):
            manifest=read(player.parent/"Backend/backend-manifest.json")
            if manifest.get("content_runtime",0)<4:
                raise ValueError("UB 多轨 Unity 运行器尚未构建")
            take=self.ub_info(body["owner"],body["slot"],document=doc)
            sequence=body.get("sequence") or take["saved"] or take["original"]
            validate_ub(sequence,doc["assets"],native=body["slot"]=="native")
            ub_phases = bool(manifest.get("ub_phases"))
            if has_transition(sequence) and not ub_phases:
                raise ValueError("隔离运行器尚未支持分段过渡轨道")
            if sequence.get("cinema") and not manifest.get("ub_cinema"):
                raise ValueError("隔离运行器尚未支持前后段视频与回场结算")
            animation={"ubSequence":attach_files(sequence, doc["assets"]),"actor":take["actor"],
                       "originalSequence":attach_files(take["original"], doc["assets"]),"roster":roster,
                       "editor":mode=="ub-edit"}
            live_ub = str(self.draft) if mode=="ub-edit" else None
        if mode == "custom" and (uses_phase_runtime(doc) or uses_cinema_runtime(doc)):
            candidate = player_override or self.ub_player()
            capability_key = "ub_cinema" if uses_cinema_runtime(doc) else "ub_phases"
            if not candidate or not read(Path(candidate).parent / "Backend/backend-manifest.json").get(capability_key):
                raise ValueError("这份草稿需要支持 UB 分段轨道的战斗试玩运行器")
            player = player_for(candidate, True)
        if mode=="animation":
            actor=self.motion_info(body.get("owner",""))
            clip=body.get("clip","attack")
            motion=doc.get("motion",{}).get(actor["id"],{})
            if clip not in ("original:attack","original:ub","idle","run","attack","hurt","death","ub","skill") and clip not in motion.get("clips",{}):
                raise ValueError("未知动作")
            animation={k:actor[k] for k in ("id","name","rig","battle","tile")}
            animation.update(clip=clip,skill=body.get("skill",""),original=body.get("original") is True)
            existing_id=body.get("originalSkill")
            if existing_id and existing_id!="existing-ub":
                row=next((r for r in actor["skills"] if r["id"]==existing_id),None)
                if not row or clip!=row["base"]:
                    raise ValueError("找不到对应的原技能演出")
                animation["originalAction"]={k:row[k] for k in ("name","effect","hits","damage") if k in row}
            if animation["original"]:
                # The original take loads the shipped textures and animation,
                # while the draft take continues to use the current draft pack.
                doc=dict(doc, resource_overrides={}, motion={})
                if actor["rig"] or actor["tile"]>=0:
                    doc=dict(doc,builtin={})
            elif animation["skill"]:
                selected=next((r for r in motion.get("skills",[]) if r["id"]==animation["skill"]),None)
                if selected is None or selected["clip"]!=clip:
                    raise ValueError("找不到对应的草稿技能演出")
                if selected["kind"]!="ub" or actor["burst"]:
                    animation["compareClip"]="ub" if selected["kind"]=="ub" else "attack"
            elif clip in motion.get("clips",{}):
                original_slot=next((slot for slot,value in motion.get("slots",{}).items() if value==clip),None)
                if original_slot and (original_slot!="ub" or actor["burst"]):
                    animation["compareClip"]=original_slot
        if mode == "layout":
            doc = dict(doc, characters=[], bosses=[], adventure=[], dawn=[])
        design = None
        if template_editor and body.get("design") is not None:
            design = studio_templates.design_options(doc, body["design"], mode)
            if isinstance(body.get("temporaryTemplate"), dict):
                temporary = body["temporaryTemplate"]
                if temporary.get("id") != design["template"]:
                    raise ValueError("临时预览必须使用选中的模板")
                doc.setdefault("templates", {})[temporary["id"]] = temporary
        session = self.preview / secrets.token_hex(10)
        session.mkdir(parents=True)
        path = self.bundle(doc, session / "pack", pack_source) if pack_source else self.bundle(doc, session / "pack")
        save = session / "save"
        if mode == "copy":
            if self.offline_exercise:
                from studio_creature_practice import copy_exercise_progress
                copy_exercise_progress(self,save)
            elif self.tutorial_position is None:
                copy_progress(save)
            else:
                source = self.directory / "tutorial-save"
                if not source.is_dir():
                    raise ValueError("这个示例没有可复制的练习进度")
                shutil.copytree(source, save)
        else:
            save.mkdir()
        if mode == "copy" and copy_seed:
            # The stage hint opens the proper screen in Unity. Preserve the copied
            # level, balances and party instead of applying demonstration defaults.
            atomic_json(save/"studio-seed.json",{"configured":True,"preserveProgress":True})
        seed = body.get("seed", {}) if mode == "custom" or mode == "copy" and copy_seed else {}
        if not isinstance(seed, dict):
            raise ValueError("无效的测试条件")
        session_info = {"mode": mode, "player": str(player), "pack": str(path), "save": str(save),
                        "frame": str(session / "frame.png"), "live": str(self.draft) if mode == "layout" else "",
                        "seed": seed}
        if page_editor:
            session_info.update(page_editor=True, view=view,
                                page_seed=secrets.token_hex(16),
                                source_pack=build.get("content_pack") if view == "release" else None,
                                live=str(self.draft) if view == "draft" else "")
            studio_pages.prepare(session, session_info)
        if template_editor:
            identity = save / "study-adventure/demo/.studio-collection.json"
            identity.parent.mkdir(parents=True, exist_ok=True)
            atomic_json(identity, {"id": secrets.token_hex(16)})
            session_info.update(template_editor=True, view=view,
                                template_entry=body.get("entry") if body.get("entry") in ("dawn", "study", "permanent", "settings", "settings-layout", "adventure-list", "growth-details",
                                                          "growth-rank", "growth-blossom", "growth-unique", "growth-sp", "growth-level", "growth-skills") else "",
                                live=str(self.draft) if view == "draft" else "")
            if design is not None:
                session_info["template_design"] = design
                if body.get("temporaryTemplate"):
                    session_info["live"] = ""
            studio_pages.prepare(session, session_info)
            if mode == "copy" and self.tutorial_position is None and not self.offline_exercise:
                memory=Path.home()/"AppData/LocalLow/KotobaGarden/言灵旅团/template-page-state.json"
                if memory.is_file():
                    shutil.copy2(memory,session/"template-page-state.json")
        if animation is not None:
            session_info["animation"]=animation
        if live_ub is not None:
            session_info["ub_live"] = live_ub
        if workshop is not None:
            session_info["workshop"] = dict(workshop)
            if mode=="copy" and workshop["owner"].startswith("characters/"):
                character="CONTENT_CHAR_"+workshop["actor"].upper()
                helper=subprocess.run([sys.executable,"-I","-B","-X","utf8",str(ROOT/"studio_creature_party.py"),
                    str(player.parent/"Backend"),str(save),str(path),character],capture_output=True,text=True,
                    encoding="utf-8",errors="replace",timeout=100,creationflags=subprocess.CREATE_NO_WINDOW)
                if helper.returncode:
                    detail=helper.stderr.strip().splitlines()
                    raise ValueError("隔离副本编队失败："+(detail[-1][:240] if detail else str(helper.returncode)))
                session_info["workshop"]["party"]=json.loads(helper.stdout.strip().splitlines()[-1])
        descriptor = session / "session.json"
        atomic_json(descriptor, session_info)
        atomic_json(self.directory / ("last-"+mode+".json"),{"session":session.name})
        started = self.run_session(descriptor,mode)
        if mode in ("ub-edit", "ub-play"):
            started["ubPhases"] = ub_phases
        return started

    def replay_page(self, body):
        state = studio_pages.registry(self)["states"].get(body.get("id"))
        if state is None:
            raise ValueError("找不到已登记的页面状态")
        initial_session = studio_pages.session_root(self, state["session"])
        descriptor = read(initial_session / "session.json")
        mode = descriptor["mode"]
        active = self.launches.get(mode)
        if active and active.poll() is None:
            raise ValueError("请先正常关闭同类试玩，再复现登记的状态")
        # Use the same starting pack, trial conditions, and clean isolated data.
        player_for(descriptor["player"], True)
        session = self.preview / secrets.token_hex(10)
        session.mkdir()
        save = session / "save"
        snapshot = initial_session / "initial-save"
        if snapshot.is_dir():
            shutil.copytree(snapshot, save)
        else:
            save.mkdir()
        checkpoint = Path(state.get("pack", descriptor["pack"])).resolve()
        if not checkpoint.is_relative_to(initial_session.resolve()):
            raise ValueError("状态内容包不属于登记的试玩")
        shutil.copytree(checkpoint.parent, session / "pack")
        descriptor.update(save=str(save), frame=str(session / "frame.png"), live="",
                          pack=str(session / "pack/document.json"), replay_origin=initial_session.name,
                          page_replay_draft=str(self.draft) if state["view"] == "draft" else "")
        studio_pages.prepare(session, descriptor)
        stamp = secrets.token_hex(8)
        atomic_json(session / "page-command.json", {"stamp": stamp, "replay": state["clicks"],
                    "route": state["route"], "conditions": state["conditions"], "scroll": state.get("scroll", {})})
        path = session / "session.json"
        atomic_json(path, descriptor)
        return dict(self.run_session(path, mode), stamp=stamp)

    def run_session(self, descriptor, mode):
        self.launches[mode] = subprocess.Popen(
            [sys.executable, "-B", str(ROOT / "unity_game.pyw"), "--managed-preview", str(descriptor)],
            cwd=ROOT, creationflags=subprocess.CREATE_NO_WINDOW)
        return {"id":descriptor.parent.name,"mode":mode,"pid":self.launches[mode].pid,
                "pageEditor":read(descriptor).get("page_editor", False),
                "templateEditor":read(descriptor).get("template_editor", False)}

    def resume_preview(self, body):
        mode=body.get("mode")
        if mode not in ("custom","copy"):
            raise ValueError("选择一种要继续的试玩")
        proc=self.launches.get(mode)
        if proc and proc.poll() is None:
            raise ValueError("请先正常退出同一个试玩窗口")
        marker=self.directory/("last-"+mode+".json")
        if not marker.is_file():
            raise ValueError("还没有这种类型的试玩记录")
        session=read(marker)["session"]
        if not re.fullmatch("[0-9a-f]{20}",session):
            raise ValueError("试玩会话格式无效")
        descriptor=self.preview/session/"session.json"
        preview=read(descriptor)
        if preview.get("mode")!=mode:
            raise ValueError("试玩记录类型不符")
        player_for(preview["player"],True)
        if preview.get("page_editor"):
            (descriptor.parent / "page-command.json").unlink(missing_ok=True)
        if preview.get("template_editor"):
            (descriptor.parent / "template-command.json").unlink(missing_ok=True)
        return self.run_session(descriptor,mode)


def serve(studio, open_browser, instance_file=None, *, manager=None):
    token = secrets.token_urlsafe(25)
    def profile(body):
        return studio_ub_library.library(studio) if body.get("example") is True else studio

    routes = {
        "/api/save": lambda p: studio.save(p),
        "/api/image": studio.image,
        "/api/check": lambda p: studio.legacy_check(),
        "/api/preview": studio.start_preview,
        "/api/resume": studio.resume_preview,
        "/api/publish": lambda p: studio.publish(p.get("confirmation"), p.get("revision")),
        "/api/compare": lambda p: studio.compare(p.get("id")),
        "/api/rollback": studio.rollback,
        "/api/history/delete": studio.delete_release,
        "/api/motion/project": studio.motion_project,
        "/api/motion/open": studio.motion_open,
        "/api/motion/sequence": studio.motion_sequence,
        "/api/ub/save": lambda p: profile(p).ub_save(p),
        "/api/ub/contact-plan": lambda p: profile(p).ub_contact_plan(p),
        "/api/ub/choreography": lambda p: profile(p).ub_choreography(p),
        "/api/ub/render": lambda p: profile(p).ub_render(p),
        "/api/ub/baked": lambda p: profile(p).ub_baked(p),
        "/api/ub/video": lambda p: studio_ub_media.ingest(profile(p), p),
        "/api/ub/video-plan": lambda p: studio_ub_media.replacement(p["sequence"], profile(p).draft_doc()["assets"], p),
        "/api/ub/example-image": lambda p: studio_ub_library.library(studio).image(p),
        "/api/ub/example-play": lambda p: studio_ub_library.library(studio).start_preview(dict(p, mode="ub-play")),
        "/api/ub/example-apply": lambda p: studio_ub_library.apply(studio, p),
        "/api/pages/capture": lambda p: studio_pages.capture(studio, p["session"], p["stamp"]),
        "/api/pages/command": lambda p: studio_pages.command(studio, p),
        "/api/pages/close": lambda p: studio_pages.close_trial(studio, p),
        "/api/pages/edit": lambda p: studio_pages.edit(studio, p),
        "/api/pages/register": lambda p: studio_pages.register(studio, p),
        "/api/pages/replay": studio.replay_page,
        "/api/templates/save": lambda p: studio_templates.save_template(studio, p),
        "/api/templates/flow": lambda p: studio_templates.save_flow(studio, p),
        "/api/templates/release": studio.template_release,
        "/api/templates/command": lambda p: studio_templates.trial_command(studio, p),
        "/api/templates/status": lambda p: studio_templates.trial_status(studio, p),
        "/api/templates/record/start": lambda p: studio_templates.record_start(studio, p),
        "/api/templates/record/end": lambda p: studio_templates.record_end(studio, p),
        "/api/templates/replay": lambda p: studio_templates.replay_case(studio, p),
    }
    if manager is not None:
        for route in tuple(routes):
            if route.startswith(("/api/pages/", "/api/templates/")) or route in ("/api/preview", "/api/resume"):
                del routes[route]
        def preview_motion(body):
            if body.get("mode") not in ("animation", "ub-play") or body.get("pageEditor") or body.get("templateEditor"):
                raise ValueError("页面只能通过管理器模板预览")
            return studio.start_preview(body)

        routes.update({
            "/api/motion/preview": preview_motion,
            "/api/authoring/save": manager.save,
            "/api/authoring/flow": manager.flow,
            "/api/authoring/style": manager.style,
            "/api/authoring/delete": manager.delete,
            "/api/authoring/media": manager.replace_media,
            "/api/authoring/release": manager.release,
            "/api/authoring/cases": manager.save_case,
        })
        if manager.artwork_editor:
            routes["/api/artwork/replace"] = manager.edit_item_artwork
        if manager.workbench_editor:
            routes.update({
                "/api/authoring/copy-element":manager.copy_element,
                "/api/authoring/paste-element":manager.paste_element,
                "/api/authoring/connect-element":manager.connect_element,
            })
    guide = None
    production = None
    assembly = None
    role_workflow = None
    creature_workshop = None
    if manager is not None and manager.asset_guide:
        from studio_asset_guide import AssetGuide, SLOTS, SAMPLE, sample_image
        guide = AssetGuide(studio)
        routes.update({
            "/api/guide/upload": guide.upload,
            "/api/guide/inspect": guide.inspect,
            "/api/guide/image": guide.import_image,
            "/api/guide/actor": guide.save_actor,
            "/api/guide/model": guide.stored,
            "/api/guide/model-status": guide.status,
            "/api/guide/model-placement": guide.update_model,
        })
        if manager.actor_workflow:
            from studio_actor_workflow import ActorWorkflow
            guide.workflow=ActorWorkflow(guide)
            if studio.reliable:
                guide.recover()
            routes.update({
                "/api/workflow/read":guide.workflow.inspect,
                "/api/workflow/starter":guide.workflow.starter,
                "/api/workflow/check":guide.workflow.check,
                "/api/workflow/trial":guide.workflow.play,
            })
        if manager.production_kits:
            from studio_production_kits import CATALOG, ProductionKits, complete_archive, kit_files, zip_bytes
            production=guide.production=ProductionKits(guide)
            routes.update({
                "/api/kits/starter":production.starter,
                "/api/kits/inspect":production.inspect,
                "/api/kits/actions":production.apply,
            })
            if getattr(studio, "actor_assembly", False):
                from studio_actor_assembly import Assembly
                import studio_rig2d
                assembly = Assembly(guide)
                if getattr(studio,"role_workflow",False):
                    from studio_role_workflow import RoleWorkflow
                    role_workflow = RoleWorkflow(studio)
                    if getattr(studio,"creature_workshop",False):
                        from studio_creature_workshop import Workshop
                        if getattr(studio,"creature_cinema_v3",False):
                            from studio_creature_bridges import BridgeWorkshop
                            creature_workshop=BridgeWorkshop(studio)
                        elif getattr(studio,"creature_cinema_v2",False):
                            from studio_creature_cinema import CinemaWorkshop
                            creature_workshop = CinemaWorkshop(studio)
                        else:
                            creature_workshop = Workshop(studio)
                        routes.update(creature_workshop.routes())
                    routes.update({"/api/role-workflow/"+action:handler for action,handler in role_workflow.routes().items()})
                routes["/api/rig2d"] = lambda body: studio_rig2d.bank(studio,body)
                routes.update({"/api/assembly/read":assembly.inspect, "/api/assembly/generate":assembly.generate,
                               "/api/assembly/apply":assembly.apply, "/api/assembly/trial":assembly.trial,
                               "/api/assembly/export":assembly.work_package, "/api/assembly/receive":assembly.receive,
                               "/api/assembly/borrow":assembly.borrow, "/api/assembly/rule":assembly.rule,
                               "/api/assembly/cloud-check":assembly.cloud_confirm,
                               "/api/assembly/model":assembly.model,
                               "/api/assembly/release-check":assembly.check_release, "/api/assembly/release":assembly.release})
    tutorials_enabled = assembly is not None and getattr(studio, "tutorials", False)
    if tutorials_enabled:
        import studio_tutorials
        routes["/api/tutorials/practice"] = lambda body: studio_tutorials.start_exercise(
            studio, body["id"], running_studio)
    if studio.reliable:
        routes.update({
            "/api/check": lambda p: release_check(studio, manager, guide),
            "/api/publish": lambda p: studio.publish(p.get("confirmation"), p.get("revision"), manager=manager, guide=guide,cinema_receipt=p.get("cinemaReceipt")),
            "/api/guide/path": guide.upload_path,
            "/api/guide/duplicate": guide.duplicate,
            "/api/guide/checkpoint": guide.checkpoints,
            "/api/preview/target": lambda p: studio.target_preview(p),
            "/api/history/check": studio.rollback_check,
        })

    class Handler(BaseHTTPRequestHandler):
        def send(self, code, data, content_type):
            try:
                self.send_response(code)
                self.send_header("Content-Type", content_type)
                self.send_header("Content-Length", str(len(data)))
                self.send_header("Cache-Control", "no-store")
                self.send_header("X-Content-Type-Options", "nosniff")
                self.send_header("Referrer-Policy", "no-referrer")
                self.end_headers()
                self.wfile.write(data)
            except (BrokenPipeError, ConnectionAbortedError, ConnectionResetError):
                pass

        def json(self, status, data):
            self.send(status, json.dumps(data, ensure_ascii=False).encode(), "application/json; charset=utf-8")

        def permitted(self):
            return self.headers.get("Host") == f"127.0.0.1:{self.server.server_port}"

        def do_GET(self):
            path = urlsplit(self.path).path
            if not self.permitted():
                self.json(403, {"error": "仅支持本机访问"})
                return
            if getattr(studio, "creature_turn", False):
                if path in ("/creature-turn.mjs","/hiyori-workshop.mjs","/hiyori-faces.mjs","/creature-pose-editor.mjs","/creature-pose-compare.mjs","/creature-pose-group.mjs","/creature-pose-pattern.mjs","/creature-pose-connections.mjs"):
                    self.send(200,(SOURCE/path[1:]).read_bytes(),"text/javascript")
                    return
                if path.startswith("/hiyori-style/tutorial/") and Path(path).name in ("custom-role.mp4","custom-role-cloud.mp4","custom-role-practice.zip","battle-comparison.mp4","hiyori-full.mp4","old-full.mp4","new-full.mp4","battle-poster.jpg"):
                    from studio_hiyori_workshop import LIBRARY
                    from studio_creature_lessons import serve_file
                    try:
                        film=LIBRARY/"tutorial"/Path(path).name
                        if film.suffix==".jpg":self.send(200,film.read_bytes(),"image/jpeg")
                        elif film.suffix==".zip":self.send(200,film.read_bytes(),"application/zip")
                        else:serve_file(self,film)
                    except (ValueError,OSError):self.json(404,{"error":"制作录像尚未安装"})
                    return
                if path.startswith("/hiyori-style/reference/"):
                    from studio_hiyori_workshop import LIBRARY
                    folder=(LIBRARY/"reference").resolve()
                    item=(folder/path.removeprefix("/hiyori-style/reference/")).resolve()
                    if item.is_relative_to(folder) and item.suffix.lower() in (".png",".webp",".gif",".mp4",".json") and item.is_file():
                        self.send(200,item.read_bytes(),mimetypes.guess_type(item.name)[0] or "application/octet-stream")
                    else:
                        self.json(404,{"error":"参考素材尚未安装"})
                    return
                if path.startswith("/creature-turn-lessons/"):
                    from studio_turn_authoring import serve_course
                    try:
                        serve_course(self,path.removeprefix("/creature-turn-lessons/"),studio)
                    except (ValueError,OSError):
                        self.json(404,{"error":"此段跟做录像尚未安装"})
                    return
            if getattr(studio,"creature_cinema_v3",False) and (path in ("/creature-bridges.mjs","/bridge-seams.mjs") or path.startswith("/cinema-v3-lessons/")):
                try:
                    if path.endswith(".mjs"):self.send(200,(SOURCE/path[1:]).read_bytes(),"text/javascript")
                    else:
                        from studio_creature_bridges import serve_lesson
                        serve_lesson(self,path.removeprefix("/cinema-v3-lessons/"))
                except (ValueError,OSError):
                    self.json(404,{"error":"未找到这版过渡原画或课程"})
                return
            if getattr(studio, "creature_turn", False) and path == "/creature-batch-materials.zip":
                sample = ROOT / "studio-content/batch-materials/批量素材示例.zip"
                if sample.is_file():
                    self.send(200, sample.read_bytes(), "application/zip")
                else:
                    self.json(404, {"error":"批量素材示例尚未安装"})
                return
            if getattr(studio, "creature_turn", False) and path.startswith("/rpg-closeup/"):
                from studio_creature_cinema import serve_closeup_review
                try:
                    serve_closeup_review(self, path.removeprefix("/rpg-closeup/"))
                except (ValueError, OSError):
                    self.json(404, {"error":"这项近景实战资料尚未安装"})
                return
            if getattr(studio,"creature_turn",False) and path.startswith("/recovery-lessons/"):
                from studio_recovery_lessons import media
                try:
                    media(studio,self,path.removeprefix("/recovery-lessons/"))
                except (ValueError,OSError):
                    self.json(404,{"error":"未找到这项练习素材"})
                return
            if getattr(studio,"creature_cinema_v2",False) and (path in ("/creature-cinema.mjs","/cinema-exposure.mjs") or path.startswith("/cinema-lessons/")):
                try:
                    if path in ("/creature-cinema.mjs","/cinema-exposure.mjs"):
                        self.send(200,(SOURCE / path[1:]).read_bytes(),"text/javascript")
                    else:
                        from studio_creature_cinema import serve_lesson
                        serve_lesson(self,path.removeprefix("/cinema-lessons/"))
                except (ValueError,OSError):
                    self.json(404,{"error":"未找到本版跟练课程"})
                return
            if creature_workshop and path.startswith("/creature-lessons/"):
                try:
                    import studio_creature_lessons
                    studio_creature_lessons.serve(self, path.removeprefix("/creature-lessons/"))
                except (ImportError,OSError,ValueError,KeyError,AttributeError):
                    self.json(404,{"error":"教程尚未录制或安装"})
                return
            if role_workflow and path in ("/role-workflow.mjs","/role-workflow.css","/creature-workshop.mjs","/creature-workshop.css","/creature-effects.mjs","/creature-art-alignment.mjs","/creature-material-palette.mjs","/contact-cutouts.mjs"):
                file = SOURCE / path[1:]
                if file.is_file():
                    self.send(200,file.read_bytes(),"text/css" if file.suffix==".css" else "text/javascript")
                else:
                    self.json(404,{"error":"此工作台模块尚未安装"})
                return
            if path in ("/", "/studio.mjs", "/studio.css", "/motions.mjs", "/ub-editor.mjs", "/pages.mjs", "/templates.mjs",
                        "/manager-preview.mjs", "/artwork.mjs", "/workbench.mjs", "/studio-workbench.css"):
                file = SOURCE / ({"/": "index.html"}.get(path, path[1:]))
                self.send(200, file.read_bytes(), mimetypes.guess_type(file.name)[0] or "application/javascript")
                return
            if assembly and path in ("/actor-assembly.mjs", "/actor-assembly.css", "/rig2d.mjs", "/rig2d.css"):
                file=SOURCE / path[1:]
                self.send(200,file.read_bytes(),"text/css" if file.suffix==".css" else "text/javascript")
                return
            rig_media = re.fullmatch(r"/rig2d/(biped|quadruped|flight)/(canvas\.zip|trim\.zip|practice\.mp4|battle\.mp4)",path) if assembly else None
            if rig_media:
                family,part=rig_media.groups()
                if part.endswith(".zip"):
                    self.send(200,studio_rig2d.kit(family,part[:-4]),"application/zip")
                else:
                    file=studio_rig2d.PROOF/family/part
                    if file.is_file():
                        import studio_tutorials as tutorial_media
                        tutorial_media.stream(self,file,"video/mp4")
                    else:
                        self.json(404,{"error":"这套实机录像还未录入"})
                return
            if tutorials_enabled and path in ("/tutorials.mjs", "/tutorials.css"):
                file = SOURCE / path[1:]
                self.send(200, file.read_bytes(), "text/css" if file.suffix == ".css" else "text/javascript")
                return
            media = re.fullmatch(r"/tutorials/([a-z0-9-]+)/(video|sample)", path) if tutorials_enabled else None
            if media:
                identifier, kind = media.groups()
                file = studio_tutorials.download_path(identifier, kind) if studio_tutorials.KEY.fullmatch(identifier) else None
                if file:
                    studio_tutorials.stream(self, file, "video/mp4" if kind == "video" else "application/zip",
                                            download=kind == "sample")
                else:
                    self.json(404, {"error": "该录屏或示例尚未就绪"})
                return
            if guide and path in ("/asset-guide.mjs", "/asset-guide.css", "/asset-guide-live2d.mjs", "/actor-workflow.mjs", "/production-kits.mjs",
                                  "/vendor/cubism-renderer.mjs", "/vendor/live2dcubismcore.min.js"):
                file = SOURCE / path[1:]
                if file.is_file():
                    self.send(200, file.read_bytes(), "text/css" if file.suffix == ".css" else "text/javascript")
                else:
                    self.json(404, {"error":"未找到预览组件"})
                return
            if guide and re.fullmatch(r"/vendor/cubism-shaders/[a-z]+\.(?:vert|frag)", path):
                file = SOURCE / path[1:]
                if file.is_file():
                    self.send(200,file.read_bytes(),"text/plain")
                else:
                    self.json(404,{"error":"未找到渲染程序"})
                return
            if self.headers.get("X-Studio-Token") != token:
                self.json(403, {"error": "请从管理器启动链接打开"})
                return
            if creature_workshop and (bundle:=re.fullmatch(r"/api/creature-archive/([0-9a-f]{16})",path)):
                from studio_hiyori_workshop import export_bundle
                try:
                    with tempfile.TemporaryFile() as output:
                        export_bundle(creature_workshop,bundle[1],output)
                        self.send_response(200)
                        self.send_header("Content-Type","application/zip")
                        self.send_header("Content-Length",str(os.fstat(output.fileno()).st_size))
                        self.send_header("Cache-Control","no-store")
                        self.end_headers()
                        shutil.copyfileobj(output,self.wfile,1024*1024)
                except (BrokenPipeError,ConnectionResetError,ConnectionAbortedError):
                    pass
                except (OSError,KeyError,ValueError) as exc:
                    self.json(400,{"error":str(exc)})
                return
            if creature_workshop and (art:=re.fullmatch(r"/api/creature-sample/(lingzhi|kilnbeast)/(portrait|icon)",path)):
                from studio_creature_workshop import EXAMPLES,TYPES
                try:
                    folder=creature_workshop.library/art[1]/"pack"
                    pack=read(folder/"document.json")
                    actor=next(row for row in pack[TYPES[art[1]][0]] if row["id"]==art[1])
                    file=folder/"blobs"/pack["assets"][actor[art[2]]]["file"]
                    self.send(200,file.read_bytes(),"image/png")
                except (KeyError,OSError,ValueError,StopIteration):
                    self.json(404,{"error":"找不到当前示例原图"})
                return
            if creature_workshop and path.startswith("/api/creature-media/"):
                match=re.fullmatch(r"/api/creature-media/([0-9a-f]{16})/(asset|frame)/([a-zA-Z0-9._-]+)(?:/([0-9a-f]{16}))?",path)
                try:
                    if not match:raise ValueError("素材地址无效")
                    project,kind,identifier,stamp=match.groups()
                    if kind=="frame":
                        raw=creature_workshop.ub_frame(project,identifier,stamp)
                        self.send(200,raw,"image/jpeg")
                    else:
                        file=creature_workshop.media(project,identifier)
                        self.send(200,file.read_bytes(),mimetypes.guess_type(file.name)[0] or "application/octet-stream")
                except (ValueError,OSError,KeyError):
                    self.json(404,{"error":"未找到制作稿素材或实机帧"})
                return
            if tutorials_enabled and path == "/api/tutorials/catalog":
                self.json(200, studio_tutorials.catalog())
                return
            if assembly and path == "/api/assembly/staged":
                from urllib.parse import parse_qsl
                try:
                    query = dict(parse_qsl(urlsplit(self.path).query))
                    if Path(query["file"]).suffix.lower() not in (".png",".jpg",".jpeg",".webp",".bmp",".wav"):
                        raise ValueError("此文件类型不支持预览")
                    with studio.lock:
                        data = guide.staged_file(query["stage"],query["file"])
                    mime = mimetypes.guess_type(query["file"])[0] or "application/octet-stream"
                    self.send(200,data,mime)
                except (ValueError,KeyError,OSError) as error:
                    self.json(400,{"error":str(error)})
                return
            if production and path in ("/api/kits/catalog","/api/kits/download","/api/kits/material"):
                from urllib.parse import parse_qsl
                query=dict(parse_qsl(urlsplit(self.path).query))
                try:
                    if path.endswith("/catalog"):
                        self.json(200,CATALOG)
                    elif path.endswith("/download"):
                        kind=query["kind"]
                        self.send(200,complete_archive() if kind=="all" else zip_bytes(kind),"application/zip")
                    else:
                        file=query["file"]
                        self.send(200,kit_files(query["kind"])[file],mimetypes.guess_type(file)[0] or "application/octet-stream")
                except (KeyError,ValueError,OSError) as error:
                    self.json(400,{"error":str(error)})
                return
            if guide and path in ("/api/guide/model-file", "/api/guide/sample-image", "/api/guide/sample-model", "/api/guide/models"):
                from urllib.parse import parse_qsl
                query = dict(parse_qsl(urlsplit(self.path).query))
                try:
                    with studio.lock:
                        if path.endswith("/model-file"):
                            self.send(200, *guide.media(query))
                        elif path.endswith("/sample-image"):
                            data = sample_image([int(query["w"]), int(query["h"])], query.get("label","SAMPLE"))
                            self.send(200,data,"image/png")
                        elif path.endswith("/sample-model"):
                            self.send(200,SAMPLE.read_bytes(),"application/zip")
                        else:
                            self.json(200,guide.bound())
                except (ValueError, OSError, KeyError, TypeError) as error:
                    self.json(400, {"error":str(error)})
                return
            if path == "/api/instance":
                self.json(200, {"application": "yanling-content-studio", "pid": os.getpid()})
                return
            if path == "/api/state":
                with studio.lock:
                    state = studio.state()
                    if manager is not None:
                        state.update(managerTemplates=manager.edition, pageStudio=False, templateStudio=True,
                                     previewReady=None)
                        if manager.artwork_editor:
                            state.update(artworkEditor=True, artBaseline=manager.formal_media(),
                                         artDefaults=manager.material_index.variants,
                                         artAtlas=manager.draft()["itemMedia"].get("shared",{}),
                                         artResources={key:str(path) for key,path in studio.resources().items()},
                                         artDraftRoot=str(studio.draft.parent/"blobs"))
                        if manager.workbench_editor:
                            state["workbenchEditor"] = True
                        if guide:
                            state["assetGuide"] = SLOTS
                            state["actorWorkflow"]=manager.actor_workflow
                            state["productionKits"]=manager.production_kits
                            state["actorAssembly"]=assembly is not None
                            state["roleWorkflow"]=role_workflow is not None
                            state["creatureWorkshop"]=creature_workshop is not None
                            state["creatureCinemaV2"]=getattr(studio,"creature_cinema_v2",False)
                            state["creatureCinemaV3"]=getattr(studio,"creature_cinema_v3",False)
                            state["creatureTurn"]=getattr(studio,"creature_turn",False)
                            state["offlineExercise"]=studio.offline_exercise
                            state["authoringPreview"]=studio.authoring_preview
                            if tutorials_enabled:
                                state["tutorials"] = True
                                state["tutorialPosition"] = studio.tutorial_position
                    if studio.reliable:
                        state.update(reliable=True, isolatedRuntime=bool(studio.ready(True)), nativeDawn=studio.has_template_player())
                    self.json(200, state)
                return
            if manager is not None and path in ("/api/authoring", "/api/authoring/cases", "/api/authoring/history"):
                try:
                    with studio.lock:
                        result = {"/api/authoring": manager.snapshot, "/api/authoring/cases": manager.cases,
                                  "/api/authoring/history": manager.rehearsal}[path]()
                except (OSError, ValueError, KeyError) as error:
                    self.json(400, {"error": str(error)})
                else:
                    self.json(200, result)
                return
            if manager is not None and path.startswith(("/api/pages", "/api/templates", "/api/frame/")):
                self.json(404, {"error": "请使用管理器模板预览"})
                return
            if manager is not None and manager.artwork_editor and path in ("/api/artwork","/api/artwork/published-image"):
                from urllib.parse import parse_qs
                identifier = parse_qs(urlsplit(self.path).query).get("id",[""])[0]
                try:
                    with studio.lock:
                        if path=="/api/artwork/published-image":
                            info = manager.published_assets().get(identifier)
                            if not info or not info["present"]:
                                self.json(404,{"error":"正式版本没有该素材文件"})
                            else:
                                file = Path(info["path"])
                                self.send(200,file.read_bytes(),mimetypes.guess_type(file.name)[0] or "image/png")
                        elif identifier:
                            self.json(200,manager.item_artwork(identifier))
                        else:
                            self.json(200,manager.item_menu())
                except (ValueError,KeyError,OSError) as error:
                    self.json(400,{"error":str(error)})
                return
            if path == "/api/inventory":
                with studio.lock:
                    self.json(200, studio.inventory(manager, guide) if studio.reliable else studio.inventory())
                return
            if path == "/api/pages":
                with studio.lock:
                    self.json(200, studio_pages.library(studio))
                return
            if path == "/api/templates":
                with studio.lock:
                    self.json(200, studio_templates.studio_snapshot(studio))
                return
            if path == "/api/templates/cases":
                with studio.lock:
                    cases=studio_templates.recorded_cases(studio)
                    self.json(200, [{"id":item["id"],"label":item["label"],"mode":item["mode"],"steps":len(item["steps"])}
                                    for item in cases.values()])
                return
            if path == "/api/pages/layer":
                from urllib.parse import parse_qs
                args = parse_qs(urlsplit(self.path).query)
                try:
                    data = studio_pages.layer_preview(studio, *(args[k][0] for k in ("session", "stamp", "layer")))
                except (ValueError, OSError, KeyError):
                    self.json(404, {"error": "图层预览不可用，请刷新实机画面"})
                else:
                    self.send(200, data, "image/jpeg")
                return
            page_frame = re.fullmatch(r"/api/pages/frame/([a-f0-9]{20})/([a-f0-9]{16})", path)
            if page_frame:
                file = studio.preview / page_frame[1] / ("page-" + page_frame[2] + ".jpg")
                if file.is_file():
                    self.send(200, file.read_bytes(), "image/jpeg")
                else:
                    self.json(404, {"error": "画面尚未就绪"})
                return
            if path in ("/api/ub", "/api/ub/examples"):
                from urllib.parse import parse_qs
                params=parse_qs(urlsplit(self.path).query)
                try:
                    with studio.lock:
                        if path.endswith("/examples"):
                            value = studio_ub_library.listing(studio)
                        else:
                            chosen = profile({"example": params.get("example") == ["1"]})
                            value = chosen.ub_info(params.get("owner",[""])[0],params.get("slot",["native"])[0])
                        self.json(200,value)
                except (ValueError, OSError, KeyError) as error:
                    self.json(400,{"error":str(error)})
                return
            ub_frame=re.fullmatch(r"/api/ub/frame/([a-f0-9]{20})/([a-f0-9]{16})",path)
            if ub_frame:
                selected = profile({"example": urlsplit(self.path).query == "example=1"})
                path_to_frame=selected.preview/ub_frame[1]/"ub-frame.jpg"
                try:
                    jpeg=path_to_frame.read_bytes()
                    if jpeg[:16].decode("ascii")==ub_frame[2]:
                        self.send(200,jpeg[16:],"image/jpeg")
                        return
                except (OSError, UnicodeDecodeError):
                    pass
                self.json(404,{"error":"Unity 正在绘制这一帧"})
                return
            if path == "/api/motion":
                from urllib.parse import parse_qs
                owner=parse_qs(urlsplit(self.path).query).get("owner",[""])[0]
                with studio.lock:
                    try:
                        result=studio.motion_info(owner)
                    except (ValueError,OSError,KeyError,TypeError) as error:
                        self.json(400,{"error":str(error)})
                    else:
                        self.json(200,result)
                return
            if path == "/api/media":
                from urllib.parse import parse_qs
                identifier = parse_qs(urlsplit(self.path).query).get("id", [""])[0]
                file, kind = studio.media(identifier)
                if not file and studio.reliable and identifier.startswith("model:"):
                    from studio_reliable import archived_media
                    file, kind = archived_media(studio, identifier)
                if file and file.is_file():
                    mime = mimetypes.guess_type(file.name)[0]
                    if kind == "配置":
                        self.send(200, file.read_bytes()[:120000], "text/plain; charset=utf-8")
                    else:
                        self.send(200, file.read_bytes(), mime or "application/octet-stream")
                    return
            if studio.reliable and path in ("/api/guide/staged-audio", "/api/audio-resource"):
                from urllib.parse import parse_qs
                query = {key: values[0] for key, values in parse_qs(urlsplit(self.path).query).items()}
                try:
                    if path.endswith("/staged-audio"):
                        file = query["file"]
                        if not file.lower().endswith(".wav"):
                            raise ValueError("请选择 WAV 音效")
                        data = guide.staged_file(query["stage"],file)
                    else:
                        identifier = query["id"]
                        source = ROOT / "UnityProject/Assets/Resources" / (identifier + ".wav")
                        if not re.fullmatch(r"BattleAudio/[a-zA-Z0-9_-]+", identifier):
                            raise ValueError("找不到原音效")
                        data = source.read_bytes()
                    self.send(200, data, "audio/wav")
                except (KeyError, ValueError, OSError) as error:
                    self.json(404, {"error":str(error)})
                return
            if path == "/api/resource":
                from urllib.parse import parse_qs
                requested=parse_qs(urlsplit(self.path).query).get("id",[""])[0]
                source=studio.resources().get(requested)
                if source and source.is_file():
                    self.send(200,source.read_bytes(),mimetypes.guess_type(source.name)[0] or "image/png")
                    return
            matched = re.fullmatch(r"/api/(frame|image)/([a-z0-9_.-]{1,64})", path)
            if matched:
                if matched[1] == "frame" and re.fullmatch("[0-9a-f]{20}", matched[2]):
                    file = studio.preview / matched[2] / "frame.png"
                else:
                    selected = profile({"example": urlsplit(self.path).query == "example=1"})
                    asset = read(selected.draft)["assets"].get(matched[2])
                    file = selected.draft.parent / "blobs" / asset["file"] if asset else None
                if file and file.is_file():
                    try:
                        data = file.read_bytes()
                    except PermissionError:
                        # Unity can be replacing the frame on Windows.
                        pass
                    else:
                        self.send(200, data, mimetypes.guess_type(file.name)[0] or "application/octet-stream")
                        return
            self.json(404, {"error": "预览尚未就绪"})

        def do_POST(self):
            if not self.permitted() or self.headers.get("X-Studio-Token") != token:
                self.json(403, {"error": "请求未授权"})
                return
            if studio.offline_exercise and self.path in ("/api/creature-workshop/close-exercise","/api/creature-cinema/close-exercise","/api/creature-bridges/close-exercise"):
                self.json(200,{"closed":True})
                threading.Thread(target=self.server.shutdown,daemon=True).start()
                return
            if self.path not in routes:
                self.json(404, {"error": "未知操作"})
                return
            try:
                length = int(self.headers.get("Content-Length", "0"))
                maximum = 30 * 1024 * 1024
                if self.path in ("/api/creature-workshop/receive","/api/creature-cinema/receive",
                                 "/api/creature-bridges/receive"):
                    from studio_creature_workshop import DRAFT_ZIP_LIMIT
                    maximum = 4 * ((DRAFT_ZIP_LIMIT + 2) // 3) + 4096
                if not 0 < length <= maximum:
                    raise ValueError("请求太大或为空")
                body = json.loads(self.rfile.read(length))
                if self.path == "/api/assembly/generate":
                    self.json(200, routes[self.path](body))
                else:
                    with studio.lock:
                        self.json(200, routes[self.path](body))
            except EditConflict as error:
                self.json(409, {"error": str(error), "conflicts": error.entries})
            except SaveError as error:
                if error.code == "E_BUSY":
                    self.json(409, {"error": "另一项管理器操作正在保存。稍等片刻后重新确认。"})
                else:
                    self.json(400, {"error": str(error)})
            except (ValueError, OSError, RuntimeError, KeyError, TypeError, zipfile.BadZipFile, subprocess.SubprocessError) as error:
                self.json(400, {"error": str(error)})

        def log_message(self, *args):
            pass

    class CinemaServer(ThreadingHTTPServer):
        # A single multi-angle gallery can request all six frames while a new draft is being submitted.
        request_queue_size=64

    server_type=CinemaServer if getattr(studio,"creature_cinema_v2",False) else ThreadingHTTPServer
    with server_type(("127.0.0.1", 0), Handler) as server:
        url = f"http://127.0.0.1:{server.server_port}/#{token}"
        if instance_file is not None:
            atomic_json(instance_file, {"pid": os.getpid(), "url": url})
        try:
            print(url, flush=True)
            if open_browser:
                webbrowser.open(url)
            server.serve_forever()
        finally:
            if instance_file is not None:
                instance_file.unlink(missing_ok=True)


def running_studio(instance_file):
    try:
        info = read(instance_file)
        match = re.fullmatch(r"http://127\.0\.0\.1:(\d{1,5})/#([A-Za-z0-9_-]+)", info["url"])
        if match is None:
            return None
        port, token = match.groups()
        with closing(HTTPConnection("127.0.0.1", int(port), timeout=1.5)) as connection:
            connection.request("GET", "/api/instance", headers={"X-Studio-Token": token})
            response = connection.getresponse()
            if response.status == 200 and json.load(response) == {"application": "yanling-content-studio", "pid": info["pid"]}:
                return info["url"]
    except (OSError, ValueError, KeyError, TypeError, HTTPException):
        pass
    return None


def start_manager(open_browser, directory=STUDIO, manifest=BUILD, *, template_editor=False, material_editor=False,
                  artwork_editor=False, workbench_editor=False, asset_guide=False, actor_workflow=False, production_kits=False,
                  reliable=False, template_publication=False, actor_assembly=False, tutorial_position=None,
                  tutorials=False, role_workflow=False, creature_workshop=False, offline_exercise=False,
                  creature_cinema_v2=False,creature_cinema_v3=False,creature_turn=False,authoring_preview=False):
    creature_cinema_v3 = creature_cinema_v3 or creature_turn
    creature_cinema_v2=creature_cinema_v2 or creature_cinema_v3
    creature_workshop = creature_workshop or creature_cinema_v2
    if creature_workshop:
        actor_assembly=role_workflow=tutorials=True
    directory.mkdir(parents=True, exist_ok=True)
    template_publication = template_publication or actor_assembly
    reliable = reliable or template_publication
    production_kits = production_kits or reliable
    instance_key = ("actor-assembly-" if actor_assembly else "template-publication-" if template_publication else "reliable-workbench-" if reliable else "production-kits-" if production_kits else "actor-workflow-" if actor_workflow else "asset-guide-" if asset_guide else "workbench-" if workbench_editor else "artwork-" if artwork_editor else
                    "material-" if material_editor else "template-" if template_editor else "")
    if creature_workshop: instance_key=studio_cinema_release.INSTANCE if creature_cinema_v2 else "creature-workshop-"
    if creature_cinema_v3:instance_key="creature-cinema-v3-"
    if creature_turn:instance_key="creature-side-puppet-"
    instance_file = directory / (instance_key + "instance.json")
    try:
        with file_lock(directory / (instance_key + "server.lock"), timeout=1):
            studio = Studio(directory, manifest)
            studio.reliable = reliable
            studio.template_publication = template_publication
            studio.actor_assembly = actor_assembly
            studio.role_workflow = role_workflow
            studio.creature_workshop = creature_workshop
            studio.creature_cinema_v2 = creature_cinema_v2
            studio.creature_cinema_v3 = creature_cinema_v3
            studio.creature_turn = creature_turn
            studio.offline_exercise = offline_exercise
            studio.authoring_preview = authoring_preview
            studio.tutorials = tutorials or tutorial_position is not None
            studio.tutorial_position = tutorial_position
            manager = None
            if template_editor or material_editor or artwork_editor or workbench_editor or asset_guide or actor_workflow or production_kits:
                from studio_manager_templates import ManagerTemplates
                manager = ManagerTemplates(studio, material_editor=material_editor, artwork_editor=artwork_editor,
                                           workbench_editor=workbench_editor, asset_guide=asset_guide,
                                           actor_workflow=actor_workflow,production_kits=production_kits)
                if actor_assembly:
                    ub_preview = studio.ub_player()
                    cinema_ready = ub_preview and read(Path(ub_preview).parent / "Backend/backend-manifest.json").get("ub_cinema")
                    manager.edition = ("2026.11.25-ub-cinema" if studio.tutorials and cinema_ready
                                       else "2026.11.25-ub-phases" if studio.tutorials and (directory / "verified-ub-runtime.json").is_file()
                                       else "2026.11.24-tutorials" if studio.tutorials
                                       else "2026.11.24-actor-assembly")
                    from studio_actor_runtime import RIG2D, verified
                    if verified(directory,{RIG2D}):
                        manager.edition = "2026.11.26-part-rigs"
                    if role_workflow:
                        manager.edition = "2026.11.26-creature-workshop" if creature_workshop else "2026.11.26-role-workflow"
                        if creature_cinema_v2:
                            manager.edition = studio_cinema_release.EDITION
                        if creature_cinema_v3:
                            from studio_creature_bridges import EDITION
                            manager.edition=EDITION
                        if creature_turn:
                            from studio_creature_bridges import REVIEW_EDITION, REVIEW_RECEIPT
                            review_ready = (directory / REVIEW_RECEIPT).is_file()
                            studio.authoring_preview = authoring_preview or review_ready
                            manager.edition = REVIEW_EDITION if review_ready else "2026.12.03-rpg-guard-loop"
                            if review_ready and (directory / studio_cinema_release.REVIEW_PAIR).is_file():
                                manager.edition = "2026.12.04-rpg-review-release"
                                reviewed = read(directory / REVIEW_RECEIPT).get("edition")
                                if reviewed in ("2026.12.04-rpg-workbench-reuse",
                                                "2026.12.04-rpg-costume-detail",
                                                "2026.12.04-rpg-equipment-detail",
                                                "2026.12.04-rpg-portrait-match"):
                                    manager.edition = reviewed
                elif template_publication:
                    manager.edition = "2026.11.24-template-publication"
                elif reliable:
                    manager.edition = "2026.11.24-reliable-workbench"
            serve(studio, open_browser, instance_file, manager=manager)
    except KeyboardInterrupt:
        return 0
    except SaveError as error:
        if error.code != "E_BUSY":
            raise
        url = running_studio(instance_file)
        if url is None:
            print("内容管理器已在运行，但暂时没有响应。请切回已打开的管理器窗口，或稍后重试。", file=sys.stderr)
            return 1
        if open_browser:
            webbrowser.open(url)
        else:
            print("内容管理器已在运行。", flush=True)
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument("--template-editor", action="store_true")
    parser.add_argument("--material-editor", action="store_true")
    parser.add_argument("--artwork-editor", action="store_true")
    parser.add_argument("--workbench-editor", action="store_true")
    parser.add_argument("--asset-guide", action="store_true")
    parser.add_argument("--actor-workflow", action="store_true")
    parser.add_argument("--production-kits", action="store_true")
    parser.add_argument("--reliable-workbench", action="store_true")
    parser.add_argument("--template-publication", action="store_true")
    parser.add_argument("--actor-assembly", action="store_true")
    parser.add_argument("--tutorial-practice")
    parser.add_argument("--tutorials", action="store_true")
    parser.add_argument("--role-workflow", action="store_true")
    parser.add_argument("--creature-workshop", action="store_true")
    parser.add_argument("--creature-cinema-v2", action="store_true")
    parser.add_argument("--creature-cinema-v3", action="store_true")
    parser.add_argument("--creature-turn", action="store_true")
    options = parser.parse_args()
    if options.tutorial_practice:
        from studio_tutorials import practice_directory
        path = practice_directory(STUDIO, options.tutorial_practice)
        position = read(path / "position.json")
        sys.exit(start_manager(not options.no_browser, path, path / "build.json",
                               actor_assembly=True, tutorial_position=position))
    sys.exit(start_manager(not options.no_browser, template_editor=options.template_editor,
                           material_editor=options.material_editor, artwork_editor=options.artwork_editor,
                           workbench_editor=options.workbench_editor, asset_guide=options.asset_guide, actor_workflow=options.actor_workflow,
                           production_kits=options.production_kits,reliable=options.reliable_workbench,
                           template_publication=options.template_publication, actor_assembly=options.actor_assembly,
                           tutorials=options.tutorials,role_workflow=options.role_workflow,creature_workshop=options.creature_workshop,
                           creature_cinema_v2=options.creature_cinema_v2,creature_cinema_v3=options.creature_cinema_v3,
                           creature_turn=options.creature_turn))

