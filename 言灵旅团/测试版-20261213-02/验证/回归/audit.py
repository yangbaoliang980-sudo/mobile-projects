import pathlib,re,hashlib,zipfile,json,sys,subprocess
P=pathlib.Path
for f in P('.').rglob('*.md'):
 for link in re.findall(r'\]\(([^)]+)\)',f.read_text()):
  if not link.startswith(('https','http','#')):
   assert (f.parent/link.split('?')[0]).exists(),(f,link)
print('local links OK')
for root in map(P,sys.argv[1:]):
 d=json.loads((root/'Player/Backend/backend-manifest.json').read_bytes())
 print(root.name,d['backend_version'],len(d['files']))
 assert all(hashlib.sha256((root/'Player/Backend'/n).read_bytes()).hexdigest()==h for n,h in d['files'].items())
 print(json.loads((root/'unity-build.json').read_bytes())['content_revision'])
for pkg in (P('../测试版-20261213-01'),P('.')):
 f=next(pkg.glob('*.zip'))
 print(f,f.stat().st_size,hashlib.sha256(f.read_bytes()).hexdigest())
 with zipfile.ZipFile(f) as z:
  assert z.testzip()==None
  for n in z.namelist():
   assert (pkg/n).read_bytes()==z.read(n),n
  print('verified source to archive',len(z.namelist()))
print('OK')

if len(sys.argv)!=4:
 raise SystemExit("Pass the original, 01 and 20261213-02 installation directories")
final=P(sys.argv[3])
dll=final/'Player/Brigade_Data/Managed/Assembly-CSharp.dll'
assert hashlib.sha256(dll.read_bytes()).hexdigest()=='bc1d30767da27b318557d4b87cc48f3d75ef3057cb6a4186b20ccb97c1c848a4'
parts=list(P('Windows/patch').rglob('*.py'))
assert len(parts)==19
for part in parts:
 assert part.read_bytes()==(final/'Player/Backend'/part.relative_to('Windows/patch')).read_bytes(),part
for pkg in (P('../测试版-20261213-01'),P('.')):
 digest,base=(pkg/'SHA256SUMS.txt').read_text().split()
 assert hashlib.sha256((pkg/base).read_bytes()).hexdigest()==digest
print('Delivery: DLL, 19 modules, 01+20261213-02 checksums OK')
old=P('../测试版-20261213-01')
manifest=json.loads((final/'Player/Backend/backend-manifest.json').read_bytes())
assert manifest['channel']=='test' and manifest['isolated_candidate']
assert manifest['release']=='20261213-02' and manifest['test_base']=='20261202-230324'
assert len(manifest['files'])==695
assert manifest['backend_version']==hashlib.sha256(json.dumps(manifest['files'],sort_keys=True).encode()).hexdigest()
for p in map(P,sys.argv[1:]):
 assert json.loads((p/'unity-build.json').read_bytes())['content_revision']=='d31d9dd5c33159ca'
before=json.loads((P(sys.argv[2])/'Player/Backend/backend-manifest.json').read_bytes())['files']
print('Changed backend modules in 02 relative to 01')
count=0
for name,digest in manifest['files'].items():
 if before[name]!=digest:
  count+=1
  print(name,digest)
assert count==9
with zipfile.ZipFile(next(P('.').glob('*.zip'))) as z:
 assert len(z.namelist())==len(set(z.namelist()))
 assert set(z.namelist())=={p.as_posix() for p in P('Windows').rglob('*') if p.is_file()}
assert P('Codex自动试玩提示词.md').read_text().startswith((old/'Codex自动试玩提示词.md').read_text().rstrip())
print('Full test channel, inherited prompt, manifest digest, content revision and ZIP file list verified')
