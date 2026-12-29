"""Read-only views of the bot database. No Telegram sessions or provider calls."""
from contextlib import closing
from pathlib import Path
import re
import secrets
import sqlite3

from . import accounts

from .addlivetag import STATES
from .product import estimated_commission

ROUTES = ('/health', '/v1/me', '/v1/links', '/v1/orders', '/v1/balance')
GROUPS = {'processing': ('unpaid', 'paid', 'pending'),
          'completed': ('completed',), 'cancelled': ('cancelled',)}
MAX_KEY = 2**63 - 1


class ApiError(Exception):
    def __init__(self, status, code):
        self.status = status
        self.code = code
        super().__init__(code)


def _integer(value, upper):
    if not re.fullmatch('[1-9][0-9]{0,18}', value) or int(value) > upper:
        raise ApiError(422, 'invalid_query')
    return int(value)


def _page(rows, limit):
    more = len(rows) > limit
    items = [dict(row) for row in rows[:limit]]
    cursor = str(items[-1]['_row']) if more else None
    for item in items:
        del item['_row']
    return {'items': items, 'next_cursor': cursor}


def _link_estimate(item):
    item['estimated_commission_vnd'] = estimated_commission(item['price_vnd'], item.pop('_commission'))
    # Older clients label this field as customer cashback. Never put the commission in it.
    item['estimated_return_vnd'] = None


def _links(db, owner, limit, cursor, *, request=None):
    rows = db.execute("""
        SELECT l.rowid AS _row, l.short AS url, l.bps AS share_bps, l.created AS created_at,
               p.name AS product_name, p.price AS price_vnd, p.image AS image_url,
               p.commission AS _commission, p.fetched AS preview_at, p.updated AS product_updated_at
        FROM live_links l LEFT JOIN live_previews p USING(tag)
        WHERE l.owner=? AND l.rowid<? AND (? IS NULL OR l.request=?)
        ORDER BY l.rowid DESC LIMIT ?
    """, (owner, cursor, request, request, limit + 1)).fetchall()
    page = _page(rows, limit)
    for item in page['items']:
        _link_estimate(item)
    return page


def _orders(db, owner, limit, cursor, group, *, checkout=None):
    if group != 'all' and group not in GROUPS:
        raise ApiError(422, 'invalid_query')
    states = GROUPS.get(group, tuple(STATES))
    placeholders = ','.join('?' for _ in states)
    rows = db.execute(f"""
        SELECT o.rowid AS _row, o.checkout AS checkout_id, o.status AS purchase_status,
               NULLIF(o.commission_status,'') AS commission_status,
               CASE WHEN o.status='cancelled' THEN 0 WHEN o.net IS NOT NULL THEN o.share END
                   AS estimated_return_vnd,
               l.bps AS share_bps, l.short AS url, p.name AS product_name, p.image AS image_url
        FROM live_orders o JOIN live_links l USING(tag) LEFT JOIN live_previews p USING(tag)
        WHERE l.owner=? AND o.disputed=0 AND o.rowid<? AND o.status IN ({placeholders})
          AND (? IS NULL OR o.checkout=?)
        ORDER BY o.rowid DESC LIMIT ?
    """, (owner, cursor, *states, checkout, checkout, limit + 1)).fetchall()
    page = _page(rows, limit)
    for item in page['items']:
        item['purchase_label'] = STATES[item['purchase_status']]
    return page


def _balance(db, owner):
    # Use the per-checkout share already calculated by the bot with the link's rate.
    row = db.execute("""
        SELECT sum(CASE WHEN net IS NOT NULL THEN share END) AS estimated_return_vnd,
               count(CASE WHEN net IS NOT NULL THEN share END) AS counted,
               count(*) AS eligible
        FROM live_orders JOIN live_links USING(tag)
        WHERE owner=? AND disputed=0 AND status!='cancelled'
    """, (owner,)).fetchone()
    return {'estimated_return_vnd': row['estimated_return_vnd'], 'counted_orders': row['counted'],
            'waiting_orders': row['eligible'] - row['counted']}


