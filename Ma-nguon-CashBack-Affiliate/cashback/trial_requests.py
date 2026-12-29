"""Simulated withdrawal lifecycle. No bank data, payment APIs or LIVE database."""
import re
import time
import unicodedata

from .core import InputError

# An allowlist of deliberately non-routable demo recipients.
DESTINATIONS = {
    'demo1': ('Vietcombank', 'TEST-0001', 'NGUYEN VAN TEST'),
    'demo2': ('MB Bank', 'TEST-0002', 'NGUYEN VAN TEST'),
}
KINDS = ('initial','add','reset','hold','cancel','process','decline','paid')
PENDING = ('pending','processing')


def install(db):
    # Rebuild once inside the caller's write transaction. Keep every old ID and revision.
    if not db.execute("SELECT 1 FROM sqlite_master WHERE name='trial_requests'").fetchone():
        db.execute('ALTER TABLE trial_entries RENAME TO old_trial_entries')
        db.execute(f"""CREATE TABLE trial_entries(
            id INTEGER PRIMARY KEY, revision TEXT NOT NULL UNIQUE,
            kind TEXT NOT NULL CHECK(kind IN {KINDS}), actor INTEGER NOT NULL, happened INTEGER NOT NULL,
            delta INTEGER NOT NULL, balance INTEGER NOT NULL CHECK(balance BETWEEN 0 AND 1000000000000),
            request_id INTEGER, UNIQUE(request_id,kind))""")
        db.execute("""INSERT INTO trial_entries(id,revision,kind,actor,happened,delta,balance)
                      SELECT id,revision,kind,actor,happened,delta,balance FROM old_trial_entries""")
        db.execute('DROP TABLE old_trial_entries')
        for operation in ('UPDATE','DELETE'):
            db.execute(f"""CREATE TRIGGER trial_no_{operation} BEFORE {operation} ON trial_entries
                           BEGIN SELECT RAISE(ABORT,'immutable trial record'); END""")
        db.execute("""CREATE TABLE trial_requests(
            id INTEGER PRIMARY KEY, viewer TEXT NOT NULL, amount INTEGER NOT NULL CHECK(amount>0),
            bank TEXT NOT NULL, number TEXT NOT NULL, holder TEXT NOT NULL,
            state TEXT NOT NULL CHECK(state IN ('pending','processing','cancelled','declined','paid')),
            created INTEGER NOT NULL, updated INTEGER NOT NULL, handler INTEGER,
            admin INTEGER NOT NULL, notified INTEGER NOT NULL DEFAULT 0, retry INTEGER NOT NULL DEFAULT 0)""")
        db.execute("""CREATE TABLE trial_tester(id INTEGER PRIMARY KEY CHECK(id=1), viewer TEXT NOT NULL)""")
    db.execute("""CREATE TRIGGER IF NOT EXISTS trial_fixed_request
                  BEFORE UPDATE OF id,viewer,amount,bank,number,holder,created,admin ON trial_requests
                  BEGIN SELECT RAISE(ABORT,'immutable trial request'); END""")
    # Completed 0.18/0.19 requests keep NULL metadata. Never invent old receipts.
    columns = {r[1] for r in db.execute('PRAGMA table_info(trial_requests)')}
    for field in ('reference','reason'):
        if field not in columns:
            db.execute(f'ALTER TABLE trial_requests ADD COLUMN {field} TEXT')
    db.execute('CREATE UNIQUE INDEX IF NOT EXISTS trial_once ON trial_requests(reference COLLATE NOCASE)')
    db.execute("""CREATE TRIGGER IF NOT EXISTS trial_close_once
        BEFORE UPDATE OF state,reference,reason ON trial_requests
        WHEN OLD.state NOT IN ('pending','processing')
        OR (NEW.state='paid') != (NEW.reference IS NOT NULL)
        OR (NEW.state='declined') != (NEW.reason IS NOT NULL)
        BEGIN SELECT RAISE(ABORT,'invalid test receipt'); END""")
    db.execute("""CREATE TABLE IF NOT EXISTS trial_updates(
        event INTEGER PRIMARY KEY, sent INTEGER NOT NULL DEFAULT 0, retry INTEGER NOT NULL DEFAULT 0)""")
    # The first invited binding is the only account allowed to spend simulated funds.
    db.execute("""INSERT OR IGNORE INTO trial_tester(id,viewer)
                  SELECT 1,viewer FROM trial_access WHERE id=1 AND viewer IS NOT NULL""")


