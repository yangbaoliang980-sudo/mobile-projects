"""以早先 05 视频中稳定的 WIN 标题裁片为参照，按输出帧比较相同区域。"""
import subprocess,sys,csv
from PIL import Image,ImageChops,ImageStat
from pathlib import Path
def video(fn):
 p=subprocess.Popen(['ffmpeg','-loglevel','error','-threads','1','-i',fn,'-vf','scale=680:425','-f','rawvideo','-fps_mode','passthrough','-pix_fmt','rgb24','pipe:1'],stdout=subprocess.PIPE)
 while True:
  b=p.stdout.read(680*425*3)
  if not b:break
  yield Image.frombytes('RGB',(680,425),b)
 assert p.wait()==0
def head(im):
 return im.crop((297,26,381,62)).convert('L')
ref=head(list(video(sys.argv[1]))[80])
for path in sys.argv[1:]:
 rows=[]
 for i,img in enumerate(video(path)):
  mad=ImageStat.Stat(ImageChops.difference(head(img),ref)).mean[0]
  level=ImageStat.Stat(img.crop((22,64,202,233)).convert('L')).mean[0]
  state='WIN' if mad<30 else 'dark' if level<58 else 'field'
  rows.append((i,round(mad,3),round(level,3),state))
 dst=Path(path).stem
 with open(dst+'帧.csv','w',encoding='utf-8',newline='')as f:
  w=csv.writer(f);w.writerow(['frame','WIN_label_MAD','left_luma','label']);w.writerows(rows)
 print(dst,len(rows),[(r[0],r[3])for i,r in enumerate(rows)if not i or r[3]!=rows[i-1][3]])
