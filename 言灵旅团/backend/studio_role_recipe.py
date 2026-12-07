"""Portable character recipes and their Excel/WPS and Markdown projections."""
import base64
from contextlib import contextmanager
from copy import deepcopy
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path, PurePosixPath
import re
from tempfile import NamedTemporaryFile
from time import monotonic, sleep
from uuid import uuid4
from zipfile import ZIP_DEFLATED, ZipFile, BadZipFile

MAX_DATA = 20 * 1024 * 1024
ID = re.compile(r"[a-z0-9][a-z0-9-]{0,63}\Z")
HASH = re.compile(r"[0-9a-f]{64}\Z")
MODES = {"reuse": "直接套用", "adapt": "套用后改", "new": "从零做"}
SHEETS = {
    "profile": ("角色", ("id", "name", "family", "position", "affinity", "hp", "attack", "growth", "skill", "power", "unlock", "description")),
    "materials": ("素材与缺件", ("id", "label", "kind", "path", "source", "status", "format", "prompt", "notes", "sha256")),
    "actions": ("动作", ("id", "label", "slot", "mode", "base", "duration", "source", "missing", "binding", "tool", "verify", "material")),
    "keys": ("轨道与关键帧", ("id", "action", "part", "tick", "rotation", "x", "y", "z", "pivotX", "pivotY", "material", "end")),
    "contacts": ("接触", ("id", "action", "tick", "anchor", "target", "settle")),
    "effects": ("命中与效果", ("id", "contact", "kind", "value", "duration", "times", "material", "target", "notes", "when")),
    "conditions": ("条件与形态", ("id", "trigger", "action", "fallback", "notes")),
    "checks": ("验收", ("id", "stage", "action", "expect", "actual", "evidence", "status")),
}
NUMBERS = {
    "profile": {"hp", "attack", "growth", "power"},
    "actions": {"duration"}, "keys": {"tick", "rotation", "x", "y", "z", "pivotX", "pivotY", "end"},
    "contacts": {"tick"}, "effects": {"value", "duration", "times"},
}
LABELS = {
    "id":"稳定编号", "name":"角色名", "family":"体型", "position":"站位", "affinity":"攻击类型",
    "hp":"基础生命", "attack":"攻击力", "growth":"成长", "skill":"技能名", "power":"原总倍率",
    "unlock":"加入方式", "description":"人物设定", "label":"名称", "kind":"种类", "path":"制作包路径",
    "source":"原始来源", "status":"状态", "format":"规格", "prompt":"提示词", "notes":"说明",
    "sha256":"文件指纹", "slot":"动作槽", "mode":"制作方式", "base":"沿用基础动作", "duration":"时长",
    "missing":"缺件", "binding":"放置位置", "tool":"工具", "verify":"Unity 看什么", "material":"素材编号",
    "action":"动作编号", "part":"关节", "tick":"起始逻辑刻", "rotation":"旋转角", "end":"结束刻（不含）",
    "z":"图层", "pivotX":"轴心 X", "pivotY":"轴心 Y", "anchor":"跟随片段", "target":"目标", "settle":"生效时机",
    "contact":"接触编号", "value":"倍率或数值", "times":"效果次数", "trigger":"触发条件", "fallback":"备用",
    "stage":"签收阶段", "expect":"预期", "actual":"实际", "evidence":"依据",
    "when":"本项生效时机",
}
STATUSES = {"missing", "ready", "reference", "verify"}


def content_hash(raw):
    return sha256(raw).hexdigest()


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")


def digest(value):
    return content_hash(canonical(value))


def ident(value, message="制作编号"):
    if not isinstance(value, str) or not ID.fullmatch(value):
        raise ValueError(f"{message}只接受 1–64 位小写字母、数字或短横线")
    return value


