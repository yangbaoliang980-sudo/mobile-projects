import os,sys,time,json,random
os.environ['PROTOCOL_BUFFERS_PYTHON_IMPLEMENTATION']='python'
os.environ['YL_ANKI_PACKAGES']=r'D:\文档\anki\app_packages'
sys.path.insert(0,r'D:\拓展使用\言灵旅团-iOS工作区')
import site
site.addsitedir(os.environ['YL_ANKI_PACKAGES'])
from anki.collection import Collection
from anki import scheduler_pb2,cards_pb2
import mobile_queue
col=Collection(r'D:\YanlingAndroid\private-performance-copy\collection.anki2')
try:
    col.decks.select(col.decks.id('NEW-JLPT',create=False))
    sizes=col.sched.get_queued_cards(fetch_limit=1)
    limit=max(1,sizes.learning_count+sizes.review_count+sizes.new_count)
    request=scheduler_pb2.GetQueuedCardsRequest(fetch_limit=limit)
    raw=col._backend.get_queued_cards_raw(request.SerializeToString())
    original=scheduler_pb2.QueuedCards.FromString(raw)
    lazy=mobile_queue._Queue.FromString(raw)
    for card,wire in zip(original.cards,lazy.entries):
        assert cards_pb2.Card(id=card.card.id).SerializeToString() in wire
    samples=random.Random(246).sample(list(original.cards),min(24,len(original.cards)))
    for target in samples:
        marker=cards_pb2.Card(id=target.card.id).SerializeToString()
        found=[mobile_queue.Entry(w) for w in lazy.entries if marker in w]
        exact=[v for v in found if v.card.id==target.card.id]
        assert len(exact)==1 and exact[0].card==target.card and exact[0].states==target.states
    result={}
    target=samples[0].card.id
    for compact in (False,True):
        values=[]
        for _ in range(3):
            start=time.perf_counter()
            entries=mobile_queue.queued_cards(col,limit,target_id=target if compact else None)
            selected=next(e for e in entries if e.card.id==target)
            states=selected.states
            values.append(round((time.perf_counter()-start)*1000,1))
        result['prefilter' if compact else 'prior_lazy']=values
    result.update(passed=True,canonical_entries=len(original.cards),exact_target_samples=len(samples))
    print(json.dumps(result))
finally:col.close()
