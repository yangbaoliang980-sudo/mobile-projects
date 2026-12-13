from PIL import Image, ImageGrab,ImageStat,ImageChops
import os,time,datetime,sys,subprocess
key=sys.argv[1]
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
  if int(sys.argv[3]):
   time.sleep(.45);subprocess.run(['xdotool','key','alt+F4']);log('exit '+str(worker.wait(timeout=30)))
  else:sys.exit(worker.wait())
  sys.exit(0)
 time.sleep(.35)
log("timeout");sys.exit(2)
