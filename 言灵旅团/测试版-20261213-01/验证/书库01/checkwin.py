"""对比连续帧与指定的参考图区域。像素坐标以 1088×680 视频画面为准。"""
import sys,subprocess,json
pts=[float(f["best_effort_timestamp_time"]) for f in json.loads(subprocess.check_output(["ffprobe","-v","error","-select_streams","v:0","-show_entries","frame=best_effort_timestamp_time","-of","json",sys.argv[1]]))["frames"]]
from PIL import Image,ImageChops,ImageStat
fps=15
rect=tuple(map(int,sys.argv[3:7]))
width=rect[2]-rect[0]
height=rect[3]-rect[1]
crop=Image.open(sys.argv[2]).resize((1088,680)).convert('L').crop(rect)
k=0;last=crop
def error(a,b):return round(ImageStat.Stat(ImageChops.difference(a,b)).mean[0],3)
print('frame,seconds,delta_from_reference,delta_from_previous')
with subprocess.Popen(['ffmpeg','-v','error','-threads','1','-i',sys.argv[1],'-vf','crop=%d:%d:%d:%d'%(width,height,rect[0],rect[1]),'-fps_mode','passthrough','-pix_fmt','gray','-f','rawvideo','-'], stdout=subprocess.PIPE) as ff:
 while True:
  raw=ff.stdout.read(width*height)
  if len(raw)<width*height:break
  current=Image.frombytes('L',(width,height),raw)
  print(k,round(pts[k],3),error(current,crop),error(current,last),sep=',')
  k+=1
  last=current
