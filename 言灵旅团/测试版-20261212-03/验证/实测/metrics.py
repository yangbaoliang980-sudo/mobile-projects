import subprocess as sp, numpy as np,sys
f=sys.argv[1]
a=np.frombuffer(sp.check_output(['ffmpeg','-loglevel','error','-i',f,'-vn','-ar','48000','-ac','2','-f','f32le','-']),'<f4')
for i in range(len(a)//96000):
 x=a[96000*i:96000*(i+1)].astype(float)
 print(i,round(20*np.log10(max(1e-6,np.abs(x).max())),2),round(10*np.log10(max(1e-12,(x*x).mean())),2))
