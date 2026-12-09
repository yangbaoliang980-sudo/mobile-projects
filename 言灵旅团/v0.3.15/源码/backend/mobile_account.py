"""App-owned AnkiWeb profiles. Credentials stay in the Android keystore vault."""
import base64
import hashlib
import json
import os
import re
import sys
import tempfile
import time
import uuid
from contextlib import closing
from pathlib import Path
from urllib.parse import urlparse

_manager = None


class LoginError(ValueError):
    """A login failure whose message is safe to display on the phone."""

def sanitize_message(text, limit=240):
    """Reduce a native message to a short, credential-free one-liner."""
    value = ' '.join(str(text).split())
    value = re.sub(r'[\w.+-]+@[\w-]+\.[\w.-]+', '<email>', value)
    value = re.sub(r'https?://\S+', '<url>', value)
    value = re.sub(r'[A-Za-z0-9+/=_-]{24,}', '<token>', value)
    return value[:limit]

def error_status(error):
    match = re.search(r'(?:status(?: code)?|http(?:error)?)[\s:=(]*(\d{3})\b', str(error), re.I)
    return int(match[1]) if match else None


def error_diagnostic(error):
    # Keep only a status code and a sanitized reason: never credentials or request data.
    detail = dict(error_type=type(error).__name__, http_status=error_status(error))
    reason = sanitize_message(error)
    if reason:
        detail['native_message'] = reason
    kind = getattr(error, 'kind', None)
    if kind is not None:
        detail['sync_kind'] = str(getattr(kind, 'name', kind))
    backtrace = getattr(error, 'backtrace', None)
    if backtrace:
        lines = [line.strip() for line in str(backtrace).splitlines() if line.strip()]
        if lines:
            detail['backtrace_tail'] = sanitize_message(lines[-1], 160)
    return detail

def report(error, stage):
    """Write the sanitized reason to stderr so ADB can capture it without the UI."""
    try:
        detail = (dict(error_type=type(error).__name__, http_status=error_status(error))
                  if stage == 'login' else error_diagnostic(error))
        sys.stderr.write('yanling-account ' + json.dumps(dict(stage=stage, **detail), ensure_ascii=False) + '\n')
        sys.stderr.flush()
    except Exception:
        pass

def retryable(error):
    """A dropped connection mid-transfer is worth repeating; a protocol refusal is not."""
    if type(error).__name__ == 'NetworkError':
        return True
    if type(error).__name__ != 'SyncError':
        return False
    text = str(error).lower()
    return any(marker in text for marker in (
        'stream failure', 'reading stream', 'flushing stream', 'timeout monitor',
        'unexpected eof', 'connection reset', 'connection aborted', 'broken pipe',
        'timed out', 'temporarily unavailable'))

def failure_message(stage):
    if stage.startswith('media'):
        return '图片和音频未全部同步（连接中断）。词卡与学习记录已完成，已下载的媒体会保留；稍后再次同步即可继续。'
    if stage.startswith('full-download'):
        return '从 AnkiWeb 下载资料库时连接中断，手机本地资料库没有被覆盖。请检查网络后重试。'
    if stage.startswith('full-upload'):
        return '上传资料库到 AnkiWeb 时连接中断，AnkiWeb 上的资料库没有被替换。请检查网络后重试。'
    if stage.startswith('collection'):
        return '词卡同步时连接中断，尚未确认完成。已保留手机资料和同步前备份，请检查网络后重试。'
    return '同步因连接中断未完成，已保留手机资料和同步前备份，请检查网络后重试。'

def manager():
    if _manager is None:
        raise ValueError('手机账户尚未初始化')
    return _manager

def initialize(directory, vault):
    global _manager
    _manager = Accounts(directory, vault)
    return _manager

