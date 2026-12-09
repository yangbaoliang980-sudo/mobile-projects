"""Start or reopen an installed manager against a persistent, private local exercise."""
from argparse import ArgumentParser
import hashlib
import os
from pathlib import Path
import subprocess
import sys
from time import monotonic, sleep
from urllib.parse import urlsplit, urlunsplit
import webbrowser

from content_runtime import ROOT, atomic_json, read
from content_studio import BUILD, STUDIO, running_studio, start_manager
from studio_cinema_release import EDITION, INSTANCE, PAIR, V3_PAIR, V3_PREVIEW
from studio_creature_bridges import EDITION as BRIDGE_EDITION, user_library


def directory_for(kit):
    kit=Path(kit).resolve(strict=True)
    if not kit.is_dir():raise ValueError("请选择已解压的离线工具包目录")
    identifier=hashlib.sha256(os.path.normcase(str(kit)).encode("utf-8")).hexdigest()[:24]
    if version(kit)==BRIDGE_EDITION:return user_library()/"creature-cinema-v3-exercises"/identifier
    edition="creature-cinema-exercises" if is_cinema(kit) else "creature-exercises"
    return STUDIO/edition/identifier


def version(kit):
    marker=Path(kit)/"cinema-edition.txt"
    return marker.read_text(encoding="utf-8-sig").strip() if marker.is_file() else ""

def is_cinema(kit):
    return version(kit) in ("2026.11.26-creature-cinema-v2",EDITION,BRIDGE_EDITION)


def prepare(target):
    target.mkdir(parents=True,exist_ok=True)
    pointer=target/"practice-build.json"
    if not pointer.exists():
        # The installed executable can be reused. A practice's release pointer and its history start empty.
        atomic_json(pointer,dict(player=read(BUILD)["player"],rollback=None))
    for name in ("runtimes.json","verified-creature-workshop-runtime.json","verified-creature-cinema-v2-runtime.json",PAIR,V3_PAIR,V3_PREVIEW,"verified-ub-runtime.json",
                 "verified-role-effects-runtime.json","verified-rig2d-runtime.json","verified-actor-runtime.json"):
        source=STUDIO/name
        if source.is_file() and (not (target/name).is_file() or (target/name).read_bytes()!=source.read_bytes()):
            atomic_json(target/name,read(source))
        elif name in (PAIR,V3_PAIR,V3_PREVIEW) and not source.exists():
            (target/name).unlink(missing_ok=True)
    return pointer


def exercise_source(studio):
    # Only an exercise created by this server can be used as the copy source.
    root=studio.preview.resolve()
    marker=studio.directory/"last-custom.json"
    if not marker.is_file():
        raise ValueError("请先完成一次本练习的独立样例试玩，正常退出后即可复制自己的练习进度。")
    active=studio.launches.get("custom")
    if active and active.poll() is None:raise ValueError("请先正常退出本练习的样例试玩，再创建进度副本。")
    sample=(root/read(marker)["session"]).resolve()
    if sample.parent!=root:raise ValueError("练习会话不在当前练习目录中")
    if not (sample/"save/save/store_marker.json").is_file():raise ValueError("最近的样例试玩尚未生成可复制的游戏进度。")
    return sample


def copy_exercise_progress(studio,destination):
    from shutil import copytree
    source=exercise_source(studio)/"save"
    from content_studio import change_preview_anki
    import shutil
    copytree(source,destination,ignore=shutil.ignore_patterns("*.lock","*.log","*-shm","demo","backups"))
    change_preview_anki(destination)


def main():
    parser=ArgumentParser()
    parser.add_argument("--kit",required=True,type=Path)
    parser.add_argument("--serve",action="store_true")
    parser.add_argument("--print-url",action="store_true")
    args=parser.parse_args()
    target=directory_for(args.kit)
    bridges=version(args.kit)==BRIDGE_EDITION
    if args.serve:
        return start_manager(False,target,prepare(target),creature_workshop=True,offline_exercise=True,creature_cinema_v2=is_cinema(args.kit),creature_cinema_v3=bridges)
    target.mkdir(parents=True,exist_ok=True)
    prefix="creature-cinema-v3-" if bridges else INSTANCE if is_cinema(args.kit) else "creature-workshop-"
    instance=target/(prefix+"instance.json")
    url=running_studio(instance)
    if not url:
        with (target/"exercise-server.log").open("ab") as log:
            proc=subprocess.Popen([sys.executable,"-B","-X","utf8",__file__,"--serve","--kit",str(args.kit.resolve())],
                                  cwd=ROOT,stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT,
                                  creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
        deadline=monotonic()+30
        while monotonic()<deadline and not url:
            url=running_studio(instance)
            if not url:sleep(.18)
        if not url:raise ValueError("隔离练习未能启动。详情见 "+str(target/"exercise-server.log"))
    parsed=urlsplit(url)
    address=urlunsplit((parsed.scheme,parsed.netloc,"/","exercise=1",parsed.fragment))
    if args.print_url:print(address)
    elif not webbrowser.open(address):raise ValueError("无法打开默认浏览器，请运行入口的 --print-url 模式。")
    return 0


if __name__=="__main__":
    sys.exit(main())

