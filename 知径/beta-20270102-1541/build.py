import compat
import article
import treepatch
import htmlpatch
import portable,upgrade as editpatch
"""Build a direct full card and an independent small Scriptable entry."""
import compose
import sys,json,hashlib,zipfile,importlib.util,tempfile
from pathlib import Path
HERE=Path(__file__).resolve().parent
BASE=HERE.parent
SHARED=HERE/'shared'
SOURCE=BASE/'beta-20261219-0612'
PREVIOUS=BASE/'beta-20261219-0650'
VERSION='20270102-1541'
MAIN='知径融阅版'
LOCAL='知径融阅备用'

def text(n):
    return ((HERE/n) if (HERE/n).is_file() else (PREVIOUS/n)).read_text()

def relayPage():
    vendor=BASE/'Windows/src/vendor'
    scripts=[(vendor/'tweetnacl-1.0.3.js').read_text(),(BASE/'Windows/src/sync/protocol.js').read_text(),
        (SOURCE/'vendor/paho-mqtt-min.js').read_text().replace('t.localStorage||function()', 'null||function()'),
        (HERE/'shared/relay.js').read_text()]
    policy="default-src 'none'; script-src 'unsafe-inline'; connect-src wss://broker.emqx.io:8084/mqtt wss://public.cloud.shiftr.io; base-uri 'none'; form-action 'none'"
    html=f'<meta http-equiv="Content-Security-Policy" content="{policy}">'
    return html+''.join('<script>'+js+'</script>' for js in scripts)

def android(out,old,cache,web_only):
    spec=importlib.util.spec_from_file_location('android_base',BASE/'beta-20261218-0451/build.py')
    a=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(a)
    a.BUILD=VERSION
    a.VERSION='测试版-'+VERSION
    a.CODE=11113
    a.HERE=SOURCE
    a.text=lambda name:(BASE/'beta-20261218-0451'/name).read_text()
    original=a.page
    a.page=lambda html,apple:original(html,True) if apple else old.base.upgrade(original(html,False))
    with tempfile.TemporaryDirectory() as tmp:
        folder=Path(tmp)
        a.build(folder,cache,web_only)
        for name in ['android.html']+([] if web_only else ['unsigned.apk']):
            (out/name).write_bytes((folder/name).read_bytes())

