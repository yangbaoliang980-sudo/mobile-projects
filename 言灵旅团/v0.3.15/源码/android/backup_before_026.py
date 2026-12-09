import subprocess,tarfile,json,hashlib,datetime,sys
from pathlib import Path
adb=[r'D:\YanlingAndroid\tools\sdk\platform-tools\adb.exe','-s','f955e4d9']
root=Path(r'D:\YanlingAndroid\backups');root.mkdir(exist_ok=True)
stamp=datetime.datetime.now().strftime('%Y%m%d-%H%M%S')
version=sys.argv[1] if len(sys.argv)>1 else '026'
assert version in ('026','027')
target=root/('phone-before-'+version+'-'+stamp+'.tar')
with target.open('wb') as stream:
    subprocess.run(adb+['exec-out','run-as','com.yanlingbrigade.gamecandidate','tar','-cf','-','--exclude=*.media','files/yanling/game-save'],stdout=stream,check=True)
with tarfile.open(target) as archive:
    files=[m for m in archive.getmembers() if m.isfile()]
    assert any(m.name.endswith('/session.sqlite') for m in files)
    assert any(m.name.endswith('/collection.anki2') and m.size>1000000 for m in files)
    for member in files:
        with archive.extractfile(member) as stream:
            remaining=member.size
            while chunk:=stream.read(1024*1024):remaining-=len(chunk)
            assert remaining==0
sha=hashlib.sha256()
with target.open('rb') as stream:
    while chunk:=stream.read(1024*1024):sha.update(chunk)
record=dict(file=str(target),size=target.stat().st_size,sha256=sha.hexdigest(),files=len(files),media_excluded=True,archive_read_verified=True)
target.with_suffix('.json').write_text(json.dumps(record,indent=2),encoding='utf8')
print(json.dumps(record))