def empty(actor_id=None, title=""):
    slots = (("idle","待机","adapt"), ("run","移动","reuse"), ("attack","普攻","new"),
             ("hurt","受击","reuse"), ("skill","技能","new"), ("ub","UB","new"))
    return {
        "schema": 1, "id": "role-" + uuid4().hex, "revision": 0,
        "profile": [{"id": actor_id or "actor-" + uuid4().hex[:12], "name": title, "family": "biped",
                     "position": "front", "affinity": "physical", "hp": 168, "attack": 25, "growth": 5,
                     "skill": "普通攻击", "power": 150, "unlock": "onboarding"}],
        "actions": [{"id": slot, "label": label, "slot": slot, "mode": mode,
                     "base": slot if slot in ("idle","run","attack","hurt") else ""} for slot,label,mode in slots],
        "materials": [], "keys": [], "contacts": [], "effects": [], "conditions": [], "checks": [],
    }


def normalize(value):
    if not isinstance(value, dict) or value.get("schema") != 1:
        raise ValueError("请选择第 1 版角色制作清单")
    ident(value.get("id"))
    if type(value.get("revision")) is not int or value["revision"] < 0:
        raise ValueError("制作稿修订号无效")
    result = {k: value[k] for k in ("schema","id","revision")}
    for section, (label, fields) in SHEETS.items():
        rows = value.get(section)
        if not isinstance(rows, list) or len(rows) > 3000 or section == "profile" and len(rows) != 1:
            raise ValueError(f"「{label}」行数无效")
        result[section] = []
        ids = set()
        for row in rows:
            if not isinstance(row, dict) or set(row) - set(fields):
                raise ValueError(f"「{label}」包含未知列")
            key = ident(row.get("id"),label+"编号")
            if key in ids:
                raise ValueError(f"「{label}」编号重复：{key}")
            ids.add(key)
            clean = {}
            for k, v in row.items():
                if v in ("", None):
                    continue
                if k in NUMBERS.get(section, ()):
                    if type(v) is not int or not -1000000 <= v <= 1000000:
                        raise ValueError(f"「{label}」{key} 的 {LABELS[k]}须填整数")
                elif not isinstance(v, str) or len(v) > 12000:
                    raise ValueError(f"「{label}」{key} 的文字栏无效")
                clean[k] = v
            result[section].append(clean)
    for row in result["actions"]:
        if row.get("mode") not in MODES:
            raise ValueError(f"{row['id']} 要选择直接套用、套用后改或从零做")
    for row in result["materials"]:
        path = row.get("path","")
        if path:
            parsed = PurePosixPath(path.replace("\\","/"))
            if parsed.is_absolute() or ".." in parsed.parts or ":" in path:
                raise ValueError("素材使用制作包内的相对路径。绝对原路径填「原始来源」")
        if row.get("sha256") and not HASH.fullmatch(row["sha256"]):
            raise ValueError("素材指纹无效")
        if row.get("status") and row["status"] not in STATUSES:
            raise ValueError("素材状态只接受 missing、ready、reference、verify")
    return result


def read_json(raw):
    return normalize(json.loads(raw.decode("utf-8-sig")))


