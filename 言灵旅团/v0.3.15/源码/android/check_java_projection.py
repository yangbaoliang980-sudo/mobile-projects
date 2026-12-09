"""Compare JVM projection with official protobuf, including malformed inputs."""
import os,sys,subprocess,struct,json,random
from pathlib import Path
os.environ['PROTOCOL_BUFFERS_PYTHON_IMPLEMENTATION']='python'
sys.path.insert(0,r'D:\文档\anki\app_packages')
from anki.collection import Collection
from anki import scheduler_pb2,cards_pb2
root=Path(r'D:\YanlingAndroid\projection-test')
jar=next(Path(r'D:\YanlingAndroid\gradle-cache\caches\modules-2\files-2.1\com.google.protobuf\protobuf-javalite').glob('*/*/*.jar'))
source=Path(r'D:\YanlingAndroid\engine-probe\app\src\main\java\com\yanlingbrigade\mobile\QueueProjection.java')
subprocess.run([r'D:\YanlingAndroid\tools\jdk\bin\javac.exe','-cp',str(jar),'-d',str(root),str(source),str(root/'ProjectionHarness.java')],check=True)
def run(wire):
    (root/'input.bin').write_bytes(wire)
    result=subprocess.run([r'D:\YanlingAndroid\tools\jdk\bin\java.exe','-cp',str(root)+';'+str(jar),'ProjectionHarness',str(root/'input.bin'),str(root/'output.bin')],capture_output=True)
    return result,list(struct.iter_unpack('>8q2i',(root/'output.bin').read_bytes())) if result.returncode==0 else []
fields=('id','note_id','deck_id','queue','reps','due','lapses','mtime_secs')
def check(wire):
    original=scheduler_pb2.QueuedCards.FromString(wire)
    status,rows=run(wire);assert status.returncode==0,status.stderr
    assert len(rows)==len(original.cards)
    for expected,row in zip(original.cards,rows):
        assert row[:8]==tuple(getattr(expected.card,k) for k in fields)
        rebuilt=scheduler_pb2.QueuedCards.QueuedCard.FromString(wire[row[8]:row[8]+row[9]])
        assert expected==rebuilt
    return len(rows)
col=Collection(r'D:\YanlingAndroid\private-performance-copy\collection.anki2')
try:
    col.decks.select(col.decks.id('NEW-JLPT',create=False))
    sizes=col.sched.get_queued_cards(fetch_limit=1)
    req=scheduler_pb2.GetQueuedCardsRequest(fetch_limit=max(1,sizes.learning_count+sizes.review_count+sizes.new_count))
    raw=col._backend.get_queued_cards_raw(req.SerializeToString())
finally:col.close()
count=check(raw)
rng=random.Random(247);fixture=scheduler_pb2.QueuedCards()
for i in range(500):
    card=fixture.cards.add().card
    for name in fields:
        if name in ('queue','due'):v=rng.choice([-2**31,-3,-2,-1,0,1,2,3,2**31-1])
        elif name in ('reps','lapses'):v=rng.choice([0,1,2**32-1])
        else:v=rng.choice([-2**63,-1,0,1,2**63-1])
        setattr(card,name,v)
    card.custom_data='原始状态🙂';card.memory_state.stability=12.3
    fixture.cards[-1].states.current.normal.review.scheduled_days=3
synthetic=check(fixture.SerializeToString()+b'\xa0\x06\x01')
for wire in (b'\x0a\x7f',b'\x0a\x02\x0a\x7f',b'\x0a\x03\x0a\x01\x08',b'\x0c'):
    status,_=run(wire);assert status.returncode!=0
report={'passed':True,'real_native_entries':count,'synthetic_boundary_entries':synthetic,'malformed_rejected':4,'original_entry_bytes_preserved':True}
(root/'verification.json').write_text(json.dumps(report),encoding='utf8')
print(json.dumps(report))
