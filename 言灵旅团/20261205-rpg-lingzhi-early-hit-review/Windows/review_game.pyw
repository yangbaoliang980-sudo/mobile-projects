"""Launch the Unity player and give it a private local adventure service."""
import ctypes
import argparse
import hashlib
from contextlib import contextmanager
from ctypes import wintypes
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time
import sys

ROOT = Path(__file__).resolve().parent


@contextmanager
def single_save_session(save_dir):
    """Keep one player/service owner per save, including the native undo session."""
    identity=os.path.normcase(str(save_dir.resolve()))
    name='Local\\YanlingBrigade.Save.'+hashlib.sha256(identity.encode('utf8')).hexdigest()
    kernel=ctypes.WinDLL('kernel32',use_last_error=True)
    kernel.CreateMutexW.argtypes=(ctypes.c_void_p,wintypes.BOOL,wintypes.LPCWSTR)
    kernel.CreateMutexW.restype=wintypes.HANDLE
    kernel.CloseHandle.argtypes=(wintypes.HANDLE,)
    handle=kernel.CreateMutexW(None,False,name)
    error=ctypes.get_last_error()
    if not handle:raise ctypes.WinError(error)
    try:
        if error==183:
            raise RuntimeError('这个存档的「言灵旅团」已经打开。\n请使用已打开的窗口；若要更新版本，请先正常退出旧窗口，再从桌面重新启动。\n\n未启动第二个游戏或 Anki 后台，以免资料库被互相占用。')
        yield
    finally:
        kernel.CloseHandle(handle)

def player_path(candidate=None):
    manifest=ROOT/'unity-build.json'
    if candidate is None and not manifest.is_file():
        raise ValueError('找不到正式发布清单，请重新发布当前 Windows 构建。')
    player=(ROOT/(candidate if candidate is not None else json.loads(manifest.read_text(encoding='utf-8-sig'))['player'])).resolve()
    secondary=(Path(os.getenv('LOCALAPPDATA',str(Path.home())))/'YanlingBrigade'/'UnityReleases').resolve()
    if not (player.is_relative_to(ROOT) or player.is_relative_to(secondary)) or not player.is_file() or player.name!='Brigade.exe':
        raise ValueError('当前 Unity 构建路径无效，请重新构建')
    return player


def native_display_args():
    user32 = ctypes.windll.user32
    user32.SetProcessDPIAware()
    work = wintypes.RECT()
    if user32.SystemParametersInfoW(0x0030, 0, ctypes.byref(work), 0):
        width, height = work.right-work.left, work.bottom-work.top
    else:
        width, height = (user32.GetSystemMetrics(axis) for axis in (0, 1))
    scale = min(width * .86 / 16, height * .85 / 10)
    return ['-screen-fullscreen', '0', '-screen-width', str(int(scale) * 16),
            '-screen-height', str(int(scale) * 10)]


def backend_path(player):
    from backend_snapshot import validate_backend
    return validate_backend(player)


def published_content(manifest, release_root):
    if not manifest or not manifest.get("content_pack"):
        return None
    from content_runtime import validate, read
    content=Path(manifest["content_pack"]).resolve()
    if not content.is_relative_to(release_root.resolve()):
        raise ValueError("正式内容包位于不可识别的位置")
    confirmed=validate(read(content),content.parent,hashes=True)
    if confirmed.get("revision")!=manifest.get("content_revision"):
        raise ValueError("正式内容和客户端版本未配对")
    return content


