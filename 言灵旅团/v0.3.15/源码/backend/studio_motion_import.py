"""Archive animation sources and validate the corresponding editor exports."""
from pathlib import Path
from uuid import uuid4
import os
import shutil
import subprocess
import zipfile

from content_runtime import atomic_json, read

SOURCE = {".spine", ".cmo3", ".can3"}
COMPANION = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".wav", ".mp3", ".atlas", ".txt", ".json", ".skel", ".bytes", ".moc3", ".psd"}
LIMIT = 800 * 1024 * 1024


def safe_member(folder, filename):
    path = (folder / filename).resolve()
    if not path.is_relative_to(folder.resolve()):
        raise ValueError("导入包内的路径越出工程目录")
    return path


def receive(source, target):
    """Only copy document and media files, keeping the supplied internal paths."""
    allowed = SOURCE | COMPANION
    target.mkdir(parents=True, exist_ok=True)
    files = []
    if source.suffix.lower() == ".zip":
        with zipfile.ZipFile(source) as package:
            for entry in package.infolist():
                if not entry.is_dir() and Path(entry.filename).suffix.lower() in allowed:
                    files.append((entry.filename, entry.file_size))
            if not files or len(files)>5000 or sum(size for _,size in files)>LIMIT:
                raise ValueError("工程包为空或文件总量过大")
            for filename,_ in files:
                path=safe_member(target,filename)
                path.parent.mkdir(parents=True,exist_ok=True)
                with package.open(filename) as stream, path.open("wb") as out:
                    shutil.copyfileobj(stream,out)
    else:
        directory=source if source.is_dir() else source.parent
        candidates=[p for p in directory.rglob("*") if p.is_file() and p.suffix.lower() in allowed
                    and p.resolve().is_relative_to(directory.resolve())]
        if not candidates or len(candidates)>5000 or sum(p.stat().st_size for p in candidates)>LIMIT:
            raise ValueError("工作目录为空或文件过多。请选择只包含这个动画工程的文件夹。")
        for path in candidates:
            relative=path.relative_to(directory)
            destination=safe_member(target,relative)
            destination.parent.mkdir(parents=True,exist_ok=True)
            shutil.copy2(path,destination)
            files.append((relative.as_posix(),path.stat().st_size))
    return [filename for filename,_ in files]


def spine_tool():
    for name in (shutil.which("Spine.com"),
                 str(Path(os.getenv("ProgramFiles","C:/Program Files"))/"Spine/Spine.com"),
                 str(Path(os.getenv("ProgramFiles(x86)","C:/Program Files (x86)"))/"Spine/Spine.com")):
        if name and Path(name).is_file():
            return Path(name)
    return None


def export_details(folder, family):
    if family=="spine":
        atlases=list(folder.rglob("*.atlas"))+list(folder.rglob("*.atlas.txt"))
        motions=[]
        for json_path in folder.rglob("*.json"):
            obj=read(json_path)
            if isinstance(obj,dict) and isinstance(obj.get("animations"),dict) and "bones" in obj:
                motions.extend(obj["animations"])
        # The text atlas lists each page image as a separate line without a key.
        # Validate PNG pages before exposing a package as complete.
        textures=[]
        for atlas in atlases:
            pages=[name.strip() for name in atlas.read_text(encoding="utf-8-sig").splitlines()
                   if name.strip().lower().endswith((".png",".jpg",".jpeg",".webp"))]
            for page in pages:
                texture=safe_member(folder,atlas.parent.relative_to(folder)/page)
                if not texture.is_file():raise ValueError("Spine 运行包缺少贴图页 "+page)
                textures.append(texture.relative_to(folder).as_posix())
        complete=bool(atlases and textures and (motions or list(folder.rglob("*.skel")) or list(folder.rglob("*.skel.bytes"))))
    else:
        textures=[];motions=[]
        models=list(folder.rglob("*.model3.json"))
        for model in models:
            refs=read(model).get("FileReferences",{})
            relative=model.parent.relative_to(folder)
            for linked in [refs.get("Moc"),*refs.get("Textures",[])]:
                if not linked or not safe_member(folder,relative/linked).is_file():
                    raise ValueError("Live2D 运行包缺少模型文件或贴图")
            textures.extend((relative/p).as_posix() for p in refs.get("Textures",[]))
            for rows in refs.get("Motions",{}).values():
                for motion in rows:
                    if not safe_member(folder,relative/motion["File"]).is_file():
                        raise ValueError("Live2D 运行包缺少动作 "+motion["File"])
        motions=[p.name.removesuffix(".motion3.json") for p in folder.rglob("*.motion3.json")]
        complete=bool(models and textures)
    return dict(ready=complete, motions=sorted(set(motions)), textures=sorted(set(textures)))


def imports_for(directory, owner):
    return [r for path in sorted((directory/"motion-imports").glob("*/package.json"))
            if (r:=read(path))["owner"]==owner]


