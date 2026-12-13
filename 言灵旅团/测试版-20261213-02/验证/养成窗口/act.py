from PIL import ImageGrab
from datetime import datetime,timezone
from pathlib import Path
import os,sys,sqlite3,subprocess as sp,time,json
def call(*args):return sp.check_output(['xdotool',*map(str,args)]).decode().strip()
def log(event):
 print(datetime.now(timezone.utc).strftime("%H:%M:%S.%f"),event,file=open('actions.txt','a'))
wid=call('search','--onlyvisible','--name','^言灵旅团$').splitlines()[-1]
geo=dict(x.split('=') for x in call('getwindowgeometry','--shell',wid).splitlines())
x,y,w,h=[int(geo[i]) for i in ('X','Y','WIDTH','HEIGHT')]
assert (w,h)==(1360,850)
for arg in sys.argv[1:]:
 if arg.startswith('+'):time.sleep(float(arg[1:]))
 elif arg.startswith('@'):
  name=arg[1:]
  img=ImageGrab.grab(bbox=(x,y,x+w,y+h),xdisplay=os.environ['DISPLAY'])
  img.save(name+'.jpg',quality=94)
  img.resize((720,450)).save('look.jpg',quality=93)
  log('capture '+name)
  db=sqlite3.connect('file:'+('retry' if name.startswith('c') else 'gear02' if name.startswith('b') else 'gear01')+'/Save/navigation.sqlite3?mode=ro',uri=True)
  tables=['equipment_materials','equipment_inventory','equipment_loadout','equipment_version','equipment_growth','character_blossom']
  state={t:db.execute('select * from '+t+' order by rowid').fetchall() for t in tables}
  state['ops']=db.execute('select count(*) from equipment_commands').fetchone()[0]
  print(state['ops'],dict(state['equipment_materials'])['装备合成碎片'],dict(state['equipment_materials'])['角色记忆碎片'],len(state['equipment_loadout']))
  Path(name+'.json').write_text(json.dumps(state,ensure_ascii=False))
 elif ',' in arg:
  u,v=[int(a) for a in arg.split(',')]
  log('click '+arg)
  call('mousemove','--window',wid,u,v);time.sleep(.22)
  call('mousedown',1);time.sleep(.16);call('mouseup',1);time.sleep(.44)
 else:
  log('key '+arg);call('key','--delay',160,arg);time.sleep(.5)
