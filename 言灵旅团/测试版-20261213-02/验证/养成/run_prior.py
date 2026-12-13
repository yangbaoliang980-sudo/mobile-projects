"""Python -B run_prior.py YANLING_REPOSITORY BACKEND05 BACKEND01 CANDIDATE"""
from pathlib import Path
from tempfile import TemporaryDirectory
import sys, shutil, subprocess, re
if not __debug__ or len(sys.argv)!=5:raise SystemExit(__doc__)
repo,old,base,new=[Path(s).resolve(strict=True) for s in sys.argv[1:]]
v3=repo/'测试版-20261212-03/验证/W14-15'
v4=repo/'测试版-20261212-04/验证/养成'
v5=repo/'测试版-20261212-05/验证/养成'
v6=repo/'测试版-20261213-01/验证/养成'
failed=[]
def check(name,*args):
    p=subprocess.run([sys.executable,'-B','-X','utf8',*map(str,args)],capture_output=True,encoding='utf8')
    out=re.sub(r'File "[^"]*[/\\]([^"/\\]+)"',r'File "\1"',p.stdout+p.stderr)
    print(name,'exit',p.returncode,flush=True)
    print(out,flush=True)
    if p.returncode:failed.append(name)
with TemporaryDirectory() as folder:
    overlay=Path(folder)
    shutil.copyfile(new/'equipment_system.py',overlay/'equipment_system.py')
    shutil.copyfile((new if (new/'auto_growth.py').is_file() else base)/'auto_growth.py',overlay/'auto_growth.py')
    check('W14/15',v3/'test_windows_progression.py',base,overlay)
    check('collection',v3/'test_windows_collection.py',base,overlay)
    check('ready',v4/'test_growth_ready.py',base,overlay)
    check('recovery',v4/'test_growth_recovery.py',base,overlay)
    check('prior-plan',v4/'test_prior_plan.py',base,overlay)
    check('builtin','-c','import sys,unittest;sys.path[:0]=sys.argv[1:];import test_auto_growth;r=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromModule(test_auto_growth));sys.exit(not r.wasSuccessful())',overlay,base)
    check('guard',v5/'test_level_guard.py',old,overlay)
    if not failed:
        check('resume',v5/'test_level_resume.py',old,overlay)
        check('checkpoint',v6/'test_checkpoint.py',old,overlay)
print('failed',failed)
sys.exit(bool(failed))
