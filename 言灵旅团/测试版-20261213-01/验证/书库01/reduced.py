"""在本轮示例目录使用游戏自己的偏好设置接口，限关闭后、无真实学习数据的副本。"""
import sqlite3, json,sys,types
from contextlib import closing
from pathlib import Path
game=Path(sys.argv[1]).resolve()
with closing(sqlite3.connect((game/'Save/study-adventure/session.sqlite').as_uri()+'?mode=ro',uri=True)) as db:
 s=json.loads(db.execute("select v from items where k='active'").fetchone()[0]);assert s['source']['demo'] and s.get('settlement')
sys.path.insert(0,str(game/'Player/Backend'))
import flow_service
app=types.SimpleNamespace(ui_db=game/'Save/navigation.sqlite3')
def status():
 with closing(sqlite3.connect(app.ui_db.as_uri()+'?mode=ro',uri=True)) as db:
  return db.execute('select motion, volume from prefs where id=1').fetchone()
print("before",status())
print(flow_service.preferences(app,dict(key='motion',value='reduced')))
print("after",status())
