"""Create standalone Scriptable packages. Build only from the pinned mobile beta."""
import base64, gzip, hashlib, json, re, sys, zipfile
from pathlib import Path
ROOT=Path(__file__).resolve().parent
BASE=ROOT.parent/'beta-20261218-0451'
BUILD='20261218-1106'
def text(relative):
    return (ROOT/'src'/relative).read_text(encoding='utf-8')
def target(dir):
    dir.mkdir(parents=True,exist_ok=True)
    file=BASE/'ios/Zhijing-iPhone-beta-20261218-0451.scriptable'
    assert hashlib.sha256(file.read_bytes()).hexdigest()=='d63426ac6a2cbf6353c34eb53a111a8ab2d72b73ad3859b4e8b364eaf6d6828b'
    before=json.loads(file.read_text())['script']
    html=json.loads(before.split('await runPage(',1)[1].rsplit(');\nScript.complete();',1)[0])
    html,n=re.subn(r'<img class="guide-princess" src="data:image/png;base64,[^"]+"[^>]*>', '',html)
    assert n==1
    html=html.replace('20261218-0451',BUILD)
    html=html.replace((BASE/'ios/queue.js').read_text(),text('queue.js'))
    html=html.replace('<body>',"""<body><script>window.ZJError='';window.addEventListener('error',function(e){
      if(!window.ZJStarted && e.message && !window.ZJError)window.ZJError=e.message+' (L'+e.lineno+')';
    });</script>""",1)
    html=html.replace('migration.ready();void lan.start();','migration.ready();window.ZJStarted=true;void lan.start();')
    html=html.replace('const ready=init().catch(error=>{','const ready=init().catch(error=>{window.ZJError=error.message;')
    html=html.replace('安装 Scriptable 并导入「知径离线版」脚本','用 Scriptable 打开「知径」')
    html=html.replace('「知径离线版」','「知径」').replace("encodeURIComponent('知径离线版')","encodeURIComponent('知径')")
    html=html.replace('可从页面底部“添加到手机桌面”查看设置步骤。','')
    html=html.replace('添加到手机桌面</button>','本机离线版</button>').replace("toast('可从手机主屏幕打开知径。')","toast('已安装离线版。下次打开 Scriptable，点知径卡片即可。')")
    assert 'window.ZJStarted=true' in html and 'function poll()' in html and 'window.ZHIJING_ARCHIVE_SOURCE=' in html
    (dir/'ios.html').write_text(html)
    raw=html.encode('utf-8')
    shell=before.split('async function runPage(html) {',1)[0]
    shell=shell.replace('20261218-0451',BUILD).replace('icon-glyph: book-open','icon-glyph: book')
    shell=shell.replace('if (!fm.fileExists(home)) fm.createDirectory(home,true);','')
    packed=base64.b64encode(gzip.compress(raw,compresslevel=9,mtime=0)).decode()
    chunks=',\n'.join("    '"+packed[i:i+2048]+"'" for i in range(0,len(packed),2048))
    def lib(name,license):
        return '/*\n'+license+'\n*/\n'+text('vendor/'+name)+'\n'
    pako=lib('pako_inflate.min.js',text('vendor/pako-LICENSE.txt')+text('vendor/zlib-LICENSE.txt'))
    hasher=lib('sha256.min.js',text('vendor/sha256-LICENSE.txt'))
    packed_source=text('packed.js').replace('__PAKO__',pako).replace('__PAYLOAD__',chunks)
    picker_source=text('picker.js').replace('__HASHER__',hasher).replace('__CHECKSUM__',hashlib.sha256(raw).hexdigest())
    for mode,source in [('iPhone',packed_source),('Backup',picker_source)]:
        name='知径测试版' if mode=='iPhone' else '知径备用启动'
        app=(shell+source+text('runtime.js')).replace('__BUILD__',BUILD)
        metadata={'name':name,'always_run_in_app':True,'icon':{'color':'deep-blue','glyph':'book'},'script':app,'share_sheet_inputs':[]}
        body=json.dumps(metadata,ensure_ascii=False,indent=2).encode()
        (dir/(mode+'.js')).write_text(app)
        (dir/(mode+'.scriptable')).write_bytes(body)
        path=dir/f'Zhijing-{mode}-{BUILD}.zip'
        with zipfile.ZipFile(path,'w',zipfile.ZIP_DEFLATED) as z:
            def put(key,data):
                z.writestr(zipfile.ZipInfo(key,(2026,12,18,11,6,0)),data,compress_type=zipfile.ZIP_DEFLATED)
            put(name+'.scriptable',body)
            if mode=='Backup':
                put('知径页面.html',raw)
                put('仅在无法导入时使用/知径备用启动.js',app.encode())
        print(mode,len(body),path.stat().st_size)
if __name__=='__main__': target(Path(sys.argv[1]))
