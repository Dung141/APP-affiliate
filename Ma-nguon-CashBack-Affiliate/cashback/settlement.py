"""Automatic wallet credits and legacy manual receipts. No bank credentials, payout or transfer calls."""
from dataclasses import dataclass
import hashlib
import re
import secrets
import time

from .core import InputError
from . import wallet_ledger
from .order_fees import calculate
from .order_inbox import approved


SCHEMA = """
CREATE TABLE IF NOT EXISTS live_settlements(
    batch TEXT PRIMARY KEY, reference_hash TEXT NOT NULL UNIQUE,
    received INTEGER CHECK(received>0),
    deductions INTEGER NOT NULL CHECK(deductions>=0),
    actor INTEGER REFERENCES live_users(owner),
    confirmed INTEGER NOT NULL, token TEXT NOT NULL UNIQUE,
    CHECK((received IS NOT NULL AND actor IS NOT NULL) OR
          (received IS NULL AND actor IS NULL AND deductions=0 AND batch GLOB 'AUTO-*'))
);
CREATE TABLE IF NOT EXISTS live_credits(
    checkout TEXT PRIMARY KEY REFERENCES live_orders(checkout),
    batch TEXT NOT NULL REFERENCES live_settlements(batch),
    owner INTEGER NOT NULL REFERENCES live_users(owner),
    tag TEXT NOT NULL REFERENCES live_links(tag),
    bps INTEGER NOT NULL CHECK(bps BETWEEN 0 AND 10000),
    net INTEGER NOT NULL CHECK(net>0), share INTEGER NOT NULL CHECK(share>=0 AND share<=net)
);
CREATE INDEX IF NOT EXISTS live_credits_owner ON live_credits(owner);
CREATE INDEX IF NOT EXISTS live_credits_batch ON live_credits(batch);
CREATE TABLE IF NOT EXISTS live_settlement_notices(
    batch TEXT NOT NULL REFERENCES live_settlements(batch),
    owner INTEGER NOT NULL REFERENCES live_order_subscribers(owner) ON DELETE CASCADE,
    attempts INTEGER NOT NULL DEFAULT 0, due INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY(batch,owner)
);
"""

SOURCE = """
    SELECT {extra} o.checkout,o.tag,o.net,o.share,l.owner,l.bps,o.status,o.commission_status,
           o.disputed,d.legacy,d.completed,d.before_fee,d.service,d.withholding
    FROM live_orders o JOIN live_links l USING(tag)
    JOIN live_order_details d USING(checkout)
"""


@dataclass(frozen=True)
class Credit:
    checkout: str
    owner: int
    tag: str
    bps: int
    net: int
    share: int


@dataclass(frozen=True)
class Draft:
    token: str
    expires: float
    batch: str
    reference_hash: str
    received: int
    deductions: int
    credits: tuple[Credit, ...]

    @property
    def total(self):
        return sum(c.share for c in self.credits)


def eligible(row):
    if (not row or row['status'] != 'completed' or row['disputed']
            or not approved(row['commission_status']) or not row['net']
            or not 0 < row['net'] <= 10**12 or not 0 <= row['bps'] <= 10000):
        return False
    value = calculate(row['net'], row['bps'], row['legacy'])
    return (row['share'], row['before_fee'], row['service'], row['withholding']) == (
        value.final, value.before_fee, value.service, value.withholding)


def upgrade(db):
    """Preserve old receipts and immutable journal rows when allowing system credits."""
    if not any(r[1] == 'received' and r[3] for r in db.execute('PRAGMA table_info(live_settlements)')):
        return
    db.execute('PRAGMA foreign_keys=OFF')
    try:
        with db:
            script = 'BEGIN IMMEDIATE;\nDROP TRIGGER IF EXISTS ledger_on_credit;\n'
            for name, schema in [('live_ledger', wallet_ledger.SCHEMA), ('live_settlements', SCHEMA)]:
                if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)).fetchone():
                    continue
                ddl = schema.split(';', 1)[0].replace(name, name + '_v2', 1)
                script += f"""{ddl};
                    INSERT INTO {name}_v2 SELECT * FROM {name};
                    DROP TABLE {name};
                    ALTER TABLE {name}_v2 RENAME TO {name};
                """
            db.executescript(script + wallet_ledger.SCHEMA)
            if db.execute('PRAGMA foreign_key_check').fetchone():
                raise RuntimeError('Invalid wallet references')
    finally:
        db.execute('PRAGMA foreign_keys=ON')


