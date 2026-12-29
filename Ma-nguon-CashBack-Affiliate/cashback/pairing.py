"""Single-use Android pairing. Bot and API share only this small sidecar database."""
from contextlib import closing, contextmanager
import hashlib
from pathlib import Path
import secrets
import sqlite3
import time

LIFETIME = 300
ALPHABET = 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789'


class PairError(Exception):
    pass


def digest(text):
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


class PairStore:
    def __init__(self, live_path, bot, affiliate, *, now=time.time):
        # Pairing transactions are always separate from bot data.
        path = Path(live_path).resolve()
        self.live_path = path
        self.path = path.with_name(path.name + '.pairing.sqlite3')
        self.scope = digest(f'{bot}:{affiliate}')
        self.now = now

    @contextmanager
    def transaction(self):
        with closing(sqlite3.connect(self.path, timeout=3)) as db, db:
            db.row_factory = sqlite3.Row
            db.execute('BEGIN IMMEDIATE')
            db.execute('CREATE TABLE IF NOT EXISTS pairing_scope(id INTEGER PRIMARY KEY, scope TEXT NOT NULL)')
            db.execute('INSERT OR IGNORE INTO pairing_scope VALUES(1,?)', (self.scope,))
            if db.execute('SELECT scope FROM pairing_scope WHERE id=1').fetchone()[0] != self.scope:
                raise PairError('scope_mismatch')
            db.execute('''CREATE TABLE IF NOT EXISTS bindings(
                subject TEXT PRIMARY KEY, owner INTEGER UNIQUE NOT NULL, linked_at INTEGER NOT NULL,
                receipt TEXT UNIQUE NOT NULL)''')
            db.execute('''CREATE TABLE IF NOT EXISTS requests(
                subject TEXT PRIMARY KEY, code_hash TEXT UNIQUE NOT NULL,
                token TEXT UNIQUE NOT NULL, check_number TEXT NOT NULL, expires INTEGER NOT NULL,
                owner INTEGER UNIQUE)''')
            db.execute('''CREATE TABLE IF NOT EXISTS attempts(
                actor TEXT PRIMARY KEY, count INTEGER NOT NULL, until_time INTEGER NOT NULL)''')
            db.execute('''CREATE TABLE IF NOT EXISTS removals(
                owner INTEGER PRIMARY KEY, token TEXT UNIQUE NOT NULL, expires INTEGER NOT NULL)''')
            now = int(self.now())
            db.execute('DELETE FROM requests WHERE expires<=?', (now,))
            db.execute('DELETE FROM attempts WHERE until_time<=?', (now,))
            db.execute('DELETE FROM removals WHERE expires<=?', (now,))
            yield db, now

    @staticmethod
    def limit(db, actor, now):
        db.execute('''INSERT INTO attempts VALUES(?,1,?)
                      ON CONFLICT(actor) DO UPDATE SET count=count+1''', (actor, now + 60))
        if db.execute('SELECT count FROM attempts WHERE actor=?', (actor,)).fetchone()[0] > 5:
            raise PairError('rate_limited')

    def status(self, subject):
        with self.transaction() as (db, now):
            row = db.execute('SELECT owner FROM bindings WHERE subject=?', (subject,)).fetchone()
            if row:
                return {'state': 'linked', 'suffix': str(row['owner'])[-4:]}
            row = db.execute('SELECT * FROM requests WHERE subject=?', (subject,)).fetchone()
            if not row:
                return {'state': 'unlinked'}
            return {'state': 'confirm' if row['owner'] else 'pending',
                    'check_number': row['check_number'], 'expires_in': row['expires'] - now}

    def issue(self, subject):
        with self.transaction() as (db, now):
            if db.execute('SELECT 1 FROM bindings WHERE subject=?', (subject,)).fetchone():
                raise PairError('already_linked')
            self.limit(db, 'app:' + subject, now)
            code = ''.join(secrets.choice(ALPHABET) for _ in range(12))
            check = f'{secrets.randbelow(1_000_000):06d}'
            db.execute('DELETE FROM requests WHERE subject=?', (subject,))
            db.execute('INSERT INTO requests VALUES(?,?,?,?,?,NULL)',
                       (subject, digest(code), secrets.token_hex(16), check, now + LIFETIME))
            return {'state': 'pending', 'code': code, 'check_number': check, 'expires_in': LIFETIME}

    def cancel(self, subject):
        with self.transaction() as (db, _):
            db.execute('DELETE FROM requests WHERE subject=?', (subject,))
        return self.status(subject)

    def claim(self, owner, code):
        # Commit failed attempts too. Re-sending the same command recovers a lost Telegram reply.
        with self.transaction() as (db, now):
            if db.execute('SELECT 1 FROM bindings WHERE owner=?', (owner,)).fetchone():
                raise PairError('already_linked')
            self.limit(db, f'tg:{owner}', now)
            row = db.execute('SELECT * FROM requests WHERE code_hash=?', (digest(code),)).fetchone()
            if row and row['owner'] in (None, owner):
                db.execute('DELETE FROM requests WHERE owner=? AND token!=?', (owner, row['token']))
                db.execute('UPDATE requests SET owner=? WHERE token=?', (owner, row['token']))
                return row['token'], row['check_number']
        raise PairError('invalid_request')

    def decide(self, owner, token, approve):
        with self.transaction() as (db, now):
            previous = db.execute('SELECT 1 FROM bindings WHERE owner=? AND receipt=?',
                                  (owner, token)).fetchone()
            if previous:
                return 'linked'
            row = db.execute('SELECT subject FROM requests WHERE owner=? AND token=?',
                             (owner, token)).fetchone()
            if not row:
                raise PairError('invalid_request')
            db.execute('DELETE FROM requests WHERE token=?', (token,))
            if not approve:
                return 'cancelled'
            db.execute('INSERT INTO bindings VALUES(?,?,?,?)', (row['subject'], owner, now, token))
            return 'linked'

    def request_removal(self, owner):
        with self.transaction() as (db, now):
            if not db.execute('SELECT 1 FROM bindings WHERE owner=?', (owner,)).fetchone():
                raise PairError('not_linked')
            token = secrets.token_hex(16)
            db.execute('INSERT OR REPLACE INTO removals VALUES(?,?,?)', (owner, token, now + LIFETIME))
            return token

    def remove(self, owner, token, approve):
        with self.transaction() as (db, _):
            if not db.execute('DELETE FROM removals WHERE owner=? AND token=?', (owner, token)).rowcount:
                raise PairError('invalid_request')
            if approve:
                db.execute('DELETE FROM bindings WHERE owner=?', (owner,))
                return 'removed'
            return 'kept'
