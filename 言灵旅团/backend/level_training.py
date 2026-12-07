"""Quoted experience use, committed atomically with source-attributed level costs."""
from copy import deepcopy
from economy.service import FrozenMessage, Record, Request, Mutation, Update, digest, checked_id, TOKEN
from runtime.meta.characters.rules import derived, purpose
from runtime.meta.wallet.rules import spend_character
from character_party_runtime.state import validate_state

PACKS={'stored':('已积累经验',0,0),'small':('小份训练经验',10,1),
       'medium':('中份训练经验',30,3),'large':('大份训练经验',100,10)}

def quote(eco,cid,pack,quantity=1,meta=None):
    if pack not in PACKS or type(quantity) is not int or not 1<=quantity<=99:
        raise ValueError('请选择有效的经验份数（1—99）。')
    meta=meta if meta is not None else eco.store.snapshot().records['meta'].value
    c=next((x for x in meta['characters'] if x['character_id']==cid),None)
    if c is None:raise ValueError('角色不存在。')
    from player_level_rules import level_for
    catalog=eco.meta_wallet.catalog;player_cap=level_for(eco);cap=min(player_cap,catalog.character(cid)['max_level'])
    name,xp,price=PACKS[pack];quantity=1 if pack=='stored' else quantity
    maximum=catalog.cost(cid,'LEVEL',cap-1)['requires_xp_total'] if cap>1 else 0
    added=min(xp*quantity,max(0,maximum-c['xp_total'])) if c['level']<cap else 0
    trial=deepcopy(meta);target=next(x for x in trial['characters'] if x['character_id']==cid)
    target['xp_total']+=added;level_cost=0
    while target['level']<cap:
        cost=catalog.cost(cid,'LEVEL',target['level'])
        if target['xp_total']<cost['requires_xp_total']:break
        level_cost+=sum(x['amount'] for x in cost['resources']);target['level']+=1
    balance=sum(x['available'] for x in meta['wallet']['lots'] if x['resource_id']==TOKEN)
    conversion=price*quantity;total=conversion+level_cost
    reason='已达玩家等级上限 Lv.'+str(player_cap)+'，请先完成冒险' if c['level']>=player_cap else '已达内容等级上限' if c['level']>=cap else '经验已足够，请使用已积累经验' if pack!='stored' and added==0 else '尚无可用于升级的已积累经验' if pack=='stored' and target['level']==c['level'] else '训练代币不足' if balance<total else ''
    return dict(character_id=cid,pack=pack,name=name,quantity=quantity,revision=meta['revision'],
        fingerprint=digest([meta['revision'],cid,pack,quantity,player_cap]),from_level=c['level'],to_level=target['level'],
        xp_before=c['xp_total'],xp_after=target['xp_total'],xp_added=added,xp_unused=xp*quantity-added,
        conversion_cost=conversion,level_cost=level_cost,cost=total,balance=balance,reason=reason,can_use=not reason,
        before=derived(meta,catalog,cid),after=derived(trial,catalog,cid),max_level=cap)

def execute(eco,body):
    cid=body['character_id'];pack=body['pack'];quantity=body.get('quantity',1)
    rid=checked_id(body['request_id']);tx='experience.'+digest(rid)
    head=eco.store.snapshot();semantic=digest({k:body[k] for k in ('character_id','pack','quantity','fingerprint')})
    request=Request(tx,semantic,'CHARACTER_WALLET',head.store_instance,head.continuity_ref)
    def decide(snapshot):
        record=snapshot.records['meta'];meta=record.value;p=quote(eco,cid,pack,quantity,meta)
        if p['fingerprint']!=body['fingerprint']:raise ValueError('角色或资源已变化，请重新选择经验。')
        if not p['can_use']:raise ValueError(p['reason'])
        value=deepcopy(meta)
        if p['xp_added']:
            grant=FrozenMessage.from_value(dict(schema_version='P17-GRANT-INPUT/0.1.0-proposal',
                grant_ref=tx,issuer='P18',profile_id=meta['profile_id'],source_kind='STAGE_REPEAT',
                identity=dict(campaign_id='training-exchange',stage_id=pack,battle_id=tx),
                eligibility_ref=tx,policy_version='training-experience-v1',policy_sha256=digest({k:list(v) for k,v in PACKS.items()}),
                resources=[],characters=[],xp=[dict(character_id=cid,amount=p['xp_added'])],equipment=[]))
            candidate=eco.meta_wallet.propose(grant,FrozenMessage.from_value(meta))
            eco.meta_wallet.validate(grant,candidate,FrozenMessage.from_value(meta))
            value=candidate.value['after_state']
        else:
            value['revision']+=1
            value['operations'].append(dict(request_id=tx,request_sha256=semantic,committed_revision=value['revision']))
        if p['conversion_cost']:
            spend_character(value['wallet'],[dict(resource_id=TOKEN,amount=p['conversion_cost'])],digest(['experience',tx]),tx)
        c=next(x for x in value['characters'] if x['character_id']==cid)
        while c['level']<p['to_level']:
            spend_character(value['wallet'],eco.meta_wallet.catalog.cost(cid,'LEVEL',c['level'])['resources'],purpose(value,cid,'LEVEL',c['level']),tx)
            c['level']+=1
        value['wallet_revision']=value['revision']
        validate_state(FrozenMessage.from_value(value),eco.meta_wallet.catalog)
        growth=dict(character_id=cid,from_level=p['from_level'],to_level=p['to_level'],before_stats=p['before'],after_stats=p['after'],xp_before=p['xp_before'],xp_after=p['xp_after'],cost=p['cost'])
        return Mutation((Update(Record.from_value('meta',value['revision'],value),record.sha256),),result=dict(growth=growth,experience=p))
    result=eco.store.execute_once(request,decide)
    return dict(duplicate=result['duplicate'],receipt=result['proof']['receipt'])
