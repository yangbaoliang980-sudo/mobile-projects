import json,sqlite3,sys
from pathlib import Path
from contextlib import closing
base=Path(sys.argv[1]).resolve()/'Save'
x=json.loads((base/'card-duel/state.json').read_text())
m=x['match'];u=m['sides']['player']
with closing(sqlite3.connect((base/'study-adventure/demo/collection.anki2').as_uri()+'?mode=ro',uri=True)) as db:
 print('phase',m.get('phase'),'rev',m['revision'],'pp',u['pp'],'hand',len(u['hand']),'board',len(u['board']),'order',bool(x.get('purchase')),'reviews',list(db.execute('select ease,count(*) from revlog where ease>0 group by ease')))
