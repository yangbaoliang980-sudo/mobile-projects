"""Navigation projection for the local portal. Domain commits stay in their owners."""
import json
import os
import re
from pathlib import Path
import subprocess
import sqlite3
from contextlib import closing
from economy.service import digest

def initialize(app, old):
    app.ui_db=app.directory/'navigation.sqlite3'
    with closing(sqlite3.connect(app.ui_db)) as db, db:
        db.execute("CREATE TABLE IF NOT EXISTS home_display(id INTEGER PRIMARY KEY CHECK(id=1), member TEXT NOT NULL)")
        db.execute("CREATE TABLE IF NOT EXISTS party_presets(slot INTEGER PRIMARY KEY, members TEXT NOT NULL)")
        import home_board
        home_board.initialize(db)
        import party_library
        party_library.initialize(db)
        db.execute("CREATE TABLE IF NOT EXISTS roster_pins(member TEXT PRIMARY KEY)")
        db.execute("CREATE TABLE IF NOT EXISTS word_choices(word TEXT PRIMARY KEY, placement TEXT NOT NULL)")
        db.execute("CREATE TABLE IF NOT EXISTS departure_words(battle TEXT PRIMARY KEY, leaf TEXT NOT NULL)")
        db.execute("CREATE TABLE IF NOT EXISTS recaps (battle TEXT PRIMARY KEY, head TEXT NOT NULL, data TEXT NOT NULL)")
        db.execute("CREATE TABLE IF NOT EXISTS prefs (id INTEGER PRIMARY KEY, intro INTEGER, invite INTEGER, motion TEXT)")
        db.execute("INSERT OR IGNORE INTO prefs(id,intro,invite,motion) VALUES(1,?,?,?)",(int(old),int(old),'normal'))
        if "volume" not in [r[1] for r in db.execute("PRAGMA table_info(prefs)")]:
            db.execute("ALTER TABLE prefs ADD COLUMN volume INTEGER NOT NULL DEFAULT 50")
        if "goal" not in [r[1] for r in db.execute("PRAGMA table_info(prefs)")]:
            db.execute("ALTER TABLE prefs ADD COLUMN goal TEXT")
    app.reviewer=None
    catalog=Path(__file__).parent/'s03/vendor/P19_BattleHUD_V0.1/upstream/P15/upstream/P03/content/cards/card_catalog.json'
    app.card_details={c['card_id']:{'name':c['display_name'],'cost':c['cost']['amount']} for c in json.loads(catalog.read_text(encoding='utf8'))['cards']}

def navigation(app):
    with closing(sqlite3.connect(app.ui_db)) as db:
        leaves={bid:json.loads(leaf) for bid,leaf in db.execute("SELECT battle,leaf FROM departure_words")}
        placement=db.execute("SELECT placement FROM word_choices WHERE word=?",("word.ja.mamoru",)).fetchone()
        recaps={bid:(head,json.loads(data)) for bid,head,data in db.execute("SELECT battle,head,data FROM recaps")}
        intro,invite,motion,volume,goal=db.execute('SELECT intro,invite,motion,volume,goal FROM prefs WHERE id=1').fetchone()
    records=app.eco.store.snapshot().records
    stage=records['stage'].value
    upgrades=upgrade_view(records['meta'].value,app.eco.meta_wallet.catalog,app.ui_db)
    attempts={a['battle_id']:a for a in stage['attempts']}
    active=stage['active_battle_id']
    result=None
    learning_active=bool(active and app.campaign._read_admission(attempts[active])["party"].get("study_mode"))
    if active and not learning_active:
        app.battle.open(app.campaign._read_admission(attempts[active]))
        live=app.battle.result()
        result=live['result']
        if result:recaps[active]=(result['final_snapshot_sha256'],live['recap'])
    rewards={s['stage_id']:app.campaign.catalog.stage(s['stage_id'])['first'] for s in app.campaign.status()['stages']}
    if active:
        admission=attempts[active]["admission"]
        if admission["catalog_sha256"]==app.eco.legacy_stage_catalog.sha256:
            stage_id=admission["stage_id"]
            rewards[stage_id]=app.eco.legacy_stage_catalog.stage(stage_id)["first"]
    wallet=records['meta'].value
    grant_keys={e['grant']['grant_ref']:e['key'] for e in wallet['entitlements']}
    credited={}
    for lot in wallet['wallet']['lots']:
        if lot['resource_id']=='MOCK_P04_TRAINING_TOKEN':
            key=lot['source']['source_key']
            credited[key]=credited.get(key,0)+lot['quantity']
    completed={}
    for k,a in attempts.items():
        if a['terminal']:
            tx='p18.tx.'+digest([stage['player_save_scope_id'],'settle.'+k])
            grant=next((e['grant'] for e in wallet['entitlements'] if e['grant']['grant_ref']==a['terminal']['grant_ref']),None)
            completed[k]=dict(xp=grant.get('xp') if grant else ([] if a['terminal']['decision'] in ('NO_CLEAR','REPEAT_DISABLED') else None),result=a['terminal']['result'],decision=a['terminal']['decision'],transaction_id=tx,credited=credited.get(grant_keys.get(a['terminal']['grant_ref'])))
            if k in recaps:completed[k]['settled_at']=recaps[k][1].get('settled_at')
    parties={bid:[m['character_id'] for m in sorted(a['admission']['party_snapshot']['members'],key=lambda m:m['slot'])] for bid,a in attempts.items()}
    return dict(learning_active=learning_active,word_placement=placement[0] if placement else None,departure_words=leaves,recaps={bid:recap for bid,(head,recap) in recaps.items() if (result if bid==active else completed.get(bid,{}).get("result") or {}).get("final_snapshot_sha256")==head},lineups=parties,intro=bool(intro),invite=bool(invite),motion=motion,volume=volume,goal=goal,active=active,
                active_stage=attempts[active]['admission']['stage_id'] if active else None,
                repeat_rewards={s['stage_id']:(app.eco.legacy_stage_catalog if active and s['stage_id']==attempts[active]['admission']['stage_id'] and attempts[active]['admission']['catalog_sha256']==app.eco.legacy_stage_catalog.sha256 else app.campaign.catalog).stage(s['stage_id'])['repeat'] for s in stage['stages']},pending=result,completed=completed,cards=app.card_details,upgrades=upgrades,rewards=rewards)

