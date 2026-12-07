import subprocess,sqlite3,json
adb=[r'D:\YanlingAndroid\tools\sdk\platform-tools\adb.exe','-s','f955e4d9','exec-out','run-as','com.yanlingbrigade.gamecandidate']
raw=subprocess.check_output(adb+['cat','files/yanling/game-save/study-adventure/session.sqlite'])
db=sqlite3.connect(':memory:');db.deserialize(raw)
row=db.execute("select v from items where k='active'").fetchone()
s=json.loads(row[0]) if row else {}
sync=json.loads(subprocess.check_output(adb+['cat','files/yanling/game-save/sync-progress.json']))
safe=not s or bool(s.get('closed') or s.get('settlement'))
print(json.dumps({'battle_closed_or_settled':safe,'pending_review':bool(s.get('pending')),'sync_stage':sync.get('stage')}))
if not safe or s.get('pending') or sync.get('stage') not in ('complete','error'):raise SystemExit(2)
