"""Bundle the offline Android-style UI into the Scriptable card."""
import base64, gzip, hashlib, json, sys, zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
PREV = HERE.parent / 'beta-20261219-0221'
LIB = HERE.parent / 'beta-20261218-1106/src/vendor'
VERSION = '20261219-0612'
NAME = '知径互传版'

def source(name):
    return (HERE.parent / 'beta-20261219-0515/src' / name).read_text().replace('知径直达版',NAME)

def build(out,upgrade):
    out.mkdir(parents=True,exist_ok=True)
    page = (PREV/'ios.html').read_text().replace('20261219-0221',VERSION)
    page = page.replace('点知径卡片即可','点「知径互传版」卡片即可')
    assert page.count('</head>')==1 and page.count('</body>')==1
    css = (HERE.parent/'beta-20261219-0555/src/portrait.css').read_text()
    layout = (HERE.parent/'beta-20261219-0555/src/portrait.js').read_text()
    page = page.replace('</head>',f'<style>{css}</style></head>').replace('</body>',f'<script>{layout}</script></body>')
    # Keep the sync status label dynamic without removing its icon.
    page = page.replace('id="lanSyncTop">局域网同步</button>', 'id="lanSyncTop"><span id="lanLabel">局域网同步</span></button>')
    page = page.replace("$('lanSyncTop').textContent =", "$('lanLabel').textContent =")
    assert page.count('id="lanLabel"')==1 and "$('lanLabel').textContent =" in page
    page = page.replace('Ctrl + Enter 快速追加','保存到本机草稿').replace('浏览器未允许自动复制。文本已选中，按 Ctrl+C 即可复制。','未能自动复制，请长按选中的文本并点「复制」。')
    raw = upgrade(page).encode()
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
    assert bridge.count('web.present(false)') == 1
    bridge = bridge.replace('web.present(false)', 'web.present(true)')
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
    with zipfile.ZipFile(out/('Zhijing-Sync-'+VERSION+'.zip'),'w') as z:
        for name,content in [(NAME+'.scriptable',package),('可选资源/压缩包组件.txt',worker)]:
            z.writestr(zipfile.ZipInfo(name,(2026,12,19,6,12,0)),content,compress_type=zipfile.ZIP_DEFLATED)
