"""只读核对测试示例库的本场操作及总数。退出游戏后执行 python report.py <游戏目录>。"""
from pathlib import Path
import sqlite3, json, contextlib,sys
root = Path(sys.argv[1]).resolve() / 'Save'
def query(path, sql):
    url=(root / path).as_uri()+'?mode=ro'
    with contextlib.closing(sqlite3.connect(url,uri=True)) as db:
        return db.execute(sql).fetchall()
s=json.loads(query('study-adventure/session.sqlite', "select v from items where k='active'")[0][0])
frame=s['frame']
print(frame['outcome'],'round',frame['turn'],'settled',bool(s.get('settlement')))
print('last battle reviews',len(s['log']),'changes', [x['rating'] for x in s['log']])
print('distinct review requests',len({x['request'] for x in s['log']}))
print('round,action,boss_before,boss_after')
for item in s['action_log']:
    print(item['before']['turn'],item['action']['kind'],item['before']['units'][-1]['hp'],item['after']['units'][-1]['hp'],sep=',')
print('total reward receipts',query('navigation.sqlite3','select count(*) from player_exp_receipts')[0][0])
print('total revlog by ease',query('study-adventure/demo/collection.anki2','select ease,count(*) from revlog group by ease order by ease'))
