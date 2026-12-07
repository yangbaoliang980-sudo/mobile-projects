"""Build configured crops. Validate the whole plan before touching output."""
from pathlib import Path
import json, os, tempfile
from PIL import Image

def unique_pairs(pairs):
 result={}
 for key,value in pairs:
  if key in result: raise ValueError('重复配置 key：'+key+'；请合并为唯一条目后重试')
  result[key]=value
 return result

def build(root, only=None):
 config=json.loads((root/'source/crops.json').read_text('utf8'), object_pairs_hook=unique_pairs)
 if not isinstance(config,dict) or not config: raise ValueError('裁剪配置为空；请恢复 crops.json 后重试')
 if only and only not in config: raise ValueError('角色不存在；请检查角色 key')
 plan=[]; seen=set()
 for key,crops in config.items():
  if not key or any(c not in 'abcdefghijklmnopqrstuvwxyz0123456789_-' for c in key): raise ValueError('角色命名冲突或非法；请使用小写唯一 key')
  source=root/'characters'/f'{key}.png'
  with Image.open(source) as original:
   im=original.copy()
  if not isinstance(crops,dict) or set(crops)!={'stand','card','avatar'}: raise ValueError('缺少玩家入口使用的 stand/card/avatar 配置')
  for kind,rect in crops.items():
   if not isinstance(rect,list) or len(rect)!=4 or any(type(v) is not int for v in rect): raise ValueError('裁剪坐标必须是四个整数')
   x,y,w,h=rect
   if min(x,y)<0 or min(w,h)<=0 or x+w>im.width or y+h>im.height: raise ValueError('裁剪越界；请对照源图尺寸修正')
   target=root/'characters'/f'{key}-{kind}.png'
   if str(target).casefold() in seen: raise ValueError('输出名称冲突')
   seen.add(str(target).casefold())
   if not only or only==key:
    size=(256,256) if kind=='avatar' else (512,768)
    plan.append((target,im.crop((x,y,x+w,y+h)).resize(size,Image.Resampling.LANCZOS)))
 # Encode every image before publishing; roll back handled write failures.
 staged=[]; originals={}; published=[]
 try:
  for target,image in plan:
   originals[target]=target.read_bytes() if target.exists() else None
   fd,tmp=tempfile.mkstemp(dir=target.parent,suffix='.png');os.close(fd)
   staged.append((target,Path(tmp)))
   image.save(tmp)
  for target,tmp in staged:
   os.replace(tmp,target);published.append(target)
 except Exception:
  for target in reversed(published):
   previous=originals[target]
   if previous is None: target.unlink(missing_ok=True)
   else: target.write_bytes(previous)
  raise
 finally:
  for _,tmp in staged: tmp.unlink(missing_ok=True)
 return [str(t) for t,_ in plan]
if __name__=='__main__':
 import argparse
 p=argparse.ArgumentParser();p.add_argument('--only');args=p.parse_args()
 print('\n'.join(build(Path(__file__).resolve().parents[1],args.only)))
