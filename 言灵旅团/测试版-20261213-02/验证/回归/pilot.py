from PIL import ImageGrab, Image, ImageChops, ImageStat
import subprocess as sp, os, datetime, time, sys
from pathlib import Path
def log(t):
 print(datetime.datetime.now(datetime.timezone.utc).strftime("%T.%f"), t, flush=True)
def call(*a):
 return sp.check_output(['xdotool',*map(str,a)]).decode().strip()
def shot():
 return ImageGrab.grab(bbox=box,xdisplay=os.environ['DISPLAY'])
def save(n):
 im=shot();im.save(n+'-02.jpg',quality=90);log(n)
def waitfor(n,reference,crop,limit=12,timeout=180):
 ref=Image.open(reference+'.jpg').convert('L').crop(crop)
 start=time.time()
 while not Path("halt_ui").exists() and time.time()-start<timeout:
  im=shot();diff=ImageChops.difference(im.convert('L').crop(crop),ref)
  dist=ImageStat.Stat(diff).mean[0]
  if dist<limit:
   log(f"{n} delta {dist:.1f}");im.save(n+'-02.jpg',quality=90);return
  time.sleep(.25)
 save('last'+n)
 raise TimeoutError(n)
def tap(x,y,double=False):
 call('mousemove','--window',wid,x,y);time.sleep(.2)
 log(f'click {x} {y} twice={double}')
 if double:call('click','--repeat',2,'--delay',160,1)
 else:call('mousedown',1);time.sleep(.17);call('mouseup',1)
 time.sleep(.35)
def key(k):
 log('key '+k)
 call("key","--delay",160,k);time.sleep(.25)
wid=call('search','--onlyvisible','--name','^言灵旅团$').splitlines()[-1]
geo=dict(x.split('=') for x in call('getwindowgeometry','--shell',wid).splitlines())
x,y,w,h=[int(geo[i]) for i in ('X','Y','WIDTH','HEIGHT')]
box=(x,y,x+w,y+h)
assert w==1360 and h==850
tag=sys.argv[1]
def record():
 sp.Popen(['ffmpeg','-hide_banner','-nostdin','-loglevel','error','-f','pulse','-i','yl7adv.monitor','-t','75','-c:a','libvorbis','-y',tag+'.ogg'])
def report():
 p=sp.run(['python','summarize.py',tag],capture_output=True)
 if p.returncode==0:log(p.stdout.decode())
def first():
 waitfor('ready'+tag,'t01ready',(1044,379,1268,412),11,450)
 tap(147,375)
 waitfor('front'+tag,'front05',(932,754,1124,775),8,240)
 time.sleep(.45)
 record()
 key('space')
 waitfor('flip'+tag,'flip05',(924,789,1131,808),8)
 time.sleep(.5);key('8')
 for i in range(50):
  time.sleep(.4)
  im=shot()
  if i<15 or i%3==0:im.save(tag+'scene%02d.jpg'%i,quality=86)
  if i%4==0:report()
  ref=(1015,748,1240,772)
  if ImageStat.Stat(ImageChops.difference(im.convert('L').crop(ref),Image.open('win01.jpg').convert('L').crop(ref))).mean[0]<9:break
 waitfor('win'+tag,'win01',(1015,748,1240,772),10,180)
 time.sleep(.6);save('post'+tag);report()
 tap(1134,749,True)
 waitfor('reward'+tag,'reward01',(578,730,771,742),13,200)
 time.sleep(.8)
 save('prize'+tag);report()
def tower():
 tap(1098,733)
 waitfor('stage'+tag,'roster01',(1140,702,1238,740),10)
 time.sleep(.55);tap(1184,718)
 waitfor('team'+tag,'formation01',(1050,637,1171,678),11)
 time.sleep(.7);tap(1118,659)
 waitfor('boss'+tag,'boss01',(932,754,1124,775),8)
if 'first' in sys.argv:first()
if 'tower' in sys.argv:tower()
