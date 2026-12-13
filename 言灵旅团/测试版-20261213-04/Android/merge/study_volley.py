"""Durable character actions. Anki receipts and combat commands are independently idempotent."""
import copy
import json
import random
import time
import uuid
import study_burst as burst

MODE = 'volley-v3'

def flexible(s):
    return s.get('review_rules') == 'manual-v1'

def set_hand(s, hand, empty_reason=''):
    action = s.get('action')
    single=s.get('single_strike') or (action and action.get('short_finish'))
    if single:hand=hand[:1]
    s['hand'] = hand
    if flexible(s) and action and not action['ratings']:
        action['required'] = len(hand) or (1 if single else 4)
    s['draw_issue'] = '' if hand else (
        (empty_reason or '当前没有可用词卡。行动已保存，可检查到期卡或保存回营。')
        if flexible(s) else '所选范围目前不足四张可出战的到期词卡。')

def charge_gain(s, rating):
    # A new normal strike grants the TP of one whole legacy action.
    # The real Anki grade remains independent of combat strength and TP.
    if s.get('single_strike'):return 4
    return 1 if flexible(s) else int(rating == 3)

def shared_round(s):
    return flexible(s) and s.get('chapter') and s['admission']['stage_id'] in (
        'MOCK_P07_STAGE_001','MOCK_P07_STAGE_002','MOCK_P07_STAGE_003','MOCK_P07_STAGE_004')

def can_short_finish(s):
    if not flexible(s) or not s.get('chapter') or s['admission']['stage_id']!='MOCK_P07_STAGE_002':
        return False
    frame=s['frame'];action=s.get('action') or {}
    if (frame['outcome']!='ONGOING' or action.get('kind')!='normal' or action.get('ratings')
        or action.get('short_finish') or len(s.get('hand',[]))<2
        or any(s.get(key) for key in ('selected','pending','pending_action','pending_end','overlay_exit'))):
        return False
    living=[u for u in frame['units'] if u['side']=='ENEMY' and u['hp']>0]
    phase=frame.get('boss_pressure') or {}
    total=phase.get('total') or frame.get('wave_total',0)
    final=total>0 and (phase.get('phase') or frame.get('wave',0))==total
    return (len(living)==1 and living[0]['hp']<=16 and not living[0].get('shield')
            and final)

def prepare_attack(s):
    action=s['action']
    units=s['frame']['units']
    enemies=sorted((u for u in units if u['side']=='ENEMY' and u['hp']>0),key=lambda u:u['slot'])
    rear=(flexible(s) and s.get('labyrinth') and action['kind']=='ub' and
          any(u['unit_id']==action['actor'] and u['definition_id']=='MOCK_P03_CHAR_C' for u in units))
    target=enemies[-1] if rear else enemies[0]
    action['target']=target['unit_id']
    # 4 denotes the original manual damage tier, never a review count.
    power=4 if flexible(s) else action['correct']
    action['power']=power
    s['pending_action']=dict(command_id='volley.'+action['id'],kind='PLAY_CARD',expected_revision=s['frame']['revision'],
                             payload=dict(actor_id=action['actor'],target_ids=[target['unit_id']],card_instance_id='volley.'+action['kind']+'.'+str(power)))

def undo_candidate(s):
    a=s.get('action') or {};last=(s.get('log') or [None])[-1]
    if (not last or s.get('undo_available_request')!=last['request'] or s.get('closed') or s['frame']['outcome']!='ONGOING'
        or any(s.get(k) for k in ('selected','pending','pending_end','overlay_exit','timeline'))
        or s.get('pending_action') and not flexible(s)
        or last.get('action_id')!=a.get('id') or not a.get('ratings') or burst.pending(s)):
        return None
    return last['request']

def enabled(s):
    return bool(s and s['admission']['party'].get('study_mode') == MODE)

def choose_hand(s, pool, *, require_full=False, count=4, partial=False):
    if count <= 0:
        return []
    remaining = max(0, s['cfg']['limit'] - s['used'])
    # Sibling cards may be buried by Anki when their first sibling is rated.
    # Deal different notes so the remaining three cards stay reviewable.
    unique = {c.get('note_id',c['id']):c for c in pool}
    cards = list(unique.values())
    random.SystemRandom().shuffle(cards)
    size = 1 if s.get('single_strike') and not require_full else count
    chosen = []
    for card in cards:
        if card['new']:
            if remaining == 0:continue
            remaining -= 1
        chosen.append(card)
        if len(chosen) == size:return chosen
    return chosen if not require_full and (partial or flexible(s)) else []

