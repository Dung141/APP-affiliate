"""Order history for the app, independent of the opt-in Telegram delivery queue."""

from . import order_fees

LIMIT = 50

# Changes and order updates commit or roll back together, even with an older bot writer.
SCHEMA = """
CREATE TABLE IF NOT EXISTS live_order_events(
    event_id INTEGER PRIMARY KEY AUTOINCREMENT,
    checkout TEXT NOT NULL REFERENCES live_orders(checkout) ON DELETE CASCADE,
    kind TEXT NOT NULL,
    purchase TEXT NOT NULL,
    amount INTEGER,
    happened INTEGER
);
CREATE INDEX IF NOT EXISTS live_event_checkout ON live_order_events(checkout, event_id);

CREATE TRIGGER IF NOT EXISTS live_inbox_insert AFTER INSERT ON live_orders
WHEN NEW.disputed=0
BEGIN
    INSERT INTO live_order_events(checkout,kind,purchase,amount,happened)
    VALUES(NEW.checkout,'new',NEW.status,CASE WHEN NEW.status='cancelled' THEN 0
        WHEN NEW.net IS NOT NULL THEN NEW.share END,CAST(strftime('%s','now') AS INTEGER));
END;

CREATE TRIGGER IF NOT EXISTS live_inbox_change
AFTER UPDATE OF status,commission_status,share,disputed ON live_orders
WHEN NEW.disputed=0 AND (OLD.disputed=1 OR OLD.status<>NEW.status OR
    OLD.commission_status<>NEW.commission_status OR OLD.share IS NOT NEW.share)
BEGIN
    INSERT INTO live_order_events(checkout,kind,purchase,amount,happened)
    VALUES(NEW.checkout, CASE
        WHEN OLD.disputed=1 THEN 'restored'
        WHEN OLD.status<>NEW.status THEN 'status'
        WHEN OLD.share IS NOT NEW.share THEN 'amount'
        ELSE 'commission' END,NEW.status,
        CASE WHEN NEW.status='cancelled' THEN 0 WHEN NEW.net IS NOT NULL THEN NEW.share END,
        CAST(strftime('%s','now') AS INTEGER));
END;
"""


def baseline(db):
    # One undated snapshot for pre-upgrade checkouts. Never label these as new orders.
    db.execute("""INSERT INTO live_order_events(checkout,kind,purchase,amount)
                  SELECT checkout,'existing',status,
                         CASE WHEN status='cancelled' THEN 0 WHEN net IS NOT NULL THEN share END
                  FROM live_orders o WHERE disputed=0 AND NOT EXISTS
                  (SELECT 1 FROM live_order_events e WHERE e.checkout=o.checkout)
                  ORDER BY o.rowid""")


def approved(label):
    return label.strip().casefold() in {
        'approved', 'đã duyệt', 'hợp lệ', 'chờ trả hoa hồng', 'đã trả hoa hồng',
    }


def expose_event(event):
    # Older Android versions understand commission changes but reject unknown kinds.
    if event['kind'] == 'settled':
        event.update(kind='commission', settled=True)
    return event


def recent(db, owner):
    if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='live_order_events'").fetchone():
        return None
    rows = db.execute(f"""
        SELECT e.event_id, e.kind, e.purchase, e.amount, e.happened, e.checkout, o.commission_status,
               substr(e.checkout,-6) AS suffix, {order_fees.short_name('p.name')} AS product
        FROM live_order_events e JOIN live_orders o USING(checkout) JOIN live_links l USING(tag)
        LEFT JOIN live_previews p USING(tag)
        WHERE l.owner=? AND o.disputed=0
        ORDER BY e.event_id DESC LIMIT ?
    """, (owner, LIMIT))
    # An explicit current approval can qualify the latest notice only. Never
    # infer commission approval from payment or completion of the purchase.
    result, seen = [], set()
    rows = rows.fetchall()
    codes = order_fees.references(db, [row['checkout'] for row in rows])
    for row in rows:
        event = dict(row)
        checkout = event.pop('checkout')
        event['order_ref'] = codes.get(checkout)
        label = event.pop('commission_status')
        if (checkout not in seen and event['purchase'] != 'cancelled'
                and event['kind'] == 'commission' and approved(label)):
            event['kind'] = 'approved'
        seen.add(checkout)
        result.append(expose_event(event))
    return result
