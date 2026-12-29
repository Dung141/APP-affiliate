"""Monthly cashback ranking. A prize is its own wallet credit, made only when an administrator approves the month."""
from contextlib import closing
from datetime import datetime
import hmac
import re
import secrets
import sqlite3
import time

from . import accounts, android_wallet, order_fees, settlement, wallet_ledger
from .api_reader import ApiError
from .core import InputError
from .product import VIETNAM

# Share of the winner's own cashback, in basis points.
PRIZES = {1: 1000, 2: 700, 3: 500}
TOP = 10
ITEMS = 30
PAY_DAY = 5
SCHEMA = (
    """CREATE TABLE IF NOT EXISTS live_board_months(
    month TEXT PRIMARY KEY CHECK(month GLOB '[2-9][0-9][0-9][0-9]-[01][0-9]'),
    closed INTEGER NOT NULL, actor INTEGER NOT NULL REFERENCES live_users(owner))""",
    """CREATE TABLE IF NOT EXISTS live_board_rows(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    month TEXT NOT NULL REFERENCES live_board_months(month),
    owner INTEGER NOT NULL REFERENCES live_users(owner),
    place INTEGER NOT NULL CHECK(place>0),
    amount INTEGER NOT NULL CHECK(typeof(amount)='integer' AND amount>0),
    orders INTEGER NOT NULL CHECK(orders>0),
    prize INTEGER NOT NULL CHECK(typeof(prize)='integer' AND prize BETWEEN 0 AND amount),
    happened INTEGER NOT NULL,
    UNIQUE(month,owner), CHECK(prize=0 OR place<=3))""",
    'CREATE INDEX IF NOT EXISTS board_owner ON live_board_rows(owner,id)',
    *(f"""CREATE TRIGGER IF NOT EXISTS {table}_no_{action.lower()} BEFORE {action} ON live_{table}
    BEGIN SELECT RAISE(ABORT,'immutable ranking'); END"""
      for table in ('board_months', 'board_rows') for action in ('UPDATE', 'DELETE')),
)
ANIMALS = ('Mèo', 'Cáo', 'Gấu', 'Thỏ', 'Rùa', 'Sóc', 'Cú', 'Nai', 'Sẻ', 'Cá', 'Hổ', 'Voi', 'Ong', 'Ếch', 'Vịt', 'Nhím')
COLOURS = ('Cam', 'Nâu', 'Trắng', 'Xanh', 'Vàng', 'Đen', 'Hồng', 'Tím', 'Bạc', 'Đỏ')


def month_of(when):
    return datetime.fromtimestamp(when, VIETNAM).strftime('%Y-%m')


def shift(month, count):
    index = int(month[:4])*12 + int(month[5:]) - 1 + count
    return f'{index//12:04d}-{index%12+1:02d}'


def starts(month, day=1):
    return int(datetime(int(month[:4]), int(month[5:]), day, tzinfo=VIETNAM).timestamp())


def pays_from(month):
    """The days before it leave time for late corrections from Shopee."""
    return starts(shift(month, 1), PAY_DAY)


def installed(db):
    return db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='live_board_rows'").fetchone()


def closed_at(db, month):
    row = installed(db) and db.execute('SELECT closed FROM live_board_months WHERE month=?', (month,)).fetchone()
    return row[0] if row else None


def span(month):
    """A month counts the cashback credited during it, in Vietnam time."""
    return starts(month), starts(shift(month, 1))


def deducted(db, month):
    """Manual receipts can be lower than the reported commission: {batch: (deductions, commission)}."""
    return {r[0]: (r[1], r[2]) for r in db.execute("""SELECT s.batch,s.deductions,sum(c.net) FROM live_settlements s
        JOIN live_credits c USING(batch) WHERE s.deductions>0 AND s.confirmed>=? AND s.confirmed<?
        GROUP BY s.batch""", span(month))}


