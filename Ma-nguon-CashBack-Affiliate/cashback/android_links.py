"""Authenticated Shopee link operations for one local USB API process."""
from contextlib import closing, contextmanager
import os
from pathlib import Path
import re
import secrets
import sqlite3
import threading

from .addlivetag import AddLiveTag, ProviderError
from .api_reader import ApiError, MAX_KEY, _integer, _links, _orders, _balance, _link_estimate
from .core import InputError, extract_link
from .live_health import record
from .live_store import LiveStore
from .trial_wallet import TrialWallet
from . import accounts, android_wallet, live_payout, order_fees, order_inbox, payout_cases, settlement
from .pairing import digest


def link_config():
    # Use the same admin allowlist as Telegram, never its token or cookies.
    names = ('ADMIN_USER_IDS', 'ALLOWED_USER_IDS', 'LIVE_DB_PATH', 'CASHBACK_BPS', 'PRODUCT_PREVIEW', 'ADDLIVETAG_AFF_ID',
             'ADDLIVETAG_API_KEY', 'ADDLIVETAG_KEY')
    values = {k: os.environ[k] for k in names if k in os.environ}
    path = Path('.env')
    if path.is_file():
        for line in path.read_text(encoding='utf-8-sig').splitlines():
            name, sep, value = line.partition('=')
            if sep and name.strip() in names:
                values.setdefault(name.strip(), value.strip().strip('"\''))
    return values


def _product_page(rows, limit=10):
    items = [dict(row) for row in rows[:limit]]
    cursor = None
    if len(rows) > limit:
        cursor = f"{items[-1]['created_at']}.{items[-1]['_row']}"
    for row in items:
        row.pop('_row')
        _link_estimate(row)
    return dict(items=items, next_cursor=cursor)


def _older_links(db, owner, item_id, before, limit=10):
    rows = db.execute("""
        SELECT l.rowid AS _row, l.short AS url, l.created AS created_at, l.bps AS share_bps,
               p.price AS price_vnd, p.commission AS _commission
        FROM live_links l JOIN live_previews p USING(tag)
        WHERE l.owner=? AND p.item_id=? AND (l.created,l.rowid)<(?,?)
        ORDER BY l.created DESC,l.rowid DESC LIMIT ?
    """, (owner, item_id, *before, limit + 1)).fetchall()
    return _product_page(rows, limit)


def _products(db, owner, before):
    # Group the whole account before applying the cursor. Unknown IDs keep their own row.
    rows = db.execute("""
        WITH owned AS (
            SELECT l.rowid AS rid, l.created,
                   CASE WHEN length(p.item_id) BETWEEN 1 AND 20 AND p.item_id GLOB '[1-9]*'
                         AND p.item_id NOT GLOB '*[^0-9]*' THEN p.item_id END AS product
            FROM live_links l LEFT JOIN live_previews p USING(tag) WHERE l.owner=?
        ), ranked AS (
            SELECT *, count(*) OVER (PARTITION BY coalesce(product, -rid)) AS link_count,
                   row_number() OVER (PARTITION BY coalesce(product, -rid)
                                      ORDER BY created DESC, rid DESC) AS pos
            FROM owned
        )
        SELECT r.rid AS _row, r.product AS item_id, r.link_count, l.short AS url,
               l.created AS created_at, l.bps AS share_bps, p.name AS product_name,
               p.price AS price_vnd, p.commission AS _commission, p.image AS image_url,
               p.fetched AS preview_at, p.updated AS product_updated_at
        FROM ranked r JOIN live_links l ON l.rowid=r.rid LEFT JOIN live_previews p ON p.tag=l.tag
        WHERE r.pos=1 AND (r.created,r.rid)<(?,?)
        ORDER BY r.created DESC,r.rid DESC LIMIT 11
    """, (owner, *before)).fetchall()
    result = _product_page(rows)
    for head, row in zip(result['items'], rows):
        if head['link_count'] > 1:
            # Compact versions keep a full ten-card page under the Android response cap.
            head['history'] = _older_links(db, owner, head['item_id'], (head['created_at'], row['_row']), 6)
        else:
            head['history'] = dict(items=[], next_cursor=None)
    return result


