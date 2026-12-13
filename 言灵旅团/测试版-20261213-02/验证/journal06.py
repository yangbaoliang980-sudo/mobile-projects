"""No reference to an earlier flower unless that earlier encounter is guaranteed."""
import sys
sys.path.insert(0,sys.argv[1])
import study_adventure as a
s=dict(admission=dict(stage_id='MOCK_P07_STAGE_003'),mode='volley-v3',
    frame=dict(outcome='WIN'),source=dict(demo=True),
    log=[dict(card=dict(summary='木',deck='旅团示例::日常'),rating=3)])
line=a.journey_line(s)
print(line)
assert '「木」' in line and '那朵花的另一半' not in line