def redraw_after_sync(s, pool):
    """Rebuild only unanswered cards, including an action suspended by UB."""
    layers = [layer for layer in (s, s.get('suspended')) if layer is not None]
    action_ids = {layer['action']['id'] for layer in layers if layer.get('action')}
    answered = [row['card'] for row in s['log'] if row.get('action_id') in action_ids]
    excluded = {card.get('note_id', card['id']) for card in answered}
    reserved_new = 0
    for layer in layers:
        action = layer.get('action')
        count = action.get('required', 4) - len(action['ratings']) if action else 0
        if s['frame']['outcome'] != 'ONGOING' or (layer is s and (s.get('overlay_exit') or s.get('sentry_wait'))):
            count = 0
        candidates = [card for card in pool if card.get('note_id', card['id']) not in excluded]
        layer['hand'] = choose_hand(dict(s, used=s['used'] + reserved_new), candidates, count=count, partial=True)
        if count > 0 and flexible(s) and not action['ratings']:
            action['required'] = len(layer['hand']) or action.get('required', 4)
        layer['selected'] = None
        excluded.update(card.get('note_id', card['id']) for card in layer['hand'])
        reserved_new += sum(bool(card['new']) for card in layer['hand'])
    s['draw_issue'] = '' if s['hand'] else '所选范围暂无可用词卡。当前评分和战斗进度已保存，可同步或检查到期词卡。'

def initialize(s):
    s.update(mode=MODE,charge={u['unit_id']:0 for u in s['frame']['units'] if u['side']=='PLAYER'},action_log=[],next_slot=-1)
    if shared_round(s) and s['admission']['stage_id'].endswith('_004'):
        s['charge']={actor:6 for actor in s['charge']}
    opening_charge=s['admission']['party'].get('encounter',{}).get('opening_charge',0)
    if opening_charge:
        s['charge']={actor:opening_charge for actor in s['charge']}
    sentry=s['admission']['party'].get('encounter',{}).get('sentry')
    if sentry:
        s['charge']={actor:sentry['charge'] for actor in s['charge']}
    new_action(s)

def new_action(s):
    actor = next((u for u in sorted(s['frame']['units'],key=lambda u:u['slot'])
                  if u['side']=='PLAYER' and u['hp']>0 and u['slot']>s['next_slot']),None)
    if actor is None:
        s['action']=None
        rev=s['frame']['revision']
        s['pending_end']=dict(command_id='volley.end.'+str(rev),kind='END_TURN',expected_revision=rev,payload={})
        return
    s['action']=dict(id=uuid.uuid4().hex,actor=actor['unit_id'],kind='normal',correct=0,ratings=[],
                     charge=s['charge'][actor['unit_id']],can_ub=s['charge'][actor['unit_id']]>=10)
    if s.get('single_strike'):s['action']['required']=1
    if s['admission']['party'].get('character_skills')=='learning-skills-v1':
        from character_skills import skill
        party=s['admission']['party']
        move=skill(actor['definition_id'],s['frame']['turn'],party.get('managed_characters',{}))
        if move:
            from character_skills import UNIQUE_VERSION,unique_skill
            member=next((m for m in party['members'] if m['unit_id']==actor['unit_id']),None)
            unique=unique_skill(actor['definition_id'],party.get('equipment_growth',{}).get(member['character_id'],{}).get('unique')) if member and party.get('unique_skill_version')==UNIQUE_VERSION and move['step']==1 else None
            s['action'].update(skill_name=unique['name'] if unique else move['name'],skill_effect=move['effect'])


