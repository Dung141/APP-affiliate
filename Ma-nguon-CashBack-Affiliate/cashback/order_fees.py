"""LIVE only. One calculation per checkout, after MCN, in integer VND."""
from dataclasses import dataclass
import re

from .core import cashback

SERVICE_BPS = 200
WITHHOLDING_BPS = 1000

SCHEMA = """
CREATE TABLE IF NOT EXISTS live_order_details(
    checkout TEXT PRIMARY KEY REFERENCES live_orders(checkout) ON DELETE CASCADE,
    legacy INTEGER NOT NULL DEFAULT 0,
    before_fee INTEGER, service INTEGER, withholding INTEGER,
    purchased INTEGER, recorded INTEGER, completed INTEGER, gmv INTEGER, gross INTEGER,
    order_sn TEXT, shopee INTEGER, xtra INTEGER, shopee_bps INTEGER, xtra_bps INTEGER
);
CREATE TABLE IF NOT EXISTS live_checkout_codes(
    checkout TEXT NOT NULL REFERENCES live_orders(checkout) ON DELETE CASCADE,
    code TEXT NOT NULL UNIQUE,
    PRIMARY KEY(checkout,code)
);
"""


@dataclass(frozen=True)
class Estimate:
    before_fee: int | None
    service: int | None
    withholding: int | None
    final: int | None


def calculate(net, bps, legacy=False):
    if net is None:
        return Estimate(None, None, None, None)
    if legacy:
        base = cashback(net, bps)
        return Estimate(base, 0, 0, base)
    if type(net) is not int or net < 0 or type(bps) is not int or not 0 <= bps <= 10000:
        raise ValueError('Invalid commission or rate')
    def rounded(value, rate):
        return (value * rate + 5000) // 10000
    base = rounded(net, bps)
    service = rounded(base, SERVICE_BPS)
    withholding = rounded(base - service, WITHHOLDING_BPS)
    return Estimate(base, service, withholding, base - service - withholding)


def upgrade(db):
    """Reprice pre-upgrade open purchases once. No inferred dates or backdated notifications."""
    rows = db.execute("""
        SELECT o.checkout,o.net,o.status,l.bps FROM live_orders o JOIN live_links l USING(tag)
        LEFT JOIN live_order_details d USING(checkout) WHERE d.checkout IS NULL AND o.disputed=0
    """).fetchall()
    for key, net, status, bps in rows:
        legacy = int(status == 'completed')
        value = calculate(0 if status == 'cancelled' else net, bps, legacy)
        db.execute('UPDATE live_orders SET share=? WHERE checkout=?', (value.final, key))
        db.execute("""INSERT INTO live_order_details(checkout,legacy,before_fee,service,withholding)
                      VALUES(?,?,?,?,?)""", (key, legacy, value.before_fee, value.service, value.withholding))


def number(row, field, *, timestamp=False):
    raw = row.get(field)
    if type(raw) not in (str, int) or not re.fullmatch(r'[0-9]{1,15}', str(raw)):
        return None
    value = int(raw)
    if timestamp and not 0 < value <= 253402300799:
        return None
    return value


def details(key, row, value, recorded):
    # The connector documents purchase and completion, not delivery or payout.
    return (key, value.before_fee, value.service, value.withholding,
            number(row, 'purchase_time', timestamp=True), recorded,
            number(row, 'complete_time', timestamp=True) if row['status_code'] == 'completed' else None,
            number(row, 'gmv'), number(row, 'gross_commission'))


UPSERT = """
    INSERT INTO live_order_details(checkout,before_fee,service,withholding,purchased,recorded,completed,gmv,gross)
    VALUES(?,?,?,?,?,?,?,?,?)
    ON CONFLICT(checkout) DO UPDATE SET
        before_fee=excluded.before_fee, service=excluded.service, withholding=excluded.withholding,
        purchased=coalesce(excluded.purchased,purchased), completed=excluded.completed,
        gmv=coalesce(excluded.gmv,gmv), gross=excluded.gross
"""


def gross_amount(row):
    # A provider snapshot may report only the platform component as gross.
    # It cannot be the pre-MCN total if it is smaller than the net commission.
    gross, net = row['gross'], row['net']
    return gross if gross is not None and net is not None and gross >= net else None


