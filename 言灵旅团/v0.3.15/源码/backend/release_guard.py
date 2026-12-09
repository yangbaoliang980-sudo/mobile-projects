"""Fail closed before changing the formal entry; candidate builds remain available."""
import hashlib,json,sys
from pathlib import Path
from backend_snapshot import validate_backend
ROOT=Path(__file__).resolve().parent
def validate(player,gate):
 player=Path(player).resolve()
 if gate.get('passed') is not True:raise ValueError('发布门槛未通过，保留原正式入口')
 if str(player)!=gate.get('verified_player'):raise ValueError('验收记录与待发布构建不一致')
 if not player.is_file():raise ValueError('待发布客户端不存在')
 targets={'verified_dll_sha256':player.parent/'Brigade_Data/Managed/Assembly-CSharp.dll',
          'verified_backend_manifest_sha256':player.parent/'Backend/backend-manifest.json'}
 for key,path in targets.items():
  if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest()!=gate.get(key):raise ValueError('构建或后端散列与验收记录不一致')
 validate_backend(player)
 return True
if __name__=='__main__':
 gate=json.loads((ROOT/'iteration/priconne-continuous/release-gate.json').read_text(encoding='utf-8-sig'))
 try:validate(sys.argv[1],gate)
 except (ValueError,KeyError,OSError,RuntimeError) as error:sys.exit(str(error))
 print('Release gate matches this exact candidate')