def credit_approved(db, keys):
    """Credit verified orders within the caller's transaction. NULL received means no receipt."""
    if not db.in_transaction:
        raise RuntimeError('Credit requires a transaction')
    rows = db.execute(SOURCE.format(extra='') + """
        LEFT JOIN live_credits c ON c.checkout=o.checkout
        WHERE c.checkout IS NULL AND o.status='completed' AND o.share>0
    """).fetchall()
    credits = [r for r in rows if r['checkout'] in keys and eligible(r)]
    if not credits:
        return 0
    now = int(time.time())
    batch = 'AUTO-' + secrets.token_hex(10).upper()
    db.execute("""INSERT INTO live_settlements
                  (batch,reference_hash,received,deductions,actor,confirmed,token)
                  VALUES(?,?,NULL,0,NULL,?,?)""",
               (batch, 'auto:' + batch, now, secrets.token_hex(16)))
    for r in credits:
        db.execute('INSERT INTO live_credits VALUES(?,?,?,?,?,?,?)',
                   (r['checkout'], batch, r['owner'], r['tag'], r['bps'], r['net'], r['share']))
        db.execute("""INSERT INTO live_order_events(checkout,kind,purchase,amount,happened)
                      VALUES(?,'settled','completed',?,?)""", (r['checkout'], r['share'], now))
    if not wallet_ledger.audit(db, entries(db)).balanced:
        raise InputError('Sổ ví không khớp khi tự động ghi có.')
    db.execute("""INSERT INTO live_settlement_notices(batch,owner)
                  SELECT DISTINCT batch,c.owner FROM live_credits c
                  JOIN live_order_subscribers s USING(owner) WHERE batch=?""", (batch,))
    return len(credits)


def current(db, checkout):
    row = db.execute(SOURCE.format(extra='') + ' WHERE o.checkout=?', (checkout,)).fetchone()
    if not eligible(row):
        raise InputError(f'Checkout {checkout} chưa đủ điều kiện. Cần hoàn thành, duyệt hoa hồng và khớp số liệu.')
    return Credit(checkout, row['owner'], row['tag'], row['bps'], row['net'], row['share'])


def entries(db, owner=None, batch=None, keys=None, confirmed=None):
    """The immutable receipt is evidence, not permission to use a corrected order's old value."""
    query = SOURCE.format(extra='''c.batch,c.owner AS original_owner,
        c.tag AS original_tag,c.bps AS original_bps,c.net AS original_net,c.share AS original_share,''') + ' JOIN live_credits c ON c.checkout=o.checkout WHERE 1=1'
    args = []
    if owner is not None:
        query += ' AND c.owner=?'
        args.append(owner)
    if batch is not None:
        query += ' AND c.batch=?'
        args.append(batch)
    if confirmed is not None:
        query += ' AND c.batch IN (SELECT batch FROM live_settlements WHERE confirmed>=? AND confirmed<?)'
        args.extend(confirmed)
    if keys is not None:
        query += ' AND c.checkout IN (' + ','.join('?' for _ in keys) + ')'
        args.extend(keys)
    for row in db.execute(query + ' ORDER BY c.rowid', args):
        ok = eligible(row) and all(row[k] == row['original_' + k] for k in ('owner','tag','bps','net','share'))
        yield row, ok


def states(db, owner, keys):
    if not keys or not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='live_credits'").fetchone():
        return {}
    return {r['checkout']: 'available' if ok else 'review' for r, ok in entries(db, owner, keys=keys)}


