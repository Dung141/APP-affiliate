"""Isolated TEST-01. No access to receipts, beneficiaries or LIVE money tables."""
from contextlib import closing
import hashlib
import secrets
import sqlite3
import time

from .core import InputError
from . import trial_requests as requests

START = 1_000_000
CEILING = 10**12
ACCOUNT = 'TEST-01'


class StaleTrial(InputError):
    pass


class TrialUnavailable(InputError):
    pass


class TrialWallet:
    def __init__(self, pairs, admins):
        self.path = pairs.path.with_name(pairs.path.name + '.test-wallet.sqlite3')
        self.pairs = pairs
        self.scope = pairs.scope
        self.drafts = {}
        self.admins = admins

    def allowed(self, actor):
        return type(actor) is int and 0 < actor <= 2**63-1 and actor in self.admins

    def _open(self, db, actor):
        tables = {row[0] for row in db.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")}
        if not tables:
            db.execute('CREATE TABLE trial_scope(scope TEXT PRIMARY KEY)')
            db.execute('INSERT INTO trial_scope VALUES(?)', (self.scope,))
            db.execute("""CREATE TABLE trial_entries(
                id INTEGER PRIMARY KEY, revision TEXT NOT NULL UNIQUE,
                kind TEXT NOT NULL CHECK(kind IN ('initial','add','reset')),
                actor INTEGER NOT NULL, happened INTEGER NOT NULL,
                delta INTEGER NOT NULL, balance INTEGER NOT NULL CHECK(balance BETWEEN 0 AND 1000000000000)
            )""")
            for operation in ('UPDATE','DELETE'):
                db.execute(f"""CREATE TRIGGER trial_no_{operation} BEFORE {operation} ON trial_entries
                               BEGIN SELECT RAISE(ABORT,'immutable trial record'); END""")
            self._append(db, actor, 'initial', START, START)
        elif (tables - {'trial_access','trial_requests','trial_tester','trial_updates'} != {'trial_scope', 'trial_entries'}
              or [row[0] for row in db.execute('SELECT scope FROM trial_scope')] != [self.scope]):
            raise TrialUnavailable('Tệp Ví TEST không khớp với hệ thống này.')

        db.execute("""CREATE TABLE IF NOT EXISTS trial_access(
            id INTEGER PRIMARY KEY CHECK(id=1), issuer INTEGER NOT NULL,
            code_hash TEXT, expires INTEGER, viewer TEXT, granted_by INTEGER
        )""")

        requests.install(db)

    def invite(self, actor, *, revoke=False):
        self.access(actor)
        code = ''.join(secrets.choice('ABCDEFGHJKLMNPQRSTUVWXYZ23456789') for _ in range(10))
        with closing(sqlite3.connect(self.path,timeout=3)) as db, db:
            db.execute('BEGIN IMMEDIATE')
            self._open(db,actor)
            if revoke:
                db.execute('DELETE FROM trial_access')
                return None
            db.execute("""INSERT INTO trial_access(id,issuer,code_hash,expires) VALUES(1,?,?,?)
                ON CONFLICT(id) DO UPDATE SET issuer=excluded.issuer,code_hash=excluded.code_hash,
                expires=excluded.expires""",
                (actor,hashlib.sha256(code.encode()).hexdigest(),int(time.time())+300))
        return code

    def viewer(self, scope):
        if not scope or not self.path.is_file() or self.path.is_symlink():
            return False
        try:
            with closing(sqlite3.connect(self.path.as_uri()+'?mode=ro',uri=True,timeout=1)) as db:
                row = db.execute("""SELECT granted_by FROM trial_access,trial_scope
                                    WHERE id=1 AND viewer=? AND scope=?""",(scope,self.scope)).fetchone()
                return bool(row and self.allowed(row[0]))
        except sqlite3.Error:
            return False

    def pending_notice(self):
        if not self.path.is_file() or self.path.is_symlink():
            return None
        try:
            with closing(sqlite3.connect(self.path.as_uri()+'?mode=ro',uri=True,timeout=1)) as db:
                row = db.execute("""SELECT r.id,r.admin FROM trial_requests r,trial_scope s
                    WHERE s.scope=? AND r.state='pending' AND r.notified=0 AND r.retry<=?
                    ORDER BY r.id LIMIT 1""",(self.scope,int(time.time()))).fetchone()
                if row and self.allowed(row[1]):
                    return row
        except sqlite3.Error:
            # Existing 0.17 database, upgraded on first access.
            return None

    def notice_result(self, number, actor, success, retry=60):
        if not self.allowed(actor) or self.path.is_symlink():
            return
        with closing(sqlite3.connect(self.path.as_uri()+'?mode=rw',uri=True,timeout=2)) as db, db:
            db.execute("""UPDATE trial_requests SET notified=?,retry=?
                          WHERE id=? AND admin=? AND EXISTS(SELECT 1 FROM trial_scope WHERE scope=?)""",
                       (int(success),int(time.time())+max(60,retry),number,actor,self.scope))

    def _check_viewer(self, db, scope, code):
        row = db.execute('SELECT * FROM trial_access WHERE id=1').fetchone()
        if not code:
            if row and row['viewer'] == scope and self.allowed(row['granted_by']):
                return
            raise InputError('Chưa được cấp quyền xem Ví TEST.')
        if (not row or not self.allowed(row['issuer']) or not row['code_hash']
                or row['expires'] <= int(time.time()) or not isinstance(code,str)
                or not secrets.compare_digest(row['code_hash'],hashlib.sha256(code.encode()).hexdigest())):
            raise InputError('Mã TEST không hợp lệ hoặc đã hết hạn.')
        db.execute("""UPDATE trial_access SET viewer=?,granted_by=issuer,
                      code_hash=NULL,expires=NULL WHERE id=1""",(scope,))

    @staticmethod
    def _append(db, actor, kind, delta, balance, number=None):
        fields = 'revision,kind,actor,happened,delta,balance'
        values = (secrets.token_hex(12),kind,actor,int(time.time()),delta,balance)
        if number is not None:
            fields += ',request_id'
            values += (number,)
        db.execute(f"INSERT INTO trial_entries({fields}) VALUES({','.join('?' for _ in values)})", values)

    def access(self, actor, *, action='read', amount=0, revision=None, viewer_scope=None, code=None,
               destination=None, number=None, review_id=None, note=None):
        admin = self.allowed(actor)
        guest_action = action in ('withdraw','cancel')
        if note is not None and (not admin or not isinstance(note,str) or action not in ('paid','decline')):
            raise InputError('Thông tin xác nhận không hợp lệ.')
        if ((review_id is not None and not admin) or type(actor) is not int or not 0 < actor <= 2**63-1 or
                (not admin and (not viewer_scope or not self.path.is_file()
                 or action not in ('withdraw','cancel','read'))) or (admin and guest_action)
                or (code is not None and action != 'read')):
            raise InputError('Không có quyền thực hiện thao tác TEST này.')
        if (type(amount) is not int or action not in ('read','add','reset','withdraw','cancel','process','decline','paid')
                or (action in ('add','withdraw') and not 1 <= amount <= CEILING)
                or (action not in ('add','withdraw') and amount != 0)):
            raise InputError('Nhập số tiền TEST bằng đồng, không dùng dấu phân cách.')
        try:
            if self.path.is_symlink():
                raise TrialUnavailable('Không mở được tệp Ví TEST.')
            with closing(sqlite3.connect(self.path, timeout=3)) as db, db:
                db.row_factory = sqlite3.Row
                db.execute('BEGIN IMMEDIATE')
                if not admin:
                    if not db.execute("SELECT 1 FROM sqlite_master WHERE name='trial_access'").fetchone():
                        raise InputError('Không có lời mời TEST.')
                self._open(db, actor)
                if not admin:
                    self._check_viewer(db, viewer_scope, code)
                    if code:
                        requests.install(db)
                last = db.execute('SELECT * FROM trial_entries ORDER BY id DESC LIMIT 1').fetchone()
                if not last:
                    raise TrialUnavailable('Thiếu lịch sử Ví TEST.')
                held, paid, funded = requests.reconcile(db, START)
                can_request = not admin and requests.permitted(db, viewer_scope)
                if action != 'read':
                    if revision != last['revision']:
                        raise StaleTrial('Ví TEST đã thay đổi. Tải lại để kiểm tra.')
                    if guest_action and not can_request:
                        raise InputError('Liên kết này không được rút thử.')
                    if action in ('add','reset'):
                        if action == 'reset' and held:
                            raise InputError('Cần xử lý hết các yêu cầu đang giữ tiền trước khi đặt lại.')
                        new = START if action == 'reset' else last['balance'] + amount
                        if new + held > CEILING:
                            raise InputError('Số dư TEST vượt giới hạn mô phỏng.')
                        self._append(db, actor, action, new - last['balance'], new)
                    elif action == 'withdraw':
                        number = requests.place(db,viewer_scope,amount,destination,last['balance'])
                        self._append(db,actor,'hold',-amount,last['balance']-amount,number)
                    else:
                        delta = requests.change(db,actor,viewer_scope,action,number,self.admins,note)
                        self._append(db,actor,action,delta,last['balance']+delta,number)
                        if action in ('process','paid','decline'):
                            db.execute('INSERT INTO trial_updates(event) VALUES(last_insert_rowid())')
                    held, paid, funded = requests.reconcile(db, START)
                review = {}
                if review_id is not None:
                    review = dict(review=requests.detail(db, review_id, actor, self.admins), funded_vnd=funded)
                rows = db.execute('SELECT * FROM trial_entries ORDER BY id DESC LIMIT 10').fetchall()
                return dict(**review, mode='TEST', account=ACCOUNT, can_manage=admin, balance_vnd=rows[0]['balance'],
                            revision=rows[0]['revision'], can_request=can_request,
                            held_vnd=held,paid_vnd=paid,withdrawals=requests.history(db,viewer_scope,admin),
                            destinations=[dict(key=k,bank=b,number=n,holder=h)
                                          for k,(b,n,h) in requests.DESTINATIONS.items()] if can_request else [],
                            items=[dict(id=r['id'],kind=r['kind'],delta_vnd=r['delta'],request_id=r['request_id'],
                                        balance_vnd=r['balance'],happened=r['happened']) for r in rows])
        except requests.AuditError as exc:
            raise TrialUnavailable(f'⛔ Dừng đối soát · {exc}') from None
        except (OSError, sqlite3.Error):
            raise TrialUnavailable('Không mở được Ví TEST. Kiểm tra tệp dữ liệu thử.') from None

    def preview_decision(self, actor, number, action, note):
        if not self.allowed(actor) or self.path.is_symlink():
            raise InputError('Chỉ Admin được xác nhận giao dịch thử.')
        try:
            with closing(sqlite3.connect(self.path.as_uri()+'?mode=ro',uri=True,timeout=1)) as db:
                return requests.decision(db,number,action,note)
        except sqlite3.Error:
            raise TrialUnavailable('Không kiểm tra được biên nhận TEST.') from None

    def updates(self, viewer=None, owner=None):
        """Read recent app events or the next undelivered private Telegram event."""
        if self.path.is_symlink() or not self.path.is_file():
            return []
        try:
            with closing(sqlite3.connect(self.path.as_uri()+'?mode=ro',uri=True,timeout=1)) as db:
                db.row_factory = sqlite3.Row
                query = """SELECT e.id AS event,e.kind,e.happened,r.id AS number,
                           r.amount,r.reference,r.reason,r.viewer,h.actor AS customer,a.granted_by
                    FROM trial_updates u JOIN trial_entries e ON e.id=u.event
                    JOIN trial_requests r ON r.id=e.request_id
                    JOIN trial_entries h ON h.request_id=r.id AND h.kind='hold'
                    JOIN trial_access a ON a.viewer=r.viewer JOIN trial_tester t ON t.viewer=r.viewer
                    WHERE EXISTS(SELECT 1 FROM trial_scope WHERE scope=?)"""
                if viewer is not None:
                    query += ' AND r.viewer=? AND h.actor=? ORDER BY e.id DESC LIMIT 5'
                    params = (self.scope, viewer, owner)
                else:
                    query += """ AND u.sent=0 AND u.retry<=?
                                 AND (e.kind!='process' OR r.state='processing')
                                 ORDER BY e.id LIMIT 1"""
                    params = (self.scope, int(time.time()))
                return [dict(row) for row in db.execute(query,params) if self.allowed(row['granted_by'])]
        except sqlite3.Error:
            # No TEST wallet, a pre-upgrade database or a transient read error.
            return []

    def inbox(self, viewer, owner):
        return [{k:r[k] for k in ('event','number','kind','happened')}
                for r in self.updates(viewer,owner)]

    def customer_notice(self):
        rows = self.updates()
        if not rows or self.pairs.path.is_symlink():
            return None
        row = rows[0]
        try:
            with closing(sqlite3.connect(self.pairs.path.as_uri()+'?mode=ro',uri=True,timeout=1)) as db:
                link = db.execute("""SELECT receipt FROM bindings,pairing_scope
                    WHERE owner=? AND scope=?""",(row['customer'],self.scope)).fetchone()
            if not link or hashlib.sha256(link[0].encode()).hexdigest() != row['viewer']:
                self.mark_update(row['event'],True)
                return None
            return row
        except sqlite3.Error:
            return None

    def mark_update(self, event, sent, retry=60):
        if self.path.is_symlink():
            return
        with closing(sqlite3.connect(self.path.as_uri()+'?mode=rw',uri=True,timeout=2)) as db, db:
            db.execute("""UPDATE trial_updates SET sent=?,retry=? WHERE event=?
                        AND EXISTS(SELECT 1 FROM trial_scope WHERE scope=?)""",
                       (int(sent),int(time.time())+max(60,retry),event,self.scope))
