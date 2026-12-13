import sqlite3,json,sys
from pathlib import Path
base=Path("Game/Save")
f=base/'card-duel/state.json'
if not f.exists():quit()
s=json.loads(f.read_text())
m=s.get("match")
if not m: print(sys.argv[1],"wins",s["wins"],"losses",s["losses"]);quit()
p=m['sides']['player']; a=m['sides']['ai']
x=s.get('purchase') or {}
c=sqlite3.connect((base/'study-adventure/demo/collection.anki2').resolve().as_uri()+'?mode=ro&immutable=1',uri=True)
with c: ratings=list(c.execute('SELECT ease,count(*) FROM revlog WHERE ease>0 GROUP BY ease'))
print(sys.argv[1],m["first"],m["phase"],m["revision"],'turn',m.get('turn'),"hp",p["hp"],a["hp"],"pp",p["pp"],p["max_pp"],'ep',p['ep'],p['sep'],'bonus',p['bonus_used_turn'],'hand',len(p["hand"]),'board',len(p["board"]),len(a['board']),'review',bool(x),bool(x.get("face")),ratings,'record',s['wins'],s['losses'])
