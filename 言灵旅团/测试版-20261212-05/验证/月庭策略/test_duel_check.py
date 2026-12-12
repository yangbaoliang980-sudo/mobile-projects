"""Usage: python -B test_duel_check.py <03/验证/W13> <backend> <local Anki packages>."""
from pathlib import Path
from unittest.mock import patch
import sys,unittest,json
if not __debug__:raise SystemExit('Use unoptimized Python')
w13,backend,anki=map(lambda v:Path(v).resolve(strict=True),sys.argv[1:])
sys.path.insert(0,str(w13))
with patch.object(sys,'argv',[sys.argv[0],str(backend),'--anki',str(anki)]):
    import duel_undo as base

class Receipt(unittest.TestCase):
    setUp=base.DuelUndo.setUp
    grades=base.DuelUndo.grades
    send=base.DuelUndo.send
    play=base.DuelUndo.play
    assert_state=base.DuelUndo.assert_state
    checks=0
    audits=0
    damage=''
    def native(self,op,**kw):
        if op=='audit':
            self.audits+=1
            src=kw.pop('source')
            self.assertEqual(src,self.source)
            return base.study_queue.main(dict(op=op,**src,**kw))
        if op=='check':self.checks+=1
        result=base.DuelUndo.native(self,op,**kw)
        if op=='rate' and self.damage:
            self.corrupt(Path(kw['proof']),self.damage)
        return result
    def corrupt(self,path,kind):
        result=base.read(path)
        row=result['review']
        if kind=='truncated':path.write_text('{',encoding='utf-8')
        elif kind=='null':path.write_text('null',encoding='utf-8')
        elif kind=='missing':path.unlink()
        elif kind.startswith('no_intent'):
            path.with_suffix('.intent').unlink()
            if kind.endswith('invalid'):
                row[0]+=1000
                result.pop('queue',None)
                base.atomic_json(path,result)
        elif kind=='wrong_plan':
            row[0]+=1000
            base.atomic_json(path.with_suffix('.intent'),row)
        elif kind=='wrong_target':
            row[1]+=1
            base.atomic_json(path.with_suffix('.intent'),row)
        else:
            if kind=='wrong_card':row[1]+=1
            elif kind=='other_id':row[0]+=1000
            elif kind=='wrong_rating':row[2]=1
            else:raise AssertionError(kind)
            base.atomic_json(path,result)
    def run_scenario(self,kind,interrupt=True,blocked=False):
        request=self.play()
        self.send('flip',request=request,swipe=3)
        self.fail_after_proof=interrupt
        proof=self.path.parent/(request+'.json')
        if interrupt:
            with self.assertRaises(OSError):
                self.send('rate',request=request,rating=3)
            self.corrupt(proof,kind)
            before=self.path.read_bytes()
            if blocked:
                for _ in range(2):
                    with self.assertRaises(ValueError):self.send('open')
                    self.assertEqual(before,self.path.read_bytes())
                self.assertEqual(self.grades(),[3])
                self.assertEqual(self.writes,[3])
                return
            view=self.send('open')
        else:
            self.damage=kind
            view=self.send('rate',request=request,rating=3)
        if kind=='no_intent':
            self.assert_state([3])
            self.assertEqual((self.audits,self.checks),(1,0))
            return
        plan=base.read(proof.with_suffix('.intent'))
        self.assert_state([3])
        self.assertEqual(base.read(proof)['review'],plan)
        self.assertEqual(view['studyCommit']['reviewId'],plan[0])
        replay=self.send('rate',request=request,rating=3)
        self.assertEqual(replay['studyCommit'],view['studyCommit'])
        self.assert_state([3])
        self.assertEqual(self.checks,1 if interrupt or kind else 0)

for fault in ('truncated','null','missing','other_id','wrong_card','wrong_rating','wrong_plan','wrong_target','no_intent','no_intent_invalid'):
    setattr(Receipt,'test_restart_'+fault,lambda self,f=fault:self.run_scenario(f,True,f in ('wrong_plan','wrong_target','no_intent_invalid')))
for fault in ('','other_id','truncated','wrong_rating'):
    setattr(Receipt,'test_live_'+(fault or 'valid'),lambda self,f=fault:self.run_scenario(f,False))
if __name__=='__main__':unittest.main(argv=[sys.argv[0]],verbosity=2)
