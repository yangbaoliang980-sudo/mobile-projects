"""Create a clean, separate test install from the extracted Windows portable release."""
from pathlib import Path
from tempfile import TemporaryDirectory
import bz2
import gzip
import hashlib
import json
import shutil
import sys

HERE = Path(__file__).resolve().parent
VERSION = '20261215-01'
BASE = '20261213-03'
PATCHES = {'dawn_encounters.py': '29d3801d8846989aa0480f84e24309ad74fb19cb011d3e339a1d1310acf68477', 'study_adventure.py': 'a0ca405fab1ae1b019244e83b723ff7ed86577edcdee396d209d7700ffff7eab'}
INDEX = '4d717e578748b91b636630865b17c98cd3edd5cbb83469cfb74a21df786b13e4'


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def apply_retry(original):
    """Apply the pre-built, pinned BSDIFF40 delta using the bundled Python."""
    delta = (HERE/'retry.bsdiff').read_bytes()
    if hashlib.sha256(delta).hexdigest() != '445981fdd4f9902be68242ffb87f07dd28febe1c17359fdab65ba2982abef367':
        raise ValueError('月庭补丁校验失败。')

    def number(block, index):
        value = int.from_bytes(block[index:index+8], 'little')
        return -(value & ((1 << 63)-1)) if value >> 63 else value

    c = 32 + number(delta, 8)
    d = c + number(delta, 16)
    commands = bz2.decompress(delta[32:c])
    diff = bz2.decompress(delta[c:d])
    extra = bz2.decompress(delta[d:])
    dst = bytearray()
    x = y = pos = 0
    for offset in range(0, len(commands), 24):
        count, tail, skip = (number(commands, offset+n) for n in (0,8,16))
        for i in range(count):
            base = original[pos+i] if 0 <= pos+i < len(original) else 0
            dst.append((diff[x+i] + base) & 255)
        dst.extend(extra[y:y+tail])
        x += count
        y += tail
        pos += count + skip
    if len(dst) != number(delta,24) or hashlib.sha256(dst).hexdigest() != 'a8652df8567b9c65702a6b9a7c1de2b4839c9ab524340bebd21a51a275d62fe5':
        raise ValueError('月庭程序集校验失败。')
    return dst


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
        client = out/'Player/Brigade_Data/Managed/Assembly-CSharp.dll'
        client.write_bytes(apply_retry(client.read_bytes()))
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
            '言灵旅团 Windows 测试版 · 星绊物语 ' + VERSION + '\n基于正式版 ' + BASE +
            '。双击 Start-Yanling.cmd，仅用示例牌组。进度位于本目录 Save，勿导入个人资料库。\n',
            encoding='utf-8-sig')
        if dest.exists():
            raise FileExistsError(dest)
        out.rename(dest)
    print('测试版已生成：', dest)


if __name__ == '__main__':
    if len(sys.argv) != 2:
        raise SystemExit('请提供正式版-20261213-03 目录。')
    prepare(Path(sys.argv[1]).resolve(strict=True))