def run(player,service_args,isolated=False,content=None,preview=None,descriptor=None):
    backend=backend_path(player)
    settings = subprocess.check_output(
        ['cmd', '/d', '/c', 'call runtime.local.cmd && set YL_'], cwd=ROOT,
        encoding='utf-8', creationflags=subprocess.CREATE_NO_WINDOW)
    env = dict(os.environ, PYTHONUTF8='1', PYTHONIOENCODING='utf-8')
    env.update(line.split('=', 1) for line in settings.splitlines() if line.startswith('YL_'))
    if isolated:
        env['YL_CANDIDATE_DEMO_ONLY']='1'
    for key in ('YL_CONTENT_PACK','YL_CONTENT_LIVE','YL_CONTENT_FRAME','YL_CONTENT_TEST','YL_CONTENT_HISTORY','YL_CONTENT_ANIMATION','YL_UB_DIRECTORY','YL_UB_PREVIEW_FILE','YL_PAGE_STUDIO','YL_PAGE_REPLAY_DRAFT','YL_PAGE_STUDIO_SEED','YL_TEMPLATE_STUDIO','YL_TEMPLATE_ENTRY','YL_TEMPLATE_DESIGN','YL_TEMPLATE_RESTORE'):
        env.pop(key,None)
    if content is not None:
        env['YL_CONTENT_PACK']=str(content)
        env['YL_CONTENT_HISTORY']=str(ROOT/'content-studio'/'releases')
    if preview is not None:
        if preview.get('live'):
            env['YL_CONTENT_LIVE']=preview['live']
        env['YL_CONTENT_FRAME']=preview['frame']
        if preview.get('template_editor'):
            env['YL_TEMPLATE_STUDIO']=str(Path(preview['frame']).parent)
            env['YL_TEMPLATE_ENTRY']=preview.get('template_entry','')
            if preview.get('template_design'):
                env['YL_TEMPLATE_DESIGN']=json.dumps(preview['template_design'],ensure_ascii=False)
            if preview.get('template_restore'):
                env['YL_TEMPLATE_RESTORE']=json.dumps(preview['template_restore'],ensure_ascii=False)
            env.pop('YL_CONTENT_FRAME',None)
        if preview.get('page_editor'):
            env['YL_PAGE_STUDIO']=str(Path(preview['frame']).parent)
            if preview.get('page_seed'):
                env['YL_PAGE_STUDIO_SEED']=preview['page_seed']
            if preview.get('page_replay_draft'):
                env['YL_PAGE_REPLAY_DRAFT']=preview['page_replay_draft']
            env.pop('YL_CONTENT_FRAME',None)
        label={'layout':'主页布局预览','custom':'自定义试玩','copy':'正式进度副本','animation':'动作实机预览',
               'ub-edit':'UB 页内渲染器','ub-play':'UB 完整演出'}[preview['mode']]
        if preview.get("ub_live"):
            env["YL_CONTENT_LIVE"]=preview["ub_live"]
            env["YL_UB_DIRECTORY"]=str(Path(preview['frame']).parent)
            env.pop("YL_CONTENT_FRAME",None)
        if preview['mode'] in ('ub-edit','ub-play'):
            env["YL_UB_PREVIEW_FILE"]=str(descriptor)
        if preview.get("animation"):
            animation_environment=json.dumps(preview["animation"],ensure_ascii=False)
            if len(animation_environment)<24000:
                env["YL_CONTENT_ANIMATION"]=animation_environment
        env['YL_DEMO_LABEL']=f"{label} · {Path(preview['frame']).parent.name[:6]}"
        env['YL_CONTENT_TEST']=json.dumps(preview.get('seed',{}),ensure_ascii=False)
        if preview['mode'] in ('ub-edit','ub-play'):
            display=(['-screen-fullscreen','0','-screen-width','960','-screen-height','640','-popupwindow']
                     if preview['mode']=='ub-edit' else native_display_args())
            log=Path(preview['save'])/'candidate-player.log'
            subprocess.run([str(player), *display, '-logFile', str(log)],cwd=ROOT,env=env,check=True)
            return
    if env.get('YL_NATIVE_PRESENTATION_QA') == '1':
        capture = Path(env['YL_PRESENTATION_CAPTURE']).resolve()
        if not capture.is_relative_to(ROOT / 'iteration' / 'runs'):
            raise ValueError('桌面验收截图目录必须位于项目 iteration/runs')
        isolated = capture.parent / 'shortcut-example'
        isolated.mkdir(exist_ok=False)
        service_args = [*service_args, '--save-dir', str(isolated)]
    if not Path(env['YL_GAME_PYTHON']).is_file():
        raise RuntimeError('找不到营地使用的 Python：\n' + env['YL_GAME_PYTHON'] +
                           '\n\n请按 WINDOWS-SETUP.txt 设置 YL_GAME_PYTHON 为有效的 python.exe 完整路径，再重新打开游戏快捷方式。')
    binary_type = wintypes.DWORD()
    if (not ctypes.windll.kernel32.GetBinaryTypeW(env['YL_GAME_PYTHON'], ctypes.byref(binary_type))
            or binary_type.value not in (0, 6)):  # Win32 or Win64 executable
        raise RuntimeError('营地无法启动配置的 Python 程序：\n' + env['YL_GAME_PYTHON'] +
                           '\n\n请按 WINDOWS-SETUP.txt 将 YL_GAME_PYTHON 指向可运行的 Windows 版 python.exe，再重新打开游戏快捷方式。')
    with subprocess.Popen([env['YL_GAME_PYTHON'], '-B', str(backend/'launch.py'), '--desktop', *service_args],
                          cwd=backend, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          encoding='utf-8', creationflags=subprocess.CREATE_NO_WINDOW) as service:
        try:
            ready = service.stdout.readline()
            if not ready:
                code = service.wait()
                raise RuntimeError(f'营地本地服务启动失败（退出码 {code}）。请检查启动配置和本地端口是否可用，然后重新打开游戏快捷方式。')
            startup = json.loads(ready)
            save_dir = Path(startup['save'])
            for component in (save_dir, *save_dir.parents):
                if component.is_dir():
                    break
                if not component.exists():
                    continue
                raise RuntimeError(f'无法打开营地存档目录：\n{save_dir}\n\n其中 {component} 已被文件占用。请将快捷方式的 --save-dir 指向正确的存档文件夹，再重新打开游戏。')
            env['YL_UNITY_ENDPOINT'] = startup['url']
            if isolated:
                env['YL_DUEL_SETTINGS_DIR'] = str(save_dir)
            else:
                env.pop('YL_DUEL_SETTINGS_DIR', None)
            started = time.time_ns()
            try:
                log_args=['-logFile',str(save_dir/'candidate-player.log')] if isolated else []
                design=preview.get('template_design') if preview else None
                display=(['-screen-fullscreen','0','-screen-width',str(design['width']),'-screen-height','720']
                         if design else native_display_args())
                if isolated and preview and preview.get("workshop") and env.get("YL_WORKSHOP_RECORD_SIZE")=="960x600":
                    display=['-screen-fullscreen','0','-screen-width','960','-screen-height','600']
                subprocess.run([str(player), *display, *log_args], cwd=ROOT, env=env, check=True)
            except subprocess.CalledProcessError as exc:
                message = f'言灵旅团客户端已意外退出（退出码 {exc.returncode}）。请重新打开原来的游戏快捷方式继续。'
                # Snapshot Unity's rotating log before the next launch replaces it.
                log = save_dir/'candidate-player.log' if isolated else Path.home() / 'AppData/LocalLow/KotobaGarden/言灵旅团/Player.log'
                try:
                    if log.stat().st_mtime_ns >= started:
                        with log.open('rb') as source, tempfile.NamedTemporaryFile(
                                prefix='YanlingBrigade-exit-', suffix='.log', delete=False) as snapshot:
                            shutil.copyfileobj(source, snapshot)
                        message += f'\n\n已保留退出时的 Unity 日志，可在反馈问题时附上：\n{snapshot.name}'
                except OSError:
                    pass
                raise RuntimeError(message) from exc
        finally:
            service.stdin.close()


