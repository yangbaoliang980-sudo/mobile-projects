"""Exhaustive string policy and canonical-byte equivalence checks."""
import sys,types,random,json
from pathlib import Path
root=Path(r'D:\拓展使用\言灵旅团-iOS工作区')
paths=[root/p/'yltt_framework/codec.py' for p in (
 'economy/p17policy/sources/P13/runtime/framework',
 's03/vendor/P19_BattleHUD_V0.1/upstream/P13/runtime/framework',
 'economy/P21_LocalSave_V0.1/sources/P18/upstream/P17/sources/P13/runtime/framework',
 'economy/P21_LocalSave_V0.1/sources/P18/upstream/P13/runtime/framework')]
source=paths[0].read_text(encoding='utf8')
assert all(p.read_text(encoding='utf8')==source for p in paths)
prior=source.replace('_UNSAFE_STRING.search(item) is not None','any(ord(c) < 32 or ord(c) == 127 or 0xD800 <= ord(c) <= 0xDFFF for c in item)').replace('_SCHEMA_KEY.fullmatch(key)',"re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*', key)").replace('return json.loads(self.raw)','return loads(self.raw)')
def load(name,text):
    module=types.ModuleType(name);sys.modules[name]=module;exec(compile(text,name,'exec'),module.__dict__);return module
old,new=load('codec_before',prior),load('codec_after',source)
for cp in range(0x110000):
    assert (new._UNSAFE_STRING.search(chr(cp)) is not None)==(cp<32 or cp==127 or 0xD800<=cp<=0xDFFF)
def outcome(fn,value):
    try:return ('ok',fn(value))
    except ValueError as error:return ('error',str(error))
rng=random.Random(246)
def value(depth=0):
    if depth>3:return rng.choice([None,True,False,rng.randrange(-10000,10000),'日本語🙂abc'])
    return rng.choice([lambda:[value(depth+1) for _ in range(rng.randrange(5))],lambda:{'key_'+str(i):value(depth+1) for i in range(rng.randrange(5))},lambda:rng.choice(['',None,False,2**53-1,-(2**53-1),'中文','x'*1000])])()
for _ in range(500):
    data=value();assert old.canonical(data)==new.canonical(data)
    a=new.FrozenMessage.from_value(data);b=old.FrozenMessage.from_value(data)
    assert a.value==b.value==data and a.raw==b.raw and a.sha256==b.sha256
    if isinstance(data,dict):
        copy=a.value;copy['extra']=True;assert a.value==data
    if isinstance(data,list):
        copy=a.value;copy.append('changed');assert a.value==data
    try:a.raw=b'invalid'
    except AttributeError:pass
    else:raise AssertionError('Frozen bytes were mutable')
invalid=[2**53,-2**53,1.5,{'bad-key':1},{1:'x'},'a\x00b','a\x7fb','\ud800',set(),['x']*100001]
deep=0
for _ in range(34):deep=[deep]
invalid.append(deep)
for data in invalid:assert outcome(old.canonical,data)==outcome(new.canonical,data)
for raw in [b'{"a":1,"a":2}',b'{"a":1.5}',b'NaN',b'\xef\xbb\xbf{}',b'\xff',b'{',b'"\\ud800"']:
    assert outcome(old.loads,raw)==outcome(new.loads,raw)
    assert outcome(old.FrozenMessage,raw)==outcome(new.FrozenMessage,raw)
print(json.dumps({'passed':True,'unicode_codepoints':0x110000,'canonical_fixtures':500,'codec_copies':4,'invalid_boundaries':len(invalid)+7}))
