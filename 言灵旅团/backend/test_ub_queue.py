import copy
import unittest
import study_burst as ub
from study_volley import choose_hand

class QueueTests(unittest.TestCase):
    def setUp(self):
        self.s=dict(frame=dict(outcome='ONGOING',revision=3,units=[dict(unit_id='a',side='PLAYER',hp=10,slot=0),dict(unit_id='b',side='PLAYER',hp=10,slot=1)]),
                    charge={'a':12,'b':10},action=dict(id='normal',actor='a',kind='normal',ratings=[3,3],correct=2),
                    hand=[dict(id=i,note_id=i,new=True,token=str(i)) for i in range(2)],selected=None,next_slot=-1,pending_end=None,used=2,cfg={'limit':100})
        self.pool=[dict(id=i,note_id=i,new=True,token=str(i)) for i in range(10)]
    def request(self,actor='a',rid='request'):
        return ub.request(self.s,dict(actor=actor,request=rid),lambda:None,lambda:copy.deepcopy(self.s))
    def activate(self):return ub.activate(self.s,lambda:self.pool,choose_hand,lambda:None)
    def test_manual_only_and_remainder(self):
        ub.sync(self.s);self.assertTrue(self.s['action']['can_ub']);self.assertFalse(self.activate())
        self.request();self.request();self.assertEqual(len(ub.pending(self.s)),1)
        self.assertTrue(self.activate());self.assertEqual(self.s['charge']['a'],2)
        self.request();self.assertEqual(self.s['charge']['a'],2)
    def test_cross_actor_queue_no_nested_overlay(self):
        original=copy.deepcopy(self.s['hand']);self.request('b');self.assertTrue(self.activate())
        self.assertEqual(self.s['action']['actor'],'b');self.request('a','next')
        self.assertFalse(self.activate());self.assertEqual(self.s['suspended']['hand'],original)
        ub.finish(self.s,self.s['action']);ub.resume(self.s,lambda:None)
        self.assertEqual(self.s['action']['id'],'normal');self.assertTrue(self.activate())
        self.assertEqual(self.s['suspended']['action']['id'],'normal')
    def test_front_selection_and_tokens_restore(self):
        self.s['selected']=dict(request='front',token='0',flipped=False)
        original=copy.deepcopy(self.s);self.request();self.assertTrue(self.activate())
        self.s['frame']['revision']=4;ub.finish(self.s,self.s['action']);ub.resume(self.s,lambda:None)
        self.assertEqual(self.s['hand'],original['hand']);self.assertEqual(self.s['selected'],original['selected'])
        ub.resume(self.s,lambda:None);self.assertEqual(self.s['charge']['a'],2)
    def test_back_and_commit_are_not_interrupted(self):
        self.s['selected']=dict(flipped=True);self.request();self.assertFalse(self.activate())
        self.s['selected']=None;self.s['pending']={'request':'rating'};self.assertFalse(self.activate())
        self.s['pending']=None;self.s['pending_action']={'command_id':'attack'};self.assertFalse(self.activate())
    def test_insufficient_cards_does_not_charge(self):
        self.pool=self.pool[:4];self.request();self.assertFalse(self.activate())
        self.assertEqual(self.s['charge']['a'],12);self.assertEqual(self.s['ub_requests'][0]['state'],'cancelled')
    def test_sibling_and_new_quota_reserved(self):
        self.pool=self.pool[:6];self.pool[-1]['note_id']=0
        self.request();self.assertFalse(self.activate())
        self.s['ub_requests']=[];self.pool[-1]['note_id']=5;self.s['cfg']['limit']=7
        self.request();self.assertFalse(self.activate())
    def test_enemy_boundary_revision_is_rebased(self):
        self.s['action']=None;self.s['hand']=[];self.s['pending_end']=dict(command_id='end.3',expected_revision=3)
        self.request();self.assertTrue(self.activate());self.s['frame']['revision']=4
        ub.finish(self.s,self.s['action']);ub.resume(self.s,lambda:None)
        self.assertEqual(self.s['pending_end']['expected_revision'],4)
    def test_terminal_ub_discards_normal_and_cancels_queue(self):
        self.request();self.assertTrue(self.activate());self.request('b','next')
        self.s['frame']['outcome']='WIN';ub.finish(self.s,self.s['action']);ub.resume(self.s,lambda:None)
        self.assertIsNone(self.s['action']);self.assertEqual(self.s['hand'],[]);self.assertFalse(ub.pending(self.s))

if __name__=='__main__':unittest.main()