class Accounts:
    def __init__(self, directory, vault, collection_factory=None):
        self.directory = Path(directory).resolve()
        self.vault = vault
        self.factory = collection_factory
        self.pending = None
        self.stage = 'idle'
        self.progress_path = self.directory / 'sync-progress.json'

    def progress(self, stage, message, **details):
        self.stage = stage
        payload = dict(stage=stage, message=message, updated=time.time(), **details)
        self.directory.mkdir(parents=True, exist_ok=True)
        temporary = self.progress_path.with_suffix('.tmp')
        temporary.write_text(json.dumps(payload, ensure_ascii=False), encoding='utf8')
        os.replace(temporary, self.progress_path)

    def media(self, col, auth):
        for attempt in range(4):
            self.progress('media', '词卡与学习记录已同步；正在同步图片和音频…', attempt=attempt+1)
            try:
                col.sync_media(auth)
                deadline = time.monotonic() + 3600
                previous = None
                while True:
                    status = col.media_sync_status()
                    if not status.active:
                        return
                    counts = tuple(getattr(status.progress, name) for name in ('checked', 'added', 'removed'))
                    if counts != previous:
                        self.progress('media', '词卡与学习记录已同步；媒体：'+' / '.join(counts), attempt=attempt+1)
                        previous = counts
                    if time.monotonic() > deadline:
                        col.abort_media_sync()
                        raise ValueError('媒体同步尚未完成，已保留下载进度，请再次同步继续')
                    time.sleep(1)
            except Exception as error:
                if attempt == 3 or not retryable(error):
                    raise
                # Native media metadata retains committed batches. Never reset it.
                self.progress('media', '媒体同步连接中断，已下载文件保留，正在重试…', attempt=attempt+1, retry=attempt+2)
                time.sleep(2*(attempt+1))

    def record(self):
        raw = self.vault.readSecret()
        return json.loads(str(raw)) if raw else None

    def save(self, value):
        self.vault.writeSecret(json.dumps(value))

    def collection(self, path):
        if self.factory:
            return self.factory(str(path))
        from anki.collection import Collection
        return Collection(str(path))

    def source(self, name):
        account = self.record()
        if not account or name != account['name']:
            raise ValueError('请先在手机登录 AnkiWeb')
        identity = hashlib.sha256(account['name'].casefold().encode()).hexdigest()
        path = self.directory / 'ankiweb' / identity / 'collection.anki2'
        return dict(file=str(path), demo=False, profile=name, account_id=identity)

    def profiles(self):
        record = self.record()
        return [dict(name=record['name'], signed_in=True)] if record else []

    @staticmethod
    def endpoint(auth, value):
        if value:
            uri = urlparse(value)
            if uri.scheme != 'https' or not ((uri.hostname or '') == 'ankiweb.net' or (uri.hostname or '').endswith('.ankiweb.net')):
                raise ValueError('同步服务器地址未通过验证')
            auth.endpoint = value

    def auth(self):
        from anki.sync import SyncAuth
        record = self.record()
        if not record:
            raise ValueError('请先在手机登录 AnkiWeb')
        auth = SyncAuth.FromString(base64.b64decode(record['auth']))
        auth.io_timeout_secs = 60
        self.endpoint(auth, auth.endpoint)
        return auth

    def remember_auth(self, auth):
        record = self.record()
        record['auth'] = base64.b64encode(auth.SerializeToString()).decode()
        self.save(record)

    def login(self, username, password, *, battle_profile=None):
        username = username.strip()
        if not username or not password:
            raise LoginError('请输入 AnkiWeb 邮箱和密码。')
        record = self.record()
        saved_profile = record['name'] if record else None
        if battle_profile is not None and any(
                profile and username.casefold() != profile.casefold()
                for profile in (battle_profile, saved_profile)):
            raise LoginError('当前战斗进行中，请用本场绑定的 AnkiWeb 账户重新登录。')
        name = battle_profile or username
        if not battle_profile and saved_profile and saved_profile.casefold() == username.casefold():
            name = saved_profile
        identity = hashlib.sha256(name.casefold().encode()).hexdigest()
        path = self.directory / 'ankiweb' / identity / 'collection.anki2'
        # Signing in during battle must leave the held collection and its undo window alone.
        with tempfile.TemporaryDirectory(prefix='anki-login-', dir=self.directory) as temporary:
            auth = self.authenticate(Path(temporary) / 'collection.anki2', username, password)
        if not path.is_file():
            path.parent.mkdir(parents=True, exist_ok=True)
            with closing(self.collection(path)):
                pass
        self.save(dict(name=name, auth=base64.b64encode(auth.SerializeToString()).decode()))
        self.pending = None
        return dict(state='signed_in')

    def authenticate(self, path, username, password):
        try:
            with closing(self.collection(path)) as col:
                auth = col.sync_login(username, password, None)
                self.endpoint(auth, auth.endpoint)
                return auth
        except Exception as error:
            report(error, 'login')
            status = error_status(error)
            kind = getattr(getattr(error, 'kind', None), 'name', '')
            if kind == 'AUTH' or status == 401:
                raise LoginError('邮箱或密码未通过 AnkiWeb 验证，请重新输入。') from None
            if status == 429:
                raise LoginError('AnkiWeb 暂时限制了登录请求，请稍后重试。') from None
            if status is not None and 500 <= status <= 599:
                raise LoginError('AnkiWeb 登录服务暂时不可用，请稍后重试。') from None
            if retryable(error):
                raise LoginError('无法连接 AnkiWeb。请保持游戏在前台，检查手机网络后重试。') from None
            raise LoginError('AnkiWeb 登录未完成，请稍后重试。') from None

    def session_settings(self, source):
        actual = self.source(source['profile'])
        if any(source.get(k) != v for k, v in actual.items()):
            raise ValueError('账户或资料库已变化，请重新选择')
        auth = self.auth()
        return auth.hkey, auth.endpoint or None, True

    def sync(self, request):
        source = self.source(request.get('profile'))
        if any(request.get(k) != v for k, v in source.items()):
            raise ValueError('同步目标与当前账户不一致')
        path = Path(source['file'])
        auth = self.auth()
        col = self.collection(path)
        try:
            self.progress('backup', '正在保存本机同步前备份…')
            backup = path.parent / 'backups'
            backup.mkdir(exist_ok=True)
            col.create_backup(backup_folder=str(backup), force=False, wait_for_completion=True)
            self.progress('collection', '正在同步牌组和学习记录…')
            result = col.sync_collection(auth, False)
            self.endpoint(auth, result.new_endpoint)
            self.remember_auth(auth)
            if result.required != result.NO_CHANGES:
                allowed = ['download', 'upload']
                if result.required == result.FULL_DOWNLOAD:
                    allowed = ['download']
                elif result.required == result.FULL_UPLOAD:
                    allowed = ['upload']
                elif result.required != result.FULL_SYNC:
                    raise ValueError('同步未完成，请重试')
                direction = request.get('direction')
                pending = self.pending
                valid = (pending and request.get('confirmation') == pending['token']
                         and pending['file'] == str(path) and pending['required'] == result.required
                         and time.monotonic() < pending['expires'] and direction in allowed)
                if direction and not valid:
                    raise ValueError('全量同步确认已失效，请重新检查并选择方向')
                if not valid:
                    token = uuid.uuid4().hex
                    self.pending = dict(token=token, file=str(path), required=result.required,
                                        expires=time.monotonic() + 300)
                    self.progress('confirmation', '等待选择全量同步方向，尚未覆盖资料库。')
                    return dict(state='full', confirmation=token, directions=allowed,
                                local_cards=col.db.scalar('select count(*) from cards'),
                                message='下载会替换手机本地词卡及学习记录；上传会替换 AnkiWeb 词卡及学习记录。已保留手机同步前备份。')
                self.pending = None
                self.progress('full-'+direction, '正在从 AnkiWeb 下载资料库…' if direction=='download' else '正在上传资料库到 AnkiWeb…')
                col.create_backup(backup_folder=str(backup), force=True, wait_for_completion=True)
                # A dropped transfer leaves the local file untouched (download) or the
                # server copy untouched (upload), so a retry is safe and keeps the
                # player from having to start a slow transfer over by hand.
                attempts = 3 if direction == 'download' else 2
                for attempt in range(attempts):
                    col.close_for_full_sync()
                    failed = None
                    try:
                        col.full_upload_or_download(auth=auth, server_usn=None, upload=direction == 'upload')
                    except Exception as error:
                        failed = error
                    finally:
                        col.reopen(after_full_sync=True)
                    if failed is None:
                        break
                    if attempt + 1 >= attempts or not retryable(failed):
                        raise failed
                    self.progress('full-'+direction, '传输中断，正在重试（第 %d 次）…' % (attempt+2), attempt=attempt+2)
                    time.sleep(3*(attempt+1))
            else:
                self.pending = None
            # Media is an independent native sync; do not report completion early.
            self.media(col, auth)
            self.progress('complete', '牌组、学习记录和媒体同步完成。', cards=col.db.scalar('select count(*) from cards'))
            return dict(state='synced', media='synced', media_complete=True,
                        cards=col.db.scalar('select count(*) from cards'))
        except Exception as error:
            stage = self.stage
            report(error, stage)
            diagnostic = error_diagnostic(error)
            if retryable(error):
                message = failure_message(stage)
                self.progress('error', message, failed_stage=stage, **diagnostic)
                raise ValueError(message) from None
            if type(error).__name__ == 'SyncError' and diagnostic.get('sync_kind') == 'AUTH':
                message = 'AnkiWeb 登录状态已失效，请重新登录账户后再同步。'
                self.progress('error', message, failed_stage=stage, **diagnostic)
                raise ValueError(message) from None
            self.progress('error', '同步未完成，请稍后重试。', failed_stage=stage, **diagnostic)
            raise
        finally:
            col.close()