def preferences(app,body):
    key=body['key']
    if key not in ('intro','invite','motion','volume','goal'):raise ValueError('未知设置')
    value=body.get('value')
    if key in ('intro','invite'):
        if not (value is True or (type(value) is int and value==1)):
            raise ValueError('此操作需要明确确认完成')
        value=1
    if key=='goal' and value not in {m['character_id'] for m in app.eco.party()['members']}:raise ValueError('未知队员')
    if key=='volume' and (type(value) is not int or not 0<=value<=100):raise ValueError('无效音量')
    if key=='motion' and value not in ('none','normal','reduced','fast'):raise ValueError('无效动效')
    with sqlite3.connect(app.ui_db) as db:db.execute('UPDATE prefs SET '+key+'=? WHERE id=1',(value,))
    return {'saved':True}

def reviewer(app,prepare):
    from portable_runtime import native_runtime
    python,packages,error=native_runtime(collection_only=False)
    if error:raise ValueError(error)
    args=[python,'-B',str(Path(__file__).parent/'anki_probe/paired_reviewer.py'),'--anki-packages',packages,'--save-dir',str(app.directory)]
    if app.reviewer and app.reviewer.poll() is None:return {'already_open':True}
    if prepare:
        try:
            subprocess.run(args+['--prepare-only'],timeout=90,check=True)
        except subprocess.CalledProcessError:
            if (app.directory/'native-anki-test').exists() and not (app.directory/'paired.sqlite').exists():
                raise ValueError('当前游戏测试档已有未配对的 Anki 目录。请保留该目录，改用空测试档或移开该目录后重试。') from None
            raise
    else:
        if not (app.directory/'paired.sqlite').exists():raise ValueError('请先配对独立资料库')
        app.reviewer=subprocess.Popen(args)
    return {'prepared':prepare}

def backup_directories(directory):
    folder=directory/'verified-backups'
    if not folder.is_dir():
        if folder.exists():
            raise ValueError('备份目录 verified-backups 被同名文件占用。请保留该文件，将其改名或移走，再重新读取。')
        return []
    def order(item):
        stamp,_,_=item.name.partition('-')
        return (int(stamp) if stamp.isascii() and stamp.isdigit() else -1,item.name)
    return sorted((item for item in folder.iterdir() if item.is_dir() and
                   (re.fullmatch(r'\d+-[0-9a-f]{8}',item.name) or (item/'manifest.json').is_file())),
                  key=order,reverse=True)


def selected_backup(backups,key):
    if key is None:return backups[0]
    for item in backups:
        if item.name==key:return item
    raise ValueError('所选备份已不存在，请刷新列表。')


def backup_progress(snapshot):
    stage=json.loads(snapshot.records['stage'].payload)
    victories=sum(bool(row['confirmed_win_battles']) for row in stage['stages'])
    return f"第一章 · 已确认胜利 {victories}/{len(stage['stages'])} 关"


def list_backups(backups,inspect):
    from p21_persistence.model import SaveError
    rows=[]
    for item in backups:
        try:
            snapshot,valid=inspect(item)
            row=dict(key=item.name,sequence=snapshot.sequence,progress=backup_progress(snapshot),valid=valid)
            if not valid:
                row['error']=row['progress']+' · 与当前存档身份或进度不符'
            rows.append(row)
        except (SaveError,OSError,ValueError,RuntimeError,KeyError):
            rows.append(dict(key=item.name,valid=False,error='备份损坏或无法读取'))
    return dict(rows=rows)


