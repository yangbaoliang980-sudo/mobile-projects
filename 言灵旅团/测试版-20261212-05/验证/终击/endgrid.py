from pathlib import Path
import csv,sys,subprocess
from PIL import Image,ImageDraw
fn=sys.argv[1]
name=Path(fn).stem
rows=list(csv.DictReader(open(name+'帧.csv')))
indices=[int(r['frame'])for i,r in enumerate(rows)if r['label']=='WIN']
assert indices
start=indices[0]
chosen=sorted(set(i for i in [start-5,start-2,start-1,start,*range(start+1,start+12),start+15,start+20,start+30,len(rows)-1] if 0<=i<len(rows)))
grid=Image.new('RGB',(340*4,240*((len(chosen)+3)//4)),(22,27,37))
p=subprocess.Popen(['ffmpeg','-loglevel','error','-threads','1','-i',fn,'-vf','scale=340:212','-f','rawvideo','-fps_mode','passthrough','-pix_fmt','rgb24','pipe:1'],stdout=subprocess.PIPE)
for i,row in enumerate(rows):
 b=p.stdout.read(340*212*3)
 if i not in chosen:continue
 j=chosen.index(i); x=j%4*340; y=j//4*240
 grid.paste(Image.frombytes('RGB',(340,212),b),(x,y))
 ImageDraw.Draw(grid).text((x+10,y+218),f'#{i}   {row["label"]}   MAD {float(row["WIN_label_MAD"]):.1f}',fill='white')
assert p.wait()==0
grid.save(name+'序列.jpg',quality=90)
