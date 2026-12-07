"""Discover desktop profiles and reuse their AnkiWeb sign-in without copying credentials."""
import hashlib
import io
import os
import pickle
import sqlite3
from contextlib import closing
from pathlib import Path
from urllib.parse import urlparse

def _root():
    return Path(os.environ['APPDATA'])/'Anki2'

def _ignore_qt(*args):
    return None

class _ProfileReader(pickle.Unpickler):
    def find_class(self,module,name):
        if module.startswith(('PyQt','sip')) and name in ('_unpickle_type','_unpickle_enum','QByteArray'):
            return _ignore_qt
        raise ValueError('Anki 档案配置格式暂不支持，请用桌面 Anki 同步。')

def _profiles():
    root=_root()
    if not (root/'prefs21.db').is_file():return {}
    with closing(sqlite3.connect((root/'prefs21.db').resolve().as_uri()+'?mode=ro',uri=True)) as db:
        rows=db.execute("select name,data from profiles where name!='_global'").fetchall()
    result={}
    for name,blob in rows:
        path=(root/name/'collection.anki2').resolve()
        if path.parent.parent!=root.resolve() or not path.is_file():continue
        settings=_ProfileReader(io.BytesIO(blob)).load()
        result[name]=(path,settings)
    return result

def profiles():
    if hasattr(__import__('sys'), 'getandroidapilevel'):
        from mobile_account import manager
        return manager().profiles()
    return [{'name':name,'signed_in':bool(cfg.get('syncKey') and cfg.get('syncUser'))}
            for name,(_,cfg) in _profiles().items()]

def _identity(name,data):
    if data is None:raise ValueError('找不到这个 Anki 档案，请刷新。')
    path,cfg=data
    user=(cfg.get('syncUser') or '').strip()
    account_id=hashlib.sha256(user.casefold().encode()).hexdigest() if user and cfg.get('syncKey') else ''
    return dict(file=str(path),demo=False,profile=name,account_id=account_id)

def profile_source(name):
    if hasattr(__import__('sys'), 'getandroidapilevel'):
        from mobile_account import manager
        return manager().source(name)
    return _identity(name,_profiles().get(name))

def validate_source(src):
    actual=profile_source(src['profile'])
    if actual['file']!=src['file']:
        raise ValueError('这个档案的资料库位置已变更，请重新关联。')

def ankiweb_endpoint(endpoint):
    if not endpoint:return None
    uri=urlparse(endpoint)
    if uri.scheme!='https' or not (uri.hostname=='ankiweb.net' or (uri.hostname or '').endswith('.ankiweb.net')):
        raise ValueError('当前档案使用自定义同步服务，请在桌面 Anki 中同步。')
    return endpoint

def session_settings(src):
    if hasattr(__import__('sys'), 'getandroidapilevel'):
        from mobile_account import manager
        return manager().session_settings(src)
    data=_profiles().get(src["profile"])
    actual=_identity(src["profile"],data)
    if not actual['account_id']:raise ValueError('这个档案只用于本地复习。若需云同步，请先在桌面 Anki 登录 AnkiWeb。')
    if actual!=src:raise ValueError('这个档案的 AnkiWeb 账户或位置已变更，请重新关联。')
    _,cfg=data
    endpoint=ankiweb_endpoint(cfg.get('currentSyncUrl') or cfg.get('customSyncUrl'))
    return cfg['syncKey'],endpoint,bool(cfg.get('syncMedia',True))
