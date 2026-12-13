import sys,sqlite3,json
from pathlib import Path
d=Path(sys.argv[1])/'Save/study-adventure'
def read(f,sql):
 with sqlite3.connect((d/f).absolute().as_uri()+'?mode=ro',uri=True,timeout=.15) as conn:
  return conn.execute(sql).fetchall()
s=json.loads(read('session.sqlite','select v from items where k="active"')[0][0])
def act(a):return [a.get(k) for k in ('kind','actor','required','ratings','charge','power')] if a else None
p=dict(stage=s['admission']['stage_id'],result=s['frame']['outcome'],turn=s['frame']['turn'],single=s.get('single_strike',False),reviews=len(s.get('log',[])),actions=[act(e['action']) for e in s.get('action_log',[])],held=len(s.get('hand',[])),action=act(s.get('action')),charge=s['charge'],ub=[u['state'] for u in s.get('ub_requests',[])],hp=[u['hp'] for u in s['frame']['units']],settled=bool(s.get('settlement')))
try:p['revlog']=read('demo/collection.anki2','select ease,count(*) from revlog where ease>0 group by ease')
except Exception:pass
print(json.dumps(p,ensure_ascii=False))
