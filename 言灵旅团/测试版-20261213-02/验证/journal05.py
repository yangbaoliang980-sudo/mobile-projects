"""A battle can show an authored recollection only after a committed demo win."""
from pathlib import Path
import copy,sys
sys.path.insert(0,str(Path(sys.argv[1]).resolve()))
import study_adventure as a
def row(w):
    return dict(card=dict(summary=w,deck='旅团示例::日常'),rating=3)
s=dict(admission=dict(stage_id='MOCK_P07_STAGE_001'),mode='volley-v3',
       frame=dict(outcome='WIN'),source=dict(demo=True),log=[row('雨'),row('風')])
assert hasattr(a,'journey_line'), 'missing journey beyond the plaza'
for i in range(1,4):
    s['admission']['stage_id']='MOCK_P07_STAGE_%03d'%i
    original=copy.deepcopy(s)
    assert '「雨」' in a.journey_line(s) and original==s
    assert '「風」' in a.journey_line(dict(s,log=[row('風')]))
    for key,value in [('log',[]),('source',dict(demo=False)),('admission',dict(stage_id='MOCK_P07_STAGE_004')),
                     ('frame',dict(outcome='ONGOING')),('frame',dict(outcome='FAIL')),('mode','manual-v1'),
                     ('log',[row('secret')]),('log',[dict(row('雨'),rating=0)]),
                     ('log',[dict(card=dict(summary='雨',deck='personal'),rating=3)])]:
        assert not a.journey_line(dict(s,**{key:value})), key
    for w in a.PLAZA_SCENES:
        for n in (1,3):
            state=dict(s,log=[dict(row(w),rating=n)])
            line=a.journey_line(state)
            assert '「'+w+'」' in line and len(line)<52, w
            if i==1:assert line==a.plaza_line(state)
    print('PASS',i,'93 terms x 2 ratings, 9 exclusions, first remaining entry, unchanged input')
assert set(a.CLOCK_SCENES)==set(a.PLAZA_SCENES)
print('Clock themes',len(set(a.CLOCK_SCENES.values())))
