"""言灵旅团 · 存档云同步服务

Zero-dependency Python HTTP service. Stores one encrypted-at-rest-agnostic
save snapshot per account. Deployed as a single-port HTTP app.

Protocol (all JSON unless noted):
  POST /api/register   {account, password} -> {token, account}
  POST /api/login      {account, password} -> {token, account}
  GET  /api/status     Bearer token        -> {has_snapshot, updated_at, size, sha256}
  GET  /api/snapshot   Bearer token        -> application/zip bytes
  POST /api/snapshot   Bearer token + zip  -> {ok, updated_at, size}
  POST /api/logout     Bearer token        -> {ok}
  GET  /api/health                          -> {ok}
"""
import hashlib
import hmac
import json
import os
import secrets
import sqlite3
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

DB_PATH = Path(os.environ.get('YL_SYNC_DB', str(Path(__file__).resolve().parent / 'sync.db')))
MAX_SNAPSHOT = 32 * 1024 * 1024  # 32 MiB per save
MAX_BODY = MAX_SNAPSHOT + 64 * 1024
TOKEN_TTL = 60 * 60 * 24 * 90
PBKDF2_ROUNDS = 180_000
_LOCK = threading.RLock()

_DB = None


def db():
    global _DB
    if _DB is None:
        DB_PATH.parent.mkdir(parents=True, exist_ok=True)
        _DB = sqlite3.connect(str(DB_PATH), check_same_thread=False, timeout=20)
        _DB.execute('PRAGMA journal_mode=WAL')
        _DB.executescript('''
            CREATE TABLE IF NOT EXISTS users(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                account TEXT NOT NULL UNIQUE,
                salt TEXT NOT NULL,
                pwdhash TEXT NOT NULL,
                created_at INTEGER NOT NULL);
            CREATE TABLE IF NOT EXISTS tokens(
                token TEXT PRIMARY KEY,
                user_id INTEGER NOT NULL,
                expires INTEGER NOT NULL);
            CREATE TABLE IF NOT EXISTS snapshots(
                user_id INTEGER PRIMARY KEY,
                updated_at REAL NOT NULL,
                size INTEGER NOT NULL,
                sha256 TEXT NOT NULL,
                blob BLOB NOT NULL);
        ''')
        _DB.commit()
    return _DB


def password_hash(password, salt):
    return hashlib.pbkdf2_hmac('sha256', password.encode('utf-8'),
                              bytes.fromhex(salt), PBKDF2_ROUNDS).hex()


def token_user(token):
    if not token:
        return None
    with _LOCK:
        row = db().execute(
            'SELECT user_id FROM tokens WHERE token=? AND expires>?',
            (token, int(time.time()))).fetchone()
    return row[0] if row else None


def read_json(handler):
    length = int(handler.headers.get('Content-Length') or 0)
    if length <= 0 or length > 16 * 1024:
        raise ValueError('请求长度无效')
    return json.loads(handler.rfile.read(length).decode('utf-8'))


def account_ok(value):
    return isinstance(value, str) and 3 <= len(value) <= 64 and all(
        ch.isalnum() or ch in '._@-+' for ch in value)


