"""Account controls shared by the LIVE bot, Android and the local admin."""
from contextlib import closing
import json
import sqlite3
import time

from .core import InputError

LOCKED = 'Tài khoản CashBack Affiliate đã bị khóa. Vui lòng liên hệ quản trị viên để được hỗ trợ.'


class Locked(InputError):
    pass


def installed(db):
    return db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='live_accounts'").fetchone()


def install(db):
    db.execute("""CREATE TABLE IF NOT EXISTS live_accounts(
        owner INTEGER PRIMARY KEY REFERENCES live_users(owner),
        rate INTEGER CHECK(rate BETWEEN 0 AND 10000),
        locked INTEGER NOT NULL CHECK(locked IN (0,1)),
        note TEXT NOT NULL, revision INTEGER NOT NULL)""")
    db.execute("""CREATE TABLE IF NOT EXISTS live_account_log(
        owner INTEGER NOT NULL REFERENCES live_users(owner), revision INTEGER NOT NULL,
        actor INTEGER NOT NULL REFERENCES live_users(owner), happened INTEGER NOT NULL,
        action TEXT NOT NULL, reason TEXT NOT NULL, previous TEXT NOT NULL, updated TEXT NOT NULL,
        PRIMARY KEY(owner,revision))""")


def locked(db, owner):
    return bool(installed(db) and db.execute(
        'SELECT 1 FROM live_accounts WHERE owner=? AND locked=1', (owner,)).fetchone())


def require_active(db, owner):
    if locked(db, owner):
        raise Locked(LOCKED)


def effective(db, owner, default):
    if installed(db):
        row = db.execute('SELECT rate FROM live_accounts WHERE owner=?', (owner,)).fetchone()
        if row and row[0] is not None:
            return row[0]
    return default


def settings(db, owner):
    row = installed(db) and db.execute(
        'SELECT rate,locked,note,revision FROM live_accounts WHERE owner=?', (owner,)).fetchone()
    return dict(row) if row else dict(rate=None, locked=0, note='', revision=0)


def clean(value, limit, required=False):
    if not isinstance(value, str) or len(value) > limit or not value.isprintable():
        if value == '' and not required:
            return ''
        raise InputError(f'Chỉ nhập một dòng, tối đa {limit} ký tự.')
    if required and not value.strip():
        raise InputError('Cần nhập lý do thay đổi.')
    return value.strip()


def change(console, actor, alias, revision, action, value, reason):
    if type(revision) is not int or revision < 0 or action not in ('rate', 'locked', 'note'):
        raise InputError('Yêu cầu không hợp lệ.')
    reason = clean(reason, 160, True)
    if action == 'rate' and value is not None and (type(value) is not int or not 0 <= value <= 10000):
        raise InputError('Tỷ lệ từ 0 đến 100%, tối đa hai chữ số thập phân.')
    if action == 'locked':
        if type(value) is not bool:
            raise InputError('Trạng thái không hợp lệ.')
        value = int(value)
    if action == 'note':
        value = clean(value, 400)
    if console.path.is_symlink():
        raise PermissionError
    with closing(sqlite3.connect(console.path.as_uri()+'?mode=rw', uri=True, timeout=3)) as db, db:
        db.row_factory = sqlite3.Row
        db.execute('PRAGMA foreign_keys=ON')
        db.execute('BEGIN IMMEDIATE')
        console.authorize(db, actor)
        owner = console.resolve(db, alias)
        if action == 'locked' and owner in console.admins:
            raise InputError('Không thể khóa tài khoản quản trị trên trang khách hàng.')
        install(db)
        state = settings(db, owner)
        if state['revision'] != revision:
            raise InputError('Hồ sơ đã thay đổi. Đóng và mở lại để kiểm tra.')
        old = state[action]
        if old == value:
            raise InputError('Chưa có thay đổi.')
        state[action] = value
        db.execute("""INSERT INTO live_accounts(owner,rate,locked,note,revision) VALUES(?,?,?,?,?)
            ON CONFLICT(owner) DO UPDATE SET rate=excluded.rate,locked=excluded.locked,
            note=excluded.note,revision=excluded.revision""",
            (owner,state['rate'],state['locked'],state['note'],revision+1))
        db.execute('INSERT INTO live_account_log VALUES(?,?,?,?,?,?,?,?)',
                   (owner,revision+1,actor,int(time.time()),action,reason,
                    json.dumps(old,ensure_ascii=False),json.dumps(value,ensure_ascii=False)))


def profile(db, owner):
    result = settings(db, owner)
    result['links'] = [dict(r) for r in db.execute("""SELECT l.created,l.short,l.bps,p.name FROM live_links l
        LEFT JOIN live_previews p USING(tag) WHERE l.owner=? ORDER BY l.rowid DESC""",(owner,))]
    result['ledger'] = [dict(r) for r in db.execute("""SELECT kind,amount,happened,checkout,batch
        FROM live_ledger WHERE owner=? ORDER BY id DESC""",(owner,))]
    result['log'] = []
    if installed(db):
        for row in db.execute("""SELECT actor,happened,action,reason,previous,updated
                FROM live_account_log WHERE owner=? ORDER BY revision DESC""",(owner,)):
            result['log'].append(dict(actor=str(row['actor']),happened=row['happened'],action=row['action'],
                reason=row['reason'],previous=json.loads(row['previous']),updated=json.loads(row['updated'])))
    return result
