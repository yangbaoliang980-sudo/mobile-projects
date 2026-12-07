import concurrent.futures as cf,os,json,hashlib,base64,re,shutil,zipfile,urllib.request,sys,time
from pathlib import Path
ROOT=Path(r'D:\YanlingAndroid')
WORK=Path(r'C:\Yanling-Android-20261205')
CACHE=WORK/'downloads'
TOOLS=WORK/'tools'
CACHE.mkdir(parents=True,exist_ok=True)
TOOLS.mkdir(exist_ok=True)
def getjson(p):return json.loads(p.read_text('utf-8-sig'))
manifest={r['id']:r for r in getjson(ROOT/'tool-installation.json')}
meta=getjson(ROOT/'unity-release-metadata.json')
def modules(v):
    if isinstance(v,dict):
        if 'id' in v and 'integrity' in v:yield v
        for a in v.values():yield from modules(a)
    elif isinstance(v,list):
        for a in v:yield from modules(a)
manifest.update({x['id']:x for x in modules(meta) if x['id']=='android-ndk-r27c'})
cmake=getjson(ROOT/'cmake-installation.json')
manifest['cmake']=dict(url=cmake['url'],integrity='sha384-'+base64.b64encode(bytes.fromhex(cmake['sha384'])).decode())
# Derive the expected folder from the original SDK build pin.
names=['android-sdk-platform-tools-37.0.1','android-open-jdk-17.0.18+8','android-sdk-build-tools-36.0.0','android-sdk-platforms-36','android-ndk-r27c','cmake']
chunk=16*1024*1024
def headers(url):
    with urllib.request.urlopen(urllib.request.Request(url,headers={'Range':'bytes=0-0','Accept-Encoding':'identity'}),timeout=30) as r:
        val=r.headers.get('Content-Range')
        if r.status==206 and val:return int(val.split('/')[-1]),True
        length=int(r.headers.get('Content-Length','0'))
        if length and r.status==200:return length,False
        raise RuntimeError('Official download returned an unexpected size')
def path_for(name):
    prop=manifest[name]
    url=prop['url']
    cache=CACHE/url.rsplit('/',1)[1]
    algorithm,expected=prop['integrity'].split('-',1)
    def matches(p):
        if not p.exists():return False
        with p.open('rb') as f:actual=base64.b64encode(hashlib.file_digest(f,algorithm).digest()).decode()
        return actual==expected
    if matches(cache):return cache
    known=ROOT/'downloads'/cache.name
    if matches(known):return known
    total,sliced=headers(url)
    print(name,'official artifact bytes',total,'range',sliced,flush=True)
    intermediate=cache.with_suffix('.download')
    if sliced:
        parts=CACHE/(name+'-parts')
        parts.mkdir(exist_ok=True)
        def pull(i):
            start=i*chunk; end=min(total,start+chunk)-1
            size=end-start+1
            p=parts/str(i)
            if p.exists() and p.stat().st_size==size:return p
            for trial in range(3):
                try:
                    req=urllib.request.Request(url,headers={'Range':f'bytes={start}-{end}','Accept-Encoding':'identity'})
                    with urllib.request.urlopen(req,timeout=50) as src,p.open('wb') as dst:
                        if src.status!=206 or src.headers.get('Content-Range')!=f'bytes {start}-{end}/{total}':
                            raise RuntimeError('Wrong official download range')
                        shutil.copyfileobj(src,dst,1024*1024)
                    if p.stat().st_size!=size:raise RuntimeError('Partial download')
                    return p
                except (OSError,RuntimeError):
                    if trial==2:raise
        with cf.ThreadPoolExecutor(6) as pool:
            results=list(pool.map(pull,range((total+chunk-1)//chunk)))
        with intermediate.open('wb') as f:
            for p in results:
                with p.open('rb') as inp:shutil.copyfileobj(inp,f,1024*1024)
    else:
        with urllib.request.urlopen(url,timeout=55) as src,intermediate.open('wb') as dst:shutil.copyfileobj(src,dst,1024*1024)
    if not matches(intermediate):raise RuntimeError('Pinned original digest mismatch for '+name)
    intermediate.replace(cache)
    return cache
def restore(name):
    source=path_for(name)
    tmp=WORK/'extract'/name
    tmp.mkdir(exist_ok=True,parents=True)
    with zipfile.ZipFile(source) as z:
        for e in z.infolist():
            if not (tmp/e.filename).resolve().is_relative_to(tmp.resolve()):raise RuntimeError('Invalid SDK member')
        z.extractall(tmp)
    def copy(src,dest):
        dest.parent.mkdir(parents=True,exist_ok=True)
        shutil.copytree(src,dest,dirs_exist_ok=True)
    if name.startswith('android-sdk-platform-tools'):
        copy(tmp/'platform-tools',TOOLS/'sdk/platform-tools')
    elif name.startswith('android-open-jdk'):
        base=next(p.parent.parent for p in tmp.rglob('java.exe') if p.parent.name=='bin')
        copy(base,TOOLS/'jdk')
    elif name.startswith('android-sdk-build-tools'):
        base=next(p.parent for p in tmp.rglob('aapt2.exe'))
        copy(base,TOOLS/'sdk/build-tools/36.0.0')
    elif name.startswith('android-sdk-platforms'):
        base=next(p.parent for p in tmp.rglob('android.jar'))
        copy(base,TOOLS/'sdk/platforms/android-36')
    elif name.startswith('android-sdk-command-line-tools'):
        base=next(p.parent.parent for p in tmp.rglob('sdkmanager.bat'))
        copy(base,TOOLS/'sdk/cmdline-tools/latest')
    elif name=='android-ndk-r27c':
        base=next(p.parent for p in tmp.rglob('source.properties') if (p.parent/'ndk-build.cmd').exists())
        copy(base,TOOLS/'android-ndk-r27c')
    elif name=='cmake':
        base=next(p.parent.parent for p in tmp.rglob('cmake.exe') if p.parent.name=='bin')
        copy(base,TOOLS/'sdk/cmake/3.22.1')
    print('Completed',name,flush=True)
choice=sys.argv[1:] or names
with cf.ThreadPoolExecutor(3) as pool:
    failures=[]
    for future,name in [(pool.submit(restore,n),n) for n in choice]:
        try:future.result()
        except Exception as e:
            failures.append(name)
            print('FAILED',name,type(e).__name__,str(e),flush=True)
if failures:raise SystemExit(1)
