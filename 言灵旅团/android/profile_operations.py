import os,sys,runpy,cProfile,pstats
from pathlib import Path
os.environ['YL_ANKI_PACKAGES']=r'D:\文档\anki\app_packages'
os.environ['PROTOCOL_BUFFERS_PYTHON_IMPLEMENTATION']='python'
sys.path.insert(0,r'D:\拓展使用\言灵旅团-iOS工作区')
from mobile_runtime import MobileRuntime
original=MobileRuntime.dispatch
seen=set()
def dispatch(self,action,body=None):
    op=(body or {}).get('op')
    if op not in ('start','rate','recover') or op in seen:return original(self,action,body)
    seen.add(op);profile=cProfile.Profile()
    result=profile.runcall(original,self,action,body)
    with Path(r'D:\YanlingAndroid\profile-'+op+'.txt').open('w',encoding='utf8') as stream:
        pstats.Stats(profile,stream=stream).strip_dirs().sort_stats('cumtime').print_stats(35)
    return result
MobileRuntime.dispatch=dispatch
sys.argv=['mobile_tests.py','--chapter']
runpy.run_module('mobile_tests',run_name='__main__')