class Handler(BaseHTTPRequestHandler):
    server_version = 'YanlingSync/1.0'

    def log_message(self, fmt, *args):
        pass  # never log tokens or account names

    def _send(self, code, payload, content_type='application/json; charset=utf-8'):
        body = payload if isinstance(payload, bytes) else json.dumps(
            payload, ensure_ascii=False).encode('utf-8')
        self.send_response(code)
        self.send_header('Content-Type', content_type)
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type, Authorization')
        self.send_header('Access-Control-Allow-Methods', 'GET, POST, OPTIONS')
        self.end_headers()
        self.wfile.write(body)

    def _error(self, code, message):
        self._send(code, {'error': message})

    def _bearer(self):
        header = self.headers.get('Authorization') or ''
        return header[7:] if header.startswith('Bearer ') else None

    def do_OPTIONS(self):
        self._send(200, b'', 'text/plain')

    def do_GET(self):
        path = self.path.split('?', 1)[0]
        if path == '/api/health':
            return self._send(200, {'ok': True, 'service': 'yanling-save-sync'})
        if path == '/':
            return self._send(200, (
                '<!doctype html><meta charset="utf-8"><title>言灵旅团 · 同步服务</title>'
                '<body style="font:16px/1.7 system-ui;max-width:640px;margin:60px auto;color:#223">'
                '<h1>言灵旅团 · 存档同步服务</h1>'
                '<p>此服务仅用于游戏客户端的账号登录与学习进度同步，不提供网页版游戏。</p>'
                '<p>请在游戏包内打开「账号同步」完成登录。</p></body>'
            ).encode('utf-8'), 'text/html; charset=utf-8')
        uid = token_user(self._bearer())
        if uid is None:
            return self._error(401, '登录状态已失效，请重新登录')
        if path == '/api/status':
            with _LOCK:
                row = db().execute(
                    'SELECT updated_at,size,sha256 FROM snapshots WHERE user_id=?',
                    (uid,)).fetchone()
            return self._send(200, {
                'has_snapshot': row is not None,
                'updated_at': row[0] if row else None,
                'size': row[1] if row else 0,
                'sha256': row[2] if row else None})
        if path == '/api/snapshot':
            with _LOCK:
                row = db().execute('SELECT blob FROM snapshots WHERE user_id=?', (uid,)).fetchone()
            if row is None:
                return self._error(404, '云端还没有存档')
            return self._send(200, bytes(row[0]), 'application/zip')
        return self._error(404, '接口不存在')

    def do_POST(self):
        path = self.path.split('?', 1)[0]
        if path in ('/api/register', '/api/login'):
            try:
                body = read_json(self)
                account, password = body.get('account'), body.get('password')
            except (ValueError, KeyError, UnicodeDecodeError):
                return self._error(400, '请求格式错误')
            if not account_ok(account) or not isinstance(password, str) or not 6 <= len(password) <= 128:
                return self._error(400, '账号需 3-64 位字母数字，密码需 6-128 位')
            with _LOCK:
                conn = db()
                row = conn.execute('SELECT id,salt,pwdhash FROM users WHERE account=?',
                                   (account,)).fetchone()
                if path == '/api/register':
                    if row:
                        return self._error(409, '该账号已注册，请直接登录')
                    salt = secrets.token_hex(16)
                    conn.execute('INSERT INTO users(account,salt,pwdhash,created_at) VALUES(?,?,?,?)',
                                 (account, salt, password_hash(password, salt), int(time.time())))
                    conn.commit()
                    row = conn.execute('SELECT id,salt,pwdhash FROM users WHERE account=?',
                                       (account,)).fetchone()
                if row is None or not hmac.compare_digest(row[2], password_hash(password, row[1])):
                    return self._error(401, '账号或密码不正确')
                uid = row[0]
                token = secrets.token_urlsafe(32)
                conn.execute('INSERT INTO tokens(token,user_id,expires) VALUES(?,?,?)',
                             (token, uid, int(time.time()) + TOKEN_TTL))
                conn.execute('DELETE FROM tokens WHERE expires<?', (int(time.time()),))
                conn.commit()
            return self._send(200, {'token': token, 'account': account})

        uid = token_user(self._bearer())
        if uid is None:
            return self._error(401, '登录状态已失效，请重新登录')
        if path == '/api/logout':
            with _LOCK:
                db().execute('DELETE FROM tokens WHERE token=?', (self._bearer(),))
                db().commit()
            return self._send(200, {'ok': True})
        if path == '/api/snapshot':
            length = int(self.headers.get('Content-Length') or 0)
            if length <= 0 or length > MAX_BODY:
                return self._error(413, '存档过大或请求无效')
            blob = self.rfile.read(length)
            if len(blob) != length:
                return self._error(400, '请求不完整')
            digest = hashlib.sha256(blob).hexdigest()
            stamp = time.time()
            with _LOCK:
                conn = db()
                conn.execute('INSERT OR REPLACE INTO snapshots(user_id,updated_at,size,sha256,blob)'
                             ' VALUES(?,?,?,?,?)', (uid, stamp, len(blob), digest, blob))
                conn.commit()
            return self._send(200, {'ok': True, 'updated_at': stamp, 'size': len(blob),
                                   'sha256': digest})
        return self._error(404, '接口不存在')


def main():
    port = int(os.environ.get('PORT') or 3000)
    db()
    server = ThreadingHTTPServer(('0.0.0.0', port), Handler)
    print(f'yanling sync listening on {port}', flush=True)
    server.serve_forever()


if __name__ == '__main__':
    main()
