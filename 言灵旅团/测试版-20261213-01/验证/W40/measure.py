"""Run python -B measure.py GAME_05 GAME_NEW [LINUX_ANKI_PACKAGES].
Runs in subprocesses with fresh local demo directories only, no GUI or network.
"""
import json, os, sys, subprocess, tempfile, sqlite3, hashlib, statistics
from contextlib import closing
from pathlib import Path
from time import perf_counter, process_time

def worker(root, packages, directory):
    sys.path.insert(0,str(root/'Player/Backend'))
    os.environ.update(YL_CONTENT_PACK=str(root/json.loads((root/'unity-build.json').read_text())['content_pack']),
                      YL_CONTENT_HISTORY=str(root/'content-studio/releases'), YL_CANDIDATE_DEMO_ONLY='1',
                      YL_ANKI_PYTHON=sys.executable,YL_GAME_PYTHON=sys.executable,YL_ANKI_PACKAGES=str(packages))
    if sys.platform=='linux':
        import fcntl,types
        sys.modules['msvcrt']=types.SimpleNamespace(locking=lambda fd,mode,n:fcntl.flock(fd,mode),LK_NBLCK=fcntl.LOCK_EX|fcntl.LOCK_NB,LK_UNLCK=fcntl.LOCK_UN)
    from launch import App
    from study_adventure import handle
    sections={}
    def sample(name,call):
        start=perf_counter()
        cpu=process_time()
        result=call()
        sections.setdefault(name+'_cpu',[]).append(round(1000*(process_time()-cpu),2))
        sections.setdefault(name+'_wall',[]).append(round(1000*(perf_counter()-start),2))
        return result
    app=sample('init',lambda:App(directory))
    try:
        first=sample('camp',app.state)
        assert first['learning_view']['environment_ready']
        again=sample('again',app.state)
        assert again==first
        party=sample('party',app.party_view)
        opened=sample('battle',lambda:handle(app,dict(op='start',unity_view=True)))
        s=opened['session']
        assert opened['demo']
        for i,rating in enumerate([3,1,3,3],1):
            b=dict(battle=s['id'],revision=s['frame']['revision'],target='enemy1',token=s['hand'][0]['token'],unity_view=True)
            b['request']=sample('front',lambda:handle(app,dict(op='front',**b)))['selected']['request']
            assert sample('back',lambda:handle(app,dict(op='back',rating=0,**b)))['back_display']
            s=sample('rate',lambda:handle(app,dict(op='rate',rating=rating,**b)))['session']
            assert s['frame']['revision']==1
    finally:
        app.close()
    with closing(sqlite3.connect((directory/'study-adventure/demo/collection.anki2').as_uri()+'?mode=ro',uri=True)) as db:
        actual=[x[0] for x in db.execute("SELECT ease FROM revlog WHERE ease>0 ORDER BY id")]
    assert actual==[3,1,3,3],actual
    # Compare the full selected gameplay projections across fresh saves.
    views={k:first[k] for k in ('roster','party','chapter','nav','learning_view')}
    views.update(party_roster=party['roster'],party_previews=party['learning_view']['previews'])
    # Different fresh P18 saves have different snapshot digests. The raw
    # digest was compared unmodified in again==first within each save.
    views['chapter']=dict(views['chapter'])
    snapshot=views['chapter'].pop('source_snapshot_sha256')
    assert len(snapshot)==64 and bytes.fromhex(snapshot).hex()==snapshot
    digest=hashlib.sha256(json.dumps(views,sort_keys=True).encode()).hexdigest()
    return dict(times=sections,views=digest,ratings=actual)

def measure(base, candidate, linux_packages):
    summaries=[{},{}]
    example=None
    print(sys.platform,sys.version.split()[0],'backend milliseconds, individual fresh processes',flush=True)
    for i in range(4):
        for idx in ((0,1) if i%2==0 else (1,0)):
            root=base if idx==0 else candidate
            packages=linux_packages or root/'Runtime/AnkiPackages'
            out=json.loads(subprocess.check_output([sys.executable,'-B','-X','utf8',__file__,'--worker',str(root),str(packages)]))
            print(i+1,('05','candidate')[idx],out['times'],out['ratings'],flush=True)
            if example is None: example=out['views']
            assert example==out['views'],out['views']
            for k,values in out['times'].items():
                summaries[idx].setdefault(k,[]).extend(values)
    print("PASS same roster, party, chapter, navigation, learning view and growth previews",example)
    for k in summaries[0]:
        before,after=(statistics.median(x[k]) for x in summaries)
        print(k,'N',len(summaries[0][k]),'median_ms',round(before,2),round(after,2),flush=True)
if __name__=='__main__':
    assert sys.flags.dont_write_bytecode and __debug__
    if sys.argv[1]=='--worker':
        with tempfile.TemporaryDirectory() as d: print(json.dumps(worker(Path(sys.argv[2]),Path(sys.argv[3]),Path(d))))
    else:
        measure(Path(sys.argv[1]).resolve(),Path(sys.argv[2]).resolve(),Path(sys.argv[3]).resolve() if len(sys.argv)>3 else None)