def recovery(app,action,key=None):
    from p21_persistence.recovery import inspect_backup,compare_snapshots
    from time import time_ns
    from uuid import uuid4
    folder=app.directory/'verified-backups'
    if action in ('backup','restore') and app.campaign.status()['active_battle_id']:
        raise ValueError('战斗进行中，请先结算再变更存档。')
    if action=='backup':
        try:
            folder.mkdir(exist_ok=True)
        except FileExistsError as exc:
            raise ValueError('备份目录 verified-backups 被同名文件占用。请保留该文件，将其改名或移走，再重新读取。') from exc
        key=f'{time_ns()}-{uuid4().hex[:8]}'
        app.eco.store.backup(folder/key)
    backups=backup_directories(app.directory)
    if action=='backupList':
        current=app.eco.store.snapshot()
        def check(item):
            manifest,old,_=inspect_backup(item)
            return old,compare_snapshots(manifest,old,current)['activation']=='EXACT_HEAD_ONLY'
        return list_backups(backups,check)
    if not backups:
        if action=='restore':raise ValueError('没有备份')
        return dict(valid=False,message='没有已验证的备份。')
    backup=selected_backup(backups,key)
    manifest,old,_=inspect_backup(backup)
    current=app.eco.store.snapshot()
    diff=compare_snapshots(manifest,old,current)
    valid=diff['activation']=='EXACT_HEAD_ONLY'
    if action=='restore':
        if not valid:raise ValueError('备份与当前见证头不一致，保留现档。')
        app.eco.store.recover_exact(backup)
    return dict(key=backup.name,valid=valid,message=f"目标：{backup_progress(old)}；当前：{backup_progress(current)}。备份序号 {old.sequence} · 当前序号 {current.sequence} · "+('校验一致' if valid else '较旧或不匹配，需核对'),diff=diff)


def damaged_backup(directory,action,key=None):
    """Use independent marker and witnessed head while the live database is unreadable."""
    from p21_persistence import Store
    from p21_persistence.recovery import inspect_backup
    backups=backup_directories(directory)
    if not backups:
        if action=='restore':raise ValueError('没有可恢复的验证备份')
        if action=='backupList':return dict(rows=[],can_create=False)
        return dict(valid=False,message='当前存档没有备份。')
    try:
        marker=json.loads((directory/'save/store_marker.json').read_text(encoding='utf8'))
        anchor=json.loads((directory/'authority/head.json').read_text(encoding='utf8'))
    except (OSError,ValueError):
        reason='存档身份或见证记录无法读取，无法验证此备份。'
        if action=='backupList':
            return dict(rows=[dict(key=item.name,valid=False,error=reason) for item in backups],can_create=False)
        if action=='backupInfo':
            return dict(valid=False,message=reason)
        raise ValueError(reason) from None
    def check(item):
        manifest,snapshot,_=inspect_backup(item)
        return snapshot,manifest['store_marker']==marker and manifest['head']==anchor
    if action=='backupList':return dict(list_backups(backups,check),can_create=False)
    item=selected_backup(backups,key)
    snapshot,valid=check(item)
    if action=='restore':
        if not valid:raise ValueError('存档身份或见证头不匹配。')
        store=Store(directory/'save',directory/'authority/head.json',expected_store_instance=marker['store_instance'])
        return store.recover_exact(item)
    return dict(key=item.name,valid=valid,message='备份序号 '+str(snapshot.sequence)+('，与独立见证一致。' if valid else '，与独立见证不一致。'))

def upgrade_view(meta,catalog,player_path=None):
    from player_level_rules import player_level
    player_cap=player_level(player_path) if player_path is not None else 1
    upgrades={}
    for character in meta['characters']:
        cid=character['character_id']
        cap=min(player_cap,catalog.character(cid)['max_level'])
        if character['level']>=cap:
            upgrades[cid]={'amount':None,'eligible':False,'note':'已达玩家等级上限 Lv.'+str(player_cap),'xp_total':character['xp_total'],'level_start_xp':catalog.cost(cid,'LEVEL',cap-1)['requires_xp_total'] if cap>1 else 0}
        else:
            cost=catalog.cost(cid,'LEVEL',character['level'])
            amount=sum(r['amount'] for r in cost['resources'])
            eligible=character['xp_total']>=cost['requires_xp_total']
            upgrades[cid]={'amount':amount,'eligible':eligible,'note':'' if eligible else '经验不足','xp_total':character['xp_total'],'requires_xp_total':cost['requires_xp_total'],'level_start_xp':catalog.cost(cid,'LEVEL',character['level']-1)['requires_xp_total'] if character['level']>1 else 0}
    return upgrades
