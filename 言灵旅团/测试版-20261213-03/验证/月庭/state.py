import sys,json,sqlite3,pathlib,datetime,hashlib
root=pathlib.Path(sys.argv[1])/'Save'
s=json.loads((root/'card-duel/state.json').read_text())
p=s['purchase'];m=s['match']
def mark(x):
 return hashlib.sha256(str(x).encode()).hexdigest()[:9] if x else '-'
def shown(m):
 a=m['sides']['player']
 if 'hand' not in a:return list(a)
 return {k:a[k] for k in ('pp','hp','hand') if k in a}
if m:print(datetime.datetime.now(datetime.timezone.utc).strftime('%T.%f'),m['phase'],m.get('turn'),m.get('revision'),shown(m),m['sides']['ai'].get('hp'))
if p:print('order',mark(p.get('id')),'rating',p.get('rating'),'index',p.get('index'),'face',bool(p.get('face')),'card',mark(p['card']['id']))
else:print('no order')
q=root/'study-adventure/demo/collection.anki2'
if q.exists():print('graded',len(s['completed']),sqlite3.connect(q.resolve().as_uri()+'?mode=ro',uri=True).execute('select ease,count(*) from revlog where ease>0 group by ease').fetchall())
