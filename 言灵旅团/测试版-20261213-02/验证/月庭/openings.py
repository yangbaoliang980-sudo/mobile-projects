"""给出纯规则的开局选择率。参数为 Windows 目录，无需任何存档。"""
from pathlib import Path
from math import comb
import sys
sys.path.insert(0,str(Path(sys.argv[1])/'Player'/'Backend'))
import card_duel as g,card_duel_study as study
print('套牌数',len(g.PRESETS),'初始卡库',len(study.initial()['collection']),'预设合并去重',len(set(k for v in g.PRESETS.values() for k in v)))
print('牌组，牌数，平均费用，1PP 空场可出张数，2PP 空场可出张数，起手四张有 1PP 可出概率，有 2PP 可出概率')
for name,deck in g.PRESETS.items():
 n=len(deck)
 a,b=(sum(study._preview_hand(deck,pp)) for pp in (1,2))
 def hit(c):return 1-comb(n-c,4)/comb(n,4)
 print(name,n,round(sum(g.CATALOG[k]['price'] for k in deck)/n,2),a,b,f'{hit(a):.1%}',f'{hit(b):.1%}')