def compute(db, month, admins):
    """Rank valid credits. Returns the rows and how many credits are held for review."""
    if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='live_credits'").fetchone():
        return [], 0
    totals, held, losses = {}, 0, deducted(db, month)
    skipped = set(admins)
    if accounts.installed(db):
        skipped.update(r[0] for r in db.execute('SELECT owner FROM live_accounts WHERE locked=1'))
    for row, ok in settlement.entries(db, confirmed=span(month)):
        owner = row['original_owner']
        if owner in skipped:
            continue
        if not ok:
            held += 1
        elif row['share'] > 0:
            total = totals.setdefault(owner, [0, 0, 0])
            total[0] += row['share']
            total[1] += 1
            # What the shop keeps from this order. The tax provision is not income.
            total[2] += row['net'] - row['before_fee'] + row['service']
            if row['batch'] in losses:
                loss, commission = losses[row['batch']]
                total[2] -= -(-loss*row['net']//commission)
    result = []
    for index, (owner, (amount, orders, kept)) in enumerate(
            sorted(totals.items(), key=lambda item: (-item[1][0], item[0])), 1):
        place = result[-1]['place'] if result and result[-1]['amount'] == amount else index
        prize = (amount*PRIZES.get(place, 0) + 5000)//10000
        result.append(dict(owner=owner, place=place, amount=amount, orders=orders, prize=min(prize, max(0, kept))))
    return result, held


def synced(db, month):
    """The latest report must have arrived after the waiting days, and not have failed since."""
    last = db.execute('SELECT last_sync FROM live_settings WHERE singleton=1').fetchone()[0] or 0
    return last >= pays_from(month) and not db.execute(
        "SELECT 1 FROM live_health WHERE channel='sync' AND failures>0").fetchone()


def standings(db, month, admins):
    """A closed month never changes, even if one of its orders is corrected later."""
    if closed_at(db, month) is None:
        return compute(db, month, admins)[0]
    return [dict(r) for r in db.execute("""SELECT owner,place,amount,orders,prize FROM live_board_rows
                                          WHERE month=? ORDER BY place,id""", (month,))]


def names(pairs, owners):
    """Random public nicknames. They say nothing about the Telegram or Google account."""
    result = {}
    with pairs.transaction() as (db, _):
        db.execute('CREATE TABLE IF NOT EXISTS board_names(owner INTEGER PRIMARY KEY, name TEXT UNIQUE NOT NULL)')
        for owner in owners:
            row = db.execute('SELECT name FROM board_names WHERE owner=?', (owner,)).fetchone()
            tries = 0
            while not row:
                # Longer numbers after repeated collisions, so a full name space never loops while holding the lock.
                name = f'{secrets.choice(ANIMALS)} {secrets.choice(COLOURS)} {secrets.randbelow(90*10**(tries//20))+10}'
                tries += 1
                if db.execute('INSERT OR IGNORE INTO board_names VALUES(?,?)', (owner, name)).rowcount:
                    row = (name,)
            result[owner] = row[0]
    return result


def personal(db, owner, month, live):
    """The customer's own credited orders of the month. Waiting orders are shown only for the current month."""
    items = []
    for row, ok in settlement.entries(db, owner, confirmed=span(month)):
        if ok and row['share'] > 0:
            extra = db.execute("""SELECT substr(p.name,1,80) AS name, d.gmv, s.confirmed FROM live_credits c
                JOIN live_settlements s USING(batch) JOIN live_order_details d USING(checkout)
                LEFT JOIN live_previews p USING(tag) WHERE c.checkout=?""", (row['checkout'],)).fetchone()
            items.append(dict(name=extra['name'], suffix=row['checkout'][-6:], happened=extra['confirmed'],
                              amount_vnd=row['share'], gmv=extra['gmv'], checkout=row['checkout']))
    items.sort(key=lambda item: -item['happened'])
    codes = order_fees.references(db, [item['checkout'] for item in items[:ITEMS]])
    for item in items[:ITEMS]:
        item['order_ref'] = codes.get(item['checkout'])
        # Opens the order through the notification route, which checks the owner again.
        item['order_event'] = db.execute("""SELECT max(e.event_id) FROM live_order_events e
            JOIN live_orders o USING(checkout) JOIN live_links l USING(tag)
            WHERE e.checkout=? AND l.owner=? AND o.disputed=0""", (item['checkout'], owner)).fetchone()[0]
    for item in items:
        del item['checkout']
    amount, spent = sum(i['amount_vnd'] for i in items), [i.pop('gmv') for i in items]
    result = dict(credited_vnd=amount, orders=len(items), items=items[:ITEMS],
                  spent_vnd=sum(spent) if spent and all(spent) else None, waiting=None)
    if live:
        split = android_wallet.breakdown(db, owner)
        funds = settlement.wallet(db, owner) or {}
        received = funds.get('credited_vnd', funds.get('available_vnd', 0))
        waiting = split['pending_orders'] + split['approved_orders'] - funds.get('available_orders', 0)
        # Waiting orders have no month yet. Cancelled ones count in the month they were reported cancelled.
        cancelled = db.execute("""SELECT count(*) FROM live_orders o JOIN live_links l USING(tag)
            WHERE l.owner=? AND o.disputed=0 AND o.status='cancelled' AND
                  (SELECT min(e.happened) FROM live_order_events e WHERE e.checkout=o.checkout
                   AND e.purchase='cancelled' AND e.happened>0) BETWEEN ? AND ?""",
                               (owner, starts(month), starts(shift(month, 1))-1)).fetchone()[0]
        result['waiting'] = dict(amount_vnd=max(0, split['pending_vnd'] + split['approved_vnd'] - received),
                                 orders=max(0, waiting), cancelled=cancelled)
    return result


def view(links, subject, period='current', *, now=None):
    if period not in ('current', 'previous'):
        raise ApiError(422, 'invalid_query')
    if not links.admins:
        # Without the administrator list the ranking could publish the owner's own cashback.
        raise ApiError(503, 'service_unavailable')
    now = int(time.time() if now is None else now)
    month = shift(month_of(now), -1 if period == 'previous' else 0)
    with links.account(subject) as (db, owner, scope):
        rows = standings(db, month, links.admins)
        mine = personal(db, owner, month, period == 'current')
        if period == 'current':
            mine['previous_vnd'] = personal(db, owner, shift(month, -1), False)['credited_vnd']
        closed = closed_at(db, month)
        sync = db.execute('SELECT last_sync FROM live_settings WHERE singleton=1').fetchone()[0]
        place = next((r for r in rows if r['owner'] == owner), None)
        shown = rows[:TOP]
    # Withdrawals lock the pairing database first and then this one, so never hold both here.
    alias = names(links.pairs, {r['owner'] for r in shown} | ({owner} if place else set()))

    def public(row):
        return dict(place=row['place'], name=alias[row['owner']], amount_vnd=row['amount'], orders=row['orders'],
                    prize_vnd=row['prize'], prize_bps=PRIZES.get(row['place'], 0), me=row['owner'] == owner)
    third = next((r['amount'] for r in reversed(rows) if r['place'] <= 3), 0)
    return dict(mode='LIVE', account_scope=scope, period=period, month=month, closed_at=closed,
                pays_from=pays_from(month), last_sync_at=sync, participants=len(rows),
                rows=[public(r) for r in shown], mine=mine, me=public(place) if place else None,
                gap_vnd=third - place['amount'] if place and place['place'] > 3 else None,
                excluded=owner in links.admins)


def revision(console, month, rows):
    """Ties an approval to the exact list the administrator saw."""
    return hmac.digest(console.key, repr((month, [sorted(r.items()) for r in rows])).encode(), 'sha256').hex()


def snapshot(db, console, *, now=None):
    now = int(time.time() if now is None else now)
    present = month_of(now)

    def public(rows):
        return [dict(user=console.alias(r['owner']), bps=PRIZES.get(r['place'], 0),
                     **{k: r[k] for k in ('place', 'amount', 'orders', 'prize')}) for r in rows]
    months = {month_of(r[0]) for r in db.execute("""SELECT DISTINCT s.confirmed FROM live_settlements s
                                                  JOIN live_credits c USING(batch)""")} | {present}
    result = []
    for month in sorted(months, reverse=True):
        closed = closed_at(db, month)
        rows, held = (standings(db, month, ()), 0) if closed else compute(db, month, console.admins)
        if not rows and month != present:
            continue
        result.append(dict(month=month, closed=closed, held=held, rows=public(rows), pays_from=pays_from(month),
                           synced=synced(db, month), current=month == present,
                           ready=closed is None and bool(rows) and now >= pays_from(month) and synced(db, month),
                           revision=revision(console, month, rows)))
    return result


def approve(console, actor, month, seen, *, now=None):
    """Freeze one finished month and credit its prizes in the same transaction."""
    if not isinstance(month, str) or not re.fullmatch(r'[2-9]\d{3}-(0[1-9]|1[0-2])', month) or not isinstance(seen, str):
        raise InputError('Yêu cầu không hợp lệ.')
    if console.path.is_symlink():
        raise PermissionError
    now = int(time.time() if now is None else now)
    with closing(sqlite3.connect(console.path.as_uri()+'?mode=rw', uri=True, timeout=5)) as db, db:
        db.row_factory = sqlite3.Row
        db.execute('PRAGMA foreign_keys=ON')
        db.execute('BEGIN IMMEDIATE')
        console.authorize(db, actor)
        for statement in SCHEMA:
            db.execute(statement)
        if closed_at(db, month) is not None:
            raise InputError('Tháng này đã chốt và cộng thưởng. Không cộng lần hai.')
        if now < pays_from(month):
            raise InputError(f'Chỉ duyệt từ ngày {PAY_DAY} tháng sau, khi đã đối soát xong.')
        if not synced(db, month):
            raise InputError('Chưa đồng bộ đơn sau ngày đối soát hoặc lần gần nhất bị lỗi. Chạy /sync trên Telegram rồi tải lại.')
        if not wallet_ledger.audit(db, settlement.entries(db)).balanced:
            raise InputError('Sổ ví chưa khớp. Kiểm tra /ledger trước khi cộng thưởng.')
        rows, _ = compute(db, month, console.admins)
        if not rows:
            raise InputError('Tháng này chưa có ai lên bảng.')
        if not hmac.compare_digest(revision(console, month, rows).encode(), seen.encode()):
            raise InputError('Bảng xếp hạng đã thay đổi. Tải lại và kiểm tra trước khi duyệt.')
        db.execute('INSERT INTO live_board_months VALUES(?,?,?)', (month, now, actor))
        db.executemany("""INSERT INTO live_board_rows(month,owner,place,amount,orders,prize,happened)
                          VALUES(?,?,?,?,?,?,?)""",
                       [(month, r['owner'], r['place'], r['amount'], r['orders'], r['prize'], now) for r in rows])
    return {'changed': True}
