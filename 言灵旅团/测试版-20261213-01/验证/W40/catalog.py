"""Count complete record decodes without timing or substituting game content."""
import os, sys, json, tempfile, threading
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from copy import deepcopy
from unittest.mock import patch
assert __debug__ and sys.flags.dont_write_bytecode
root = Path(sys.argv[1]).resolve(strict=True)
sys.path.insert(0,str(root/"Player/Backend"))
os.environ.update(YL_CONTENT_PACK=str(root/json.loads((root/"unity-build.json").read_bytes())['content_pack']),
                 YL_CONTENT_HISTORY=str(root/"content-studio/releases"), YL_CANDIDATE_DEMO_ONLY="1")
from launch import App
from character_party_runtime.content import Catalog as Members, load_catalog as members
from stage_runtime.content import Catalog as Stages, load_catalog as stages
from yltt_framework.codec import FrozenMessage

def error(call,code):
    try: call()
    except ValueError as exc:
        assert getattr(exc,"code",None)==code,(exc,code)
    else: raise AssertionError("accepted "+code)

def verify():
    # Prime valid names then change one field of a new valid catalog version.
    m,s=members(),stages()
    cid=m.value["characters"][0]["character_id"]
    sid=s.value["stages"][0]["stage_id"]
    def read(i):
        mc,sc=(m,s) if i%2==0 else (mm,ss)
        a=mc.character(cid); b=sc.stage(sid)
        assert a['base']['attack']==m0+i%2 and b['first']['tokens']==s0+i%2
        a['base']['attack']=b['first']['tokens']=0
        b['enemy_refs'].clear()
        assert sc.stage(sid)['enemy_refs']
    mv,sv=m.value,s.value
    m0=m.character(cid)['base']['attack'];s0=s.stage(sid)['first']['tokens']
    mv["characters"][0]['base']['attack']+=1
    sv["stages"][0]['first']['tokens']+=1
    mm,ss=Members(FrozenMessage.from_value(mv)),Stages(FrozenMessage.from_value(sv))
    assert m.sha256!=mm.sha256 and s.sha256!=ss.sha256
    mv["characters"][0]['base']['attack']=0
    sv["stages"][0]['first']['tokens']=0
    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(read,range(80)))
    print("PASS 80 concurrent independent reads, isolated nested mutations, two catalog revisions")
    # Cached names never excuse new invalid documents or identifiers.
    mv=m.value;mv["characters"].append(deepcopy(mv["characters"][0]))
    sv=s.value;sv["stages"][0]["prerequisites"]=[sid]
    error(lambda:Members(FrozenMessage.from_value(mv)),"E_CONTENT_DUPLICATE")
    error(lambda:Stages(FrozenMessage.from_value(sv)),"E_STAGE_GRAPH_CYCLE")
    error(lambda:m.character('missing'),"E_CHARACTER_NOT_FOUND")
    error(lambda:s.stage('missing'),"E_UNKNOWN_STAGE")
    error(lambda:m.character({}),"E_CHARACTER_ID_TYPE")
    error(lambda:s.stage([]),"E_IDENTIFIER")
    print("PASS invalid catalog, cyclic stage and four id errors")
    for v in (m,mm):
        assert all(v.character(row["character_id"])==row for row in v.value["characters"])
    for v in (s,ss):
        assert all(v.stage(row["stage_id"])==row for row in v.value["stages"])
    print("PASS all rows equal source records")
    counts=Counter()
    old=FrozenMessage.value.fget
    def counted(doc):
        if doc==m.document: counts['members']+=1
        if doc==s.document: counts['stages']+=1
        return old(doc)
    with patch.object(FrozenMessage,'value',property(counted)):
        for _ in range(64):
            assert m.character(cid)['base']['attack']==m0
            assert s.stage(sid)['first']['tokens']==s0
    print('64 same-document lookups each, full decodes:',counts['members'],counts['stages'])
    return counts['members']<=1 and counts['stages']<=1

def app_reads():
    with tempfile.TemporaryDirectory() as temp:
        app=App(Path(temp))
        try:
            m=app.eco.meta_wallet.catalog.base
            s=app.campaign.catalog
            counts=Counter()
            old=FrozenMessage.value.fget
            def counted(doc):
                if doc==m.document: counts['members']+=1
                if doc==s.document: counts['stages']+=1
                return old(doc)
            with patch.object(FrozenMessage,'value',property(counted)):
                state=app.state()
            assert state["economy"]==app.eco.status() and state["chapter"]==app.campaign.status()
            print('full App.state catalog decodes:',counts['members'],counts['stages'],
                  'for roster',len(state["roster"]),'stages',len(state["chapter"]["stages"]))
        finally: app.close()
    return counts['members']<32 and counts['stages']<32

if __name__=='__main__':
    row_ok=verify();app_ok=app_reads()
    if not (row_ok and app_ok):
        print('FAIL: repeated full-document decodes')
        sys.exit(1)
    print('PASS lookup and response decode budgets')
