"""The launch card holds native code only. The optional web client is a separate, verified file."""
import hashlib, json, sys, zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
OLD = HERE.parent / 'beta-20261218-1122'
VERSION = '20261219-0221'
CARD = '知径本机'
PAGE = '知径界面.html'

def src(file):
    return (HERE / 'src' / file).read_text()

def build(out):
    out.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(OLD / 'Zhijing-Direct-20261218-1122.zip') as z:
        app = json.loads(z.read('知径直开.scriptable'))
        page = z.read('可选资源/知径页面.html').decode()
        worker = z.read('可选资源/压缩包组件.txt')
    # No blocking front layer. Present only after the bridge and first library read succeed.
    progress = (OLD / 'src/progress.html').read_text()
    assert page.count(progress) == 1
    page = page.replace(progress, '').replace('20261218-1122', VERSION)
    base = app['script']
    menu = base[:base.index('async function main()')]
    menu = menu.replace("  const fields=['子标题','正文'];",
        "  return addUnder(before,doc,section);\n}\nasync function addUnder(before,doc,section){\n  const e=engine();\n  const fields=['子标题','正文'];")
    native = base[base.index('let fm,home;'):base.index('async function readPage()')]
    native = native.replace('project:markdown=>({markdown})','project:markdown=>({markdown}),fieldsOf:()=>({})')
    archive = base[base.index('async function archiveWorker()'):base.index('function deadline(')]
    script = '\n'.join([menu,native,archive,src('page.js'),src('home.js')])
    script = script.replace('__BUILD__',VERSION).replace('__HASH__',hashlib.sha256(page.encode()).hexdigest())
    app.update(name=CARD, script=script)
    package = json.dumps(app, ensure_ascii=False).encode()
    assert len(package)<150000
    (out/(CARD+'.scriptable')).write_bytes(package)
    (out/'direct.js').write_text(script)
    (out/'ios.html').write_text(page)
    with zipfile.ZipFile(out/('Zhijing-iPhone-'+VERSION+'.zip'),'w') as z:
        for name,content in [(CARD+'.scriptable',package),(PAGE,page.encode()),('压缩包组件.txt',worker)]:
            z.writestr(zipfile.ZipInfo(name,(2026,12,19,2,21,0)),content,compress_type=zipfile.ZIP_DEFLATED)

if __name__=='__main__':
    build(Path(sys.argv[1]))
