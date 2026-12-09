import tarfile,hashlib,json,subprocess,sys
from pathlib import Path
version=sys.argv[1] if len(sys.argv)>1 else '026'
assert version in ('026','027')
archive=sorted(Path(r'D:\YanlingAndroid\backups').glob('phone-before-'+version+'-*.tar'))[-1]
adb=[r'D:\YanlingAndroid\tools\sdk\platform-tools\adb.exe','-s','f955e4d9','shell','run-as','com.yanlingbrigade.gamecandidate']
results=[]
with tarfile.open(archive) as backup:
    for item in backup.getmembers():
        if not item.isfile() or not item.name.endswith('/collection.anki2'):continue
        digest=hashlib.sha256()
        with backup.extractfile(item) as stream:
            while chunk:=stream.read(1024*1024):digest.update(chunk)
        current=subprocess.check_output(adb+['sha256sum',item.name],text=True).split()[0]
        assert current==digest.hexdigest(),'Collection differs from pre-update backup'
        results.append({'size':item.size,'sha256_unchanged':True})
assert results
print(json.dumps({'collections':results,'backup':archive.name,'passed':True}))
