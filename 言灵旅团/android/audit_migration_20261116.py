import ast,hashlib,json,shutil,re
from pathlib import Path

SOURCE=Path(r'D:\拓展使用\言灵旅团-学习成长体验版')
MOBILE=Path(r'D:\拓展使用\言灵旅团-iOS工作区')
RELEASE=Path(r'C:\Users\ybl\AppData\Local\YanlingBrigade\UnityReleases\20261116-022951')
OUT=MOBILE/'android/migration-20261116'
OUT.mkdir(exist_ok=True)
manifest=json.loads((RELEASE/'Backend/backend-manifest.json').read_text(encoding='utf8'))
assert Path(json.loads((SOURCE/'unity-build.json').read_text(encoding='utf8'))['player']).parent.name=='20261116-022951'
old=json.loads((MOBILE/'backend-baseline-manifest.json').read_text(encoding='utf8'))['files']
report={'baseline':'20261116-022951','files':len(manifest['files']),'bytes':0,'upstream_changed':[],'mobile_patches':[],
        'working_source_differs':[],'unity_changed':[],'unity_added':[],'external_imports':{},'system_boundaries':{},'syntax_errors':[]}
for name,digest in manifest['files'].items():
    origin=RELEASE/'Backend'/name
    assert origin.resolve().is_relative_to((RELEASE/'Backend').resolve())
    data=origin.read_bytes();report['bytes']+=len(data)
    assert hashlib.sha256(data).hexdigest()==digest,'Invalid release file '+name
    if old.get(name)!=digest:report['upstream_changed'].append(name)
    local=MOBILE/name
    if local.exists() and old.get(name) and hashlib.sha256(local.read_bytes()).hexdigest()!=old[name]:
        report['mobile_patches'].append(name)
    working=SOURCE/name
    if working.exists() and hashlib.sha256(working.read_bytes()).hexdigest()!=digest:report['working_source_differs'].append(name)
    if origin.suffix in ('.py','.json','.jsonl','.tsv','.csv','.sql','.txt','.html','.css'):
        dest=OUT/'upstream-backend'/name;dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(data)
    if origin.suffix=='.py':
        text=data.decode('utf-8-sig')
        try:tree=ast.parse(text)
        except SyntaxError as error:
            report['syntax_errors'].append({'file':name,'line':error.lineno,'message':error.msg});continue
        imports=set()
        for node in ast.walk(tree):
            if isinstance(node,ast.Import):imports.update(x.name.split('.')[0] for x in node.names)
            if isinstance(node,ast.ImportFrom) and node.module:imports.add(node.module.split('.')[0])
        report['external_imports'][name]=sorted(imports)
        hits=[line.strip() for line in text.splitlines() if re.search(r'subprocess\.|Popen\(|winreg|ctypes\.|127\.0\.0\.1|localhost|os\.startfile|os\.system|socket\.|requests\.|http[s]?://',line)]
        if hits:report['system_boundaries'][name]=hits
for file in (SOURCE/'UnityProject/Assets').rglob('*.cs'):
    relative=file.relative_to(SOURCE/'UnityProject');target=MOBILE/'UnityProject'/relative
    if not target.exists():report['unity_added'].append(str(relative))
    elif file.read_bytes()!=target.read_bytes():report['unity_changed'].append(str(relative))
(OUT/'upstream-backend/backend-manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf8')
(OUT/'audit.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
print(json.dumps({k:v for k,v in report.items() if k not in ('external_imports','system_boundaries')},ensure_ascii=False,indent=2))
