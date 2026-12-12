"""Linux backend only. Usage: python -B linux_demo.py CASE GAME ANKI_PACKAGES [CANDIDATE_BACKEND].
Use Linux flock instead of Windows msvcrt with the same application entry point,
and system Python with Linux Anki. All exercises use fresh demo workspaces.
"""
import sys,os,fcntl,types,subprocess,runpy
from pathlib import Path
case,game,packages,*extra=sys.argv[1:]
assert sys.platform=='linux' and case in ('receipts_native','interrupted')
assert (Path(packages)/'anki/_rsbridge.so').is_file()
sys.argv=[case+'.py',game,*extra]
sys.modules['msvcrt']=types.SimpleNamespace(locking=lambda fd,mode,n:fcntl.flock(fd,mode),LK_NBLCK=fcntl.LOCK_EX|fcntl.LOCK_NB,LK_UNLCK=fcntl.LOCK_UN)
script=Path(__file__).with_name(case+'.py')
source=script.read_text()
prefix="import study_adventure as sa"
assert source.count(prefix)==1
exec(compile(source.replace(prefix,"os.environ['YL_ANKI_PACKAGES']=packages;"+prefix),str(script),mode='exec'))
