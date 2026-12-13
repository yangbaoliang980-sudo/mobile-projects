"""python -B single_cases.py BACKEND [MODULE_OVERLAY]. Synthetic states only, no Anki or personal archive."""
from pathlib import Path
from copy import deepcopy
import sys,unittest,json
sys.path[:0]=[str(Path(a).resolve(strict=True)) for a in reversed(sys.argv[1:])]
import study_adventure as api
import study_volley as volley
import study_burst as burst

def state(stage=1):
    units=[dict(unit_id=k,definition_id='demo',side='PLAYER' if i<2 else 'ENEMY',slot=i%2,hp=80) for i,k in enumerate('abcd')]
    s=dict(frame=dict(units=units,outcome='ONGOING',revision=1,turn=1),
           admission=dict(party=dict(study_mode=volley.MODE),stage_id=f'MOCK_P07_STAGE_{stage:03d}'),
           single_strike=True,review_rules='manual-v1',chapter=True,log=[],used=0,cfg={'limit':20},pending=None,selected=None)
    volley.initialize(s)
    volley.set_hand(s,[])
    return s
def cards(n):return [dict(id=i+1,token=str(i+1),note_id=i+1,new=False) for i in range(n)]
def engine(s):
    def call(op,**payload):
        def native(*args,**kwargs):raise AssertionError('unexpected card operation')
        def battle(cmd):
            before=deepcopy(s['frame'])
            assert cmd['expected_revision']==before['revision']
            before['revision']+=1
            return dict(frame=before,receipt={'command_id':cmd['command_id']},events=[])
        return volley.handle(s,dict(op=op,**payload),None,native,battle,lambda:None,lambda:None)
    return call
def queue(s,actor='a',rid='1'):engine(s)('ub',actor=actor,request=rid)
def advance(s):engine(s)('recover')
def flip(s):
    s['selected']=dict(token=s['hand'][0]['token'],target='c',request='front',flipped=True)
    return deepcopy(s['selected'])
def ub_start(s):
    advance(s)
    assert s['pending_action'] and s['action']['kind']=='ub' and s['action']['required']==0
    assert not s['hand'] and not s.get('selected') and not s['action']['ratings']
def done(s):
    advance(s)
    assert s['overlay_exit']
    advance(s)
    assert not s.get('overlay_exit') and not s.get('suspended')

