from datetime import date,timedelta
import sys
from pathlib import Path
sys.path.insert(0,str(Path(sys.argv[1])/'Player/Backend'))
from study_adventure import saved_draw_hint
for demo in [False,True]:
    for day in [1,-1,0]:
        raw=f'没有可用词卡。下一批预计 {date.today()+timedelta(days=day)} 到期，届时可刷新。'
        s={'source':dict(demo=demo)}
        result=saved_draw_hint(s,raw)
        print('demo',demo,'day',day,result)
        assert (result!=raw)==(demo and day<=0)
        assert saved_draw_hint(s,result)==result
assert saved_draw_hint(s,'未到期')=='未到期'
print('PASS')
