"""Pass a test installation. Inject only the import probe failure, no collection."""
from pathlib import Path
from unittest.mock import patch
from subprocess import TimeoutExpired,CalledProcessError
import tempfile,sys,os
p=Path(sys.argv[1]).resolve(strict=True)
sys.path.insert(0,str(p/'Player/Backend'))
import portable_runtime as r
with tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp)
    python=root/'py.exe'
    packages=root/'packages'
    packages.mkdir()
    env=dict(YL_ANKI_PYTHON=str(python),YL_ANKI_PACKAGES=str(packages),YL_CANDIDATE_DEMO_ONLY='1')
    with patch.dict(os.environ,env):
        python.touch()
        effects=[TimeoutExpired('import',25),CalledProcessError(1,'import'),None,None,None]
        with patch.object(r.subprocess,'run',side_effect=effects) as probe:
            messages=[r.native_runtime()[2] for _ in range(4)]
            print('demo attempts',messages, 'child processes',probe.call_count)
            assert messages[0] and messages[1] and not any(messages[2:])
            assert probe.call_count==3 and probe.call_args.kwargs['check']
            assert probe.call_args.kwargs['timeout']==45
            assert not r.native_runtime(False)[2] and probe.call_count==4
            os.environ['YL_ANKI_PACKAGES']=str(root/'absent')
            assert r.native_runtime()[2] and probe.call_count==4
            (root/'absent').mkdir()
            os.environ['YL_CANDIDATE_DEMO_ONLY']='0'
            assert not r.native_runtime()[2] and probe.call_count==5
            assert probe.call_args.kwargs['timeout']==25
            assert all(call.args[0][1:4]==['-I','-B','-c'] for call in probe.call_args_list)
            print('PASS retry, cache success, scope, path changes, missing then installed, original non-demo timeout')
