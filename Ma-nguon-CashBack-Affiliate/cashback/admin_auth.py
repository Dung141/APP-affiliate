"""Private Telegram login for the loopback console. All durable tokens are hashed."""
from contextlib import closing, contextmanager
import secrets
import sqlite3
import threading
import time

from .pairing import digest

HOST = '127.0.0.1'
PORT = 8765
ORIGIN = f'http://{HOST}:{PORT}'
# One sign-in lasts two hours. It lives in memory, so restarting run-admin.cmd ends it.
LIFETIME = 2 * 3600
BUTTON = '🌐 Quản trị web'


@contextmanager
def tickets(pairs):
    path = pairs.path.with_name(pairs.path.name + '.admin.sqlite3')
    if path.is_symlink():
        raise ValueError('Invalid login store')
    with closing(sqlite3.connect(path, timeout=2)) as db, db:
        db.execute('BEGIN IMMEDIATE')
        db.execute("""CREATE TABLE IF NOT EXISTS web_tickets(
            scope TEXT, actor INTEGER, hashed TEXT UNIQUE, expires INTEGER,
            PRIMARY KEY(scope, actor))""")
        db.execute('DELETE FROM web_tickets WHERE expires<=?', (int(pairs.now()),))
        yield db


def issue(pairs, actor, admins):
    if not pairs or type(actor) is not int or actor not in admins:
        raise PermissionError
    code = secrets.token_hex(10).upper()
    with tickets(pairs) as db:
        db.execute('INSERT OR REPLACE INTO web_tickets VALUES(?,?,?,?)',
                   (pairs.scope, actor, digest(code), int(pairs.now()) + 300))
    return code


class Sessions:
    def __init__(self, pairs, admins):
        self.pairs, self.admins = pairs, admins
        self.active = {}
        self.lock = threading.Lock()

    def login(self, code):
        if not isinstance(code, str) or len(code.strip()) != 20:
            raise PermissionError
        with tickets(self.pairs) as db:
            hashed = digest(code.strip().upper())
            row = db.execute('SELECT actor FROM web_tickets WHERE scope=? AND hashed=?',
                             (self.pairs.scope, hashed)).fetchone()
            if not row or row[0] not in self.admins:
                raise PermissionError
            db.execute('DELETE FROM web_tickets WHERE hashed=?', (hashed,))
        token = secrets.token_urlsafe(32)
        with self.lock:
            self.active = {key: value for key, value in self.active.items()
                           if value[0] != row[0] and value[1] > time.monotonic()}
            self.active[digest(token)] = (row[0], time.monotonic() + LIFETIME)
        return token

    def check(self, token, logout=False):
        with self.lock:
            key = digest(token)
            actor, expiry = self.active.get(key, (None, 0))
            if actor not in self.admins or expiry <= time.monotonic():
                raise PermissionError
            if logout:
                del self.active[key]
            return actor