def permitted(db, scope):
    return bool(scope and db.execute("""SELECT 1 FROM trial_tester t JOIN trial_access a ON a.viewer=t.viewer
                                     WHERE t.id=1 AND t.viewer=?""", (scope,)).fetchone())


def totals(db):
    return tuple(db.execute("""SELECT
        coalesce(sum(CASE WHEN state IN ('pending','processing') THEN amount ELSE 0 END),0),
        coalesce(sum(CASE WHEN state='paid' THEN amount ELSE 0 END),0)
        FROM trial_requests""").fetchone())


class AuditError(InputError):
    pass


PATHS = {
    'pending': (('hold',),),
    'processing': (('hold','process'),),
    'cancelled': (('hold','cancel'),),
    'declined': (('hold','decline'), ('hold','process','decline')),
    'paid': (('hold','process','paid'),),
}


def reconcile(db, start):
    """Replay the isolated ledger in the same transaction as any decision."""
    tester = db.execute('SELECT viewer FROM trial_tester WHERE id=1').fetchone()
    requests = {r['id']: r for r in db.execute('SELECT * FROM trial_requests')}
    paths = {key: [] for key in requests}
    balance = funded = 0
    for i, entry in enumerate(db.execute('SELECT * FROM trial_entries ORDER BY id')):
        kind, delta, key = entry['kind'], entry['delta'], entry['request_id']
        balance += delta
        if (type(delta) is not int or balance != entry['balance']
                or (i == 0) != (kind == 'initial')):
            raise AuditError('Số dư từng bước của Ví TEST không khớp.')
        if kind in ('initial','add','reset'):
            if key is not None or (delta <= 0 if kind == 'add' else balance != start):
                raise AuditError('Khoản cấp hoặc đặt lại Ví TEST không khớp.')
            funded += delta
            continue
        row = requests.get(key)
        if not row:
            raise AuditError('Bút toán TEST thiếu yêu cầu rút.')
        expected = {'hold': -row['amount'], 'cancel': row['amount'], 'decline': row['amount'],
                    'process': 0, 'paid': 0}
        if expected.get(kind) != delta:
            raise AuditError(f'T{key} · Số tiền giữ hoặc hoàn không khớp.')
        paths[key].append((kind,entry['actor']))
    for key, row in requests.items():
        if (not tester or row['viewer'] != tester[0] or type(row['amount']) is not int
                or (row['bank'],row['number'],row['holder']) not in DESTINATIONS.values()):
            raise AuditError(f'T{key} · Liên kết hoặc nơi nhận mẫu không hợp lệ.')
        path = paths[key]
        if tuple(kind for kind, _ in path) not in PATHS[row['state']]:
            raise AuditError(f'T{key} · Trạng thái không khớp lịch sử xử lý.')
        handler = None if row['state'] in ('pending','cancelled') else path[-1][1]
        if row['handler'] != handler or (row['state'] == 'cancelled' and path[0][1] != path[-1][1]):
            raise AuditError(f'T{key} · Người xử lý không khớp lịch sử.')
    held, paid = totals(db)
    if funded != balance + held + paid:
        raise AuditError('Tổng nguồn tiền TEST lệch số dư, khoản giữ và khoản đã chi.')
    return held, paid, funded


DEFAULT_REASON = 'Thông tin yêu cầu cần được kiểm tra lại.'


def decision(db, number, action, note):
    if action == 'paid':
        code = f'TEST-T{number}' if note is None else note.strip().upper()
        if not re.fullmatch(r'TEST-[A-Z0-9][A-Z0-9_-]{1,23}',code):
            raise InputError('Mã chi thử cần bắt đầu bằng TEST- và có 2–24 ký tự chữ, số, - hoặc _.')
        if db.execute('SELECT 1 FROM trial_requests WHERE reference=? COLLATE NOCASE',(code,)).fetchone():
            raise InputError('Mã giao dịch TEST đã dùng. Kiểm tra lại yêu cầu trước khi xác nhận.')
        return code, None
    if action == 'decline':
        reason = DEFAULT_REASON if note is None else unicodedata.normalize('NFC',note.strip())
        if (not 5 <= len(reason) <= 120 or not any(c.isalpha() for c in reason)
                or not all(c.isalpha() or c in ' .,!?()-' for c in reason)
                or re.search(r'[a-zA-Z]\.\w', reason)):
            raise InputError('Nhập lý do 5–120 ký tự, không kèm số, liên kết hoặc thông tin riêng.')
        return None, reason
    return None, None