def attach(db, owner, items):
    status = states(db, owner, [item['checkout_id'] for item in items])
    for item in items:
        if item['checkout_id'] in status:
            item['credit_status'] = status[item['checkout_id']]
        elif (item['purchase_status'] == 'completed' and item['estimated_return_vnd']
                and approved(item['commission_status'] or '')):
            item['credit_status'] = 'settling'


def prizes(db, owner=None):
    """Approved ranking prizes, see leaderboard.approve."""
    if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='live_board_rows'").fetchone():
        return 0
    where, values = ('', ()) if owner is None else (' WHERE owner=?', (owner,))
    return db.execute('SELECT coalesce(sum(prize),0) FROM live_board_rows' + where, values).fetchone()[0]


def wallet(db, owner):
    if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='live_credits'").fetchone():
        return None
    result = dict(available_vnd=0, available_orders=0, review_orders=0)
    for row, ok in entries(db, owner):
        if ok:
            result['available_vnd'] += row['share']
            result['available_orders'] += 1
        else:
            result['review_orders'] += 1
    credited, held, paid, bonus = result['available_vnd'], 0, 0, prizes(db, owner)
    if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='live_payouts'").fetchone():
        held, paid = db.execute('''SELECT coalesce(sum(CASE WHEN state IN ('pending','processing','transferring','uncertain') THEN amount END),0),
                   coalesce(sum(CASE WHEN state='paid' THEN amount END),0) FROM live_payouts WHERE owner=?''',
                   (owner,)).fetchone()
        # A transfer that was recorded but never sent is back in the wallet.
        from . import payout_cases
        paid -= payout_cases.refunded(db, owner).get(owner, 0)
    if held or paid or bonus:
        # credited_vnd stays the cashback of orders. Ranking prizes are reported on their own.
        net = credited + bonus - held - paid
        result.update(credited_vnd=credited, reserved_vnd=held, paid_vnd=paid,
                      deficit_vnd=max(0,-net), available_vnd=max(0,net))
    if bonus:
        result['bonus_vnd'] = bonus
    return result


def valid_code(raw):
    return re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,47}', raw) is not None


def parse(text):
    lines = [line.split() for line in text.strip().splitlines() if line.strip()]
    if len(lines) < 2 or len(lines[0]) != 5:
        raise InputError('Thiếu thông tin kỳ hoặc chi tiết từng checkout. Xem mẫu bằng /settle.')
    _, batch, ref, received, deductions = lines[0]
    if not valid_code(batch) or not valid_code(ref):
        raise InputError('Mã kỳ và mã tham chiếu chỉ gồm chữ không dấu, số, dấu gạch ngang hoặc gạch dưới.')
    if not all(re.fullmatch(r'0|[1-9][0-9]{0,15}', v) for v in (received, deductions)) or int(received) <= 0:
        raise InputError('Nhập tiền nguyên đồng, không dấu phân cách. Thực nhận phải lớn hơn 0.')
    amounts = {}
    for i, line in enumerate(lines[1:], 2):
        if (len(line) != 2 or not re.fullmatch('[1-9][0-9]{0,31}', line[0])
                or not re.fullmatch('[1-9][0-9]{0,12}', line[1])):
            raise InputError(f'Dòng {i} cần mã checkout và hoa hồng sau MCN nguyên đồng.')
        if line[0] in amounts:
            raise InputError(f'Dòng {i} trùng checkout. Mỗi checkout chỉ ghi một lần.')
        amounts[line[0]] = int(line[1])
    if sum(amounts.values()) != int(received) + int(deductions):
        raise InputError('Tổng hoa hồng phải bằng thực nhận cộng khấu trừ trên bảng kê. Kiểm tra lại toàn kỳ.')
    return batch.upper(), hashlib.sha256(ref.upper().encode('ascii')).hexdigest(), int(received), int(deductions), amounts