def archive(directory, owner, request):
    source=Path(request.get("path",""))
    mode=request.get("mode")
    family=request.get("family")
    if not source.is_absolute() or not source.exists() or mode not in ("source","runtime") or family not in ("spine","live2d"):
        raise ValueError("请选择本机工程目录或 ZIP 绝对路径")
    root=directory/"motion-imports"
    identifier=request.get("id") or uuid4().hex
    if len(identifier)!=32 or any(c not in "0123456789abcdef" for c in identifier):
        raise ValueError("工程编号无效")
    container=root/identifier
    metadata=container/"package.json"
    record=read(metadata) if metadata.is_file() else dict(id=identifier,owner=owner,family=family)
    if record["owner"]!=owner or record["family"]!=family:
        raise ValueError("工程与角色或 Boss 不匹配")
    destination=container/(mode+"-"+uuid4().hex[:8])
    files=receive(source.resolve(),destination)
    record[mode]=dict(original=request.get("display") or str(source.resolve()),directory=str(destination),files=files)
    record["message"]=""
    if mode=="source":
        expected={".spine"} if family=="spine" else {".cmo3",".can3"}
        source_files=[f for f in files if Path(f).suffix.lower() in expected]
        if not source_files:
            if family!="spine" or request.get("createSource") is not True:
                raise ValueError("所选目录没有该类源工程")
            skeletons=[]
            for part in destination.rglob("*.json"):
                candidate=read(part)
                if isinstance(candidate,dict) and isinstance(candidate.get("bones"),list) and isinstance(candidate.get("animations"),dict):
                    skeletons.append(part)
            tool=spine_tool()
            if not tool:
                raise ValueError("需要可保存并导出的已授权 Spine 编辑器才能从骨骼 JSON 生成真实源工程")
            if len(skeletons)!=1:
                raise ValueError("请提供一份骨骼 JSON 和其配套分层贴图")
            project=destination/"actor.spine"
            result=subprocess.run([str(tool),"-i",str(skeletons[0]),"-o",str(project),"-r","actor"],
                                  capture_output=True,timeout=150,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
            if result.returncode or not project.is_file():
                raise ValueError("Spine 未能创建源工程，请核对授权、骨骼版本和贴图")
            source_files=[project.name]
            record[mode]["files"]=[*files,project.name]
        record["engineering"]=source_files
        record["message"]="源工程已归档，请完成对应编辑器导出。"
        if family=="spine" and request.get("export") is True:
            tool=spine_tool()
            if tool is None:
                record["message"]="源工程已归档。未找到本机 Spine.com，可先导入已导出的运行包。"
            else:
                out=container/("runtime-"+uuid4().hex[:8])
                for part in source_files:
                    source_file=safe_member(destination,part)
                    result=subprocess.run([str(tool),"-i",str(source_file),"-o",str(out / source_file.stem),"-e","json+pack"],
                        capture_output=True,text=True,encoding="utf-8",errors="replace",timeout=150,
                        creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
                    if result.returncode:
                        record["message"]="Spine 导出未完成，请在编辑器核对授权或贴图路径。"
                        break
                else:
                    record["runtime"]=dict(original="Spine 编辑器导出",directory=str(out),
                                           files=[p.relative_to(out).as_posix() for p in out.rglob("*") if p.is_file()])
                    record.update(export_details(out,family))
        elif family=="live2d":
            from studio_creator import configured_script,invoke
            adapter=configured_script("YL_STUDIO_CUBISM_EXPORT_SCRIPT")
            if request.get("export") is True and adapter:
                out=container/("runtime-"+uuid4().hex[:8])
                out.mkdir()
                invoke(adapter,dict(operation="exportCubism",source=str(destination),output=str(out)),container)
                details=export_details(out,family)
                if not details["ready"]:
                    raise ValueError("Cubism 导出没有生成可校验的模型、贴图与动作")
                record["runtime"]=dict(original="Cubism 本机导出",directory=str(out),
                                       files=[p.relative_to(out).as_posix() for p in out.rglob("*") if p.is_file()])
                record.update(details)
            else:
                record["message"]="源工程已归档。Cubism 骨骼生产可用已配置导出工具，或接收编辑器导出的运行包。"
    else:
        record.update(export_details(destination,family))
        if not record["ready"]:
            record["message"]="已归档。还缺少匹配的运行模型、图集或贴图。"
    atomic_json(metadata,record)
    return record


def open_source(directory, owner, identifier, filename):
    record=next((r for r in imports_for(directory,owner) if r["id"]==identifier),None)
    if not record or filename not in record.get("engineering",[]):
        raise ValueError("请选此条目已归档的 Spine 或 Cubism 源工程")
    path=safe_member(Path(record["source"]["directory"]),filename)
    try:
        os.startfile(path)
    except OSError as error:
        raise ValueError("请先为这个文件类型安装或关联对应的本机编辑器") from error
