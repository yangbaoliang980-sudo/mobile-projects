"""python -B build.py ORIGINAL.apk MERGE_DIR unsigned.apk"""
from pathlib import Path
import zipfile,struct,copy,json,hashlib,sys,io
base,merge,dest=map(Path,sys.argv[1:])
assert hashlib.sha256(base.read_bytes()).hexdigest()=='a76dbe9e6bb6cea4e4c76cc81e4f72725ef497ba2d6366323ce60016faca6d59'
pkg='com.yanlingbrigade.gameparallel1'
old='com.yanlingbrigade.gamecandidate'
label='言灵旅团·星绊物语共存版'
prev='言灵旅团·学习成长体验版'
def change(d,key,new,n=1,encoding='utf8'):
    k,v=key.encode(encoding),new.encode(encoding)
    assert d.count(k)==n and len(k)==len(v),(key,n,len(k),len(v))
    return d.replace(k,v)
def manifest(d):
    d=bytearray(change(change(d,old,pkg,3,'utf-16le'),'0.3.15','0.3.16',1,'utf-16le'))
    pos=8
    while pos<len(d):
        t,h,l=struct.unpack_from('<HHI',d,pos)
        assert l>0
        if t==0x102:
            off,stride,count=struct.unpack_from('<HHH',d,pos+24)
            k=pos+16+off
            assert count>=2 and stride==20 and d[k+15]==0x10 and struct.unpack_from('<I',d,k+16)[0]==28
            struct.pack_into('<I',d,k+16,29)
            return bytes(d)
        pos+=l
    raise ValueError('Missing manifest')
def metadata(d):
    assert struct.unpack_from('<8I',d)==(4205910959,108,500,59488,14872,59988,384739,14871)
    offsets=struct.unpack_from('<14872I',d,500)
    s=[d[59988+a:59988+b].decode() for a,b in zip(offsets,offsets[1:])]
    edits={
      45:'\n\nUB：蓄满 10 点，点头像直接释放。',
      115:'\n这些效果不会自动评分。每张词卡触发一次普通行动。',
      433:' · 评一张就出手',434:' · 释放 UB，无需评分',551:' 件 · 标注碎片的装备将自动合成',1219:'/1',1220:'/1 · 正确 ',
      5497:'普通行动使用第 1 张的按键。月庭对决可另设评分键。支持 Ctrl / Shift / Alt 组合键。',
      12188:'、满档倍率估算，未计减伤、克制和遗物',
      13213:'普通行动用第 1 张的按键。点击后输入单键或组合键。',
      13421:'旅团 · 翻面 0/1  评分 0/1',
      3800:s[3800].replace('四卡行动','一张一击'),
      6965:'UB 就绪后，点头像直接释放。',6969:'UB 满 10 点后，点头像直接释放。\n',
      12201:s[12201].replace('四卡评分','词卡评分'),12315:'有 1 张到期卡即可出战。',12351:'每次评一张就出手。实际张数随队伍与敌方行动变化。',
      12393:s[12393].replace('四卡与 UB 学习条件不变。','必杀无需评分。'),
      12424:'优先穿空闲装备，缺少时用碎片合成。',12435:'队员按编队顺序出手。评一张词卡，倒计时结束后自动攻击前排敌人。技能随回合轮换，可治疗、加盾或追加攻击。选择忘记也会正常出手。',
      12438:'保存后用于新战斗，每次发一张符合条件的词卡。',
      12668:'只填空槽，优先穿空闲装备。缺少时每件消耗 10 枚碎片自动合成，不替换已穿装备。',
      12760:'当前固定 140% · 下表仅供旧规则参考',12761:'已评分 · 正在出手',12792:'基础伤害 200%\n直接释放',
      12847:'星绊物语共存版',12857:'每次普通评分积累 4 点能量，满 10 点可释放 UB。',12864:'评一张词卡就出手',
      13576:'出手前停留',13704:'招募概率固定 · 评分不影响奖励概率',
      13779:'每位队员单独蓄力。普通行动评一张加 4 点，达到 10 点后点击头像。UB 不发词卡，不写评分，结束后继续原来的行动。',
      13787:'上滑良好，下滑忘记。每次评一张词卡，查看背面后自动出手。两种评分都能蓄力，请按记忆情况选择。可在「卡片与战斗节奏」调整停留时间。',
      13816:s[13816].replace('战斗保留四张词卡一次行动、答对蓄力和独立 UB 四卡。','一张词卡一次普通行动。能量满 10 点后，点头像释放 UB，无需额外评分。'),
      14069:'满 10 点后点击头像即可释放，无需额外评分。基础伤害为普攻的 200%，按角色附加治疗或护盾。结束后回到原来的词卡。',
      14090:'约 14 张',14091:'约 1 张',14092:'约 3 张',14336:'词卡评分 · 出手前停留'}
    for i,val in edits.items():s[i]=val
    raw=bytearray()
    idx=[0]
    for v in s:
        raw.extend(v.encode())
        idx.append(len(raw))
    assert len(raw)<=384739,len(raw)
    out=bytearray(d)
    struct.pack_into('<I',out,24,len(raw))
    struct.pack_into('<14872I',out,500,*idx)
    out[59988:59988+384739]=raw.ljust(384739,b'\0')
    assert len(out)==len(d)
    return bytes(out)