class Settlements:
    def __init__(self, store, admins):
        self.store = store
        self.db = store.db
        self.admins = admins
        self.pending = {}

    def authorize(self, actor):
        if type(actor) is not int or actor not in self.admins or not self.store.registered(actor):
            raise InputError('Lệnh dành cho quản trị viên đã bấm /start.')
        if self.db.execute("SELECT 1 FROM sqlite_master WHERE name IN ('api_demo_marker','mock_reports')").fetchone():
            raise InputError('Không đối soát trên dữ liệu mô phỏng.')

    def verify_journal(self):
        if not wallet_ledger.audit(self.db, entries(self.db)).balanced:
            raise InputError('Sổ giao dịch lệch dữ liệu. Tạm dừng ghi có. Kiểm tra /ledger.')

    def check(self, batch, reference, amounts):
        settings = self.store.settings()
        if (not settings['account'] or not settings['last_sync']
                or self.db.execute("SELECT 1 FROM live_health WHERE channel='sync' AND failures>0").fetchone()):
            raise InputError('Chưa có báo cáo đồng bộ thành công hoặc lần đồng bộ gần nhất bị lỗi. Kiểm tra /status.')
        if self.db.execute('SELECT 1 FROM live_settlements WHERE batch=? OR reference_hash=?',
                           (batch, reference)).fetchone():
            raise InputError('Mã kỳ hoặc giao dịch đã được xác nhận. Kiểm tra /settle history.')
        credits = []
        for key, expected in amounts.items():
            if self.db.execute('SELECT 1 FROM live_credits WHERE checkout=?', (key,)).fetchone():
                raise InputError(f'Checkout {key} đã đối soát. Không ghi có lần hai.')
            credit = current(self.db, key)
            if expected != credit.net:
                raise InputError(f'Checkout {key} lệch hoa hồng sau MCN. Chưa ghi có.')
            credits.append(credit)
        self.verify_journal()
        return tuple(credits)

    def preview(self, actor, text):
        self.authorize(actor)
        self.pending.pop(actor, None)
        batch, ref, received, deductions, amounts = parse(text)
        credits = self.check(batch, ref, amounts)
        draft = Draft(secrets.token_hex(12), time.monotonic()+600, batch, ref, received, deductions, credits)
        if draft.total > received:
            raise InputError('Thực nhận thấp hơn tổng phần của khách. Giữ lại để kiểm tra.')
        self.pending[actor] = draft
        return draft

    def finish(self, actor, token, confirm):
        self.authorize(actor)
        db = self.db
        with db:
            # Revalidate after acquiring the write lock. A retried callback returns its original receipt.
            db.execute('BEGIN IMMEDIATE')
            prior = db.execute('SELECT batch FROM live_settlements WHERE actor=? AND token=?',
                               (actor, token)).fetchone()
            if prior:
                return prior['batch']
            draft = self.pending.get(actor)
            if not draft or draft.token != token or time.monotonic() >= draft.expires:
                raise InputError('Bản xem trước đã hết hiệu lực. Dùng /settle để kiểm tra lại.')
            if not confirm:
                self.pending.pop(actor)
                return None
            amounts = {c.checkout: c.net for c in draft.credits}
            if self.check(draft.batch, draft.reference_hash, amounts) != draft.credits:
                raise InputError('Dữ liệu đơn đã thay đổi. Lập lại bản xem trước.')
            now = int(time.time())
            db.execute('INSERT INTO live_settlements VALUES(?,?,?,?,?,?,?)',
                       (draft.batch, draft.reference_hash, draft.received, draft.deductions, actor, now, token))
            for c in draft.credits:
                db.execute('INSERT INTO live_credits VALUES(?,?,?,?,?,?,?)',
                           (c.checkout, draft.batch, c.owner, c.tag, c.bps, c.net, c.share))
                db.execute("""INSERT INTO live_order_events(checkout,kind,purchase,amount,happened)
                              VALUES(?,'settled','completed',?,?)""", (c.checkout, c.share, now))
            self.verify_journal()
            db.execute("""INSERT INTO live_settlement_notices(batch,owner)
                          SELECT DISTINCT batch,c.owner FROM live_credits c
                          JOIN live_order_subscribers s USING(owner) WHERE batch=? AND c.share>0""", (draft.batch,))
        self.pending.pop(actor, None)
        return draft.batch
