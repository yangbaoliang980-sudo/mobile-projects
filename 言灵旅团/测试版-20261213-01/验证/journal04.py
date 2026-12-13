"""The scene must follow the committed demo log, never a pending or arbitrary word."""
from pathlib import Path
import copy,sys,itertools
sys.path.insert(0,str(Path(sys.argv[1]).resolve()))
import study_adventure as a
row=lambda word:dict(card=dict(summary=word,deck='旅团示例::日常'),rating=3)
s=dict(admission=dict(stage_id='MOCK_P07_STAGE_001'),mode='volley-v3',
       frame=dict(outcome='WIN'),source=dict(demo=True),log=[row('雨'),row('風')])
if not hasattr(a,'plaza_line'):raise AssertionError('Missing plaza word scene')
original=copy.deepcopy(s)
assert '「雨」' in a.plaza_line(s) and original==s
for key,value in [('log',[]),('source',dict(demo=False)),('admission',dict(stage_id='EXTRA')),
                  ('frame',dict(outcome='ONGOING')),('frame',dict(outcome='FAIL')),
                  ('mode','manual-v1'),('log',[row('<b>雨</b>')]),('log',[row('a'*900)]),
                  ('log',[dict(card=dict(summary='雨',deck='personal'),rating=3)])]:
    assert not a.plaza_line(dict(s,**{key:value})),key
s['log'].pop(0)
assert '「風」' in a.plaza_line(s) and '「雨」' not in a.plaza_line(s)
s['log'][0]['rating']=1
assert '「風」' in a.plaza_line(s)
assert len(a.PLAZA_SCENES)==93
for w in a.PLAZA_SCENES:
    line=a.plaza_line(dict(s,log=[row(w)]))
    assert '「'+w+'」' in line and len(line)<60, w
print('PASS all 93 built-in words, undo, both ratings, nine exclusion cases, input unchanged')
