"""Local, non-network command boundary for the campaign's P14 encounter."""
import json,sqlite3,sys
from copy import deepcopy
from pathlib import Path
from battle_worker import Encounter,support
from boss_summons import profiles_for
def run(req, cache=None):
    if 'admissionRef' in req:
        kept=(cache or {}).get('key')
        if not kept or kept[1]!=req['directory'] or kept[0].get('battle_id')!=req['admissionRef']:
            return {'needAdmission':True}
        req=dict(req,admission=kept[0])
    key=(req['admission'],req['directory'])
    journal_path=Path(req['directory'])/'battle-inputs.sqlite'
    def stamp():
        stat=journal_path.stat()
        return stat.st_ino,stat.st_size,stat.st_mtime_ns
    e=cache.get('encounter') if cache is not None else None
    if e is not None and (cache['key']!=key or not journal_path.is_file() or cache['stamp']!=stamp()):
        cache.clear()
        e=None
    if e is None:
        e=Encounter(req['admission'],Path(req['directory']))
    else:
        e.journal=sqlite3.connect(journal_path,check_same_thread=False)
        e.journal.execute("PRAGMA synchronous=FULL")
    try:
        def frame():
            s=e.core.snapshot(e.context.battle_id).value
            labyrinth_status={}
            relics=req['admission']['party'].get('labyrinth_effects',{})
            if relics:
                labyrinth_status={u['unit_id']:dict(spirit=0,recovery_available=bool(relics.get('guard_recovery')))
                                  for u in s['units'] if u['side']=='PLAYER'}
                for trace in e.core.resolution_traces():
                    for step in trace.value['steps']:
                        status=labyrinth_status.get(step.get('unit_id'))
                        if status is None:continue
                        if step.get('kind')=='LABYRINTH_GUARD_SPIRIT':status['spirit']=step['stacks']
                        elif step.get('kind')=='LABYRINTH_GUARD_RECOVERY':status['recovery_available']=False
            # 068: surface the relic/series triggers from the most recent action.
            relic_triggers=[]
            traces=e.core.resolution_traces()
            if traces:
                for step in traces[-1].value['steps']:
                    if step.get('kind')=='LABYRINTH_RELIC_TRIGGER':
                        relic_triggers.append(dict(effect=step['effect'],amount=step['amount'],unit_id=step.get('unit_id'),source=step.get('source')))
            damage=8
            if s['boss_states'] and s['outcome']=='ONGOING':
                from chapter_tactics import effect_amount
                enemy=next(u for u in s['units'] if u['side']=='ENEMY')
                intent=e.foe.preview(e.core.snapshot(e.context.battle_id))
                damage=effect_amount('study.attack','DAMAGE',8,enemy,s,(),intent['kind']=='ENTRY_WAIT')
            intents=e.read()['context']['intents'] if s['outcome']=='ONGOING' else []
            profile=req['admission']['party'].get('encounter',{})
            wave_total=int(profile.get('wave_total') or 0)
            phase_total=int(profile.get('phase_total') or 0)
            # Existing admissions recorded the same enemy's phase graph as a wave count.
            if profile.get('wave_source')=='P06-boss-phase-graph':
                phase_total,wave_total=wave_total,0
            wave=1 if wave_total else 0
            if profile.get("authored_waves"):
                wave=max((step['wave'] for trace in traces for step in trace.value['steps']
                          if step['kind']=='CONTENT_WAVE_ENTERED'),default=1)
            pressure=None
            if profile.get('pressure_version') in ('boss-pressure-v1','boss-pressure-v2','boss-pressure-v3') and s['boss_states']:
                from boss_pressure import armour_percent,enrage_percent
                from frontier import boss_phase_total
                phase=int(s['boss_states'][0]['current_phase_id'][-1]);turn=s['turn_number']
                boost=enrage_percent(profile,turn)
                fracture=profile.get('fracture_bonus',0) if phase>1 and s['outcome']=='ONGOING' and intent['kind']=='ENTRY_WAIT' else 0
                pressure=dict(phase=phase,total=phase_total or boss_phase_total(),
                    armour=armour_percent(profile,phase,bool(fracture)),fracture_bonus=fracture,
                    boost=boost,enrage_turn=profile['enrage_turn'],phase_bonus=profile['phase_bonus'],name=profile['enemy'])
                if profile.get('frost_core_percent') and s['outcome']=='ONGOING':
                    pressure['frost_core_damage']=e.foe.open_frost_core(turn)
            result=dict(attack_amount=damage,battle=s['battle_id'],revision=s['revision'],turn=s['turn_number'],energy=s['energy'],phases=s['boss_states'],units=s['units'],outcome=s['outcome'],labyrinth_status=labyrinth_status,intent=intents[0] if intents else {},intents=intents,wave=wave,wave_total=wave_total,
                enemy_traits=req['admission']['party'].get('encounter',{}).get('traits',[]),
                enemy_profiles=profiles_for(s['units'],profile),
                relic_feedback=req['admission']['party'].get('relic_feedback',[]),
                relic_triggers=relic_triggers)
            if pressure is not None:result["boss_pressure"]=pressure
            if req['admission']['party'].get('companion'):
                trigger=next((step for trace in reversed(traces) for step in trace.value['steps'] if step['kind']=='PAPER_LANTERN'),None)
                result['companion']=dict(actor=(trigger or {}).get('actor_id'),target=(trigger or {}).get('target_unit_id'),
                                         amount=(trigger or {}).get('amount',0),used=trigger is not None)
            if profile.get('sentry'):
                from sentry_tactics import front,progress
                completed,resolution=progress(e.core)
                target=front(s['units'])
                trigger=profile['sentry']['trigger']
                result['sentry']=dict(completed=completed,resolution=(resolution or {}).get('outcome'),trigger=trigger)
                if target and s['turn_number']==1 and s['outcome']=='ONGOING':
                    if resolution:
                        result.update(intent={},intents=[])
                    else:
                        capacity=sum(u['side']=='PLAYER' and u['hp']>0 for u in s['units'])
                        when='第 '+str(trigger)+' 次友方行动后' if capacity>=trigger else '本轮结束后'
                        intent=dict(result['intent'],target_ids=[target['unit_id']],base_amount=profile['sentry']['damage'],
                                    label=('蓄力中' if completed>=trigger-1 else '冲撞预告')+' · '+when+'冲撞前排')
                        result.update(intent=intent,intents=[intent])
            return result
        if req.get('retire'):
            current=e.core.snapshot(e.context.battle_id).value
            if current['outcome']=='ONGOING':
                cmd=support.message('BattleCommand',battle_id=e.context.battle_id,
                    command_id='leave.'+e.context.battle_id,kind='ABORT',expected_revision=current['revision'],
                    payload={'reason_code':'PLAYER_EXIT'})
                reply=e.core.abort(cmd).value
                if reply['result']!='COMMITTED':raise ValueError(reply['code'])
            return dict(snapshot=e.core.snapshot(e.context.battle_id).value,frame=frame())
        if req.get('terminal'):
            result=e.core.result()
            if not result:raise ValueError('战斗尚未结束')
            return dict(snapshot=e.core.snapshot(e.context.battle_id).value,result=result.value,recap=e.recap())
        if 'command' not in req:return frame()
        c=support.message('BattleCommand',battle_id=req['admission']['battle_id'],**req['command']).value;prior=next((r for r in e.history if r['command']['command_id']==c['command_id']),None)
        before_units=deepcopy(e.core.snapshot(e.context.battle_id).value['units'])
        reply=prior['reply'] if prior else e.submit(c)
        if reply['result']!='COMMITTED':raise ValueError(reply['code'])
        current=frame()
        events=[event for row in e.history for event in (row['reply'].get('commit') or {}).get('events',[])
                if req['command']['expected_revision'] < event['revision'] <= current['revision']]
        party=req['admission']['party']
        if (party.get('enemy_group_version')=='labyrinth-group-v1' or party.get('encounter',{}).get('sentry')) and not prior:
            units={u['unit_id']:u for u in before_units};sequence=[]
            for event in events:
                d=event['data'];kind=event['event_type'];target=d.get('target_unit_id') or d.get('unit_id')
                if target not in units:continue
                if kind=='DAMAGE_APPLIED':
                    actor=d.get('source_unit_id')
                    enemy_hit=actor in units and units[actor]['side']=='ENEMY'
                    before_hit=deepcopy(list(units.values())) if enemy_hit and getattr(e.foe,'sentry',None) and not sequence else None
                    units[target]['hp']=d['hp_after'];units[target]['shield']=d['shield_after']
                    if enemy_hit:
                        label='蓄力冲撞' if party.get('encounter',{}).get('sentry') else '敌人 '+str(units[actor]['slot']+1)+' 行动'
                        step=dict(actor_id=actor,target_ids=[target],label=label,units=deepcopy(list(units.values())))
                        if before_hit is not None:step['units_before']=before_hit
                        sequence.append(step)
                elif kind=='HEAL_APPLIED':units[target]['hp']=d['hp_after']
                elif kind=='SHIELD_CHANGED' and 'shield_after' in d:units[target]['shield']=d['shield_after']
            if sequence:current['enemy_sequence']=sequence
        return dict(frame=current,receipt=reply,events=events)
    except BaseException:
        if cache is not None:cache.clear()
        raise
    finally:
        e.journal.close()
        if cache is not None and sys.exc_info()[0] is None:
            cache.update(key=key,encounter=e,stamp=stamp())
if __name__=='__main__':
    if '--serve' in sys.argv:
        cache={}
        for line in sys.stdin:
            try:result=run(json.loads(line),cache)
            except Exception as e:result={'error':str(e)}
            print('YL_NATIVE_RESULT '+json.dumps(result),flush=True)
    else:
        print(json.dumps(run(json.load(sys.stdin))))
