"""Synthetic native Anki probe. Contains no game source, accounts or personal data."""
import json,platform,sys,tempfile
from pathlib import Path
from anki.collection import Collection
from anki import _rsbridge
from anki.scheduler_pb2 import CardAnswer

def run(directory):
    path=Path(directory)/'collection.anki2'
    c=Collection(str(path))
    try:
        model=c.models.by_name('Basic')
        for i in range(8):
            n=c.new_note(model);n['Front']='Probe '+str(i);n['Back']='Synthetic answer '+str(i);c.add_note(n,1)
        for rating in (1,2,3,4):
            q=c.sched.get_queued_cards(fetch_limit=1);assert len(q.cards)==1
            entry=q.cards[0];card=c.get_card(entry.card.id)
            assert card.question() and card.answer()
            card.start_timer()
            a=c.sched.build_answer(card=card,states=entry.states,rating=[CardAnswer.AGAIN,CardAnswer.HARD,CardAnswer.GOOD,CardAnswer.EASY][rating-1])
            c.sched.answer_card(a)
        before=c.db.scalar('select count(*) from revlog');assert before==4
        c.undo();assert c.db.scalar('select count(*) from revlog')==3
        ids=c.db.list('select id from cards order by id')
    finally:c.close()
    c=Collection(str(path))
    try:
        assert c.db.scalar('select count(*) from revlog')==3
        assert c.db.list('select id from cards order by id')==ids
        assert c.db.all('pragma integrity_check')==[['ok']]
    finally:c.close()
    return {'platform':sys.platform,'machine':platform.machine(),'buildhash':_rsbridge.buildhash(),
            'ratings':[1,2,3,4],'undo_remaining_reviews':3,'restart_and_integrity':True,
            'device_acceptance':False,'scope':'Synthetic native-engine probe only'}

if __name__=='__main__':
    with tempfile.TemporaryDirectory(prefix='yl-engine-probe-') as directory:result=run(directory)
    output=Path(sys.argv[1] if len(sys.argv)>1 else 'engine-report.json')
    output.write_text(json.dumps(result,indent=2),encoding='utf8');print(json.dumps(result))
