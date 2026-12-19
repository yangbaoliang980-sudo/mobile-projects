"""Rebuild the iPhone update with the same peer protocol as Android 0612."""
import sys,json,zipfile,hashlib
from pathlib import Path
HERE=Path(__file__).resolve().parent
BASE=HERE.parent/'beta-20261219-0612'
sys.path.insert(0,str(BASE))
import importlib.util
spec=importlib.util.spec_from_file_location("mobile_base",BASE/"build.py")
base=importlib.util.module_from_spec(spec)
spec.loader.exec_module(base)
import ios

VERSION='20261219-0634'
NAME='知径直开修复版'
COMPAT='知径兼容启动'
def generate(out):
    ios.VERSION=base.VERSION=VERSION
    ios.NAME=NAME
    ios.build(out,lambda page:base.upgrade(page).replace('知径互传版',NAME))
    main=out/(NAME+'.scriptable')
    app=json.loads(main.read_bytes())
    old=app['script']
    start=old.index('async function openPage()')
    end=old.index('// Keep the first screen independent',start)
    bridge=(HERE/'view.js').read_text()
    bridge=bridge.replace('__PAGE_SHA__',hashlib.sha256((out/'ios.html').read_bytes()).hexdigest())
    script=old[:start]+bridge+'\n'+old[end:]
    assert script.count('const compatibility=false;')==1
    (out/'direct.js').write_text(script)
    files=[]
    for name in [NAME,COMPAT]:
        card=out/(name+'.scriptable')
        body=script if name==NAME else script.replace('const compatibility=false;','const compatibility=true;')
        card.write_text(json.dumps(dict(app,name=name,script=body),ensure_ascii=False))
        files.append(card)
    previous=out/('Zhijing-Sync-'+VERSION+'.zip')
    with zipfile.ZipFile(previous) as z:
        extra='可选资源/压缩包组件.txt'
        data=z.read(extra)
    previous.unlink()
    package=out/('Zhijing-iPhone-'+VERSION+'.zip')
    with zipfile.ZipFile(package,'w') as z:
        for name,contents in [(main.name,main.read_bytes()),('备用/'+files[1].name,files[1].read_bytes()),(extra,data)]:
            z.writestr(zipfile.ZipInfo(name,(2026,12,19,6,34,0)),contents,compress_type=zipfile.ZIP_DEFLATED)
    (out/'SHA256SUMS').write_text(''.join(hashlib.sha256(f.read_bytes()).hexdigest()+'  '+f.name+'\n' for f in [package,main]))
if __name__=='__main__':
    generate(Path(sys.argv[1]).resolve())