def workbook(recipe):
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter
    from openpyxl.worksheet.datavalidation import DataValidation
    book = Workbook()
    info = book.active
    info.title = "填写说明"
    info.append(("角色制作清单", "Excel / WPS"))
    for row in (("制作稿",recipe["id"]),("修订",recipe["revision"]),
                ("往返方式","编辑后保存为 .xlsx，回到向导点「打开清单」。以稳定编号关联。"),
                ("常用选项","动作 reuse／adapt／new；素材 missing／ready／reference／verify；生效 contact／return。"),
                ("路径","分别保存制作包相对路径与原始来源。保留表头和隐藏的往返信息。")):
        info.append(row)
    info.column_dimensions["A"].width = 27
    info.column_dimensions["B"].width = 84
    for section, (label, fields) in SHEETS.items():
        sheet = book.create_sheet(label)
        sheet.append(fields)
        sheet.append([LABELS.get(field,field) for field in fields])
        sheet.freeze_panes = "B3"
        for cell in sheet[1] + sheet[2]:
            cell.font = Font(bold=True,color="FFFFFF")
            cell.fill = PatternFill("solid",fgColor="285581")
        for index, field in enumerate(fields, 1):
            sheet.column_dimensions[get_column_letter(index)].width = 35 if field in (
                "path","source","binding","verify","notes","description","prompt","missing","evidence","expect") else 20
        for row in recipe[section]:
            sheet.append([row.get(field) for field in fields])
            for cell in sheet[sheet.max_row]:
                if isinstance(cell.value,str):
                    cell.data_type = "s"
                cell.alignment = Alignment(vertical="top",wrap_text=True)
        sheet.auto_filter.ref = f"A2:{get_column_letter(len(fields))}{max(3, sheet.max_row)}"
        for field, alternatives in (("mode", "reuse,adapt,new"), ("settle", "contact,return"),
                                    ("status", "missing,ready,reference,verify")):
            if field not in fields or field == "status" and section != "materials":
                continue
            letter = get_column_letter(fields.index(field)+1)
            rule = DataValidation(type="list",formula1=f'"{alternatives}"',allow_blank=True)
            sheet.add_data_validation(rule)
            rule.add(f"{letter}3:{letter}3002")
    base = book.create_sheet("_工作流往返")
    base.sheet_state = "hidden"
    base.append((digest(recipe),))
    data = canonical(recipe).decode("utf-8")
    for start in range(0,len(data),12000):
        base.append((data[start:start+12000],))
        base.cell(base.max_row,1).data_type = "s"
    output = BytesIO()
    book.save(output)
    return output.getvalue()


def zip_entries(raw):
    with ZipFile(BytesIO(raw)) as archive:
        entries = archive.infolist()
        if len(entries)>512 or sum(item.file_size for item in entries)>80*1024*1024:
            raise ValueError("文件包超过 512 项或 80 MiB 解包限制")
        names = [item.filename for item in entries]
        if len(names) != len(set(names)):
            raise ValueError("文件包中有重名项目")
        return {item.filename:archive.read(item) for item in entries if not item.is_dir()}


def read_workbook(raw):
    from openpyxl import load_workbook
    from openpyxl.utils.exceptions import InvalidFileException
    zip_entries(raw)
    try:
        book = load_workbook(BytesIO(raw), read_only=True, data_only=False, keep_links=False)
        try:
            meta = iter(book["_工作流往返"].values)
            fingerprint = next(meta)[0]
            base = normalize(json.loads("".join(row[0] for row in meta)))
            if digest(base) != fingerprint:
                raise ValueError("工作簿的原始修订记录无法核对，请从向导重新导出")
            value = deepcopy(base)
            for section,(label,fields) in SHEETS.items():
                rows = book[label].iter_rows(max_col=len(fields))
                header=tuple(cell.value for cell in next(rows))
                if header != fields and not (section=="effects" and header==(*fields[:-1],None)):
                    raise ValueError(f"「{label}」列编号被改动")
                next(rows)
                data = []
                for cells in rows:
                    if any(cell.data_type == "f" for cell in cells):
                        raise ValueError(f"「{label}」请填数值或文本，导入时不会计算公式")
                    row = {key:cell.value for key,cell in zip(fields,cells) if cell.value is not None}
                    if row:
                        data.append(row)
                    if len(data)>3000:
                        raise ValueError(f"「{label}」最多 3000 行")
                value[section] = data
            return base,normalize(value)
        finally:
            book.close()
    except (KeyError, StopIteration, InvalidFileException, TypeError) as error:
        raise ValueError("工作簿缺少有效的角色制作表或原始修订记录") from error


def write_atomic(path, raw):
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        temporary = Path(stream.name)
        stream.write(raw)
        stream.flush()
        os.fsync(stream.fileno())
    try:
        os.replace(temporary,path)
    finally:
        temporary.unlink(missing_ok=True)


