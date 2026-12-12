"""在闲置的本地示例库读取指定练习的音调，传入测试游戏目录。不写入任何内容。"""
import pathlib, sqlite3, sys, contextlib
source=(pathlib.Path(sys.argv[1])/'Save/study-adventure/demo/collection.anki2').resolve()
keys=['森','時間','星','風','目','足']
with contextlib.closing(sqlite3.connect(source.as_uri()+'?mode=ro',uri=True)) as db:
    for word in keys:
        for row in db.execute('select flds from notes where flds like ?', (word+'\x1f%',)):
            pitch=row[0].split('\x1f')[5]
            print(word, pitch, ' '.join(f'U+{ord(c):04X}' for c in pitch))
