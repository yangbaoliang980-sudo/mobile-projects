import hashlib
import io
import json
import os
import re
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BIN = ROOT / 'tools/sdk/build-tools/36.0.0'
APK = ROOT / 'export/launcher/build/outputs/apk/debug/launcher-debug.apk'
CERTIFICATE = '76e17a794064e81ecc6226a190bca57f8956be8e83298ba61d2bf1f17eabfe8d'
os.environ['JAVA_HOME'] = str(ROOT / 'tools/jdk')


def sha(file):
    with file.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def cert(apk):
    command = [str(BIN / 'apksigner.bat'), 'verify', '--print-certs', str(apk)]
    result = subprocess.run(command, check=True, capture_output=True, encoding='utf-8', errors='replace')
    return re.search(r'certificate SHA-256 digest: ([a-f0-9]{64})', result.stdout)[1]


def verify():
    assert cert(APK) == CERTIFICATE
    assert cert(ROOT / 'previous-formal-0.3.14.apk') == CERTIFICATE
    badging = subprocess.check_output([str(BIN / 'aapt2.exe'), 'dump', 'badging', str(APK)],
                                      encoding='utf-8', errors='replace')
    first = badging.splitlines()[0]
    assert "name='com.yanlingbrigade.gamecandidate'" in first
    assert "versionCode='28'" in first and "versionName='0.3.15'" in first
    assert badging.count('launchable-activity:') == 1
    receipt = json.loads((ROOT / 'game-probe-manifest.json').read_text('utf-8'))
    with zipfile.ZipFile(APK) as apk:
        entries = set(apk.namelist())
        assert 'lib/arm64-v8a/libil2cpp.so' in entries
        assert any(name.startswith('lib/arm64-v8a/') and 'python3.13' in name for name in entries)
        assert 'lib/arm64-v8a/librsdroid.so' in entries
        assert not any(name.startswith(('lib/armeabi-v7a/', 'lib/x86/', 'lib/x86_64/')) for name in entries)
        bundle = apk.read('assets/game-probe.zip')
    assert hashlib.sha256(bundle).hexdigest() == receipt['zip_sha256']
    with zipfile.ZipFile(io.BytesIO(bundle)) as archive:
        release = json.loads(archive.read('mobile-release.json'))
        assert release['version'] == '0.3.15'
        assert release['baseline'] == '20261202-230324'
        assert release['content_revision'] == 'd31d9dd5c33159ca'
        for row in receipt['files']:
            assert hashlib.sha256(archive.read(row['path'])).hexdigest() == row['sha256'], row['path']
    result = dict(apk=str(APK), sha256=sha(APK), package='com.yanlingbrigade.gamecandidate',
                  application_version='0.3.15', version_code=28, offline_backend=True,
                  verified_bundled_files=len(receipt['files']), active_release=release)
    (ROOT / 'apk-verification.json').write_text(json.dumps(result, indent=2), encoding='utf-8')
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    verify()
