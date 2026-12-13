import zipfile,pathlib,io,hashlib,struct,json,sys
path=pathlib.Path(sys.argv[1])
target=pathlib.Path(sys.argv[2])
with zipfile.ZipFile(path) as z,path.open('rb') as raw:
 assert not z.testzip()
 assert len(z.infolist())==len(set(z.namelist()))==2713
 for i in z.infolist():
    if i.compress_type==0:
        raw.seek(i.header_offset+26)
        n,b=struct.unpack('<HH',raw.read(4))
        assert (raw.tell()+n+b)%(16384 if i.filename.endswith('.so') else 4)==0
 print('Zip CRC/16KiB OK',flush=True)
 q=zipfile.ZipFile(io.BytesIO(z.read('assets/game-probe.zip')))
 m=json.loads(q.read('mobile-probe-manifest.json'))
 assert len(m)==1107
 for e in m:
    name=e['path']
    data=q.read(name)
    assert hashlib.sha256(data).hexdigest()==e['sha256']
    d=target/name
    assert d.resolve().is_relative_to(target.resolve())
    d.parent.mkdir(exist_ok=True,parents=True)
    d.write_bytes(data)
 print('manifest OK',q.read('mobile-release.json'),flush=True)