if __name__ == '__main__':
    try:
        parser=argparse.ArgumentParser(add_help=False)
        parser.add_argument('--candidate',type=Path)
        parser.add_argument('--save-dir',type=Path)
        parser.add_argument('--managed-preview',type=Path)
        args,service_args=parser.parse_known_args()
        if args.managed_preview:
            from content_studio import player_for, studio_path
            descriptor=studio_path(args.managed_preview)
            preview=json.loads(descriptor.read_text(encoding='utf-8'))
            save_dir=studio_path(preview['save'])
            content=studio_path(preview['pack'])
            if descriptor.parent!=save_dir.parent or descriptor.parent!=content.parent.parent:
                raise ValueError('预览客户端必须使用专用会话目录')
            player=player_for(preview['player'],True)
            with single_save_session(save_dir):
                run(player,[*service_args,'--save-dir',str(save_dir)],isolated=True,content=content,preview=preview,descriptor=descriptor)
            sys.exit(0)
        manifest=None
        if args.candidate is None:
            manifest=json.loads((ROOT/'unity-build.json').read_text(encoding='utf-8-sig'))
        player=player_path(args.candidate if args.candidate is not None else manifest['player'])
        if args.candidate:
            manifest=json.loads((player.parent/'Backend/backend-manifest.json').read_text(encoding='utf-8'))
            if manifest.get('isolated_candidate') is not True or args.save_dir is not None:
                raise ValueError('候选版必须使用其专用存档，且需要带隔离标记的构建')
            save_dir=ROOT/'iteration'/'runs'/'candidate-play'/player.parent.name/'save'
            save_dir.mkdir(parents=True,exist_ok=True)
        else:
            save_dir=args.save_dir or Path(os.getenv('LOCALAPPDATA',str(Path.home())))/'YanlingBrigade'/'learning-growth-test'
        with single_save_session(save_dir):
            content=None if args.candidate else published_content(manifest,ROOT/"content-studio"/"releases")
            run(player,[*service_args,'--save-dir',str(save_dir)],isolated=args.candidate is not None,content=content)
    except Exception as exc:
        ctypes.windll.user32.MessageBoxW(None, str(exc), '言灵旅团 Unity', 16)
