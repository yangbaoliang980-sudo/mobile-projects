"""Lazy decoding of native queue entries for the embedded Python host.

Length-delimited protobuf messages and bytes have identical wire encoding.
Keep scheduling states opaque until an actual answer needs them; all card
eligibility and scheduling data still come from the same native queue call.
"""
from google.protobuf import descriptor_pb2, descriptor_pool, message_factory
from anki import cards_pb2, scheduler_pb2
import sys,struct
from collections import namedtuple

CardSummary=namedtuple('CardSummary','id note_id deck_id queue reps due lapses mtime_secs')
_EXPECTED_FIELDS={'id':(1,3),'note_id':(2,3),'deck_id':(3,3),'queue':(8,17),
                  'reps':(12,13),'due':(9,17),'lapses':(13,13),'mtime_secs':(5,3)}
for _name,(_number,_type) in _EXPECTED_FIELDS.items():
    _field=cards_pb2.Card.DESCRIPTOR.fields_by_name[_name]
    if (_field.number,_field.type)!=(_number,_type):raise RuntimeError('Native card projection schema mismatch')

class ProjectedEntry:
    def __init__(self,wire,row):
        self.card=CardSummary(*row[:8])
        self._wire=wire
        self._offset,self._length=row[8:]

    @property
    def states(self):
        return Entry(self._wire[self._offset:self._offset+self._length]).states

def projected_entries(wire):
    from java import jclass,jarray,jbyte
    data=bytes(jclass('com.yanlingbrigade.mobile.QueueProjection').project(jarray(jbyte)(wire)))
    return (ProjectedEntry(wire,row) for row in struct.iter_unpack('>8q2i',data))

def _types():
    file=descriptor_pb2.FileDescriptorProto(name='yanling_lazy_queue.proto',package='yanling.mobile',syntax='proto3')
    file.dependency.append(cards_pb2.DESCRIPTOR.name)
    entry=file.message_type.add(name='Entry')
    entry.field.add(name='card',number=1,type=11,type_name='.anki.cards.Card',label=1)
    entry.field.add(name='states_wire',number=3,type=12,label=1)
    queue=file.message_type.add(name='Queue')
    queue.field.add(name='entries',number=1,type=12,label=3)
    for name,number in [('new_count',2),('learning_count',3),('review_count',4)]:
        queue.field.add(name=name,number=number,type=13,label=1)
    pool=descriptor_pool.Default()
    descriptor=pool.AddSerializedFile(file.SerializeToString())
    return tuple(message_factory.GetMessageClass(descriptor.message_types_by_name[name]) for name in ('Queue','Entry'))

_Queue,_Entry=_types()

class Entry:
    def __init__(self,wire):
        self._entry=_Entry.FromString(wire)
        self.card=self._entry.card

    @property
    def states(self):
        return scheduler_pb2.SchedulingStates.FromString(self._entry.states_wire)

def queued_cards(col,limit,target_id=None):
    request=scheduler_pb2.GetQueuedCardsRequest(fetch_limit=limit,intraday_learning_only=False)
    wire=col._backend.get_queued_cards_raw(request.SerializeToString())
    if hasattr(sys,'getandroidapilevel'):
        entries=projected_entries(wire)
        return (entry for entry in entries if target_id is None or entry.card.id==target_id)
    queue=_Queue.FromString(wire)
    entries=queue.entries
    if target_id is not None and target_id>0:
        # Native prost encodes Card.id as the canonical field-1 varint. Its
        # bytes must occur in an entry containing that card. This is only a
        # permissive prefilter: a coincidental match elsewhere is harmless,
        # because the full card, queue membership and token are still checked.
        # No cached scheduling states or eligibility decisions are reused.
        marker=cards_pb2.Card(id=target_id).SerializeToString()
        entries=(entry for entry in entries if marker in entry)
    return (Entry(entry) for entry in entries)
