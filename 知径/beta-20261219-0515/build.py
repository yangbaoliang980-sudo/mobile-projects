"""Bundle the offline Android-style UI into the Scriptable card."""
import base64, gzip, hashlib, json, sys, zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
PREV = HERE.parent / 'beta-20261219-0221'
LIB = HERE.parent / 'beta-20261218-1106/src/vendor'
VERSION = '20261219-0515'
NAME = '知径直达版'

def source(name):
    return (HERE / 'src' / name).read_text()

def build(out):
    out.mkdir(parents=True,exist_ok=True)
    page = (PREV/'ios.html').read_text().replace('20261219-0221',VERSION)
    page = page.replace('点知径卡片即可','点「知径直达版」卡片即可')
    raw = page.encode()
    packed = base64.b64encode(gzip.compress(raw,compresslevel=9,mtime=0)).decode()
    parts = ',\n'.join("    '"+packed[i:i+1536]+"'" for i in range(0,len(packed),1536))
    license_text = '\n'.join((LIB/(n+'-LICENSE.txt')).read_text() for n in ('pako','zlib'))
    inflate = '/*\n'+license_text+'\n*/\n'+(LIB/'pako_inflate.min.js').read_text()+'\n'
    start = source('start.js').replace('__INFLATE__',inflate).replace('__PACKED__',parts)
    start = start.replace('__SHA__',hashlib.sha256(raw).hexdigest()).replace('__VERSION__',VERSION)
    decoder = (LIB.parent/'packed.js').read_text()
    start = decoder[decoder.index('function unpack64'):decoder.index('async function readPage')]+start
    app = json.loads((PREV/'知径本机.scriptable').read_text())
    old = app['script']
    native = old[:old.index('async function verifiedPage()')]
    bridge = (PREV/'src/page.js').read_text()
    bridge = ('async function fullView(){\n  const {web,token}=await openPage();\n'
              + bridge[bridge.index('  const quote='):bridge.index('  const token=')]
              + bridge[bridge.index('  let closed='):bridge.index('  const stamp=')]
              + bridge[bridge.index('  const gate='):])
    recovery = (PREV/'src/home.js').read_text().split('await run();')[0].replace('__BUILD__',VERSION)
    script = '\n'.join([native,start,bridge,recovery,source('launch.js')])
    assert '选择知径界面' not in script and 'raw.githubusercontent.com' not in script
    app.update(name=NAME,script=script)
    package = json.dumps(app,ensure_ascii=False).encode()
    (out/(NAME+'.scriptable')).write_bytes(package)
    (out/'ios.html').write_bytes(raw)
    (out/'direct.js').write_text(script)
    with zipfile.ZipFile(PREV/'Zhijing-iPhone-20261219-0221.zip') as oldzip:
        worker = oldzip.read('压缩包组件.txt')
    with zipfile.ZipFile(out/('Zhijing-Direct-'+VERSION+'.zip'),'w') as z:
        for name,content in [(NAME+'.scriptable',package),('可选资源/压缩包组件.txt',worker)]:
            z.writestr(zipfile.ZipInfo(name,(2026,12,19,5,15,0)),content,compress_type=zipfile.ZIP_DEFLATED)

if __name__=='__main__':
    build(Path(sys.argv[1]))
