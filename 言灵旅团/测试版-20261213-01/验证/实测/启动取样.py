from PIL import Image, ImageGrab,ImageStat,ImageChops
import os,time,datetime,sys,subprocess
from pathlib import Path
# Xvfb 1600 x 1000, a private Wine display and one clean sample installation.
key=sys.argv[1]
program=Path(sys.argv[2])
if not key.isascii() or not key.isalnum() or (program/'Save').exists():
 raise SystemExit("Expected an alphanumeric sample name and a clean installation")
if not (program/'Start-Yanling.cmd').is_file() or not (program/'Player/Backend/backend-manifest.json').is_file():
 raise SystemExit("Game files missing")
if b'YL_CANDIDATE_DEMO_ONLY=1' not in (program/'Start-Yanling.cmd').read_bytes():
 raise SystemExit("Use the isolated test launcher")
if subprocess.run(['xdotool','search','--onlyvisible','--name','^言灵旅团$'],capture_output=True).stdout:
 raise SystemExit("Another client is open")
os.environ['YL_CANDIDATE_DEMO_ONLY']='1'
target=Image.open('oldcamp.jpg').convert('L')
def dt():return datetime.datetime.now(datetime.timezone.utc).strftime('%T.%f')
fields=[(465,730,875,755),(1044,379,1268,412),(97,160,204,200),(133,355,237,381)]
def log(t): print(dt(),key,t,flush=True)
log("launch")
worker=subprocess.Popen(['wine64','cmd','/c','Start-Yanling.cmd'],cwd=sys.argv[2],stdout=open(key+'.log','wb'),stderr=subprocess.STDOUT)
w=None;t0=time.time()
while time.time()-t0<420:
 if worker.poll()!=None:log("exit"+str(worker.returncode));sys.exit(1)
 if w is None:
  ids=subprocess.run(['xdotool','search','--onlyvisible','--name','^言灵旅团$'],capture_output=True).stdout.split()
  if not ids:time.sleep(.19);continue
  w=ids[-1];log('visible')
  geo=dict(k.split('=') for k in subprocess.check_output(['xdotool','getwindowgeometry','--shell',w]).decode().strip().splitlines())
  x,y=int(geo['X']),int(geo['Y'])
  assert int(geo['WIDTH'])==1360 and int(geo['HEIGHT'])==850
  shot=False;camp=False;steps=0
 im=ImageGrab.grab(bbox=(x,y,x+1360,y+850),xdisplay=os.environ['DISPLAY'])
 gray=im.convert('L')
 a,b,c,d=[int(ImageStat.Stat(ImageChops.difference(target.crop(f),gray.crop(f))).mean[0]) for f in fields]
 print(dt(),a,b,c,d,int(ImageStat.Stat(gray).mean[0]),flush=True)
 if not shot and ImageStat.Stat(gray).mean[0]>40:
  im.save(key+'opening.jpg',quality=88);shot=True;firstArt=time.time();log('art')
 if shot and steps<2 and time.time()>firstArt+(4.8 if steps==0 else 8.4):
  steps+=1;im.save(key+"page"+str(steps)+".jpg",quality=88)
 if c<10 and not camp:
  im.save(key+'camp.jpg',quality=90);camp=True;log('camp')
 if c<10 and b<13:
  im.save(key+'ready.jpg',quality=90);log('ready')
  if sys.argv[3]=="1":
   time.sleep(.5)
   subprocess.run(['xdotool','mousemove','--window',w,'299','793'])
   time.sleep(.2)
   log("click")
   subprocess.run(['xdotool','mousedown','1'])
   time.sleep(.14)
   subprocess.run(['xdotool','mouseup','1'])
   alt=Image.open('roster05.jpg').convert('L').crop((484,135,784,280))
   seen=False
   for step in range(180):
    current=ImageGrab.grab(bbox=(x,y,x+1360,y+850),xdisplay=os.environ['DISPLAY'])
    test=current.convert('L')
    if not seen and ImageStat.Stat(ImageChops.difference(test.crop(fields[2]),target.crop(fields[2]))).mean[0]>30:
     log('feedback');seen=True
    if ImageStat.Stat(ImageChops.difference(test.crop((484,135,784,280)),alt)).mean[0]<14:
     log('roster');current.save(key+'roster.jpg',quality=85);break
    time.sleep(.22)
   else:log("no response")
   subprocess.run(['xdotool','key','alt+F4']);log('exit '+str(worker.wait(timeout=30)))
  else:sys.exit(worker.wait())
  sys.exit(0)
 time.sleep(.25)
log("timeout");sys.exit(2)
