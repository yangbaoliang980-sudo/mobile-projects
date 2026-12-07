from contextlib import closing
"""Player-level gates. Read only; never reduce existing character progress."""
import sqlite3
from pathlib import Path
from copy import deepcopy

class ProgressionCatalog:
    """Keep legacy content identity/cost receipts; extend only unconfigured levels.

    Existing levels retain byte-equivalent costs. Beyond the fixture ceiling,
    continue its last XP and token-cost increments, using existing stat growth.
    The actual upgrade gate is the player level, not this technical ceiling.
    """
    version='player-level-growth-v1'
    def __init__(self,base):self.base=base
    def __getattr__(self,name):return getattr(self.base,name)
    def character(self,cid):
        result=deepcopy(self.base.character(cid));result['max_level']=1000;return result
    def cost(self,cid,kind,rank):
        old=self.base.character(cid)['max_level']
        if kind!='LEVEL' or rank<old:return self.base.cost(cid,kind,rank)
        last=self.base.cost(cid,kind,old-1);prev=self.base.cost(cid,kind,max(1,old-2))
        row=deepcopy(last);steps=rank-(old-1)
        row.update(from_rank=rank,to_rank=rank+1)
        row['requires_xp_total']+=steps*max(1,last['requires_xp_total']-prev['requires_xp_total'])
        for value in row['resources']:
            previous=next((x['amount'] for x in prev['resources'] if x['resource_id']==value['resource_id']),0)
            value['amount']+=steps*max(0,value['amount']-previous)
        return row

def player_level(path):
    path=Path(path)
    if not path.exists():return 1
    with closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True)) as db:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE name='player_profile'").fetchone():return 1
        row=db.execute('SELECT player_level FROM player_profile WHERE id=1').fetchone()
    return max(1,int(row[0])) if row else 1

def level_for(eco):
    return player_level(eco.progression_path)

def require_upgrade(eco,current):
    limit=level_for(eco)
    if current>=limit:raise ValueError('角色等级不能超过玩家等级 Lv.'+str(limit)+'；请先通过冒险获取玩家经验。')