def bundle(d):
    buf=io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(d)) as inp,zipfile.ZipFile(buf,'w') as out:
        manifest='mobile-probe-manifest.json'
        rows=json.loads(inp.read(manifest))
        files={p.relative_to(merge).as_posix():p for p in merge.rglob('*.py')}
        assert set(files)<={e['path'] for e in rows}
        for e in rows:
            name=e['path']
            data=inp.read(name)
            assert hashlib.sha256(data).hexdigest()==e['sha256']
            if name in files:data=files[name].read_bytes()
            if name=='mobile-release.json':
                data=json.dumps(dict(json.loads(data),version='0.3.16',windows_release='20261213-03'),indent=2).encode()
            e['sha256']=hashlib.sha256(data).hexdigest()
            out.writestr(inp.getinfo(name),data)
        out.writestr(inp.getinfo(manifest),json.dumps(rows,ensure_ascii=False,indent=2).encode())
    return buf.getvalue()
mods={'assets/game-probe.zip':bundle,'AndroidManifest.xml':manifest,
      'resources.arsc':lambda d:change(change(d,old,pkg,1,'utf-16le'),prev,label),
      'assets/bin/Data/globalgamemanagers':lambda d:change(change(d,prev,label),'0.3.15','0.3.16'),
      'assets/bin/Data/boot.config':lambda d:change(d,prev,label),
      'assets/bin/Data/Managed/Metadata/global-metadata.dat':metadata}
with zipfile.ZipFile(base) as src,zipfile.ZipFile(dest,'w') as dst,base.open('rb') as raw:
    for entry in src.infolist():
        i=copy.copy(entry)
        name=i.filename
        assert i.flag_bits==0
        i.extra=b''
        i.header_offset=dst.fp.tell()
        if i.compress_type==0:
            boundary=16384 if name.endswith('.so') else 4
            pad=-(i.header_offset+30+len(name.encode()))%boundary
            if pad:
                if pad<4:pad+=boundary
                i.extra=struct.pack('<HH',0xd935,pad-4)+bytes(pad-4)
        if name in mods:
            dst.writestr(i,mods.pop(name)(src.read(entry)))
        else:
            raw.seek(entry.header_offset+26)
            a,b=struct.unpack('<HH',raw.read(4))
            raw.seek(a+b,1)
            dst.fp.write(i.FileHeader(False))
            dst.fp.write(raw.read(i.compress_size))
            dst.filelist.append(i)
            dst.NameToInfo[name]=i
            dst.start_dir=dst.fp.tell()
            dst._didModify=True
    assert not mods
