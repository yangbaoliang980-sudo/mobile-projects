"""GAME PREVIOUS_VERIFICATION. Observe healing without changing any submitted command."""
import sys,collections
from pathlib import Path
v=Path(sys.argv.pop(2)).resolve()
sys.path.insert(0,str(v/'逆鳞'))
import pressure_routes as cases
from volley_tactics import VolleyActions
from tempfile import TemporaryDirectory
from unittest.mock import patch
original=VolleyActions.effect
def watch(self,source,target,effect,depth=0):
    unit=self.units[target]
    hp=unit['hp']
    res=original(self,source,target,effect,depth)
    if effect.kind=='HEAL' and hp and unit['side']=='PLAYER':
        used=unit['hp']-hp
        heal['requested']+=effect.amount
        heal['effective']+=used
        heal['overheal']+=effect.amount-used
    return res
with TemporaryDirectory() as d:
    root=Path(d)
    app=cases.App(root/'demo')
    try:
        cases.prepare_build(app,5,4,3,5,5)
        for n in [10,7,8,9]:
            party=cases.party(app,2,n,cases.CRIT)
            for strategy in ('ready','crack'):
                heal=collections.Counter()
                with patch.object(VolleyActions,'effect',watch):
                    result=cases.fight(root,party,2,n,strategy,'r4plus')
                print('D',n,strategy,dict(heal),'netHP',result['team_max']-result['team_left'],flush=True)
                assert heal['requested']==heal['overheal']+heal['effective']
    finally:app.close()