class ReadApi:
    """Short lived local credentials are bound to one owner by the server, never the client."""

    def __init__(self, path, mode, credentials, default_bps=None):
        if mode not in ('MOCK', 'LIVE_READONLY') or not credentials:
            raise ValueError('Missing explicit mode or credentials')
        if default_bps is not None and (type(default_bps) is not int or not 0 <= default_bps <= 10000):
            raise ValueError('Invalid default rate')
        for token, owner in credentials.items():
            if type(owner) is not int or not 0 < owner <= MAX_KEY:
                raise ValueError('Invalid account')
            if not re.fullmatch(r'[A-Za-z0-9_-]{32,128}', token):
                raise ValueError('Invalid API credential')
        self._credentials = dict(credentials)
        self._uri = Path(path).resolve().as_uri() + '?mode=ro'
        self.mode = mode
        self.default_bps = default_bps

    def _owner(self, header):
        parts = header.split()
        if len(parts) == 2 and parts[0].lower() == 'bearer' and parts[1].isascii():
            for token, owner in self._credentials.items():
                if secrets.compare_digest(token, parts[1]):
                    return owner
        raise ApiError(401, 'unauthorized')

    def get(self, path, query=(), authorization=''):
        if path not in ROUTES:
            raise ApiError(404, 'not_found')
        owner = None if path == '/health' else self._owner(authorization)
        allowed = {'limit', 'cursor'} if path in ('/v1/links', '/v1/orders') else set()
        if path == '/v1/orders':
            allowed.add('group')
        params = {}
        for key, value in query:
            if key not in allowed or key in params:
                raise ApiError(422, 'invalid_query')
            params[key] = value
        limit = _integer(params.get('limit', '20'), 50)
        cursor = _integer(params.get('cursor', str(MAX_KEY)), MAX_KEY)
        try:
            with closing(sqlite3.connect(self._uri, uri=True, timeout=2)) as db:
                db.row_factory = sqlite3.Row
                db.execute('PRAGMA query_only=ON')
                db.execute('BEGIN')
                return self._read(db, path, owner, limit, cursor, params.get('group', 'all'))
        except (sqlite3.Error, ValueError, OverflowError):
            raise ApiError(503, 'data_unavailable') from None

    def _read(self, db, path, owner, limit, cursor, group):
        tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        required = {'live_users', 'live_settings', 'live_links', 'live_orders',
                    'live_previews', 'live_rate_changes', 'live_health'}
        if not required <= tables or 'mock_reports' in tables or (
                ('api_demo_marker' in tables) != (self.mode == 'MOCK')):
            raise ApiError(503, 'wrong_database')
        settings = db.execute('SELECT last_sync FROM live_settings WHERE singleton=1').fetchone()
        if settings is None:
            raise ApiError(503, 'data_unavailable')
        if path == '/health':
            return {'mode': self.mode, 'status': 'ok', 'read_only': True}
        if not db.execute('SELECT 1 FROM live_users WHERE owner=?', (owner,)).fetchone():
            raise ApiError(403, 'account_unavailable')
        if self.mode == 'LIVE_READONLY' and accounts.locked(db, owner):
            raise ApiError(423, 'account_locked')
        failure = db.execute("SELECT failures FROM live_health WHERE channel='sync'").fetchone()
        result = {'mode': self.mode, 'last_sync_at': settings['last_sync'],
                  'sync_failed': bool(failure and failure[0])}
        if path == '/v1/me':
            rate = db.execute('SELECT new_bps FROM live_rate_changes ORDER BY revision DESC LIMIT 1').fetchone()
            bps = rate[0] if rate else self.default_bps
            if self.mode == 'LIVE_READONLY':
                bps = accounts.effective(db, owner, bps)
            result.update(new_link_share_bps=bps, read_only=True)
        elif path == '/v1/links':
            result.update(_links(db, owner, limit, cursor))
        elif path == '/v1/orders':
            result.update(_orders(db, owner, limit, cursor, group))
        else:
            result.update(_balance(db, owner))
        return result
