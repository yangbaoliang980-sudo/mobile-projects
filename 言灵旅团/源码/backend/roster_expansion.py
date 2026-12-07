"""Additive roster upgrade through the existing authoritative commit journal."""
def ensure_roster(economy):
    from economy.service import FrozenMessage,Record,Request,Mutation,Update,digest
    from character_party_runtime.content import load_catalog
    from character_party_runtime.state import validate_state
    current=economy.meta_wallet.catalog
    old=load_catalog(legacy=True)
    head=economy.store.snapshot()
    if head.records['meta'].value['content_sha256']!=current.sha256:
        tx='content.roster-seven.v1'
        request=Request(tx,digest([old.sha256,current.sha256]),'CHARACTER_WALLET',head.store_instance,head.continuity_ref)
        def migrate(snapshot):
            record=snapshot.records['meta']
            value=validate_state(FrozenMessage(record.payload),old)
            value['content_sha256']=current.sha256
            value['revision']+=1
            value['operations'].append(dict(request_id=tx,request_sha256=digest([old.sha256,current.sha256]),committed_revision=value['revision']))
            validate_state(FrozenMessage.from_value(value),current)
            return Mutation((Update(Record.from_value('meta',value['revision'],value),record.sha256),),result={'catalog_before':old.sha256,'catalog_after':current.sha256})
        economy.store.execute_once(request,migrate)
    head=economy.store.snapshot()
    new=[f'MOCK_P04_CHAR_{i:03d}' for i in range(4,8)]
    owned={c['character_id'] for c in head.records['meta'].value['characters']}
    if set(new)<=owned:return
    if set(new)&owned:raise ValueError('新增角色入队记录不完整，请保留存档并检查入队回执。')
    tx='roster.seven.join.v1'
    request=Request(tx,digest(new),'CHARACTER_WALLET',head.store_instance,head.continuity_ref)
    def grant_members(snapshot):
        record=snapshot.records['meta'];meta=FrozenMessage(record.payload)
        grant=FrozenMessage.from_value(dict(schema_version='P17-GRANT-INPUT/0.1.0-proposal',
            grant_ref=tx,issuer='P18',profile_id=meta.value['profile_id'],source_kind='STAGE_REPEAT',
            identity=dict(campaign_id='roster-expansion',stage_id='roster-join',battle_id=tx),
            eligibility_ref='roster-seven-v1',policy_version='roster-seven-v1',policy_sha256=digest(new),
            resources=[],characters=new,xp=[],equipment=[]))
        candidate=economy.meta_wallet.propose(grant,meta)
        economy.meta_wallet.validate(grant,candidate,meta)
        value=candidate.value['after_state']
        return Mutation((Update(Record.from_value('meta',value['revision'],value),record.sha256),),result={'joined':new,'candidate_sha256':candidate.sha256})
    economy.store.execute_once(request,grant_members)

def ensure_stages(economy):
    from economy.service import FrozenMessage,Record,Request,Mutation,Update,digest
    from stage_runtime.state import validate_state
    expected={row['stage_id'] for row in economy.stage_catalog.value['stages']}
    head=economy.store.snapshot()
    existing={row['stage_id'] for row in head.records['stage'].value['stages']}
    if existing==expected:return
    previous={f'MOCK_P07_STAGE_{i:03d}' for i in range(1,6)}
    oldest={f'MOCK_P07_STAGE_{i:03d}' for i in range(1,3)}
    if existing not in (previous,oldest):raise ValueError('关卡目录不是可识别的旧版本，请保留存档并检查版本。')
    tx='content.stages-twenty-five.v1';semantic=digest(sorted(expected))
    request=Request(tx,semantic,'STAGE_PROGRESS_WALLET',head.store_instance,head.continuity_ref)
    def migrate(snapshot):
        record=snapshot.records['stage']
        value=validate_state(FrozenMessage(record.payload),economy.five_stage_catalog)
        have={row['stage_id'] for row in value['stages']}
        value['stages'].extend(dict(stage_id=sid,confirmed_win_battles=[],review_required=False) for sid in sorted(expected-have))
        value['revision']+=1
        value['operations'].append(dict(request_id=tx,request_sha256=semantic,committed_revision=value['revision']))
        validate_state(FrozenMessage.from_value(value),economy.stage_catalog)
        return Mutation((Update(Record.from_value('stage',value['revision'],value),record.sha256),),result={'added_stages':sorted(expected-have)})
    economy.store.execute_once(request,migrate)
