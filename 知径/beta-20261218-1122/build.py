import zipfile, json, re, hashlib, sys
from pathlib import Path
here=Path(__file__).resolve().parent
prev=here.parent/'beta-20261218-1106'
base=here.parent/'beta-20261218-0451'
vendor=here.parent/'Windows/src'
ver='20261218-1122'
def src(name):
    return (here/'src'/name).read_text()
def build(dest):
    dest.mkdir(parents=True,exist_ok=True)
    with zipfile.ZipFile(prev/'Zhijing-Backup-20261218-1106.zip') as z:
        html=z.read('知径页面.html').decode()
    html=html.replace('20261218-1106',ver).replace('<body>','<body>'+src('progress.html'),1)
    # Keep the original archive worker in the app. It is only needed when importing a ZIP or 7z file.
    m=re.search(r'window.ZHIJING_ARCHIVE_SOURCE=("(?:[^"\\]|\\.)*");',html)
    assert m
    worker=json.loads(m[1])
    html=html[:m.start()]+"window.ZHIJING_ARCHIVE_SOURCE='';"+html[m.end():]
    for needle in ['const result=await root.ZhijingArchive.extract(bytes,name,']:
        assert html.count(needle)==1
        html=html.replace(needle,"if(!root.ZHIJING_ARCHIVE_SOURCE)root.ZHIJING_ARCHIVE_SOURCE=await Native.request('archive.worker');"+needle)
    html=html.replace("case 'sync.join': case 'peer.load':","case 'archive.worker': case 'sync.join': case 'peer.load':")
    scripts=re.findall(r'<script>(.*?)</script>',html,re.S)
    helpers=[(vendor/'sync/protocol.js').read_text()]
    for marker in ['else root.ZhijingImports=api;','\nfunction searchDocuments(documents,options)','function insertBranch(']:
        helpers.append(next(s for s in scripts if marker in s and 'window.ZHIJING_WORKER_SOURCE' not in s))
    helpers.append((base/'shared/peer.js').read_text())
    engine=src('engine.js').replace('__NACL__',(vendor/'vendor/tweetnacl-1.0.3.js').read_text()).replace('__HELPERS__','\n'.join(helpers))
    shell=(base/'ios/shell.js').read_text()
    shell='let fm,home;\n'+shell[shell.index('function read(name)'):shell.index('async function runPage(html)')]
    shell=shell.replace("case 'library.read':","case 'archive.worker': return await archiveWorker();\n    case 'library.read':")
    lib=prev/'src/vendor'
    sha='/*\n'+(lib/'sha256-LICENSE.txt').read_text()+'\n*/\n'+(lib/'sha256.min.js').read_text()
    picker=(prev/'src/picker.js').read_text().replace('__HASHER__',sha).replace('__CHECKSUM__',hashlib.sha256(html.encode()).hexdigest()).replace('首次启动知径','首次打开完整版')
    archive=picker[picker.index('async function readPage'):].replace('readPage()','archiveWorker()').replace('zhijing-ui-','zhijing-worker-').replace('知径页面.html','压缩包组件.txt').replace('首次打开完整版','首次导入 ZIP 或 7z').replace('return null;', "throw Error('已取消解压。');").replace(hashlib.sha256(html.encode()).hexdigest(),hashlib.sha256(worker.encode()).hexdigest())
    script='\n'.join([src('menu.js'),shell,engine,picker,archive,src('full.js'),'await main();\nScript.complete();\n']).replace('__BUILD__',ver)
    (dest/'direct.js').write_text(script)
    (dest/'ios.html').write_text(html)
    package=json.dumps({'name':'知径直开','icon':{'color':'deep-blue','glyph':'book'},'script':script,'always_run_in_app':True,'share_sheet_inputs':[]},ensure_ascii=False)
    (dest/'知径直开.scriptable').write_text(package)
    with zipfile.ZipFile(dest/('Zhijing-Direct-'+ver+'.zip'),'w') as z:
        for name,data in [('知径直开.scriptable',package),('可选资源/知径页面.html',html),('可选资源/压缩包组件.txt',worker),('可选资源/仅供手动导入/知径直开.js',script)]:
            z.writestr(zipfile.ZipInfo(name,(2026,12,18,11,22,0)),data.encode(),compress_type=zipfile.ZIP_DEFLATED)
if __name__=='__main__':build(Path(sys.argv[1]))