def verified_review(pending, proof, s, native, live=None):
    """A replay validates Anki's own row. Never submit a rating to repair proof."""
    invalid='评分凭据无法与本次行动对应。进度已保留，请先核对原记录，勿重复评分。'
    intent=proof.with_suffix('.intent')
    def read(path):
        try:return json.loads(path.read_text(encoding='utf8'))
        except (FileNotFoundError,UnicodeError,ValueError,RecursionError):return None
    def valid(row):
        return (isinstance(row,list) and len(row)==3 and
                all(type(n) is int and n>0 for n in row) and
                row[1:]==[pending['card']['id'],pending['rating']])
    def receipt(data):
        row=data.get('review') if isinstance(data,dict) else None
        return row if valid(row) else None
    result=read(proof)
    row=receipt(result)
    args=dict(source=s['source'],scope=s['scope'])
    if intent.is_file():
        plan=read(intent)
        if not valid(plan):raise ValueError(invalid)
        # Preserve the in-process native undo window only when both files
        # match the response from the write that just completed.
        if row==plan and receipt(live)==plan:return result
        verified=native('check',proof=str(proof),**args)
        repaired=read(proof)
        if receipt(verified)==plan and receipt(repaired)==plan:return repaired
    elif row and not pending.get('intent_required'):
        # Historical records can lack an intent. Only a matching native row
        # allows the old pending operation to advance.
        audit=native('audit',reviews=[row],**args)
        if isinstance(audit,dict) and audit.get(str(row[0]))=='已核对':return result
    raise ValueError(invalid)

def apply_undo(s,save):
    last=s['log'][-1];request=last['request']
    a=s['action'];a['ratings'].pop();correct=int(last['rating']==3)
    a['correct']-=correct;s['charge'][a['actor']]-=charge_gain(s,last['rating'])
    s['used']-=int(last['card']['new'])
    s['hand'].insert(min(last.get('hand_index',0),len(s['hand'])),copy.deepcopy(last['card']))
    s['log'].pop();s.setdefault('undone_reviews',[]).append(last)
    s['pending_action']=None
    s['last_review_undo']=request;s['undo_available_request']=None;burst.sync(s);save()


def recover_undo(s,root,native,battle,save):
    # A crash after Anki undo but before the local save must not turn a
    # withdrawn last card into damage, or let a new card hide the interruption.
    request=undo_candidate(s)
    if not request:return
    entry=s['log'][-1]
    # Legacy actions without an embedded native receipt cannot be inferred.
    expected=(entry.get('review') or {}).get('review')
    if expected is None:return
    proof=root/s['id']/(request+'.json')
    intent=proof.with_suffix('.undoing');marker=proof.with_suffix('.undone')
    if not intent.exists() and not marker.exists():return
    error='上次撤回未能核对，进度已保留。请检查原资料库后再继续。'
    def read(path):
        try:return json.loads(path.read_text(encoding='utf8'))
        except (UnicodeError,ValueError,OSError,RecursionError):raise ValueError(error) from None
    def same(row):
        return isinstance(row,list) and all(type(n) is int and n>0 for n in row) and row==expected
    if not (same(expected) and len(expected)==3 and expected[1:]==[entry['card']['id'],entry['rating']]):raise ValueError(error)
    receipt=read(proof)
    if not (isinstance(receipt,dict) and same(receipt.get('review')) and same(read(intent))):raise ValueError(error)
    if marker.exists():
        done=read(marker)
        if not isinstance(done,dict) or not same(done.get('undone')):raise ValueError(error)
    status=native('undoStatus',source=s['source'],scope=s['scope'],review=expected)
    if not isinstance(status,dict) or not same(status.get('review')):raise ValueError(error)
    if status.get('state')=='present' and not marker.exists():
        # The interruption preceded the native commit. The original rating
        # remains valid, and this read-only check closed the old undo window.
        intent.unlink()
        return
    if status.get('state')!='removed':raise ValueError(error)
    if s.get('pending_action') and battle()['revision']!=s['frame']['revision']:raise ValueError(error)
    apply_undo(s,save)


