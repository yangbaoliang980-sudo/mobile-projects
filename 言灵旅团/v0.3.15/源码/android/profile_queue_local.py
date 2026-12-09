"""Read-only scheduler investigation on a local copy; never submit a review."""
import os,sys,json,subprocess,cProfile,pstats,time
from pathlib import Path
os.environ['PROTOCOL_BUFFERS_PYTHON_IMPLEMENTATION']='python'
os.environ['YL_ANKI_PACKAGES']=r'D:\文档\anki\app_packages'
sys.path.insert(0,r'D:\拓展使用\言灵旅团-iOS工作区')
adb=[r'D:\YanlingAndroid\tools\sdk\platform-tools\adb.exe','-s','f955e4d9','exec-out','run-as','com.yanlingbrigade.gamecandidate']
root=Path(r'D:\YanlingAndroid\private-performance-copy');root.mkdir(exist_ok=True)
journal='files/yanling/game-save/study-adventure/campaign.ca251ccfc1754f5e9b2b495d12701859/804ab05dbd224879a1aa06ebe15562e5.request'
req=json.loads(subprocess.check_output(adb+['cat',journal]))
dest=root/'collection.anki2'
if not dest.exists():
    with dest.open('wb') as f:subprocess.run(adb+['cat',req['file']],stdout=f,check=True)
from anki_probe import study_queue
req={k:req[k] for k in ('cfg','demo')}
req.update(file=str(dest),op='pool',text_only=True)
profile=cProfile.Profile();start=time.perf_counter()
cards=profile.runcall(study_queue.main,req,retain_review=True)['cards']
print('pool_seconds',time.perf_counter()-start,'sample_size',len(cards))
with (root/'profile.txt').open('w',encoding='utf8') as f:pstats.Stats(profile,stream=f).strip_dirs().sort_stats('cumtime').print_stats(35)
print((root/'profile.txt').read_text(encoding='utf8'))
