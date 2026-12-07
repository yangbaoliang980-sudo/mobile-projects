"""Freeze local backend code/data beside a Unity player; never include player saves/config."""
import argparse,datetime,hashlib,json,shutil
from pathlib import Path

ROOT=Path(__file__).resolve().parent
def snapshot(player,baseline=None,isolated=False):
 player=Path(player).resolve()
 if not player.is_file() or player.name!='Brigade.exe':raise ValueError('Unity player missing')
 target=player.parent/'Backend'
 if target.exists():raise ValueError('Backend snapshot already exists; build a new candidate')
 target.mkdir()
 for p in ROOT.glob('*.py'):shutil.copy2(p,target/p.name)
 shutil.copy2(ROOT/'labyrinth_rules_v1.json',target/'labyrinth_rules_v1.json')
 templates=ROOT/'UnityProject/Assets/Resources/StudioTemplates'
 if templates.is_dir():
  shutil.copytree(templates,target/templates.relative_to(ROOT),ignore=shutil.ignore_patterns('*.meta'))
 for name in ('economy','interop','anki_probe','s03','web','assets'):
  shutil.copytree(ROOT/name,target/name,ignore=shutil.ignore_patterns('__pycache__','*.pyc','.git'))
 if baseline:
  for name in ('launch.py','study_adventure.py','equipment_system.py'):
   shutil.copy2(Path(baseline)/name,target/name)
 files={str(p.relative_to(target)).replace('\\','/'):hashlib.sha256(p.read_bytes()).hexdigest() for p in target.rglob('*') if p.is_file()}
 backend_version=hashlib.sha256(json.dumps(files,sort_keys=True).encode()).hexdigest()
 manifest=dict(created=datetime.datetime.now().astimezone().isoformat(),player=str(player),
               release=player.parent.name,backend_version=backend_version,isolated_candidate=isolated,
               baseline_overrides=str(baseline) if baseline else None,files=files)
 assembly=player.parent/'Brigade_Data/Managed/Assembly-CSharp.dll'
 if assembly.is_file():
  code=assembly.read_bytes()
  if b'UbPresentationOpacity' in code:
   manifest['ub_continuity']=True
  if b'UbTransitionOpacity' in code:
   manifest['ub_phases']=True
  if b'UbCinemaVideo' in code:
   manifest['ub_cinema']=True
  if b'SummonAppearance' in code and (target/'boss_summons.py').is_file():
   manifest['actor_capabilities']=['summon-overrides-v1']
  if b'DrawOrdinaryRig' in code and (target/'rig2d_rules.py').is_file():
   manifest.setdefault('actor_capabilities',[]).append('part-rigs-v1')
  if b'StudioPoseSlot' in code and b'STUDIO_ROLE_EFFECT' in (target/'motion_combat.py').read_bytes():
   manifest.setdefault('actor_capabilities',[]).append('role-effects-v1')
  if b'InitializeTemplateRuntime' in code:
   manifest['content_runtime']=6
  elif b'InitializePageStudio' in code:
   manifest['content_runtime']=5
  elif b'DrawUbSequence' in code:
   manifest['content_runtime']=4
  elif b'DrawStudioAnimation' in code:
   manifest['content_runtime']=3
  elif b'ContentAudio' in code and b'ManagedCharacters' in code:
   manifest['content_runtime']=2
  elif b'InitializeManagedContent' in code:
   manifest['content_runtime']=1
 (target/'backend-manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf-8')
 return target

if __name__=='__main__':
 parser=argparse.ArgumentParser();parser.add_argument('player');parser.add_argument('--baseline',type=Path)
 parser.add_argument('--isolated-candidate',action='store_true')
 args=parser.parse_args();print(snapshot(args.player,args.baseline,args.isolated_candidate))
