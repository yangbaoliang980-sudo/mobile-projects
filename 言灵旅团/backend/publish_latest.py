"""Publish a validated Windows player under the configured retention policy."""
import json,os,sys
from pathlib import Path
from datetime import datetime
from backend_snapshot import validate_backend
ROOT=Path(__file__).resolve().parent
manifest=ROOT/'unity-build.json'
def checked(value):
 p=Path(value).resolve()
 roots=[(ROOT/'UnityReleases').resolve(),(Path(os.environ['LOCALAPPDATA'])/'YanlingBrigade/UnityReleases').resolve()]
 if p.name!='Brigade.exe' or not any(p.parent.parent==r for r in roots):raise ValueError('Not a direct release player')
 if not p.is_file() or not (p.parent/'Brigade_Data/Managed/Assembly-CSharp.dll').is_file():raise ValueError('Incomplete player')
 validate_backend(p)
 return p
old = json.loads(manifest.read_text(encoding='utf-8-sig'))
latest_only = old.get('retention') == 'latest-only'
if len(sys.argv) != 2:
    sys.exit('用法：publish_latest.py <Brigade.exe 路径> 或 --rollback')
requested = sys.argv[1]
rollback = old.get('rollback')
if requested == '--rollback':
    if latest_only or not rollback:
        sys.exit('当前没有可回退的 Windows 版本。')
    requested = rollback
current = checked(ROOT / old['player'])
target = checked(requested)
target_runtime = json.loads((target.parent/'Backend/backend-manifest.json').read_text(encoding='utf-8'))
if target_runtime.get('isolated_candidate'):
 sys.exit('隔离候选不可替换正式入口。')
previous = None
if not latest_only:
    if target != current:
        previous = str(current)
    elif rollback:
        previous = str(checked(rollback))
data = {
    'player': str(target),
    'rollback': previous,
    'built': datetime.now().astimezone().isoformat(),
    'activation': 'User-authorized publication; does not claim full-game acceptance',
    'retention': 'latest-only' if latest_only else 'latest-and-previous',
}
if old.get('content_pack'):
 from content_runtime import read,validate
 from studio_history import release_manifest
 pack=Path(old['content_pack']).resolve(strict=True)
 if not pack.is_relative_to((ROOT/'content-studio/releases').resolve()):
  sys.exit('正式内容包位置超出已发布目录。')
 document=validate(read(pack),pack.parent,hashes=True)
 if document.get('revision')!=old.get('content_revision'):
  sys.exit('正式内容包的版本校验未通过。')
 current_runtime=json.loads((current.parent/'Backend/backend-manifest.json').read_text(encoding='utf-8'))
 if (target_runtime.get('content_runtime',0)<current_runtime.get('content_runtime',0)
     or any(current_runtime.get(key) and not target_runtime.get(key)
            for key in ('ub_phases','ub_cinema','ub_continuity'))
     or not set(current_runtime.get('actor_capabilities',[]))<=set(target_runtime.get('actor_capabilities',[]))):
  sys.exit('新运行器的内容能力不足以兼容当前正式内容包。')
 data=release_manifest(old,pack,target,'runtime-update')
 data['activation']='Windows runtime update with published content retained'
 data['rollback']=str(current) if target!=current else rollback
temp=manifest.with_suffix('.next.json')
temp.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
os.replace(temp,manifest)
print(json.dumps(data,ensure_ascii=False))
