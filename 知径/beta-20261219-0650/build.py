"""Build a direct full card and an independent small Scriptable entry."""
import sys,json,hashlib,zipfile,importlib.util,tempfile
from pathlib import Path
HERE=Path(__file__).resolve().parent
BASE=HERE.parent
SHARED=BASE/'beta-20261219-0612/shared'
VERSION='20261219-0650'
MAIN='知径启动版'
LOCAL='知径本机直开'

def text(n):
    return (HERE/n).read_text()

def build(out):
    out.mkdir(parents=True,exist_ok=True)
    spec=importlib.util.spec_from_file_location('previous',BASE/'beta-20261219-0634/build.py')
    old=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(old)
    old.VERSION=VERSION
    old.NAME=MAIN
    with tempfile.TemporaryDirectory() as td:
        work=Path(td)
        old.generate(work)
        (out/'ios.html').write_bytes((work/'ios.html').read_bytes())
        app=json.loads((work/(MAIN+'.scriptable')).read_bytes())
        with zipfile.ZipFile(work/('Zhijing-iPhone-'+VERSION+'.zip')) as z:
            worker=z.read('可选资源/压缩包组件.txt')
    s=app['script']
    protocol=(SHARED/'peer.js').read_text().replace('  /* FILE_TRANSPORT */',(SHARED/'file.js').read_text())
    s=s[:s.index('/* One foreground session.')]+protocol+s[s.index('  loaded=globalThis;'):]
    s=s.replace("const docs=before.book.documents;\n  let report;", "if(pair.relay)throw Error('本机菜单支持 ZJM1 直连。跨网请用离线加密包，或从完整版使用中转。');\n  const docs=before.book.documents;\n  let report;")
    native=s[:s.index('function digest(text)')]
    # The small card has no HTML payload, web bridge, or FileManager use at startup.
    local=native[:native.index('async function pick(')]+native[native.index('// Keep all web-only globals local'):]
    local=local.replace("await dispatch({method:'peer.load',params:{}})","JSON.parse(read('peers.json')||'{}')").replace("await dispatch({method:'peer.save',params:{value}});","write('peers.json',JSON.stringify(value));")
    menu=text('offline.js')+'\n'+s[s.index('// Keep the first screen independent'):s.index('async function launch(){')]
    def menuFor(full):
        rows=menu.splitlines()
        idx=next(i for i,r in enumerate(rows) if r.startswith("  ['安卓风格界面'"))
        rows[idx:idx+1]=["  ['离线加密包','导出或预览合并安卓加密包','lock.doc',offlineSync],"]+([rows[idx]] if full else [])
        return '\n'.join(rows)+'\n'
    local+=menuFor(False)+'\nawait run();\nScript.complete();\n'
    assert 'new WebView' not in local and 'dispatch(' not in local
    launch=text('launch.js')
    policy=(out/'ios.html').read_text().split('Content-Security-Policy" content="',1)[1].split('"',1)[0]
    splash=text('start.html').replace('__POLICY__',policy)
    launch=launch.replace('__SPLASH__',json.dumps(splash,ensure_ascii=False)).replace('__FAIL__',json.dumps(splash.replace('正在打开本机笔记…','请点左上角的叉进入本机菜单。').replace('如果页面没有继续打开，点左上角的叉即可进入本机菜单。','可以直接查看、备份或追加笔记。'),ensure_ascii=False))
    full=s[:s.index('async function openPage()')]+menuFor(True)+launch
    (out/'direct.js').write_text(full)
    artifacts=[]
    for name,body in [(MAIN,full),(LOCAL,local)]:
        f=out/(name+'.scriptable')
        f.write_text(json.dumps(dict(app,name=name,script=body),ensure_ascii=False))
        artifacts.append(f)
    for tag,items in [('Local',[('Zhijing.scriptable',artifacts[1].read_bytes())]),('iPhone',[(artifacts[0].name,artifacts[0].read_bytes()),('备用/'+artifacts[1].name,artifacts[1].read_bytes()),('可选资源/压缩包组件.txt',worker)])]:
        f=out/('Zhijing-'+tag+'-'+VERSION+'.zip')
        with zipfile.ZipFile(f,'w') as z:
            for key,value in items:
                z.writestr(zipfile.ZipInfo(key,(2026,12,19,6,50,0)),value,compress_type=zipfile.ZIP_DEFLATED)
        artifacts.append(f)
    (out/'SHA256SUMS').write_text(''.join(hashlib.sha256(f.read_bytes()).hexdigest()+'  '+f.name+'\n' for f in artifacts))

if __name__=='__main__':build(Path(sys.argv[1]).resolve())