@contextmanager
def recipe_lock(path):
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open("a+b") as handle:
        if os.name=="nt":
            from msvcrt import locking, LK_NBLCK, LK_UNLCK
            deadline=monotonic()+6
            while True:
                try:
                    handle.seek(0)
                    locking(handle.fileno(),LK_NBLCK,1)
                except OSError:
                    if monotonic()>=deadline:
                        raise ValueError("另一窗口正在保存。当前填写内容可以稍后重试")
                    sleep(.05)
                else:
                    break
            try:
                yield
            finally:
                handle.seek(0)
                locking(handle.fileno(),LK_UNLCK,1)
        else:
            from fcntl import flock, LOCK_EX, LOCK_UN
            flock(handle,LOCK_EX)
            try:
                yield
            finally:
                flock(handle,LOCK_UN)


def summaries(recipe):
    actions = {row["id"]:row for row in recipe["actions"]}
    materials = {row["id"]:row for row in recipe["materials"]}
    profile = recipe["profile"][0]
    lines = [f"制作稿 {recipe['id']} · 修订 {recipe['revision']} · {digest(recipe)[:16]}",
             f"角色 {profile.get('name','待命名')} · {profile['id']}"]
    body = []
    for row in actions.values():
        body.extend(("", f"### {row.get('label',row['id'])} · {MODES[row['mode']]}",
                     f"- 来源 {row.get('source') or row.get('base') or '待确认'}",
                     f"- 缺件 {row.get('missing','待核对')}｜导入位置 {row.get('binding','待确认')}",
                     f"- 工具 {row.get('tool','管理器或指定外部工具')}｜实战 {row.get('verify','待填写')}"))
    for key,row in materials.items():
        body.extend(("",f"### 素材 {key} · {row.get('label','')}",
                     f"- 文件 {row.get('path','待提供')}｜规格 {row.get('format','待确认')}｜状态 {row.get('status','verify')}",
                     f"- 来源 {row.get('source','待确认')}｜提示词 {row.get('prompt','待填写')}"))
    for row in recipe["keys"]:
        body.append(f"- 关节或区间 {row['id']} · {row.get('action','')} / {row.get('part','')} · "
                    f"{row.get('tick',0)}–{row.get('end','关键帧')} · {row.get('material','')}")
    effects = []
    for row in recipe["contacts"]:
        effects.append(f"- {row['id']} · {row.get('action','')} · {row.get('tick','待填')} 刻 · "
                       f"对 {row.get('target','待填')} · {'回场生效' if row.get('settle')=='return' else '命中生效'}")
        for effect in recipe["effects"]:
            if effect.get("contact")==row["id"]:
                effects.append(f"  - {effect['id']} · {effect.get('kind','')} · 数值 {effect.get('value','—')} · "
                               f"次数 {effect.get('times',1)} · 素材 {effect.get('material','—')} · "
                               f"{'回场' if (effect.get('when') or row.get('settle'))=='return' else '命中'}")
    checks = [f"- [ ] {row['id']} · {row.get('action','')} · {row.get('expect','')}｜"
              f"实际 {row.get('actual','待实测')}｜{row.get('evidence','')}" for row in recipe["checks"]]
    def render(title, extra):
        return "\n".join([f"# {title}","",*lines,"",*extra,"","## 本次动作与素材",*body,
                          "","## 接触与效果",*effects,"","## 实战验收",*checks,""])
    return {
        "操作卡.md":render("角色制作操作卡",["按动作准备素材，再逐一到对应入口预览。"]),
        "Codex制作任务.md":render("Codex 角色制作任务",["以同包 JSON 为执行依据。先用隔离草稿验证，再由用户决定正式发布。"]),
        "Unity验收表.md":render("Unity 隔离实战验收表",["记录实际播放器、存档、逻辑刻、渲染帧与原声音轨。"]),
    }


