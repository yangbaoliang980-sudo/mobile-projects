"""Compare manually observable key events against timestamps from the two UI logs."""
import sys,re,datetime as dt
from pathlib import Path
from statistics import median
def events(log):
 rows=[]
 for line in Path(log).read_text(encoding='utf-8').splitlines():
  m=re.fullmatch(r'(\d\d:\d\d:\d\d\.\d+) (.+)',line)
  if m:rows.append((dt.datetime.strptime(m[1],'%H:%M:%S.%f'),m[2]))
 return rows
for f in sys.argv[1:]:
 tag=Path(f).name[:3]
 timeline=events(f)
 if not timeline:raise ValueError('missing timestamped logs')
 origin=next(t for t,s in timeline if s==tag+' launch')
 print(tag,'seconds')
 def elapsed(a,b):return round((b-a).total_seconds(),3)
 bins={'tower flip':[],'tower score':[],'desk flip':[],'desk score':[]}
 for k,(t,s) in enumerate(timeline):
  if s in [tag+' launch',tag+' visible',tag+' art',tag+' camp',tag+' ready']:
   print(s,elapsed(origin,t))
  for command,result in [('click 147 375','front'+tag),('click 1134 749','reward'+tag),('click 594 685',tag+'restored')]:
   if s.startswith(command):
    for t2,x in timeline[k+1:]:
     if x.startswith(result+' '):
      print(command,'->',result,elapsed(t,t2))
      break
  if not s.startswith('key '):continue
  for t2,x in timeline[k+1:]:
   if x.startswith(('key ','click ')):break
   if ' delta ' in x:
    target=x.split()[0]
    value=elapsed(t,t2)
    print(t.strftime('%T.%f'),s,'->',target,value)
    if target.startswith(tag+'back'):bins['tower flip'].append(value)
    if target.startswith((tag+'normal',tag+'readyUB')):bins['tower score'].append(value)
    if target.startswith(tag+'deskBack'):bins['desk flip'].append(value)
    if target.startswith(tag+'deskReady'):bins['desk score'].append(value)
    break
 for k,v in bins.items():
  if v:print(k,len(v),'min/median/max',min(v),round(median(v),3),max(v))