class AndroidLinks:
    def __init__(self, path, pairs, provider, default_bps, previews=True, *, admins=()):
        self.path = Path(path).resolve()
        self.pairs = pairs
        self.admins = frozenset(admins)
        self.trial = TrialWallet(pairs, admins)
        self.provider = provider
        self.bps = default_bps
        self.previews = previews
        self.lock = threading.Lock()
        with self.read() as db:
            self.bot, aff = db.execute('SELECT bot,aff FROM live_settings WHERE singleton=1').fetchone()
            if provider.aff_id != aff or pairs.scope != digest(f'{self.bot}:{aff}'):
                raise ValueError('Account mismatch')

    @contextmanager
    def read(self):
        with closing(sqlite3.connect(self.path.as_uri() + '?mode=ro', uri=True, timeout=3)) as db:
            db.row_factory = sqlite3.Row
            db.execute('BEGIN')
            tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if ('mock_reports' in tables or 'api_demo_marker' in tables
                    or not {'live_links', 'live_previews', 'live_users', 'live_settings',
                            'live_rate_changes'} <= tables):
                raise ApiError(503, 'wrong_database')
            row = db.execute('SELECT bot,aff FROM live_settings WHERE singleton=1').fetchone()
            if not row or digest(f'{row[0]}:{row[1]}') != self.pairs.scope:
                raise ApiError(503, 'wrong_database')
            yield db

    def binding(self, subject, *, readonly=False):
        if readonly:
            with closing(sqlite3.connect(self.pairs.path.as_uri()+'?mode=ro', uri=True, timeout=2)) as db:
                row = db.execute('SELECT owner, receipt FROM bindings, pairing_scope '
                                 'WHERE subject=? AND scope=? AND id=1', (subject, self.pairs.scope)).fetchone()
        else:
            with self.pairs.transaction() as (db, _):
                row = db.execute('SELECT owner, receipt FROM bindings WHERE subject=?', (subject,)).fetchone()
        if not row:
            raise ApiError(403, 'pair_required')
        binding = tuple(row)
        with self.read() as db:
            if accounts.locked(db, binding[0]):
                raise ApiError(423, 'account_locked')
        return binding

    @contextmanager
    def account(self, subject, expected=None, *, readonly=False):
        binding = self.binding(subject, readonly=True) if readonly else self.binding(subject)
        if expected is not None and binding != expected:
            raise ApiError(403, 'pair_required')
        owner, _ = binding
        with self.read() as db:
            if not db.execute('SELECT 1 FROM live_users WHERE owner=?', (owner,)).fetchone():
                raise ApiError(403, 'account_unavailable')
            yield db, owner, digest(binding[1])
        if (self.binding(subject, readonly=True) if readonly else self.binding(subject)) != binding:
            raise ApiError(403, 'pair_required')

    @staticmethod
    def summary(db, owner):
        sync = db.execute("SELECT last_sync FROM live_settings WHERE singleton=1").fetchone()
        failure = db.execute("SELECT failures FROM live_health WHERE channel='sync'").fetchone()
        return dict(_balance(db, owner), last_sync_at=sync[0], sync_failed=bool(failure and failure[0]))

    def balance(self, subject):
        with self.account(subject) as (db, owner, scope):
            return dict(self.summary(db, owner), mode='LIVE', account_scope=scope)

    def wallet(self, subject, group='all', cursor=None):
        with self.account(subject) as (db, owner, scope):
            reader = android_wallet.cash_history if group in ('cash','in','out') else android_wallet.history
            result = reader(db, owner, group, cursor)
            result.update(mode='LIVE', account_scope=scope, balance=self.summary(db, owner),
                          breakdown=android_wallet.breakdown(db, owner), settlement=settlement.wallet(db, owner))
            return result

    def orders(self, subject, group='all', cursor=None):
        # Read rows, account-wide totals and the last successful sync in the same SQLite snapshot.
        with self.account(subject) as (db, owner, scope):
            result = _orders(db, owner, 10, MAX_KEY if cursor is None else _integer(cursor, MAX_KEY), group)
            order_fees.attach(db, result['items'])
            settlement.attach(db, owner, result['items'])
            android_wallet.attach_estimates(db, owner, result['items'])
            result.update(mode='LIVE', account_scope=scope, group=group, balance=self.summary(db, owner),
                          breakdown=android_wallet.breakdown(db, owner), settlement=settlement.wallet(db, owner))
            result['notifications'] = order_inbox.recent(db, owner)
            result['payout_updates'] = live_payout.inbox(db, owner, steps=True)
            result['case_updates'] = payout_cases.results(db, owner)
            if not self.trial.allowed(owner) and self.trial.viewer(scope):
                result['test_updates'] = self.trial.inbox(scope, owner)
            return result

    def notification(self, subject, event):
        """Re-check current attribution before opening an older notification."""
        with self.account(subject) as (db, owner, scope):
            key = _integer(event, MAX_KEY)
            row = db.execute("""SELECT e.checkout FROM live_order_events e JOIN live_orders o USING(checkout)
                              JOIN live_links l USING(tag)
                              WHERE e.event_id=? AND l.owner=? AND o.disputed=0""", (key, owner)).fetchone()
            if not row:
                raise ApiError(404, 'notification_unavailable')
            result = _orders(db, owner, 1, MAX_KEY, 'all', checkout=row[0])
            order_fees.attach(db, result['items'])
            settlement.attach(db, owner, result['items'])
            android_wallet.attach_estimates(db, owner, result['items'])
            return dict(mode='LIVE', account_scope=scope, event_id=key, order=result['items'][0])

    def products(self, subject, cursor=None, item_id=None):
        before = (MAX_KEY, MAX_KEY)
        if cursor is not None:
            if not re.fullmatch(r'[1-9][0-9]{0,18}\.[1-9][0-9]{0,18}', cursor):
                raise ApiError(422, 'invalid_cursor')
            before = tuple(_integer(part, MAX_KEY) for part in cursor.split('.'))
        if item_id is not None and (not cursor or not re.fullmatch(r'[1-9][0-9]{0,19}', item_id)):
            raise ApiError(422, 'invalid_product')
        with self.account(subject) as (db, owner, scope):
            page = (_products(db, owner, before) if item_id is None
                    else _older_links(db, owner, item_id, before))
            page.update(mode='LIVE', account_scope=scope, item_id=item_id)
            return page

    def page(self, subject, cursor=None, *, request=None, expected=None):
        with self.account(subject, expected) as (db, owner, scope):
            rate = db.execute('SELECT new_bps FROM live_rate_changes ORDER BY revision DESC LIMIT 1').fetchone()
            result = _links(db, owner, 10, MAX_KEY if cursor is None else _integer(cursor, MAX_KEY),
                            request=request)
            result.update(new_link_share_bps=accounts.effective(db,owner,rate[0] if rate else self.bps), mode='LIVE', account_scope=scope)
            if request is None:
                if self.trial.allowed(owner) or self.trial.viewer(scope):
                    result['test_wallet_enabled'] = True
                    result['test_wallet_admin'] = self.trial.allowed(owner)
                    if not result['test_wallet_admin']:
                        result['test_updates'] = self.trial.inbox(scope, owner)
                result['balance'] = self.summary(db, owner)
                result['breakdown'] = android_wallet.breakdown(db, owner)
                result['settlement'] = settlement.wallet(db, owner)
                result['notifications'] = order_inbox.recent(db, owner)
                result['payout_updates'] = live_payout.inbox(db, owner, steps=True)
                result['case_updates'] = payout_cases.results(db, owner)
        return result

    def reserve(self, subject, binding, key, url):
        # Keep the same sub1 even if the provider times out before the short link is saved.
        with self.pairs.transaction() as (db, now):
            db.execute('''CREATE TABLE IF NOT EXISTS android_requests(
                request TEXT PRIMARY KEY, fingerprint TEXT NOT NULL, tracking TEXT UNIQUE NOT NULL)''')
            request = 'android:' + digest(binding[1] + ':' + key)
            row = db.execute('SELECT fingerprint,tracking FROM android_requests WHERE request=?',
                             (request,)).fetchone()
            if row:
                if row[0] != digest(url):
                    raise ApiError(409, 'request_conflict')
                return request, row[1]
            self.pairs.limit(db, 'link:' + subject, now)
            tag = 'cb' + secrets.token_hex(12)
            db.execute('INSERT INTO android_requests VALUES(?,?,?)', (request, digest(url), tag))
            return request, tag

    def create(self, subject, key, text):
        if not re.fullmatch(r'[a-f0-9]{32}', key):
            raise ApiError(422, 'invalid_key')
        try:
            url = extract_link(text)
            if re.search(r'[\x00-\x1f\x7f]', url) or url.lower().count('https://') != 1:
                raise InputError()
            url.encode('utf-8')
        except (InputError, UnicodeError):
            raise ApiError(422, 'invalid_link') from None
        # Single process, one provider quota. No SQLite transaction is held during HTTP.
        if not self.lock.acquire(timeout=2):
            raise ApiError(429, 'busy')
        try:
            binding = self.binding(subject)
            owner, _ = binding
            with self.read() as db:
                if not db.execute('SELECT 1 FROM live_users WHERE owner=?', (owner,)).fetchone():
                    raise ApiError(403, 'account_unavailable')
            request, tag = self.reserve(subject, binding, key, url)
            with closing(LiveStore(self.path, self.provider, self.bps, self.bot)) as live:
                if self.binding(subject) != binding:
                    raise ApiError(403, 'pair_required')
                try:
                    live.create_link(owner, url, request, tracking=tag)
                except accounts.Locked:
                    raise ApiError(423, 'account_locked') from None
                except ProviderError as exc:
                    with live.db:
                        record(live.db, 'link', exc.issue, request)
                    if exc.issue == 'item':
                        raise ApiError(422, 'unsupported_product') from None
                    if exc.issue == 'limit':
                        raise ApiError(429, 'rate_limited') from None
                    raise ApiError(502, 'provider_unavailable') from None
                if self.previews:
                    try:
                        live.preview(owner, request, url)
                    except (ProviderError, InputError, sqlite3.Error):
                        pass  # A saved, verified short link is usable without a quote.
            result = self.page(subject, request=request, expected=binding)
            if len(result['items']) != 1:
                raise ApiError(503, 'missing_link')
            return result
        finally:
            self.lock.release()


def configured_admins(config):
    """Mirror bot.main's single-user fallback without promoting a multi-user allowlist."""
    admins = {int(s.strip()) for s in config.get('ADMIN_USER_IDS','').split(',') if s.strip()}
    allowed = {int(s.strip()) for s in config.get('ALLOWED_USER_IDS','').split(',') if s.strip()}
    return allowed if not admins and len(allowed) == 1 else admins


def configured_links(path, pairs, config):
    key = config.get('ADDLIVETAG_API_KEY') or config.get('ADDLIVETAG_KEY', '')
    if not key or ';' in key or key.startswith(('[', '{')):
        raise ValueError('Missing provider configuration')
    provider = AddLiveTag(key, config.get('ADDLIVETAG_AFF_ID', '17396480480'))
    bps = int(config.get('CASHBACK_BPS', '10000'))
    if not 0 <= bps <= 10000:
        raise ValueError('Invalid rate')
    try:
        admins = configured_admins(config)
    except ValueError:
        admins = set()
    return AndroidLinks(path, pairs, provider, bps, config.get('PRODUCT_PREVIEW', '1') == '1', admins=admins)
