"""Verify single-option counts and PP cost warnings independently of availability."""
import copy, sys, random
from pathlib import Path
sys.path.insert(0,str(Path(sys.argv[1]).resolve(strict=True)))
import card_duel as g
import card_duel_study as st
g.RNG=random.Random(1205)
source=dict(demo=True)
def value(cards,pp,first='player',units=0,missing=False):
    m=g.new_match('林灯守线',g.PRESETS['林灯守线'],0)
    s=st.initial()
    s['match']=m
    m.update(first=first,phase='battle',turn=1,revision=1,seconds=60)
    p=m['sides']['player']
    p.update(turns=1,pp=pp,max_pp=pp,hand=cards)
    for _ in range(units):
        g.summon(m,'player','lantern')
    before=copy.deepcopy(s)
    view=st.present(s,source,missing,show_tactics=True)
    legacy=st.present(s,source,missing)
    assert s==before and legacy=={k:v for k,v in view.items() if k not in ('turnAdvice','turnCounts')}
    return view,m
def check(label,cards,pp,expected,**kw):
    view,m=value(cards,pp,**kw)
    print(label,pp,view['turnCounts'],'⇒',repr(view['turnAdvice']),flush=True)
    assert view['turnAdvice']==expected and len(expected)<=14
    return m
hand=['bulwark','dart','duel_1_33','watchtower']
# One-cost buff needs a target; two-cost guard does not fit. Two legal cards, one spend.
v,b=value(hand,1)
assert v['turnCounts']=='可出 2 张   可攻 0 人'
for i,t in ((0,None),(1,'leader')):
    m=copy.deepcopy(b)
    g.play(m,'player',i,t)
    assert m['sides']['player']['pp']==0
    assert not any(g.play_options(m,'player',k) for k in m['sides']['player']['hand'])
print('Two distinct choices, one payable. Both legal branches exhausted PP.')
check('ordinary',hand,1,'单张可选，连出需重算')
check('second',hand,1,'加1PP多出 1 张可选',first='ai')
check('single',['dart','watchtower'],1,'')
check('limited slot',['bulwark','bulwark'],2,'单张可选，连出需重算',units=4)
check('two slots',['bulwark','bulwark'],2,'单张可选，连出需重算',units=3)
check('missing',hand,1,'当前没有可用词卡',missing=True)
check('full board',hand,1,'单张可选，连出需重算',units=5)
check('many',['mountain']*9,5,'单张可选，连出需重算')
print('PASS.')
