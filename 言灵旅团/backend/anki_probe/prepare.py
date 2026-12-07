"""Prepare only a fresh, synthetic Anki base for the installed desktop."""
import json, os, sys, site, uuid
from pathlib import Path
site.addsitedir(os.environ["YL_ANKI_PACKAGES"])
from aqt.profiles import ProfileManager
from anki.collection import Collection
from anki.lang import set_lang
base=Path(sys.argv[1])
base.mkdir(parents=True,exist_ok=False)
set_lang("en_US")
pm=ProfileManager(base)
pm.setupMeta()
pm.setLang("en_US")
name="YL-S04"
pm.create(name); pm.load(name)
pm.profile["autoSync"]=False; pm.meta["checkForUpdates"]=False
pm.save()
col=Collection(str(Path(pm.profileFolder())/"collection.anki2"))
mapped_cards = {}
words=[("守る","まもる · 保护、守护"),("猫","ねこ · 猫"),("山","やま · 山"),("読む","よむ · 读"),("明るい","あかるい · 明亮"),("水","みず · 水"),("走る","はしる · 跑"),("静か","しずか · 安静"),("本を読む","读书")]
for front,back in words:
    note=col.new_note(col.models.current())
    note.fields[:]=[front,back]
    col.add_note(note,1)
    if front == '守る':
        mapped_cards.update({str(cid): 'word.ja.mamoru' for cid in note.card_ids()})
col.close()
(base/"yl-s04-test.json").write_text(json.dumps({"lab_generation":str(uuid.uuid4()),"project_cards":mapped_cards}),encoding="utf-8")

