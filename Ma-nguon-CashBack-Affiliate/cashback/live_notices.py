"""Opt-in private Telegram updates for verified LIVE checkouts."""
import logging
import time

from . import accounts
from .addlivetag import STATES
from .settlement import entries
from .core import money
from .telegram_api import TelegramError


SCHEMA = '''
CREATE TABLE IF NOT EXISTS live_order_subscribers(
    owner INTEGER PRIMARY KEY REFERENCES live_users(owner) CHECK(owner>0)
);
CREATE TABLE IF NOT EXISTS live_order_notices(
    checkout TEXT PRIMARY KEY REFERENCES live_orders(checkout) ON DELETE CASCADE,
    owner INTEGER NOT NULL REFERENCES live_order_subscribers(owner) ON DELETE CASCADE,
    old_status TEXT, old_commission TEXT, old_share INTEGER,
    attempts INTEGER NOT NULL DEFAULT 0, due INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS live_notice_due ON live_order_notices(due);
'''


def preference(db, owner, text):
    args = text.lower().split()[1:]
    if args == ['on']:
        with db:
            db.execute('INSERT OR IGNORE INTO live_order_subscribers VALUES(?)', (owner,))
    elif args == ['off']:
        with db:
            db.execute('DELETE FROM live_order_subscribers WHERE owner=?', (owner,))
    elif args:
        return 'Dùng /notify để kiểm tra, /notify on để bật hoặc /notify off để tắt.'
    enabled = db.execute('SELECT 1 FROM live_order_subscribers WHERE owner=?', (owner,)).fetchone()
    if enabled:
        return ('🔔 Thông báo đơn hàng đang bật.\n'
                'Bot sẽ báo trong chat này khi ghi nhận đơn hoặc cập nhật trạng thái, tiền hoàn dự kiến.'
                '\nTắt bằng /notify off.')
    return ('🔕 Thông báo đơn hàng đang tắt.\n'
            'Gửi /notify on để nhận cập nhật đơn hàng và tiền hoàn dự kiến trong chat riêng.')


def enqueue(db, known, changes, conflicts):
    """Part of sync_pages' transaction. Keep the first unsent baseline, read latest data on delivery."""
    if not db.execute('SELECT 1 FROM live_order_subscribers LIMIT 1').fetchone():
        return
    db.executemany('DELETE FROM live_order_notices WHERE checkout=?', ((key,) for key in conflicts))
    for key, (tag, status, label, _, share) in changes.items():
        old = known.get(key)
        previous = (old['status'], old['commission_status'], old['share']) if old else (None, None, None)
        if previous == (status, label, share):
            continue
        db.execute('''INSERT INTO live_order_notices(checkout,owner,old_status,old_commission,old_share)
                      SELECT ?,l.owner,?,?,? FROM live_links l JOIN live_order_subscribers s USING(owner)
                      WHERE l.tag=? ON CONFLICT(checkout) DO NOTHING''', (key, *previous, tag))
        # A correction may restore the exact state from before a failed delivery.
        db.execute('''DELETE FROM live_order_notices WHERE checkout=? AND old_status=?
                      AND old_commission=? AND old_share IS ?''', (key, status, label, share))


def reference(checkout):
    return '#' + ('…' if len(checkout) > 6 else '') + checkout[-6:]


def message(row):
    new = row['old_status'] is None
    title = '📦 Đã ghi nhận đơn' if new else '🔔 Cập nhật đơn'
    lines = [f"{title} {reference(row['checkout'])}", 'Đơn mua · ' + STATES[row['status']]]
    if row['status'] == 'cancelled':
        lines.append('Đơn này không được tính tiền hoàn.')
    elif row['share'] is None:
        lines.append('Đang chờ số liệu hoa hồng.')
    else:
        lines.append('Hoàn dự kiến · ' + money(row['share']))
    if not new and row['old_commission'] != row['commission_status']:
        lines.append('Trạng thái hoa hồng đã thay đổi.')
    lines.append('Xem đơn /orders · Tắt thông báo /notify off')
    return '\n'.join(lines)


def deliver_one(db, api):
    """Single polling process. No open write transaction during Telegram I/O."""
    row = db.execute('''
        SELECT n.*,o.status,o.commission_status,o.share
        FROM live_order_notices n
        JOIN live_order_subscribers s ON s.owner=n.owner
        JOIN live_orders o ON o.checkout=n.checkout AND o.disputed=0
        JOIN live_links l ON l.tag=o.tag AND l.owner=n.owner
        WHERE n.due<=? ORDER BY n.due,n.rowid LIMIT 1
    ''', (int(time.time()),)).fetchone()
    if row is None:
        return deliver_credit(db, api)
    if accounts.locked(db, row['owner']):
        with db:
            db.execute('UPDATE live_order_notices SET due=? WHERE checkout=?',
                       (int(time.time())+300, row['checkout']))
        return True
    try:
        api.call('sendMessage', {'chat_id': row['owner'], 'text': message(row)}, timeout=5)
    except TelegramError as exc:
        logging.warning('Chưa gửi được thông báo đơn hàng. Mã Telegram %s.', exc.code)
        with db:
            if exc.code == 403:
                db.execute('DELETE FROM live_order_subscribers WHERE owner=?', (row['owner'],))
            else:
                delay = max(exc.retry_after, 3600 if exc.code == 400 else 60 * 2**min(row['attempts'], 6))
                db.execute('''UPDATE live_order_notices SET attempts=attempts+1,due=?
                              WHERE checkout=?''', (int(time.time()) + delay, row['checkout']))
        if exc.code in (401, 409, 429):
            raise
    else:
        with db:
            db.execute('DELETE FROM live_order_notices WHERE checkout=?', (row['checkout'],))
    return True


def deliver_credit(db, api):
    notice = db.execute("""SELECT n.* FROM live_settlement_notices n
        JOIN live_order_subscribers USING(owner) WHERE due<=? ORDER BY due,n.rowid LIMIT 1""",
        (int(time.time()),)).fetchone()
    if not notice:
        return False
    owner, batch = notice['owner'], notice['batch']
    if accounts.locked(db, owner):
        with db:
            db.execute('UPDATE live_settlement_notices SET due=? WHERE owner=? AND batch=?',
                       (int(time.time())+300,owner,batch))
        return True
    credits = [r['share'] for r, ok in entries(db, owner, batch) if ok and r['share'] > 0]
    try:
        if credits:
            text = (f"💰 Đã cộng ví cho {len(credits)} đơn · {money(sum(credits))} khả dụng trong Ví.\n"
                    "Chưa chuyển tiền về ngân hàng. Xem /balance · Tắt thông báo /notify off")
            api.call('sendMessage', {'chat_id': owner, 'text': text}, timeout=5)
    except TelegramError as exc:
        with db:
            if exc.code == 403:
                db.execute('DELETE FROM live_order_subscribers WHERE owner=?', (owner,))
            else:
                delay = max(exc.retry_after, 3600 if exc.code == 400 else 60 * 2**min(notice['attempts'], 6))
                db.execute("""UPDATE live_settlement_notices SET attempts=attempts+1,due=?
                              WHERE owner=? AND batch=?""", (int(time.time())+delay, owner, batch))
        if exc.code in (401,409,429):
            raise
    else:
        with db:
            db.execute('DELETE FROM live_settlement_notices WHERE owner=? AND batch=?', (owner,batch))
    return True
