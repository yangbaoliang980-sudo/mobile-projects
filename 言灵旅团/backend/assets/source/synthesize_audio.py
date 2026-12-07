"""Original procedural sound sources; no external samples."""
import math,wave,struct
from pathlib import Path
root=Path(__file__).resolve().parents[1]/'audio';root.mkdir(exist_ok=True)
for name,notes,duration in [('click',[660],.07),('attack',[180,90],.2),('shield',[330,660],.25),('heal',[523,659,784],.4),('phase',[110,165,220],.6),('win',[523,659,784,1046],.7),('loss',[330,294,220],.7)]:
 rate=22050;n=int(rate*duration)
 with wave.open(str(root/(name+'.wav')),'wb') as w:
  w.setparams((1,2,rate,n,'NONE','not compressed'));data=[]
  oscillator=0.0
  for i in range(n):
   t=i/rate;phase=t/duration;note_phase=(phase*len(notes))%1;freq=notes[min(len(notes)-1,int(phase*len(notes)))];env=math.sin(math.pi*phase)**.7*math.sin(math.pi*note_phase)**.7
   oscillator+=2*math.pi*freq/rate
   sample=.25*env*(math.sin(oscillator)+.2*math.sin(2*oscillator))
   data.append(struct.pack('<h',int(sample*28000)))
  w.writeframes(b''.join(data))
