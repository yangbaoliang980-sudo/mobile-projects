"""Read-only player projections over verified P11/P17/P21 records."""
from copy import deepcopy
from pathlib import Path
import os
from portable_runtime import native_runtime
from blade_growth import BLADE, edge_damage, attack_to_next_edge
from economy.service import review, FrozenMessage
from runtime.meta.characters.rules import derived

def project(app, history):
    snap=app.eco.store.snapshot();meta=snap.records['meta'].value
    entries={x['key']:x for x in meta['entitlements']}
    events={review(x['event_id'],x['rating'])['family_id']:x for x in history['rows'] if x['kind']=='ANSWER'}
    lots={}
    for lot in meta['wallet']['lots']:
        entry=entries.get(lot['source']['source_key'],{})
        origin=entry.get('grant',{}).get('identity',{})
        event=events.get(origin.get('family_id'))
        lots[lot['lot_id']]={**lot,'entitlement_status':entry.get('status'),'event_seq':event['seq'] if event else None,
            'event_id':event['event_id'] if event else None,'transaction_id':event['transaction_id'] if event else None}
    study=[x for x in lots.values() if x['event_id']]
    growth=[]
    grouped={}
    for spend in meta['wallet']['consumptions']:
        grouped.setdefault(spend['request_id'],dict(request_id=spend['request_id'],allocations=[]))['allocations'].extend(spend['allocations'])
    for spend in grouped.values():
        proof=app.eco.store.lookup(spend['request_id']).get('proof')
        row=(proof or {}).get('receipt',{}).get('result',{}).get('growth')
        allocations=[{**a,'source':lots.get(a['lot_id'])} for a in spend['allocations']]
        growth.append({**(row or {}),'transaction_id':spend['request_id'],'allocations':allocations,
                       'historical_attributes_available':bool(row),'receipt_sequence':proof['receipt']['sequence'] if proof else None})
    previews=growth_previews(app,meta)
    first_lot_by_event={}
    for lot in study:
        first_lot_by_event.setdefault(lot['event_id'],lot)
    transactions_by_event={}
    for spend in growth:
        # One consumption may allocate several lots from the same event.
        ids={a['source']['event_id'] for a in spend['allocations']
             if a.get('source') and a['source'].get('event_id')}
        for event_id in ids:
            transactions_by_event.setdefault(event_id,[]).append(spend['transaction_id'])
    rows=[]
    for event in history['rows']:
        event_id=event['event_id']
        own=first_lot_by_event.get(event_id)
        amount=None
        if own and event['receipt']:
            amount=own['quantity'] if event['kind']=='ANSWER' else -own['revoked']
        rows.append({**event,'amount':amount,'source_lot':own,
                     'growth_transactions':list(transactions_by_event.get(event_id,()))})
    answer_ids={x['event_id'] for x in rows if x['kind']=='ANSWER' and x['acknowledged']}
    undo_ids={x['event_id'] for x in rows if x['kind']=='UNDO' and x['acknowledged']}
    environment_error = '' if getattr(app, 'embedded_workers', None) is not None else native_runtime()[2]
    return {'scope_label':'本次资料库累计','time_rule':'不显示今日或连续天数；观察日志尚无经过校验的本地时间/日界。系统时区Asia/Shanghai仅作环境记录。',
        'confirmed_answers':len(answer_ids),'undo_count':len(undo_ids),'effective_events':len({x['event_id'] for x in study if x['entitlement_status']=='ACTIVE'}),
        'gross_credited':sum(x['quantity'] for x in study),'revoked_unspent':sum(x['revoked'] for x in study),
        'available_study':sum(x['available'] for x in study),'pending':sum(not x['acknowledged'] and x['status']!='QUARANTINED' for x in rows),
        'reconciliation':sum(x['spent'] for x in study if x['entitlement_status']=='REVOKED'),
        'quarantined':len(history['quarantined']),'events':rows,'growth':growth,'previews':previews,'lots':list(lots.values()),
        'environment_ready':not environment_error, 'environment_error':environment_error,
        'reviewer_failed':bool(app.reviewer and app.reviewer.poll() not in (None,0)),
        'reviewer_running':bool(app.reviewer and app.reviewer.poll() is None),'word_mapping':'NOT_IMPLEMENTED_NO_VERIFIED_MAPPING_OR_LICENSE'}

def growth_previews(app,meta,party=None):
    previews={}
    for member in (party['members'] if party is not None else app.eco.roster(meta)):
        cid=member['character_id'];definition=app.eco.meta_wallet.catalog.character(cid);after=None
        from player_level_rules import level_for
        if member['level']<min(definition['max_level'],level_for(app.eco)):
            trial=deepcopy(meta)
            next(x for x in trial['characters'] if x['character_id']==cid)['level']+=1
            after=derived(trial,app.eco.meta_wallet.catalog,cid)
        previews[cid]={'before':member['stats'],'after':after,'from_level':member['level'],'to_level':member['level']+1 if after else None}
        if cid == BLADE:
            previews[cid]['attack_to_next_edge']=attack_to_next_edge(after['attack']) if after else None
            previews[cid]['edge_before'] = edge_damage(member['stats']['attack'])
            previews[cid]['edge_after'] = edge_damage(after['attack']) if after else None
    return previews