def handle(s,b,root,native,battle,save,public):
    op=b['op']
    burst.sync(s)
    if op=='shortFinish':
        if (s.get('action') or {}).get('short_finish') and b.get('revision')==s['frame']['revision']:return public()
        if type(b.get('revision')) is not int or b['revision']!=s['frame']['revision'] or not can_short_finish(s):
            raise ValueError('当前不能使用一张词卡的收尾行动。请刷新战况。')
        s['action']['short_finish']=True
        set_hand(s,s['hand'])
        save();return public()
    if op=='ub':return burst.request(s,b,save,public)
    if op=='undoReview':
        request=b.get('request')
        if request and s.get('last_review_undo')==request:return public()
        if not request or undo_candidate(s)!=request:
            raise ValueError('只能在打开下一张卡之前，撤回当前未结算行动的最近一张评分。')
        if s.get('pending_action') and battle()['revision']!=s['frame']['revision']:
            raise ValueError('本组已经出手，不能撤回末张评分。请先恢复当前战况。')
        last=s['log'][-1]
        native('undoReview',source=s['source'],scope=s['scope'],proof=str(root/s['id']/(request+'.json')))
        apply_undo(s,save);return public()
    def pool():return native('pool',source=s['source'],scope=s['scope'],cfg=s['cfg'])['cards']
    def deal():
        if s['frame']['outcome']!='ONGOING' or not s.get('action') or s.get('pending_action') or s.get('sentry_wait'):return
        try:
            action=s['action']
            remaining=action.get('required',4)-len(action['ratings']) if action['ratings'] else 4
            result=native('pool',source=s['source'],scope=s['scope'],cfg=s['cfg'])
            set_hand(s,choose_hand(s,result['cards'],count=remaining,partial=bool(action['ratings'])),result.get('empty_reason',''))
        except (ValueError,OSError) as exc:
            s['hand']=[];s['draw_issue']=str(exc)
        save()

    def complete_review(live=None):
        p=s['pending'];proof=root/s['id']/(p['request']+'.json')
        # Only the embedded owner can replay the exact journaled request
        # after checking the absence of its native row. Always re-read intent.
        if live is None and p.get('started') is not None and not proof.exists():
            live=native('check',source=s['source'],scope=s['scope'],proof=str(proof))
        rated=verified_review(p,proof,s,native,live)
        a=s['action'];correct=p['rating']==3
        s['log'].append(dict(request=p['request'],card=p['card'],rating=p['rating'],target=p['target'],
                             actor=a['actor'],action_id=a['id'],kind=a['kind'],review=rated,
                             before=p['before'],after=copy.deepcopy(s['frame']),receipt=None,back_display=p.get('back_display',''),
                             hand_index=next((i for i,c in enumerate(s['hand']) if c['token']==p['card']['token']),0)))
        a['ratings'].append(p['rating']);a['correct']+=int(correct)
        s['charge'][a['actor']]+=charge_gain(s,p['rating']);a['charge']=s['charge'][a['actor']]
        s['used']+=int(p['card']['new'])
        s['hand']=[c for c in s['hand'] if c['token']!=p['card']['token']]
        s['pending']=s['selected']=None
        s['undo_available_request']=p['request']
        if len(a['ratings'])==a.get('required',4):prepare_attack(s)
        burst.sync(s);save();return public()

    def finish_action(a, before, result):
        s['frame'] = result['frame']
        s['action_log'].append(dict(action=a,before=before,after=result['frame'],receipt=result['receipt'],events=result['events']))
        if result['frame'].get('relic_triggers'):
            s['last_relic_trigger']=dict(round=before['turn'],actor=a['actor'],triggers=result['frame']['relic_triggers'])
        s['last_action']=a
        if a['kind']=='ub' and s.get('suspended'):
            burst.finish(s,a);save();return public()
        s['next_slot']=next(u['slot'] for u in before['units'] if u['unit_id']==a['actor'])
        s['pending_action']=None;s['hand']=[];s['action']=None
        if s['frame']['outcome']=='ONGOING':
            new_action(s)
            if a['kind']=='normal' and not s.get('single_strike') and shared_round(s) and s['action']:
                following=s['action']
                following.update(ratings=list(a['ratings']),correct=a['correct'],required=a['required'])
                s['charge'][following['actor']]+=len(following['ratings'])
                sentry=s['frame'].get('sentry') or {}
                if not sentry.get('resolution') and sentry.get('completed')==sentry.get('trigger',0)-1:
                    s['sentry_wait']=True
                else:prepare_attack(s)
                burst.sync(s)
        save()
        deal();return public()

    def finish_turn(before, result, command):
        s.setdefault('turn_log',[]).append(dict(command_id=command['command_id'],before=before,after=result['frame'],
                                             receipt=result['receipt'],events=result['events']))
        s['frame']=result['frame'];s['pending_end']=None;s['next_slot']=-1;s['hand']=[]
        if s['frame']['outcome']=='ONGOING':new_action(s)
        save();deal();return public()

    def begin_timeline(skill, command, enemy=False):
        from motion_rules import EFFECTS
        s['timeline'] = dict(skill, cast=command['command_id'], frame=-1, next_step=0, enemy=enemy)
        if skill.get('scene'):
            cast_frame=copy.deepcopy(s['frame'])
            boss=s['admission']['party'].get('studio_boss_id')
            for unit in cast_frame['units']:
                if unit['unit_id']=='enemy1' and boss:
                    unit['studio_identity']=boss
            s['timeline'].update(stage_frame=cast_frame, target=(s.get('action') or {}).get('target'))
            if skill['scene'].get('cinema'):
                s['timeline'].update(damageTotals={}, impactProof=[])
        if skill.get('ordinaryContact'):
            s['timeline'].update(damageTotals={}, impactProof=[], stage_frame=copy.deepcopy(s['frame']))
        s['timeline_work'] = dict(before=copy.deepcopy(s['frame']), events=[], receipt=None, pending=None,
            steps=[i for i,event in enumerate(skill['events']) if event['kind'] in (*EFFECTS, 'native')])
        if skill.get('original_resolution'):
            s['timeline_work']['native_command'] = command
        save()

    def advance_timeline(frame):
        from content_runtime import integer
        timeline=s['timeline'];work=s['timeline_work']
        frame=integer(frame, 0, timeline['duration'], '时间轴帧')
        if frame<timeline['frame']:return public()
        actor=timeline['actor']
        for step in range(timeline['next_step'],len(work['steps'])):
            index=work['steps'][step];row=timeline['events'][index]
            if row['frame']>frame:break
            living=any(u['hp'] and u['unit_id']==actor for u in s['frame']['units'])
            if living and s['frame']['outcome']=='ONGOING':
                if not work['pending']:
                    if row['kind']=='native':
                        work['pending']=dict(work['native_command'], expected_revision=s['frame']['revision'])
                    else:
                        reviews=0 if timeline['enemy'] else s['action'].get('power',s['action']['correct'])
                        token=f"studio.{timeline['index']}.{index}.{reviews}.{int(step+1==len(work['steps']) and not timeline.get('original_resolution'))}"
                        work['pending']=dict(command_id=timeline['cast']+'.frame.'+str(index),kind='PLAY_CARD',
                            expected_revision=s['frame']['revision'],payload=dict(actor_id=actor,target_ids=[actor],card_instance_id=token))
                    save()
                before_step=s['frame']
                result=battle(work['pending']);s['frame']=result['frame']
                if row['kind'] in ('energy','form','break','knockup'):
                    from motion_rules import recipients
                    targets=recipients({u['unit_id']:u for u in before_step['units']},actor,row['target'])
                    changed_roles=[]
                    for target in targets:
                        if row['kind']=='energy' and target in s['charge']:
                            previous=s['charge'][target]
                            s['charge'][target]=max(previous,min(10,previous+row['value']))
                            changed_roles.append(dict(unit=target,before=previous,after=s['charge'][target]))
                        elif row['kind']=='form' and s['admission']['party']['studio_motion'].get(target,{}).get('form'):
                            forms=s.setdefault('studio_forms',{})
                            previous=forms.get(target,0)
                            forms[target]=row['turns'] if row['value'] else 0
                            changed_roles.append(dict(unit=target,before=previous,after=forms[target]))
                        elif row['kind'] in ('break','knockup') and row['value']:
                            row_end=before_step['turn']+row['turns']-1
                            statuses=s.setdefault('studio_marks',{}).setdefault(target,{})
                            statuses[row['kind']]=max(statuses.get(row['kind'],0),row_end)
                            changed_roles.append(dict(unit=target,until=statuses[row['kind']]))
                    timeline.setdefault('roleProof',[]).append(dict(id=row.get('id',str(index)),frame=row['frame'],
                                                         kind=row['kind'],changes=changed_roles))
                if 'damageTotals' in timeline:
                    earlier={unit['unit_id']:unit for unit in before_step['units']}
                    actor_side=earlier[actor]['side']
                    changed=[]
                    for unit in s['frame']['units']:
                        prior=earlier.get(unit['unit_id'])
                        if prior and (unit['hp'],unit['shield'],unit.get('statuses'))!=(prior['hp'],prior['shield'],prior.get('statuses')):
                            lost=max(0,prior['hp']-unit['hp'])
                            if lost and unit['side']!=actor_side:
                                totals=timeline['damageTotals']
                                totals[unit['unit_id']]=totals.get(unit['unit_id'],0)+lost
                            changed.append(dict(unit=unit['unit_id'], hpBefore=prior['hp'], hpAfter=unit['hp'],
                                                shieldBefore=prior['shield'], shieldAfter=unit['shield']))
                    timeline['impactProof'].append(dict(frame=row['frame'], id=row.get('id', str(index)),
                                                        kind=row['kind'], units=changed))
                work['events'].extend(result['events']);work['receipt']=result['receipt'];work['pending']=None
                if row['kind']=='native':
                    work['native_done']=True
            timeline['next_step']=step+1
            # Persist completed steps with the next pending command or cursor. On a crash the previous
            # saved pending command reuses its authoritative encounter receipt.
            if b.get('compactTimeline') is not True or frame==timeline['duration']:save()
        timeline['frame']=frame
        if frame<timeline['duration']:
            save();return public()
        s.setdefault('studio_casts',[]).append([actor,timeline['id']])
        if timeline.get('form'):
            forms=s.setdefault('studio_forms',{})
            forms[actor]=max(0,forms.get(actor,0)-1)
        result=dict(frame=s['frame'],receipt=work['receipt'],events=work['events'])
        s.pop('timeline');s.pop('timeline_work')
        if timeline['enemy']:
            command=s['pending_end']
            if s['frame']['outcome']=='ONGOING' and not work.get('native_done'):
                command=dict(command,expected_revision=s['frame']['revision'])
                ending=battle(command)
                result.update(frame=ending['frame'],receipt=ending['receipt'],events=result['events']+ending['events'])
            return finish_turn(work['before'],result,command)
        a=dict(s['action'],skill_name=timeline['name'],timeline_skill=timeline['id'])
        return finish_action(a,work['before'],result)

    if op in ('rate','swipe'):
        if any(r['request']==b.get('request') for r in s.get('undone_reviews',[])):
            raise ValueError('这次评分已撤回，请重新选择该卡评分。')
        prior=next((r for r in s['log'] if r['request']==b.get('request')),None)
        if prior:
            if (prior['rating'],prior['target'],prior['card']['token'])!=(b.get('rating'),b.get('target'),b.get('token')):
                raise ValueError('该评分已按原选择提交，请刷新战况')
            result=public()
            if op=='swipe':result['back_display']=prior.get('back_display','')
            return result
        pending=s.get('pending')
        if op=='swipe' and pending and pending['request']==b.get('request'):
            if (pending['rating'],pending['target'],pending['card']['token'])!=(b.get('rating'),b.get('target'),b.get('token')):
                raise ValueError('评分待核对，不能改变方向')
            result=complete_review()
            result['back_display']=pending.get('back_display','')
            return result
    if op=='timelineStep':
        if not s.get('timeline') or s['timeline']['cast']!=b.get('request'):
            raise ValueError('该技能时间轴已结束或已变化')
        return advance_timeline(b.get('frame'))
    if op=='recover':
        if s.get('overlay_exit'):
            burst.resume(s,save);return public()
        if s.get('pending'):return complete_review()
        if s.get('timeline'):
            if not b.get('unity_view'):
                return advance_timeline(s['timeline']['duration'])
            return public()
        if s.get('pending_action'):
            command=s['pending_action'];before=copy.deepcopy(s['frame']);a=copy.deepcopy(s['action'])
            from motion_rules import select_skill
            skill=select_skill(s,a['actor'],a['kind'],before)
            if skill:
                begin_timeline(skill,command)
                return public()
            return finish_action(a,before,battle(command))
        if burst.pending(s) and burst.activate(s,pool,choose_hand,save):return public()
        if s.get('sentry_wait'):
            s['sentry_wait']=False
            if s['frame']['outcome']=='ONGOING' and s.get('action'):prepare_attack(s)
            save();return public()
        if s.get('pending_end'):
            cmd=s['pending_end'];before=copy.deepcopy(s['frame'])
            from motion_rules import select_skill
            skill=select_skill(s,"enemy1","normal",before)
            if skill:
                begin_timeline(skill,cmd,True)
                return public()
            return finish_turn(before,battle(cmd),cmd)
        if not s['hand'] and s.get('action'):deal()
        return public()
    if s.get('pending') or s.get('pending_action') or s.get('pending_end'):
        raise ValueError('请先核对正在提交的行动')
    if s.get('closed') or s['frame']['outcome']!='ONGOING':raise ValueError('本场已经结束')
    a=s['action']
    if op=='refreshEmpty':
        before=len(s['hand'])
        if not s['hand']:deal()
        return dict(public(),refresh_count=len(s['hand'])-before,available_count=len(s['hand']))
    if s.get('overlay_exit'):raise ValueError('请先恢复覆盖层下的行动')
    if op=='end':raise ValueError('本次评分后自动出手。' if s.get('single_strike') else '完成当前行动的词卡后自动推进。')
    if op=='undoBack':
        identity=[b.get('request'),b.get('token'),b.get('target')]
        if s.get('last_undo')==identity:return public()
        sel=s.get('selected')
        if not sel or [sel['request'],sel['token'],sel['target']]!=identity or not sel.get('flipped'):
            raise ValueError('只能撤回当前展示中的卡背')
        s['last_undo']=identity
        s['selected']=None
        save();return public()
    if op=='cancel':
        if s['selected'] and s['selected']['request']!=b.get('request'):raise ValueError('选牌已变化')
        if s['selected'] and s['selected'].get('swipe'):raise ValueError('已选择评分，请完成背面核对')
        s['selected']=None;save();return public()
    if op=='resumeCard':
        sel=s['selected']
        if not sel:raise ValueError('没有待恢复词卡')
        return dict(**native('back' if sel['flipped'] else 'front',source=s['source'],scope=s['scope'],cfg=s['cfg'],token=sel['token']),selected=sel)
    card=next((c for c in s['hand'] if c['token']==b.get('token')),None)
    if not card:raise ValueError('词卡已变化，请刷新战况')
    target=next(u for u in sorted(s['frame']['units'],key=lambda u:u['slot']) if u['side']=='ENEMY' and u['hp']>0)
    if b.get('target')!=target['unit_id']:
        if s.get('labyrinth') and any(u['unit_id']==b.get('target') and u['side']=='ENEMY' and u['hp']>0 for u in s['frame']['units']):
            raise ValueError('前排仍存活：词卡行动锁定前排。凯露的 UB 在出手时直击最后排，其他队员可先击破前排。')
        raise ValueError('当前攻击目标已变化')
    args=dict(source=s['source'],scope=s['scope'],cfg=s['cfg'],token=card['token'])
    if op=='front':
        if s['selected'] or b.get('revision')!=s['frame']['revision']:raise ValueError('选牌或战况已变化')
        face=native('front',**args)
        s['undo_available_request']=None
        s['selected']=dict(token=card['token'],target=target['unit_id'],request=uuid.uuid4().hex,started=time.time()*1000,flipped=False)
        save();return dict(**face,selected=s['selected'])
    sel=s['selected']
    if not sel or (sel['request'],sel['token'],sel['target'])!=(b.get('request'),card['token'],b.get('target')):
        raise ValueError('选牌已变化，请刷新')
    rating=b.get('rating')
    if op=='back' and type(rating) is int and rating==0 and sel.get('swipe',0)==0:
        face=native('back',**args)
        sel.update(flipped=True,back_display=face.get('back_display',''))
        save()
        return dict(face,selected=sel)
    if type(rating) is not int or rating not in (1,3) or sel.get('swipe',rating)!=rating:raise ValueError('请选择良好或忘记，已确认的方向不能改变')
    if op in ('back','swipe'):
        face=native('back',**args);sel.update(flipped=True,swipe=rating,back_display=face.get('back_display',''))
        if op=='back':save();return face
    if op not in ('rate','swipe') or not sel['flipped']:raise ValueError('请先查看词卡背面')
    if battle()['revision']!=s['frame']['revision']:raise ValueError('战况版本不同，未写入评分')
    if op=='rate':
        face=dict(back_display=sel['back_display']) if 'back_display' in sel else native('back',**args)
    s['pending']=dict(intent_required=True,back_display=face.get('back_display',''),request=sel['request'],card=card,rating=rating,target=sel['target'],before=copy.deepcopy(s['frame']),started=sel['started'])
    save()
    live=native('rate',**args,rating=rating,started=sel['started'],proof=str(root/s['id']/(sel['request']+'.json')))
    result=complete_review(live)
    if op=='swipe':result['back_display']=face.get('back_display','')
    return result
