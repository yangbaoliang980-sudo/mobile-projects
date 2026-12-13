from datetime import datetime as dt
from pathlib import Path
import statistics
summaries={'05':[],'06':[]}
print('sample launch_utc window_s black_s art_s camp_s ready_s click_feedback_s click_roster_s')
for f in ['b2','b3','new1','new2','new3','soloa05','soloa06','solob06','solob05','soloc05','soloc06']:
 p=Path(f+'.time')
 if not p.exists():continue
 d={l.split()[2]:dt.strptime(l.split()[0],'%H:%M:%S.%f') for l in p.read_text().splitlines() if ' '+f+' ' in l}
 if 'ready' not in d:continue
 def delta(i,j='launch'):
  return round((d[i]-d[j]).total_seconds(),2) if i in d and j in d else None
 row=[delta('visible'),delta('art','visible'),delta('art'),delta('camp'),delta('ready'),delta('feedback','click'),delta('roster','click')]
 print(f,d['launch'].time(),*row)
 if f.startswith('solo'):summaries[f[-2:]].append(row)
for label,subset in summaries.items():
 if len(subset)==3:print('medians',label,*[statistics.median(x) if None not in x else '-' for x in zip(*subset)])
