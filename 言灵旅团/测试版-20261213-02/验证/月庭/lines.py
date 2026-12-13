"""只读复制自独立内置示例自然第三轮，分支全在内存中。参数为 Windows 安装目录。附带的是去除双方牌库与对方手牌的可见局面，可选第二参数为对应独立示例 card-duel/state.json。"""
import sys,json
from pathlib import Path
from copy import deepcopy
sys.path.insert(0,str(Path(sys.argv[1])/'Player'/'Backend'))
import card_duel as g
source=json.loads(Path(sys.argv[2]).read_text())['match'] if len(sys.argv)>2 else json.loads(Path(__file__).with_name('public3.json').read_text())
assert source['turn']==3 and source['phase']=='battle'
assert source['sides']['player']['hand']==['bulwark','lampcaptain','watchtower','duel_1_33','lampcaptain']
def outcome(s):
 p=s['sides']['player'];foe=s['sides']['ai']
 def units(team):return ','.join(g.CATALOG[u['card']]['name']+str(u['attack'])+'/'+str(u['hp']) for u in team['board']) or '空'
 return f"HP {p['hp']}/{foe['hp']}，己方 PP {p['pp']}，己方 {units(p)}，敌方 {units(foe)}"
print('只作规则比较，不执行客户端评分。初始',outcome(source))
for title,seq in [('先增益再清治疗者',['rally','3-2','1-leader']),('先增益再推血线',['rally','3-leader','1-leader']),('先直击再增益',['3-leader','1-leader','rally']),('先增益清另一名敌人',['rally','1-4','3-leader'])]:
 s=deepcopy(source);print(title)
 for token in seq:
  if token=='rally':g.play(s,'player',1,None)
  else:g.attack(s,'player',*token.split('-'))
  s['revision']+=1
 print('己方打完',outcome(s))
 if len(sys.argv)==2:continue
 g.end_turn(s,'player');s['revision']+=1
 for _ in range(16):
  if s['phase']!='opponent':break
  g.ai_step(s);s['revision']+=1
 print('对手回合后',outcome(s))
