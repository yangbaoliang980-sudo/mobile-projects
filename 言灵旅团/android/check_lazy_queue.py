import os,sys,time,json
os.environ['PROTOCOL_BUFFERS_PYTHON_IMPLEMENTATION']='python'
os.environ['YL_ANKI_PACKAGES']=r'D:\文档\anki\app_packages'
sys.path.insert(0,r'D:\拓展使用\言灵旅团-iOS工作区')
import site
site.addsitedir(os.environ['YL_ANKI_PACKAGES'])
from anki.collection import Collection
from anki import scheduler_pb2
from anki_probe import study_queue
import mobile_queue
path=r'D:\YanlingAndroid\private-performance-copy\collection.anki2'
col=Collection(path)
try:
    col.decks.select(col.decks.id('NEW-JLPT',create=False))
    sizes=col.sched.get_queued_cards(fetch_limit=1)
    request=scheduler_pb2.GetQueuedCardsRequest(fetch_limit=max(1,sizes.learning_count+sizes.review_count+sizes.new_count))
    raw=col._backend.get_queued_cards_raw(request.SerializeToString())
    expected=scheduler_pb2.QueuedCards.FromString(raw)
    lazy=mobile_queue._Queue.FromString(raw)
    assert len(expected.cards)==len(lazy.entries)
    for original,wire in zip(expected.cards,lazy.entries):
        entry=mobile_queue.Entry(wire)
        assert original.card==entry.card
        assert original.states==entry.states
    print('exact_native_card_and_states_matches',len(expected.cards))
    for name in ('new_count','learning_count','review_count'):assert getattr(lazy,name)==getattr(expected,name)
finally:col.close()
cfg=dict(decks=['NEW-JLPT'],children=True,fields={},rules=[],fallback='skip',due_only=True,sample_hand=True,combat_mode='volley-v3')
req=dict(file=path,demo=False,op='pool',cfg=cfg,text_only=True)
result={}
for compact in (False,True):
    values=[]
    for _ in range(3):
        start=time.perf_counter()
        cards=study_queue.main(req,retain_review=compact)['cards']
        assert len(cards)==8
        values.append(round((time.perf_counter()-start)*1000,1))
    result['lazy' if compact else 'original']=values
print(json.dumps(result))
from pathlib import Path
Path(r'D:\YanlingAndroid\private-performance-copy\lazy-queue-results.json').write_text(json.dumps(result),encoding='utf8')
