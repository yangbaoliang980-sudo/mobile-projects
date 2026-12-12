"""Create a clean, separate test install from the extracted Windows portable release."""
from pathlib import Path
from tempfile import TemporaryDirectory
import gzip
import hashlib
import json
import shutil
import sys

HERE = Path(__file__).resolve().parent
VERSION = '20261212-01'
BASE = '20261202-230324'
PATCHES = {'card_duel.py': '24c8c4688709bfa4de4d87ea9fbccd9e8a57d43a4d6eebdfd4d8db5884e70e30', 'card_duel_study.py': 'edbcf785448ea8ac54dfe5669152281553d1853c8584c1cfc059628963aa9140'}
INDEX = '7a333444221639fb7d15b0963abcd4d8ea41521a1e95179952485461e806a0c4'


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def prepare(source):
    dest = source.parent / ('测试版-' + VERSION)
    if dest.exists():
        raise FileExistsError(f'已存在 {dest}，为保护进度不会覆盖。')
    index = HERE / 'base.json.gz'
    if sha(index) != INDEX:
        raise ValueError('原文件清单校验失败。')
    files = json.loads(gzip.decompress(index.read_bytes()))
    print(f'基准 {BASE}，校验并复制 {len(files)} 个原版文件，不复制 Save。', flush=True)
    with TemporaryDirectory(dir=source.parent, prefix='yl-build-') as stage:
        out = Path(stage) / 'game'
        for name, digest in files.items():
            p = source / name
            if not p.resolve().is_relative_to(source) or name.split('/')[0].lower() == 'save':
                raise ValueError('文件路径异常。')
            q = out / name
            q.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(p, q)
            if sha(q) != digest:
                raise ValueError('请使用原版 ' + BASE + '，校验失败：' + name)
        backend = out / 'Player/Backend'
        manifest = backend / 'backend-manifest.json'
        data = json.loads(manifest.read_text(encoding='utf8'))
        if data['release'] != BASE:
            raise ValueError('基准错误。')
        for name, digest in PATCHES.items():
            patch = HERE / 'patch' / name
            if sha(patch) != digest or sha(backend/name) != data['files'][name]:
                raise ValueError('补丁或基准不匹配：' + name)
            shutil.copyfile(patch, backend/name)
            data['files'][name] = digest
        data.update(release=VERSION, test_base=BASE, player='Player/Brigade.exe',
                    channel='test', isolated_candidate=True,
                    backend_version=hashlib.sha256(json.dumps(data['files'], sort_keys=True).encode()).hexdigest())
        manifest.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding='utf8')
        sys.path.insert(0, str(out))
        from backend_snapshot import validate_backend
        validate_backend(out / 'Player/Brigade.exe')
        launcher = out / 'Start-Yanling.cmd'
        cmd = launcher.read_text(encoding='utf8')
        if cmd.count('setlocal') != 1:
            raise ValueError('无法确认启动器版本。')
        cmd = cmd.replace('setlocal', 'setlocal\nset "YL_CANDIDATE_DEMO_ONLY=1"\ntitle Yanling TEST ' + VERSION)
        launcher.write_text(cmd, encoding='utf8', newline='\r\n')
        (out/'README-中文.txt').write_text(
            '言灵旅团 Windows 测试版 ' + VERSION + '\n基于正式版 ' + BASE +
            '。双击 Start-Yanling.cmd，仅用示例牌组。进度位于本目录 Save，勿导入个人资料库。\n',
            encoding='utf-8-sig')
        if dest.exists():
            raise FileExistsError(dest)
        out.rename(dest)
    print('测试版已生成：', dest)


if __name__ == '__main__':
    if len(sys.argv) != 2:
        raise SystemExit('请提供原版 YanlingBrigade-Windows 目录。')
    prepare(Path(sys.argv[1]).resolve(strict=True))
