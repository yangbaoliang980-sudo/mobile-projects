"""Validate only the read-only UI snapshots captured with act.py."""
import json
from pathlib import Path

root=Path(__file__).resolve().parent
def get(name):
 return json.loads((root/(name+'.json')).read_text('utf8'))
def counts(state):
 mats=dict(state['equipment_materials'])
 return (state['ops'],mats['装备合成碎片'],mats['角色记忆碎片'],len(state['equipment_loadout']))
assert get('aDetail')==get('aRecipe')==get('bDetail')==get('bCancel')==get('bAsk')==get('bRecipeAsk')
assert get('bSingle')==get('bFill')
assert get('bSix')==get('bRankAsk')
assert get('bRank')==get('bStarAsk')
assert get('bStar')==get('bStarAfter')
print('Matched start resources · preview/cancel read-only')
a,b='MOCK_P04_CHAR_001','MOCK_P04_CHAR_002'
for n,step in enumerate(['bDetail','bSingle','bSix','bRank','bStar']):
 s=get(step)
 assert counts(s)==[(1,30,20,1),(2,20,20,2),(3,0,20,7),(4,0,20,1),(5,0,0,1)][n]
 assert [b,'accessory','healing_ring'] in s['equipment_loadout']
 assert len(s['equipment_growth'])==int(n>=3)
 if n>=3:assert s['equipment_growth'][0][:2]==[a,2]
 if n==4:assert s['character_blossom']==[[a,2,20]]
 assert s['equipment_version']==[[1,4+n]]
 print(step,'(commands,equipment shards,memory shards,occupied)',counts(s),'revision',s['equipment_version'][0][1])
print('One request for each atomic mutation. Other hero retained her ring.')
for suffix in ('Detail','Ask','Single','Fill','Six','RankAsk','Rank','StarReady','StarAsk','Star','StarAfter'):
 assert get('c'+suffix)==get('b'+suffix),suffix
print('Final direct equip path matches the prior recipe shortcut at all 11 shared snapshots.')
