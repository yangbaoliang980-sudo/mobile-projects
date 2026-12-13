import subprocess as sp,sys,numpy as np
key=sys.argv[1]
raw=sp.check_output(['ffmpeg','-v','error','-threads','1','-i',key+'.mp4','-vf','fps=8,scale=164:102','-pix_fmt','rgb24','-f','rawvideo','-'])
s=np.frombuffer(raw,dtype=np.uint8).reshape((-1,102,164,3)).astype(float)
print('8 samples/s',key)
for n,sr in [('full',s),('hero',s[:,10:34,10:36]),('prompts',s[:,87:94,59:97]),('duel',s[:,38:52,127:157])]:
 sig=sr.mean(axis=(1,2,3))
 last=-100
 for i,v in enumerate(sig):
  if abs(last-v)>15:
   print(n,round(i/8,3),round(v));last=v