def build(out,cache,web_only):
    out.mkdir(parents=True,exist_ok=True)
    spec=importlib.util.spec_from_file_location('previous',BASE/'beta-20261219-0634/build.py')
    old=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(old)
    old.VERSION=VERSION
    old.NAME=MAIN
    old.base.text=lambda n:((HERE/n) if (HERE/n).is_file() else (SOURCE/n)).read_text()
    upgrade=old.base.upgrade
    def page(html):
        html=old.base.swap(upgrade(html),'connect-src wss://broker.emqx.io:8084/mqtt;', 'connect-src wss://broker.emqx.io:8084/mqtt wss://public.cloud.shiftr.io;')
        if 'window.readZhijingCode=async' in html:
            vendor=BASE/'Windows/src/vendor'
            qr=(vendor/'qrcode-generator-2.0.4.js').read_text()
            license=(vendor/'qrcode-generator-LICENSE.txt').read_text()
            html=old.base.swap(html,'window.readZhijingCode=async','/*'+license+'*/\n'+qr+'\n;window.readZhijingCode=async')
        # Both apps use the same navigation, including while the keyboard is up.
        source=BASE/'beta-20261219-0555/src'
        css=(source/'portrait.css').read_text()
        layout=(source/'portrait.js').read_text()
        if 'window.readZhijingCode=async' not in html:
            html=old.base.swap(html,'</head>','<style>'+css+'</style></head>')
            html=old.base.swap(html,'</body>','<script>'+layout+'</script></body>')
        mobile='(max-width:760px) and (orientation:portrait)'
        html=old.base.swap(html,css,css.replace(mobile,'(max-width:760px)'))
        html=old.base.swap(html,layout,layout.replace(mobile,'(max-width:760px)').replace('const edge=layout.matches','const edge=!!window.ZJScriptable&&layout.matches'))
        return compat.apply(article.add(treepatch.add(htmlpatch.add(editpatch.upgrade(portable.patch(compose.page(html)))))))
    old.base.upgrade=page
    with tempfile.TemporaryDirectory() as td:
        work=Path(td)
        old.generate(work)
        (out/'ios.html').write_bytes((work/'ios.html').read_bytes())
        app=json.loads((work/(MAIN+'.scriptable')).read_bytes())
        with zipfile.ZipFile(work/('Zhijing-iPhone-'+VERSION+'.zip')) as z:
            worker=z.read('可选资源/压缩包组件.txt')
    android(out,old,cache,web_only)
    s=app['script']
    protocol=(SHARED/'peer.js').read_text().replace('  /* FILE_TRANSPORT */',(SOURCE/'shared/file.js').read_text())
    s=s[:s.index('/* One foreground session.')]+protocol+s[s.index('  loaded=globalThis;'):]
    s=s.replace("在安卓创建配对码，粘贴整段 ZJM1 配对码。两端将共享全部笔记，开始后请立即在安卓端允许。","粘贴 ZJR1 加密中转码或 ZJM1 同一 Wi-Fi 直连码。两端将共享全部笔记，开始后请在出码手机上允许。").replace("ZJM1@…","ZJR1@… 或 ZJM1@…")
    s=s.replace("输入安卓配对码，双向同步","ZJR1 加密中转或 ZJM1 直连")
    s=old.base.swap(s,"  await core.join(pair,api,packet=>exchange", "  if(pair.relay){if(!await relayJoin(pair,api))return;}\n  else await core.join(pair,api,packet=>exchange")
    relay=text('relay-client.js').replace('__TRANSPORT__',json.dumps(relayPage()))
    s=old.base.swap(s,"async function syncNow()",relay+"\nasync function syncNow()")
    s=s.replace('copy.updatedAt=doc.updatedAt;var attached=', 'copy.updatedAt=doc.updatedAt;if(Number.isFinite(doc.createdAt)&&doc.createdAt>0)copy.createdAt=doc.createdAt;var attached=')
    s=s.replace('name,content,demo:false,updatedAt:Date.now()', 'name,content,demo:false,createdAt:Date.now(),updatedAt:Date.now()')
    native=s[:s.index('function digest(text)')]
    # The small card has no web UI, relay or FileManager use at startup.
    local=native[:native.index('async function pick(')]+native[native.index('// Keep all web-only globals local'):]
    local=local.replace("await dispatch({method:'peer.load',params:{}})","JSON.parse(read('peers.json')||'{}')").replace("await dispatch({method:'peer.save',params:{value}});","write('peers.json',JSON.stringify(value));")
    menu=text('offline.js')+'\n'+s[s.index('// Keep the first screen independent'):s.index('async function launch(){')]
    menu=compose.menu(menu,(out/'ios.html').read_text())
    def menuFor(full):
        rows=menu.splitlines()
        idx=next(i for i,r in enumerate(rows) if r.startswith("  ['安卓风格界面'"))
        rows[idx:idx+1]=["  ['离线加密包','导出或预览合并安卓加密包','lock.doc',offlineSync],"]+([rows[idx]] if full else [])
        return '\n'.join(rows)+'\n'
    local+=menuFor(False)+"\ntry{if(await jot(true))await run();}catch(e){await note('知径 · 操作未完成',String(e.message||e));await run();}\nScript.complete();\n"
    assert local.count('new WebView')==1 and 'dispatch(' not in local
    launch=text('launch.js')
    policy=(out/'ios.html').read_text().split('Content-Security-Policy" content="',1)[1].split('"',1)[0]
    splash=text('start.html').replace('__POLICY__',policy)
    launch=launch.replace('__SPLASH__',json.dumps(splash,ensure_ascii=False)).replace('__FAIL__',json.dumps(splash.replace('正在打开本机笔记…','请点左上角的叉进入本机菜单。').replace('如果页面没有继续打开，点左上角的叉即可进入本机菜单。','可以直接查看、备份或追加笔记。'),ensure_ascii=False))
    full=s[:s.index('async function openPage()')]+menuFor(True)+launch
    # Read both local files on the initial bridge turn. Never copy peer history
    # into a note, an undo snapshot or an exported backup.
    full=old.base.swap(full,"      return lastRead;",'''      let peers;
      try{peers=JSON.parse(read('peers.json')||'{}');}catch(_){peers=null;}
      return {notes:lastRead,peers};''')
    full=old.base.swap(full,'return url===origin||', "return url==='wss://public.cloud.shiftr.io/'||url==='wss://broker.emqx.io:8084/mqtt'||url===origin||")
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
                z.writestr(zipfile.ZipInfo(key,(2026,12,30,10,1,0)),value,compress_type=zipfile.ZIP_DEFLATED)
        artifacts.append(f)
    (out/'SHA256SUMS').write_text(''.join(hashlib.sha256(f.read_bytes()).hexdigest()+'  '+f.name+'\n' for f in artifacts))

if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser()
    p.add_argument('out',type=Path)
    p.add_argument('--cache',type=Path,default=Path.home()/'.cache/zhijing-build')
    p.add_argument('--web-only',action='store_true')
    args=p.parse_args()
    build(args.out.resolve(),args.cache.resolve(),args.web_only)
