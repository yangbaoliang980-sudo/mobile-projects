"""Update only the isolated mobile workspace from the audited release."""
import hashlib,json,shutil
from pathlib import Path
ROOT=Path(__file__).resolve().parent.parent
SOURCE=Path(r'D:\拓展使用\言灵旅团-学习成长体验版')
WORK=ROOT/'android/migration-20261116';UP=WORK/'upstream-backend'
audit=json.loads((WORK/'audit.json').read_text(encoding='utf8'))
manifest=json.loads((UP/'backend-manifest.json').read_text(encoding='utf8'))
backup=WORK/'previous-mobile-sources'
def save(path,relative):
    target=backup/relative
    if path.exists() and not target.exists():target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(path,target)
for name in set(audit['upstream_changed']+audit['mobile_patches']+['backend-baseline-manifest.json']):save(ROOT/name,Path(name))
old=(ROOT/'study_adventure.py').read_text(encoding='utf-8-sig')
new=(UP/'study_adventure.py').read_text(encoding='utf-8-sig')
def section(text,start,end):return text[text.index(start):text.index(end,text.index(start))]
new=new.replace(section(new,'def handle(app,b):','\n# Keep unreadable'),section(old,'def handle(app,b):','\n# Keep unreadable'))
marker='        def native(operation,**values):\n'
embedded=section(old,marker,'            python,packages,error=native_runtime(collection_only=True)')
assert new.count(marker)==1;new=new.replace(marker,embedded,1)
replacements={
 "            if cmd:args['command']=cmd\n":"            if cmd:args['command']=cmd\n            embedded=getattr(app,'embedded_workers',None)\n            if embedded is not None:return embedded.battle(args)\n",
 "if op in ('close','settle') and getattr(app,'native_worker',None) is not None:":"if op in ('close','settle') and (getattr(app,'native_worker',None) is not None or getattr(app,'embedded_workers',None) is not None):",
 "stages=stage_views() if op in ('status','settle') else app.campaign.status()['stages']":"stages=stage_views() if op in ('status','settle') else (None if b.get('unity_view') is True and op in ('rate','swipe','recover','front','back','undoBack','undoReview') else app.campaign.status()['stages'])",
 "result=native('accountSync')":"result=native('accountSync',direction=b.get('direction'),confirmation=b.get('confirmation'))",
 "            if result['state']=='full':\n":"            if result['state']=='full':\n                if getattr(app,'embedded_workers',None) is not None:return result\n",
 "scope=native('info')['scope']":"scope=native('identity' if getattr(app,'embedded_workers',None) is not None else 'info')['scope']"}
for before,after in replacements.items():
    assert new.count(before)==1,before
    new=new.replace(before,after,1)
for name in manifest['files']:
    source=UP/name
    if not source.is_file() or name in audit['mobile_patches']:continue
    target=ROOT/name
    if not target.exists() or target.read_bytes()!=source.read_bytes():
        target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(source,target)
(ROOT/'study_adventure.py').write_text(new,encoding='utf8')
shutil.copy2(UP/'backend-manifest.json',ROOT/'backend-baseline-manifest.json')
changed=[]
assets=SOURCE/'UnityProject/Assets';mobile=ROOT/'UnityProject/Assets'
def digest(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        while data:=f.read(1024*1024):h.update(data)
    return h.digest()
for source in assets.rglob('*'):
    if not source.is_file():continue
    relative=source.relative_to(assets)
    if 'Newtonsoft.Json.dll' in source.name:continue # Preserve Android AOT package.
    target=mobile/relative
    if target.exists() and source.stat().st_size==target.stat().st_size and digest(source)==digest(target):continue
    if source.suffix in ('.cs','.meta','.json','.asset'):save(target,Path('UnityProject/Assets')/relative)
    target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(source,target);changed.append(str(relative))
only_mobile=[str(p.relative_to(mobile)) for p in mobile.rglob('*.cs') if not (assets/p.relative_to(mobile)).exists()]
packages=ROOT/'UnityProject/Packages/manifest.json';save(packages,Path('UnityProject/Packages/manifest.json'))
value=json.loads((SOURCE/'UnityProject/Packages/manifest.json').read_text(encoding='utf8'))
value['dependencies'].update({'com.unity.modules.androidjni':'1.0.0','com.unity.nuget.newtonsoft-json':'3.2.1'})
packages.write_text(json.dumps(value,indent=2),encoding='utf8')
result={'updated_unity_assets':len(changed),'only_mobile_scripts':only_mobile,'preserved_mobile_patches':audit['mobile_patches'],'baseline':'20261116-022951'}
(WORK/'merge.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
print(json.dumps(result,ensure_ascii=False))