def detail(db, number, actor, admins):
    if type(number) is not int or not 0 < number <= 2**63-1:
        raise InputError('Mã yêu cầu TEST không hợp lệ.')
    row = db.execute("""SELECT id,amount,bank,number,holder,state,created,updated,handler,reference,reason
                        FROM trial_requests WHERE id=?""", (number,)).fetchone()
    if not row:
        raise InputError('Không tìm thấy yêu cầu TEST.')
    events = [dict(r) for r in db.execute("""SELECT id,kind,happened,balance,delta
              FROM trial_entries WHERE request_id=? ORDER BY id""",(number,))]
    return dict(row, events=events, before_vnd=events[0]['balance']+row['amount'],
                after_vnd=events[0]['balance'],
                can_handle=row['state'] in PENDING and
                (row['handler'] == actor or row['handler'] not in admins))


def place(db, scope, amount, destination, balance):
    if not permitted(db,scope) or not isinstance(destination,str) or destination not in DESTINATIONS:
        raise InputError('Nơi nhận TEST không hợp lệ.')
    if type(amount) is not int or not 0 < amount <= balance:
        raise InputError('Số tiền rút thử vượt số dư khả dụng hoặc không hợp lệ.')
    now = int(time.time())
    admin = db.execute('SELECT granted_by FROM trial_access WHERE viewer=?',(scope,)).fetchone()[0]
    return db.execute("""INSERT INTO trial_requests(viewer,amount,bank,number,holder,state,created,updated,admin)
                         VALUES(?,?,?,?,?,'pending',?,?,?)""",
                      (scope,amount,*DESTINATIONS[destination],now,now,admin)).lastrowid


def change(db, actor, scope, action, number, admins, note=None):
    if type(number) is not int or not 0 < number <= 2**63-1:
        raise InputError('Mã yêu cầu TEST không hợp lệ.')
    row = db.execute('SELECT * FROM trial_requests WHERE id=?',(number,)).fetchone()
    if not row:
        raise InputError('Không tìm thấy yêu cầu TEST.')
    state = row['state']
    if action == 'cancel':
        if not permitted(db,scope) or row['viewer'] != scope or state != 'pending':
            raise InputError('Yêu cầu đã được xử lý hoặc không thuộc liên kết này.')
        new, handler = 'cancelled', None
    else:
        if actor not in admins or action not in ('process','decline','paid'):
            raise InputError('Chỉ Admin xử lý yêu cầu TEST.')
        if state not in PENDING or (state == 'processing' and row['handler'] != actor
                                    and row['handler'] in admins):
            raise InputError('Yêu cầu đã kết thúc hoặc đang do Admin khác xử lý.')
        if action == 'process' and state != 'pending' or action == 'paid' and state != 'processing':
            raise InputError('Trạng thái đã thay đổi. Kiểm tra lại yêu cầu TEST.')
        new, handler = {'process':'processing','paid':'paid','decline':'declined'}[action],actor
    reference, reason = decision(db,number,action,note)
    db.execute('UPDATE trial_requests SET state=?,handler=?,updated=?,reference=?,reason=? WHERE id=?',
               (new,handler,int(time.time()),reference,reason,number))
    return row['amount'] if action in ('cancel','decline') else 0


def history(db, scope, admin):
    if not admin and not permitted(db,scope):
        return []
    rows = [dict(r) for r in db.execute("""
        SELECT r.id,r.amount,r.bank,r.number,r.holder,r.state,r.created,r.updated,r.reference,r.reason,
               e.balance AS after_vnd, e.balance+r.amount AS before_vnd
        FROM trial_requests r JOIN trial_entries e ON e.request_id=r.id AND e.kind='hold'
        WHERE ? OR r.viewer=? ORDER BY r.state IN ('pending','processing') DESC,r.id DESC LIMIT 50
    """,(admin,scope))]
    by_id = {row['id']:row for row in rows}
    if rows:
        marks = ','.join('?' for _ in rows)
        for event in db.execute(f"""SELECT request_id,id,kind,happened,balance
                FROM trial_entries WHERE request_id IN ({marks}) ORDER BY id""",tuple(by_id)):
            by_id[event['request_id']].setdefault('events',[]).append(
                dict(id=event['id'],kind=event['kind'],happened=event['happened'],balance=event['balance']))
    return rows
