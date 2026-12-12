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
VERSION = '20261212-04'
BASE = '20261202-230324'
PATCHES = {'auto_growth.py': 'b3fc7ef228bf340e3b601b92852ab4d6ab633b6555e3d7c7246f6f43f5a9eded', 'card_duel.py': '24c8c4688709bfa4de4d87ea9fbccd9e8a57d43a4d6eebdfd4d8db5884e70e30', 'card_duel_study.py': '5cb7d27899f20139b6d6bd58b45e57a029572a660e15418f7b73a5dc4f4f955b', 'dawn_encounters.py': '73eda0227141a4eeadedea5aa8061fa98bf65302b59741daec5356cb44df6f31', 'equipment_system.py': '245011274d20086e5e8f33a56b9027ea21fd52ec41b0a1115bc2647d5253c62d', 'interop/service.py': 'df7b0a3330d2443170cf37f49e9ce44d530773b4ac0b52f76b61cea7e0463776', 'launch.py': 'b316a4cbb614d66ea4d28fc2b088ca27a5f7681e4eb41cfd97c0560cf86fa372', 'study_adventure.py': '0b93551d916d9308b3d4f240e86123fccf84bceadba0ba84d53ef5773547529b', 'study_review_desk.py': '2ea4c7ecdfded08595ec310421af0449b1b1332bc10b8cfdbdd392901ebeb846', 'study_volley.py': 'bc899dbd68c07a6a804703049cb5284d9a3eaa9113afe7637fc9fa7bffa2b0a3', 'test_volley_v3.py': '2867fb71ecc9df27d4b05ff586f70a57e2ba98c8bbc28a0c69c04c9a1abd255f'}
INDEX = '7a333444221639fb7d15b0963abcd4d8ea41521a1e95179952485461e806a0c4'


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


from hashlib import sha256

ORIGINAL = '3734a487163ff967744e18f649c40353b94db2158e06c995cd2f1beda95501f6'
DISABLED = '1745dd01e34e7e0fa896b626a4f60ee9f221b6216cdd1d70626e09dfecdaad09'

def disable_splash(data: bytes) -> bytes:
    """Set PlayerSettings.showUnitySplashScreen and showUnitySplashLogo to false."""
    digest = sha256(data).hexdigest()
    if digest == DISABLED:
        return data
    if digest != ORIGINAL or data[1368:1370] != b'\x01\x01':
        raise ValueError('此配置仅适用于已核对的《言灵旅团》Windows 版 globalgamemanagers。')
    result = data[:1368] + bytes(2) + data[1370:]
    if sha256(result).hexdigest() != DISABLED:
        raise ValueError('启动画面配置校验失败。')
    return result


def link_opening(original):
    """Apply the pre-built, pinned BSDIFF40 delta using the bundled Python."""
    delta = (HERE/'art/opening.bsdiff').read_bytes()
    if hashlib.sha256(delta).hexdigest() != '19f6283619efb5159608c7d49b7c0f41ea4b0e7925ce24edca7c6a98e457d225':
        raise ValueError('开场补丁校验失败。')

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
    if len(dst) != number(delta,24) or hashlib.sha256(dst).hexdigest() != 'cd753bab7198580408fc55ac69061869f1feb1ff9b32031ac107826fc4b921f0':
        raise ValueError('开场程序集校验失败。')
    return dst


def fix_presentation(out):
    """Fix DrawHomeMotion and DrawFinalParty only for the exact, verified Mono build."""
    dll = out / 'Player/Brigade_Data/Managed/Assembly-CSharp.dll'
    if sha(dll) != '0d0845105fd35e305bfe8970dfbd7d3b1dfb9b57f8fdbe2432e4bb327a719eaa':
        raise ValueError('看板程序与基准不匹配。')
    code = bytearray(dll.read_bytes())
    # BrigadeHomeBoard.cs: seq[(int)(unchecked((uint)Mathf.FloorToInt(Now * 30f))
    #                                      % (uint)seq.Count)]
    # This nonempty clip uses a signed remainder in the original assembly.
    # Keep all normal indices identical. Only change rem to rem.un at IL_0102.
    if code[0x4164F:0x41665] != bytes.fromhex('280d01000a086ffe00000a5d6f0e01000a282e02000a'):
        raise ValueError('看板动画取帧指令与基准不匹配。')
    code[0x4165A] = 0x5E
    # DrawFinalParty: use a single clock independent of the pause-adjusted
    # combat clock for celebration start, elapsed time and character poses.
    # The original delay and manual reward confirmation remain unchanged.
    for offset in (0xAB8B, 0xABBA, 0xB093):
        if code[offset:offset+6] != bytes.fromhex('022825010006'):
            raise ValueError('结算演出程序与基准不匹配。')
        code[offset:offset+6] = bytes.fromhex('00287e03000a')
    # Reward receipt appearance uses the same elapsed time source as the result.
    for offset in (0x1A4AA, 0x1A98A):
        if code[offset:offset+6] != bytes.fromhex('022825010006'):
            raise ValueError('奖励演出程序与基准不匹配。')
        code[offset:offset+6] = bytes.fromhex('00287e03000a')
    if hashlib.sha256(code).hexdigest() != '86fce4260c40685c1f2466d474b8190f7ad35b113514c5abb3b4dda01a50f24a':
        raise ValueError('看板和结算动画修复校验失败。')
    data = out/'Player/Brigade_Data'
    screen = data/'globalgamemanagers'
    screen.write_bytes(disable_splash(screen.read_bytes()))
    art = data/'StreamingAssets/starlight.png'
    shutil.copyfile(HERE/'art/starlight.png', art)
    if sha(art) != '998d6a1cae0ff4e2e77ee87a8bb78fe8235301d7508551000892351df25c2d5d':
        raise ValueError('星图插画校验失败。')
    dll.write_bytes(link_opening(code))
    if sha(dll) != 'cd753bab7198580408fc55ac69061869f1feb1ff9b32031ac107826fc4b921f0':
        raise ValueError('测试版游戏程序集写入不完整。')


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
        fix_presentation(out)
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
        raise SystemExit('请提供原版 YanlingBrigade-Windows 目录。')
    prepare(Path(sys.argv[1]).resolve(strict=True))
