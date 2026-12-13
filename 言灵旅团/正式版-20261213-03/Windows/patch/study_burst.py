"""Manual UB queue and one durable suspension layer; no nested card stacks."""
import copy
import uuid

def pending(s):
    return [r for r in s.get('ub_requests',[]) if r['state']=='queued']

def sync(s):
    s.setdefault('ub_requests',[])
    a=s.get('action')
    if a:
        a['charge']=s['charge'].get(a['actor'],0)
        a['can_ub']=a['charge']>=10 and not any(r['actor']==a['actor'] and r['state'] in ('queued','active') for r in s['ub_requests'])

def request(s,b,save,public):
    sync(s)
    rid=b.get('request');actor=b.get('actor')
    if not isinstance(rid,str) or not 1<=len(rid)<=100:raise ValueError('UB 请求标记无效')
    prior=next((r for r in s['ub_requests'] if r['id']==rid),None)
    if prior:
        if prior['actor']!=actor:raise ValueError('UB 请求与原角色不同')
        return public()
    if s['frame']['outcome']!='ONGOING' or s.get('closed'):raise ValueError('战斗已结束')
    if not any(u['unit_id']==actor and u['side']=='PLAYER' and u['hp']>0 for u in s['frame']['units']):raise ValueError('UB 角色不可用')
    if any(r['actor']==actor and r['state'] in ('queued','active') for r in s['ub_requests']):return public()
    if s['charge'].get(actor,0)<10:raise ValueError('UB 尚未充满')
    s['ub_requests'].append(dict(id=rid,actor=actor,state='queued'))
    s['ub_notice']='';sync(s);save();return public()

def activate(s,pool,choose_hand,save):
    if s.get('suspended') or s.get('overlay_exit') or s.get('pending') or s.get('pending_action'):return False
    if (s.get('action') or {}).get('kind')=='ub':return False
    manual=s.get('review_rules')=='manual-v1'
    if s.get('selected') and s['selected'].get('flipped'):return False
    for r in pending(s):
        alive=any(u['unit_id']==r['actor'] and u['hp']>0 for u in s['frame']['units'])
        if not alive or s['frame']['outcome']!='ONGOING':
            r.update(state='cancelled',reason='角色无法行动或战斗已结束');save();continue
        if s['charge'].get(r['actor'],0)<10:
            r.update(state='cancelled',reason='UB 尚未充满');sync(s);save();continue
        hand=[]
        if not manual:
            available=pool()
            held=s.get('hand',[])
            ids={c['id'] for c in held}
            notes={c.get('note_id',c['id']) for c in held}
            notes.update(c.get('note_id',c['id']) for c in available if c['id'] in ids)
            candidates=[c for c in available if c['id'] not in ids and c.get('note_id',c['id']) not in notes]
            allowance=dict(s,used=s['used']+sum(bool(c['new']) for c in held))
            hand=choose_hand(allowance,candidates,require_full=True)
            if len(hand)!=4:
                count=len(choose_hand(dict(allowance,review_rules='manual-v1'),candidates))
                r.update(state='cancelled',reason=f'UB 尚缺 {4-count} 张额外词卡，能量已保留。')
                s['ub_notice']=r['reason'];sync(s);save();continue
        s['suspended']={k:copy.deepcopy(s.get(k)) for k in ('action','hand','selected','next_slot','pending_end')}
        s['suspended']['id']=r['id']
        if manual:s['suspended']['draw_issue']=s.pop('draw_issue','')
        s['charge'][r['actor']]-=10;r['state']='active'
        s['action']=dict(id=uuid.uuid4().hex,actor=r['actor'],kind='ub',correct=0,ratings=[],charge=s['charge'][r['actor']],can_ub=False,request_id=r['id'])
        s['hand']=hand;s['selected']=None;s['pending_end']=None;s['ub_notice']=''
        if manual:
            # Persist charge, suspension and one idempotent battle command
            # together. No queue query, Anki rating or review receipt.
            from study_volley import prepare_attack
            s['action']['required']=0
            prepare_attack(s)
        sync(s);save();return True
    return False

def finish(s,action):
    r=next(r for r in s['ub_requests'] if r['id']==s['suspended']['id'])
    r['state']='completed'
    s['overlay_exit']=r['id']
    s['pending_action']=None;s['selected']=None;s['hand']=[]
    # Hold the suspended action until the visual layer has exited. A replayed
    # recovery restores it without submitting another battle command.
    if s['frame']['outcome']!='ONGOING':
        for queued in pending(s):queued.update(state='cancelled',reason='战斗结束')

def resume(s,save):
    if not s.get('overlay_exit'):return
    original=s.pop('suspended')
    if s['frame']['outcome']=='ONGOING':
        for key in ('action','hand','selected','next_slot','pending_end'):s[key]=original[key]
        if 'draw_issue' in original:s['draw_issue']=original['draw_issue']
        if (s.get('selected') or {}).get('target') and not any(u['unit_id']==s['selected']['target'] and u['hp']>0 for u in s['frame']['units']):
            new_target=min((u for u in s['frame']['units'] if u['side']=='ENEMY' and u['hp']>0),key=lambda u:u['slot'])
            s['selected']['target']=new_target['unit_id']
        if s.get('pending_end'):
            rev=s['frame']['revision']
            s['pending_end'].update(command_id='volley.end.'+str(rev),expected_revision=rev)
        a=s.get('action')
        if a and not any(u['unit_id']==a['actor'] and u['hp']>0 for u in s['frame']['units']):
            s['next_slot']=next(u['slot'] for u in s['frame']['units'] if u['unit_id']==a['actor'])
            s['hand']=[];s['action']=None;s['selected']=None
            from study_volley import new_action
            new_action(s)
    else:
        s['action']=None;s['hand']=[];s['selected']=None;s['pending_end']=None
        s.pop('sentry_wait',None)
    s['overlay_exit']=None;sync(s);save()