class Strike(unittest.TestCase):
    def test_single_even_when_full_pool(self):
        s=state()
        for n in range(9):
            volley.set_hand(s,volley.choose_hand(s,cards(n)))
            self.assertEqual(len(s['hand']),min(n,1))
            self.assertEqual(s['action']['required'],1)
            self.assertFalse(volley.can_short_finish(s))
    def test_no_bypass_new_card_allowance(self):
        s=state();s['used']=20
        self.assertEqual(volley.choose_hand(s,[dict(c,new=True) for c in cards(3)]),[])
        self.assertEqual(len(volley.choose_hand(s,cards(3))),1)
    def test_unchanged_old_hand(self):
        s=state();s.pop('single_strike')
        for n in range(1,8):
            volley.set_hand(s,volley.choose_hand(s,cards(n)))
            self.assertEqual(len(s['hand']),min(n,4))
            self.assertEqual(s['action']['required'],len(s['hand']))
            self.assertEqual(volley.charge_gain(s,3),1)
    def test_first_four_do_not_fabricate_follow_up(self):
        for i in range(1,5):
            s=state(i)
            count=0
            def native(op,**kw):
                nonlocal count
                self.assertEqual(op,'pool');count+=1
                return dict(cards=cards(5))
            s.update(source=dict(demo=True),scope='demo')
            s['action'].update(ratings=[1],correct=0)
            s['charge']['a']+=volley.charge_gain(s,1)
            volley.prepare_attack(s)
            def battle(cmd):
                self.assertEqual(cmd['payload']['card_instance_id'],'volley.normal.4')
                return dict(frame=dict(s['frame'],revision=2),receipt={},events=[])
            volley.handle(s,dict(op='recover'),None,native,battle,lambda:None,lambda:None)
            self.assertEqual(count,1)
            self.assertEqual(len(s['action_log']),1)
            self.assertFalse(s.get('pending_action'))
            self.assertEqual(s['action']['actor'],'b')
            self.assertEqual(s['action']['ratings'],[])
            self.assertEqual(len(s['hand']),1)
            self.assertEqual(s['charge']['b'],6 if i==4 else 0)
    def test_sentry_hint_without_automatic_attack(self):
        s=state(3);s['frame']['sentry']=dict(completed=2,trigger=3,resolution=None)
        initial=deepcopy(s);self.assertTrue(api.sentry_alert(s));self.assertEqual(s,initial)
        self.assertFalse(s.get('sentry_wait'))
        for name,value in [('pending',True),('closed',True),('selected',dict(flipped=True)),('single_strike',False)]:
            self.assertFalse(api.sentry_alert(dict(s,**{name:value})))
        for change in [dict(completed=1),dict(completed=3),dict(resolution='interrupted')]:
            f=dict(s['frame'],sentry=dict(s['frame']['sentry'],**change))
            self.assertFalse(api.sentry_alert(dict(s,frame=f)))
    def test_fourth_stage_tp_and_remainder(self):
        s=state(4);self.assertEqual(s['charge'],dict(a=6,b=6))
        s['charge']['a']+=volley.charge_gain(s,1);burst.sync(s)
        self.assertTrue(s['action']['can_ub'])
        queue(s);ub_start(s);done(s)
        self.assertEqual(s['charge'],dict(a=0,b=6))
        with self.assertRaises(ValueError):queue(s,rid='retry')
    def test_no_card_no_native_calls_no_energy_refund(self):
        s=state();s['charge']['a']=12;s['draw_issue']='still waiting';s['used']=20
        queue(s);queue(s);queue(s,rid='another')
        self.assertEqual(len(burst.pending(s)),1)
        ub_start(s);self.assertFalse(s.get('draw_issue'))
        s=json.loads(json.dumps(s))
        self.assertEqual(s['pending_action']['payload']['card_instance_id'],'volley.ub.4')
        done(s);queue(s)
        self.assertEqual(s['charge']['a'],2)
        self.assertEqual(s['used'],20);self.assertEqual(s['draw_issue'],'still waiting')
        self.assertEqual(s['log'],[]);self.assertEqual(len(s['action_log']),1)
        self.assertEqual(api.study_action_details(s),[])
    def test_legacy_mid_group_ub_uses_no_new_cards(self):
        s=state();s.pop('single_strike');s['charge']['b']=10
        s['hand']=cards(2);s['action'].update(required=4,ratings=[3,1],correct=1)
        original=deepcopy(s);queue(s,'b');ub_start(s);done(s)
        self.assertEqual(s['action'],original['action'])
        self.assertEqual(s['hand'],original['hand'])
    def test_rebase_enemy_turn_after_two_ubs(self):
        s=state();s['action']=None;s['pending_end']=dict(command_id='end',expected_revision=1)
        s['charge']=dict(a=10,b=12);queue(s);queue(s,'b','2')
        ub_start(s);done(s)
        self.assertEqual(s['pending_end']['expected_revision'],2)
        ub_start(s);done(s)
        self.assertEqual(s['pending_end']['expected_revision'],3)
        self.assertEqual(s['charge'],dict(a=0,b=2))
        self.assertEqual([r['action']['actor'] for r in s['action_log']],['a','b'])
    def test_front_retargeted_after_ub(self):
        s=state();s['hand']=cards(1);s['charge']['b']=10
        sel=flip(s);s['selected']['flipped']=False
        queue(s,'b');ub_start(s)
        s['frame']['units'][2]['hp']=0
        done(s);self.assertEqual(s['selected']['target'],'d')
        self.assertEqual(s['selected']['request'],sel['request'])
        self.assertEqual(s['hand'],cards(1))
    def test_no_activation_between_flip_and_rate(self):
        s=state();s['hand']=cards(1);s['charge']['a']=12
        sel=flip(s);queue(s);advance(s)
        self.assertEqual(s['selected'],sel)
        self.assertEqual(s['charge']['a'],12)
        self.assertEqual(len(burst.pending(s)),1)
    def test_full_charge_does_not_cast_automatically(self):
        s=state();s['hand']=cards(1);s['charge']['a']=20
        advance(s);self.assertFalse(burst.pending(s))
        queue(s);ub_start(s);done(s)
        self.assertEqual(s['charge']['a'],10)
        self.assertTrue(s['action']['can_ub'])
        advance(s);self.assertEqual(len(s['action_log']),1)
        queue(s,rid='2');ub_start(s);done(s)
        self.assertEqual(s['charge']['a'],0)
        self.assertFalse(s['action']['can_ub'])
    def test_queued_actor_died_before_release(self):
        s=state();s['hand']=cards(1);s['charge']['b']=10
        queue(s,'b');s['frame']['units'][1]['hp']=0;advance(s)
        self.assertFalse(burst.pending(s))
        self.assertEqual(s['charge']['b'],10)
        self.assertEqual(s['ub_requests'][0]['state'],'cancelled')
    def test_terminal_ub_cancels_remaining_requests(self):
        s=state();s['charge']=dict(a=10,b=10);queue(s);queue(s,'b','2')
        ub_start(s);s['frame']['outcome']='WIN'
        done(s);self.assertFalse(s['action']);self.assertFalse(burst.pending(s))
        self.assertEqual(s['charge'],dict(a=0,b=10))
        self.assertFalse(s.get('pending_end'))
    def test_labyrinth_ub_hits_rear(self):
        s=state();s['labyrinth']='sample';s['frame']['units'][0]['definition_id']='MOCK_P03_CHAR_C'
        s['charge']['a']=10;queue(s);ub_start(s)
        self.assertEqual(s['pending_action']['payload']['target_ids'],['d'])
        done(s)
    def test_accuracy_window(self):
        s=state()
        def add(kind,r):s['action_log'].append(dict(action=dict(kind=kind,ratings=r)))
        for r in [1,3,1]:add('normal',[r])
        add('ub',[]);self.assertEqual(api.recent_volley_accuracy(s),0.0)
        add('normal',[3]);add('ub',[]);self.assertEqual(api.recent_volley_accuracy(s),.5)
        add('normal',[3]);self.assertEqual(api.recent_volley_accuracy(s),.75)
        s.pop('single_strike');add('normal',[1,1,1,3]);add('ub',[])
        self.assertEqual(api.recent_volley_accuracy(s),.25)

if __name__=='__main__':unittest.main(argv=[__file__,'-v'])
