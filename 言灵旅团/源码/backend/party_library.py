from contextlib import closing
"""Versioned local presets. Existing slot/member rows remain compatible."""
import json
import sqlite3

def initialize(db):
    db.execute('CREATE TABLE IF NOT EXISTS party_library_meta(key TEXT PRIMARY KEY,value TEXT NOT NULL)')
    db.execute("INSERT OR IGNORE INTO party_library_meta VALUES('revision','0')")
    db.execute('CREATE TABLE IF NOT EXISTS party_library_receipts(request TEXT PRIMARY KEY,body TEXT NOT NULL,result TEXT NOT NULL)')

def project(db):
    meta=dict(db.execute('SELECT key,value FROM party_library_meta'))
    return dict(revision=int(meta.pop('revision')),names={k[5:]:v for k,v in meta.items() if k.startswith('name:')},groups={k[6:]:v for k,v in meta.items() if k.startswith('group:')},tags={k[4:]:v for k,v in meta.items() if k.startswith('tag:')})

def mutate(path,body,roster):
    request=body.get('request_id')
    if not isinstance(request,str) or not 1<=len(request)<=120: raise ValueError('缺少有效操作凭据')
    payload=json.dumps(body,sort_keys=True,ensure_ascii=False)
    with closing(sqlite3.connect(path)) as db, db:
        db.execute('BEGIN IMMEDIATE')
        prior=db.execute('SELECT body,result FROM party_library_receipts WHERE request=?',(request,)).fetchone()
        if prior:
            if prior[0]!=payload: raise ValueError('操作凭据不匹配')
            return json.loads(prior[1])
        revision=project(db)['revision']
        if body.get('revision')!=revision: raise ValueError('预设已变更，请重新打开队伍列表')
        op=body.get('op');slot=body.get('slot')
        if type(slot) is not int or not 1<=slot<=(5 if op=='groupName' else 50):raise ValueError('无效预设位置')
        if op in ('rename','groupName','metadata'):
            name=body.get('name')
            if not isinstance(name,str) or not 1<=len(name.strip())<=10 or any(ord(c)<32 for c in name):raise ValueError('名称须为1–10个字符')
            if op=='metadata':
                tag=body.get('tag')
                if tag not in ('none','quest','event','arena','clan','dungeon','tower'):raise ValueError('无效的队伍分类')
                db.execute('INSERT OR REPLACE INTO party_library_meta VALUES(?,?)',('tag:'+str(slot),tag))
            db.execute('INSERT OR REPLACE INTO party_library_meta VALUES(?,?)',(('group:' if op=='groupName' else 'name:')+str(slot),name.strip()))
        elif op=='clear':
            db.execute('DELETE FROM party_presets WHERE slot=?',(slot,))
        elif op in ('save','copy'):
            members=body.get('members')
            if op=='copy':
                source=body.get('source')
                if type(source) is not int or not 1<=source<=50 or source==slot:raise ValueError('无效复制来源')
                row=db.execute('SELECT members FROM party_presets WHERE slot=?',(source,)).fetchone()
                if not row:raise ValueError('来源预设为空')
                members=json.loads(row[0])
            if not isinstance(members,list) or not 1<=len(members)<=5 or any(not isinstance(x,str) for x in members) or len(set(members))!=len(members) or not set(members)<=set(roster):raise ValueError('编队须包含1–5名不同的已拥有角色')
            existing=db.execute('SELECT members FROM party_presets WHERE slot=?',(slot,)).fetchone()
            if existing and body.get('overwrite') is not True:raise ValueError('请确认覆盖已有预设')
            db.execute('INSERT OR REPLACE INTO party_presets(slot,members) VALUES(?,?)',(slot,json.dumps(members)))
        else:raise ValueError('无效预设操作')
        result=dict(durable=True,revision=revision+1,op=op,slot=slot)
        db.execute("UPDATE party_library_meta SET value=? WHERE key='revision'",(str(revision+1),))
        db.execute('INSERT INTO party_library_receipts VALUES(?,?,?)',(request,payload,json.dumps(result)))
        return result