def reconcile(db, key, *, order_sn, gmv, purchased, recorded, shopee=None, xtra=None,
              shopee_bps=None, xtra_bps=None):
    """Supplement a verified checkout from the admin's dashboard without changing its money."""
    current = db.execute("""SELECT o.net,o.status,d.* FROM live_order_details d JOIN live_orders o USING(checkout)
                            WHERE checkout=? AND disputed=0""", (key,)).fetchone()
    if current is None or not re.fullmatch(r'[A-Za-z0-9]{1,40}', order_sn):
        raise ValueError('Unknown checkout or invalid order number')
    gross = gross_amount(current)
    expected = gross if gross is not None else current['net']
    split = (shopee, xtra, shopee_bps, xtra_bps)
    if any(x is not None for x in split) and (
            not all(type(x) is int and x >= 0 for x in split) or max(shopee_bps,xtra_bps) > 10000
            or shopee + xtra != expected):
        raise ValueError('Commission mismatch')
    if (type(gmv) is not int or not 0 <= gmv <= 10**15 or
            type(purchased) is not int or type(recorded) is not int or
            not 0 < purchased <= recorded < 253402300799 or
            current['order_sn'] not in (None, order_sn) or current['gmv'] not in (None, gmv)):
        raise ValueError('Inconsistent order data')
    db.execute("""UPDATE live_order_details SET order_sn=?,gmv=?,purchased=coalesce(purchased,?),
                  recorded=coalesce(recorded,?),shopee=?,xtra=?,shopee_bps=?,xtra_bps=?
                  WHERE checkout=?""", (order_sn, gmv, purchased, recorded, *split, key))


def short_name(column, size=60):
    """SQL for a product name in lists. A name that was cut says so."""
    return f"CASE WHEN length({column})>{size} THEN rtrim(substr({column},1,{size - 1}))||'…' ELSE {column} END"


def references(db, checkouts):
    """Last characters of the Shopee order codes, for lists that customers compare with Shopee.

    Checkouts without a verified code are left out, so callers keep showing the payment code.
    Callers pass only checkouts that belong to the customer they answer."""
    keys = list(set(checkouts))
    if not keys or not db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='live_order_details'").fetchone():
        return {}
    marks = ','.join('?' for _ in keys)
    rows = db.execute(f"SELECT checkout,order_sn FROM live_order_details WHERE checkout IN ({marks})", keys)
    return {key: code[-6:].upper() for key, code in rows if code and re.fullmatch(r'[A-Za-z0-9]{1,40}', code)}


def attach(db, items):
    """Add details only to rows already selected for this authenticated owner."""
    if not items or not db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='live_order_details'").fetchone():
        return
    keys = [item['checkout_id'] for item in items]
    marks = ','.join('?' for _ in keys)
    rows = db.execute(f"""SELECT d.*,o.net,o.share FROM live_order_details d
        JOIN live_orders o USING(checkout) WHERE d.checkout IN ({marks})""", keys)
    by_id = {r['checkout']: r for r in rows}
    for item in items:
        row = by_id.get(item['checkout_id'])
        if row is None:
            continue
        net = row['net']
        value = calculate(net, item['share_bps'], row['legacy'])
        if value.final != item['estimated_return_vnd'] or value.final != row['share']:
            continue  # Do not display an inconsistent breakdown from an older writer.
        gross = gross_amount(row)
        split = (row['shopee'] is not None and row['xtra'] is not None and
                 row['shopee'] + row['xtra'] == (gross if gross is not None else net))
        item.update(purchased_at=row['purchased'], recorded_at=row['recorded'],
                    completed_at=row['completed'], order_sn=row['order_sn'],
                    order_value_vnd=row['gmv'], gross_vnd=gross, commission_vnd=net,
                    before_fee_vnd=value.before_fee, service_vnd=value.service,
                    withholding_vnd=value.withholding,
                    service_bps=0 if row['legacy'] else SERVICE_BPS,
                    withholding_bps=0 if row['legacy'] else WITHHOLDING_BPS)
        if split:
            item['gross_vnd'] = row['shopee'] + row['xtra']
            item.update(shopee_vnd=row['shopee'], xtra_vnd=row['xtra'],
                        shopee_bps=row['shopee_bps'], xtra_bps=row['xtra_bps'])
