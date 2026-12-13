"""只读分析 1088×680 帧的可见变化。按原视频帧次序，记录各区域与前帧的平均绝对灰度差。"""
from PIL import Image,ImageChops,ImageStat
import subprocess,sys,json
pts=[float(f["best_effort_timestamp_time"]) for f in json.loads(subprocess.check_output(["ffprobe","-v","error","-select_streams","v:0","-show_entries","frame=best_effort_timestamp_time","-of","json",sys.argv[1]]))["frames"]]
boxes=[(282,90,778,155),(36,190,740,414),(780,186,950,404),(0,446,343,491),(619,470,1050,660)]
def err(a,b,rect):return round(ImageStat.Stat(ImageChops.difference(a.crop(rect),b.crop(rect))).mean[0],2)
print('index,seconds,boss_title,party,target,hover,card')
with subprocess.Popen(['ffmpeg','-v','error','-threads','1','-i',sys.argv[1],'-fps_mode','passthrough','-pix_fmt','gray','-f','rawvideo','-'], stdout=subprocess.PIPE) as ff:
 last=None;n=0
 while True:
  buf=ff.stdout.read(1088*680)
  if not buf:break
  f=Image.frombytes('L',(1088,680),buf)
  print(n,round(pts[n],3),*[err(f,last,r) if last is not None else 0 for r in boxes],sep=',')
  n+=1;last=f
