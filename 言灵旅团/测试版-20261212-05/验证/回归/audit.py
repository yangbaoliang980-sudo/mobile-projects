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
for pkg in (P('../测试版-20261212-04'),P('.')):
 f=next(pkg.glob('*.zip'))
 print(f,f.stat().st_size,hashlib.sha256(f.read_bytes()).hexdigest())
 with zipfile.ZipFile(f) as z:
  assert z.testzip()==None
  for n in z.namelist():
   assert (pkg/n).read_bytes()==z.read(n),n
  print('verified source to archive',len(z.namelist()))
print('OK')

if len(sys.argv)!=4:
 raise SystemExit("Pass the original, 04 and 05 installation directories")
final=P(sys.argv[3])
dll=final/'Player/Brigade_Data/Managed/Assembly-CSharp.dll'
assert hashlib.sha256(dll.read_bytes()).hexdigest()=='8457c67ff49168a4364bb32ff121231c6065b0fbdcae4804f817b0b3923fab33'
parts=list(P('Windows/patch').rglob('*.py'))
assert len(parts)==12
for part in parts:
 assert part.read_bytes()==(final/'Player/Backend'/part.relative_to('Windows/patch')).read_bytes(),part
for pkg in (P('../测试版-20261212-04'),P('.')):
 digest,base=(pkg/'SHA256SUMS.txt').read_text().split()
 assert hashlib.sha256((pkg/base).read_bytes()).hexdigest()==digest
print('Delivery: DLL, 12 modules, 04+05 checksums OK')