class RecipeStore:
    def __init__(self, root, merge=None):
        self.root = Path(root)
        self.merge = merge

    def folder(self, identifier):
        return self.root / ident(identifier)

    def get(self, identifier):
        return read_json((self.folder(identifier)/"role.recipe.json").read_bytes())

    def list(self):
        result = []
        for path in sorted(self.root.glob("*/role.recipe.json"),key=lambda p:p.stat().st_mtime,reverse=True):
            try:
                value = self.get(path.parent.name)
                result.append({"id": value["id"],"name":value["profile"][0].get("name","未命名"),
                               "revision":value["revision"]})
            except (OSError,ValueError):
                continue
        return result

    def history(self, identifier):
        return [{"revision":item["revision"],"digest":digest(item)[:16]} for item in
                (read_json(path.read_bytes()) for path in sorted(
                    (self.folder(identifier)/"history").glob("*.json"),reverse=True))]

    def restore(self, body):
        current = self.get(body["id"])
        number = body.get("revision")
        if type(number) is not int or not 1<=number<current["revision"]:
            raise ValueError("请选择旧制作稿修订")
        previous = read_json((self.folder(body["id"])/"history"/f"{number:010d}.json").read_bytes())
        section=body.get("section")
        if section not in SHEETS:
            raise ValueError("请选择要恢复的制作页")
        value = deepcopy(current)
        focus = body.get("row","")
        if focus:
            restored = next((row for row in previous[section] if row["id"]==focus),None)
            if not restored:
                raise ValueError("该修订里没有这一项")
            rows = value[section]
            position = next((i for i,row in enumerate(rows) if row["id"]==focus),None)
            if position is None:
                rows.append(restored)
            else:
                rows[position]=restored
        else:
            value[section]=previous[section]
        proof=digest([current,previous,section,focus])
        if "receipt" not in body:
            return {"before":current[section], "after":value[section],"receipt":proof}
        if body["receipt"]!=proof:
            raise ValueError("恢复范围或当前修订已变化")
        return self.save(value,current)

    def save(self, value, base=None, decisions=None):
        value = normalize(value)
        path = self.folder(value["id"])/"role.recipe.json"
        with recipe_lock(path.with_suffix(".lock")):
            return self.save_current(path,value,base,decisions)

    def save_current(self,path,value,base,decisions):
        if path.is_file():
            current = self.get(value["id"])
            if digest(current)==digest(value):
                return current
            if base is None or normalize(base)["id"]!=current["id"]:
                raise ValueError("本机已有同编号制作稿，请从已有文件打开后再合并")
            if digest(base)!=digest(current):
                if self.merge is None:
                    raise ValueError("制作稿已在别处保存。当前编辑仍在界面中，请导出副本再比较")
                value = normalize(self.merge(dict(base,revision=0),dict(value,revision=0),
                                             dict(current,revision=0),decisions))
            elif value["profile"][0]["id"]!=current["profile"][0]["id"]:
                raise ValueError("角色编号已固定。请另建制作稿来生成另一个角色")
            if value["profile"][0]["id"]!=current["profile"][0]["id"]:
                raise ValueError("角色编号已固定。请另建制作稿来生成另一个角色")
            proposed = dict(value,revision=current["revision"])
            if proposed==current:
                return current
            value["revision"]=current["revision"]+1
            write_atomic(path.parent/"history"/f"{current['revision']:010d}.json",canonical(current))
        else:
            value["revision"]+=1
        write_atomic(path, canonical(value))
        return value

    def asset(self, identifier, fingerprint):
        if not isinstance(fingerprint,str) or not HASH.fullmatch(fingerprint):
            raise ValueError("无效素材指纹")
        return self.folder(identifier)/"media"/fingerprint

    def upload(self, identifier, raw):
        self.get(identifier)
        if not raw or len(raw)>MAX_DATA:
            raise ValueError("单个制作素材上限 20 MiB")
        fingerprint = content_hash(raw)
        path = self.asset(identifier,fingerprint)
        if not path.exists():
            write_atomic(path,raw)
        return fingerprint

    def preview(self, body):
        value = self.get(body["id"])
        media = next((row for row in value["materials"] if row["id"]==body["material"]),None)
        if not media or not media.get("sha256"):
            raise ValueError("请先保存这个素材")
        raw = self.asset(value["id"],media["sha256"]).read_bytes()
        kind = "image/png" if raw.startswith(b"\x89PNG\r\n\x1a\n") else (
            "audio/wav" if raw[:4]==b"RIFF" and raw[8:12]==b"WAVE" else None)
        if not kind:
            raise ValueError("请选择 PNG 或 WAV 做页内预览。ZIP 用于导入分件和动作")
        return {"type":kind,"data":base64.b64encode(raw).decode("ascii")}

    def export(self, recipe, format):
        recipe = normalize(recipe)
        if format=="xlsx":
            return recipe["id"]+".xlsx", workbook(recipe)
        if format=="json":
            return "role.recipe.json",canonical(recipe)
        reports = summaries(recipe)
        if format in reports:
            return format,reports[format].encode("utf-8")
        if format!="zip":
            raise ValueError("未知导出格式")
        output = BytesIO()
        with ZipFile(output,"w",ZIP_DEFLATED) as archive:
            archive.writestr("role.recipe.json",canonical(recipe))
            archive.writestr("角色制作清单.xlsx",workbook(recipe))
            for filename, data in reports.items():
                archive.writestr(filename,data)
            fingerprints = {row["sha256"] for row in recipe["materials"] if row.get("sha256")}
            for fingerprint in sorted(fingerprints):
                path = self.asset(recipe["id"],fingerprint)
                if path.is_file():
                    archive.write(path,"media/"+fingerprint)
        return recipe["id"]+".zip",output.getvalue()

    def opened(self, filename, raw):
        suffix = Path(filename).suffix.lower()
        if suffix==".xlsx":
            base, value = read_workbook(raw)
        elif suffix==".json":
            value = base = read_json(raw)
        elif suffix==".zip":
            entries = zip_entries(raw)
            if "role.recipe.json" not in entries:
                raise ValueError("ZIP 缺少 role.recipe.json")
            value = base = read_json(entries["role.recipe.json"])
            pending = {}
            for row in value["materials"]:
                fingerprint = row.get("sha256")
                key = "media/"+str(fingerprint)
                if fingerprint and key in entries:
                    media = entries[key]
                    if not 0<len(media)<=MAX_DATA or content_hash(media)!=fingerprint:
                        raise ValueError(f"{row['id']} 的文件大小或指纹不符")
                    pending[fingerprint]=media
            for fingerprint, media in pending.items():
                path=self.asset(value["id"],fingerprint)
                if not path.is_file():
                    write_atomic(path,media)
        else:
            raise ValueError("请选择角色制作 JSON、XLSX 或 ZIP")
        if (self.folder(value["id"])/"role.recipe.json").is_file():
            current=self.get(value["id"])
            if suffix!=".xlsx" and current!=value:
                return {"value":value,"base":base,"current":current,"portableConflict":True}
        return {"value": value, "base": base}


def decode(body):
    raw = base64.b64decode(body["data"], validate=True)
    if len(raw)>MAX_DATA:
        raise ValueError("单个导入包上限 20 MiB")
    return raw


def actions(store):
    def export(body):
        filename, raw = store.export(body["value"],body["format"])
        return {"file":filename,"data":base64.b64encode(raw).decode("ascii")}
    return {
        "list":lambda _:store.list(),
        "new":lambda _:{"value":empty()},
        "get":lambda body:store.get(body["id"]),
        "save":lambda body:store.save(body["value"],body.get("base"),body.get("decisions")),
        "open":lambda body:store.opened(body["name"],decode(body)),
        "upload":lambda body:{"sha256":store.upload(body["id"],decode(body))},
        "media":store.preview,
        "history":lambda body:store.history(body["id"]),
        "restore":store.restore,
        "export":export,
        "reports":lambda body:summaries(normalize(body["value"])),
        "schema":lambda _:{key:{"label":label,"fields":fields,"numeric":list(NUMBERS.get(key,()))}
                           for key,(label,fields) in SHEETS.items()} | {"labels":LABELS},
    }
