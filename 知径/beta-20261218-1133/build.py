"""Build the offline, single-card Scriptable edition from the published 1122 page."""
import base64, gzip, json, re, sys, zipfile
from pathlib import Path

here = Path(__file__).resolve().parent
prev = here.parent / 'beta-20261218-1122'
vendor = here.parent / 'beta-20261218-1106/src/vendor'
ver = '20261218-1133'
name = '知径完整版'

def src(filename):
    return (here / 'src' / filename).read_text()

def packed(fn, payload):
    raw = json.dumps(payload, ensure_ascii=False, separators=(',', ':')).encode()
    data = base64.b64encode(gzip.compress(raw, compresslevel=9, mtime=0)).decode()
    chunks = [data[i:i+64000] for i in range(0,len(data),64000)]
    print(fn, len(raw), 'bytes,', len(chunks), 'parts')
    return 'function '+fn+'(){return [\n'+',\n'.join(map(json.dumps,chunks))+'\n];}\n'

def build(dest):
    dest.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(prev / 'Zhijing-Direct-20261218-1122.zip') as z:
        html = z.read('可选资源/知径页面.html').decode()
        worker = z.read('可选资源/压缩包组件.txt')
        app = json.loads(z.read('知径直开.scriptable'))
    progress = (prev / 'src/progress.html').read_text()
    assert html.count(progress) == 1
    html = html.replace(progress, '').replace('20261218-1122', ver)
    header, html = html.split('<style', 1)
    html = '<html><head><style'+html
    css, = [line for line in html.splitlines() if line.startswith('@font-face{font-display:block;font-family:KaTeX_AMS')]
    html = html.replace(css,'',1)
    core, extras = [], []
    def extract(match):
        js = match[1]
        delayed = ('webpackUniversalModuleDefinition' in js and 'root["jsQR"]' in js) or ('!function(e,t)' in js and 'KaTeX' in js and len(js)>200000)
        (extras if delayed else core).append(js)
        return ''
    html = re.sub(r'<script>(.*?)</script>', extract, html, flags=re.S)
    assert len(extras)==2 and len(core)==40 and '<script' not in html
    licenses = '\n'.join((vendor / (k+'-LICENSE.txt')).read_text() for k in ('pako','zlib'))
    inflate = '/*\n'+licenses+'\n*/\n'+(vendor / 'pako_inflate.min.js').read_text()
    loader = header+src('loader.html').replace('__INFLATE__',inflate)
    # Retain the same native menu, storage, archive verifier and transport.
    old = app['script']
    native = old[:old.index('async function readPage()')]+old[old.index('async function archiveWorker()'):old.index('function deadline(')]
    native = native.replace('20261218-1122  ·  本机笔记',ver+'  ·  启动恢复模式')
    script = native+'\nfunction bootHTML(){return '+json.dumps(loader,ensure_ascii=False)+';}\n'
    script += packed('pageParts',dict(html=html,scripts=core))
    script += packed('optionalParts',dict(css=css,scripts=extras))
    script += src('full.js')
    app.update(name=name,script=script)
    package = json.dumps(app,ensure_ascii=False).encode()
    (dest/'direct.js').write_text(script)
    (dest/(name+'.scriptable')).write_bytes(package)
    with zipfile.ZipFile(dest/('Zhijing-Full-'+ver+'.zip'),'w') as z:
        for filename,data in [(name+'.scriptable',package),('可选资源/压缩包组件.txt',worker)]:
            z.writestr(zipfile.ZipInfo(filename,(2026,12,18,11,33,0)),data,compress_type=zipfile.ZIP_DEFLATED)

if __name__ == '__main__':
    build(Path(sys.argv[1]))
