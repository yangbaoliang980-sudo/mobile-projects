"""Build an unsigned, side-by-side APK from the published 1.10.6 shell."""
import hashlib
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import zipfile

HERE = Path(__file__).resolve().parent
BASE = HERE / '知径-Android离线版-1.10.6.apk'
OLD = 'app.zhijing.offline'
PACKAGE = OLD + '.branch'
VERSION = '1.11.0'


def manifest(data):
    # Preserve string indices referenced by the binary XML nodes and resource map.
    header, size, count, styles, flags, start, _ = struct.unpack_from('<7I', data, 8)
    assert header == 0x001c0001 and not (styles or flags)
    out = bytearray(data[:8 + start])
    for index in range(count):
        entry = 36 + 4 * index
        pos = 8 + start + struct.unpack_from('<I', data, entry)[0]
        length = struct.unpack_from('<H', data, pos)[0]
        value = data[pos+2:pos+2+2*length].decode('utf-16le')
        value = {OLD: PACKAGE, '.MainActivity': OLD + '.MainActivity',
                 '知径': '知径 1.11', '1.10.6': VERSION}.get(value, value)
        struct.pack_into('<I', out, entry, len(out) - 8 - start)
        out.extend(struct.pack('<H', len(value)) + value.encode('utf-16le') + bytes(2))
    out.extend(bytes(-len(out) % 4))
    struct.pack_into('<I', out, 12, len(out) - 8)
    nodes = data[8+size:]
    code = struct.pack('<II', 0x10000008, 11006)
    assert nodes.count(code) == 1
    out.extend(nodes.replace(code, struct.pack('<II', 0x10000008, 11100)))
    struct.pack_into('<I', out, 4, len(out))
    return out


def build(destination):
    if hashlib.sha256(BASE.read_bytes()).hexdigest() != 'adaee6be654edfd00bec878d2d09354f73ca4705aebf85dc544a0f851f0eff04':
        raise ValueError('Expected original 1.10.6 APK')
    with zipfile.ZipFile(BASE) as src, zipfile.ZipFile(destination, 'x') as dst:
        for name in src.namelist():
            if name.startswith('META-INF/'):
                continue
            data = src.read(name)
            info = zipfile.ZipInfo(name)
            info.compress_type = src.getinfo(name).compress_type
            if name == 'AndroidManifest.xml':
                data = manifest(data)
            elif name == 'resources.arsc':
                old = OLD.encode('utf-16le').ljust(256, b'\0')
                assert data.count(old) == 1
                data = data.replace(old, PACKAGE.encode('utf-16le').ljust(256, b'\0'))
                # Keep the uncompressed table aligned for Android 11+.
                padding = -(dst.fp.tell() + 30 + len(name)) % 4
                info.extra = struct.pack('<HH', 0xffff, padding) + bytes(padding)
            elif name == 'assets/index.html':
                with tempfile.TemporaryDirectory() as tmp:
                    page = Path(tmp) / 'index.html'
                    page.write_bytes(data)
                    subprocess.run(['patch', '-s', '--fuzz=0', str(page), str(HERE / 'branch.patch')], check=True)
                    data = page.read_bytes()
            dst.writestr(info, data)


if __name__ == '__main__':
    build(sys.argv[1])
