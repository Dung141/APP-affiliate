"""Dedicated database for one Telegram bot and one verified affiliate account."""
import logging
import re
import secrets
import sqlite3
import time
from datetime import datetime
from pathlib import Path

from .addlivetag import ProviderError, STATES, commission, identifier
from .core import InputError, PollingStore, extract_link
from .product import Product, VIETNAM, estimated_commission
from .live_health import record
from . import accounts, live_notices, live_stats, order_fees, order_inbox, settlement, wallet_ledger


class LiveStore(PollingStore):
    live = True

    def __init__(self, path, provider, share_bps, bot_id):
        if type(share_bps) is not int or not 0 <= share_bps <= 10000:
            raise ValueError('CASHBACK_BPS must be 0..10000')
        self.provider = provider
        self.share = share_bps
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path, timeout=10)
        self.db.row_factory = sqlite3.Row
        try:
            tables = {r[0] for r in self.db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if tables and ('live_settings' not in tables or 'mock_reports' in tables):
                raise ValueError('LIVE requires a separate database.')
            self.db.execute('PRAGMA foreign_keys=ON')
            self.db.executescript('''
                CREATE TABLE IF NOT EXISTS live_settings(
                  singleton INTEGER PRIMARY KEY CHECK(singleton=1), aff TEXT NOT NULL,
                  bot TEXT NOT NULL, account TEXT, last_sync INTEGER, unmatched INTEGER DEFAULT 0);
                CREATE TABLE IF NOT EXISTS runtime(key TEXT PRIMARY KEY, value TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS live_users(owner INTEGER PRIMARY KEY);
                CREATE TABLE IF NOT EXISTS live_health(
                  channel TEXT PRIMARY KEY, issue TEXT NOT NULL, failures INTEGER NOT NULL,
                  checked INTEGER NOT NULL, request TEXT, alert TEXT NOT NULL, key_failed INTEGER NOT NULL);
                CREATE TABLE IF NOT EXISTS live_health_sent(
                  owner INTEGER NOT NULL REFERENCES live_users(owner), channel TEXT NOT NULL,
                  alert TEXT NOT NULL, PRIMARY KEY(owner,channel));
                CREATE TABLE IF NOT EXISTS live_rate_changes(
                  revision INTEGER PRIMARY KEY, actor INTEGER NOT NULL REFERENCES live_users(owner),
                  previous_bps INTEGER NOT NULL CHECK(previous_bps BETWEEN 0 AND 10000),
                  new_bps INTEGER NOT NULL CHECK(new_bps BETWEEN 0 AND 10000),
                  confirmation TEXT UNIQUE NOT NULL, changed_at INTEGER NOT NULL);
                CREATE TABLE IF NOT EXISTS live_links(
                  tag TEXT PRIMARY KEY, owner INTEGER NOT NULL REFERENCES live_users(owner),
                  request TEXT NOT NULL, short TEXT UNIQUE NOT NULL, bps INTEGER NOT NULL,
                  created INTEGER NOT NULL, UNIQUE(owner,request));
                CREATE TABLE IF NOT EXISTS live_orders(
                  checkout TEXT PRIMARY KEY, tag TEXT NOT NULL REFERENCES live_links(tag),
                  status TEXT NOT NULL, commission_status TEXT NOT NULL, net INTEGER,
                  share INTEGER, disputed INTEGER NOT NULL DEFAULT 0);
                CREATE TABLE IF NOT EXISTS live_previews(
                  tag TEXT PRIMARY KEY REFERENCES live_links(tag), item_id TEXT NOT NULL,
                  name TEXT NOT NULL, price INTEGER, image TEXT, updated INTEGER,
                  commission INTEGER, fetched INTEGER NOT NULL);
                CREATE TABLE IF NOT EXISTS live_preview_rates(
                  tag TEXT PRIMARY KEY REFERENCES live_previews(tag) ON DELETE CASCADE,
                  xtra_bps INTEGER NOT NULL, shopee_bps INTEGER NOT NULL);
                CREATE INDEX IF NOT EXISTS live_order_tag ON live_orders(tag);
            ''' + live_notices.SCHEMA + order_fees.SCHEMA + live_stats.SCHEMA)
            with self.db:
                self.db.execute('INSERT OR IGNORE INTO live_settings(singleton,aff,bot) VALUES(1,?,?)',
                                (provider.aff_id, bot_id))
                settings = self.settings()
                if (settings['aff'], settings['bot']) != (provider.aff_id, bot_id):
                    raise ValueError('Bot or affiliate changed. Use a new LIVE database.')
                order_fees.upgrade(self.db)
            self.db.executescript(order_inbox.SCHEMA + settlement.SCHEMA)
            with self.db:
                order_inbox.baseline(self.db)
            settlement.upgrade(self.db)
            wallet_ledger.initialize(self.db, settlement.entries(self.db))
        except Exception:
            self.close()
            raise

    def settings(self):
        return self.db.execute('SELECT * FROM live_settings').fetchone()

    def register(self, owner):
        with self.db:
            self.db.execute('INSERT OR IGNORE INTO live_users VALUES(?)', (owner,))

    def registered(self, owner):
        return bool(self.db.execute('SELECT 1 FROM live_users WHERE owner=?', (owner,)).fetchone())

    def current_rate(self):
        row = self.db.execute('SELECT revision,new_bps FROM live_rate_changes ORDER BY revision DESC LIMIT 1').fetchone()
        return (row['revision'], row['new_bps']) if row else (0, self.share)

    def create_link(self, owner, text, request, *, tracking=None):
        accounts.require_active(self.db, owner)
        url = extract_link(text)
        prior = self.db.execute('SELECT short FROM live_links WHERE owner=? AND request=?',
                                (owner, request)).fetchone()
        if prior:
            return prior[0]
        tag = tracking or 'cb' + secrets.token_hex(12)
        if not re.fullmatch(r'cb[0-9a-f]{24}', tag):
            raise InputError('Mã theo dõi không hợp lệ.')
        created = int(time.time())
        short, account = self.provider.create_link(url, tag)
        with self.db:
            self.db.execute('UPDATE live_settings SET account=? WHERE account IS NULL', (account,))
            accounts.require_active(self.db, owner)
            if account != self.settings()['account']:
                raise ProviderError('ID nội bộ AddLiveTag đã thay đổi. Cần đối chiếu tài khoản.', issue='account')
            try:
                self.db.execute('INSERT INTO live_links VALUES(?,?,?,?,?,?)',
                                (tag, owner, request, short, accounts.effective(self.db, owner, self.current_rate()[1]), created))
            except sqlite3.IntegrityError:
                raise ProviderError('Không thể xác minh link riêng cho khách.') from None
            record(self.db, 'link', request=request)
        return short

    def preview(self, owner, request, text):
        """One quote per verified link. Never add preview amounts to orders."""
        link = self.db.execute('SELECT tag,bps FROM live_links WHERE owner=? AND request=?',
                               (owner, request)).fetchone()
        if not link:
            raise InputError('Không tìm thấy link của bạn.')
        tag = link['tag']
        row = self.db.execute('SELECT * FROM live_previews WHERE tag=?', (tag,)).fetchone()
        if row is None:
            product = self.provider.product(text)
            if product is None:
                return None
            updated = int(product.updated.timestamp()) if product.updated else None
            with self.db:
                inserted = self.db.execute('''INSERT INTO live_previews
                    (tag,item_id,name,price,image,updated,commission,fetched) VALUES(?,?,?,?,?,?,?,?)
                    ON CONFLICT(tag) DO NOTHING''',
                    (tag, product.item_id, product.name, product.price, product.image, updated,
                     product.commission, int(time.time())))
                if inserted.rowcount and product.xtra_bps is not None and product.shopee_bps is not None:
                    self.db.execute('INSERT INTO live_preview_rates VALUES(?,?,?)',
                                    (tag, product.xtra_bps, product.shopee_bps))
            row = self.db.execute('SELECT * FROM live_previews WHERE tag=?', (tag,)).fetchone()
        updated = datetime.fromtimestamp(row['updated'], VIETNAM) if row['updated'] is not None else None
        rates = self.db.execute('SELECT xtra_bps, shopee_bps FROM live_preview_rates WHERE tag=?',
                                (tag,)).fetchone() or (None, None)
        product = Product(row['item_id'], row['name'], row['price'], row['image'], updated, row['commission'], *rates)
        return (product, estimated_commission(product.price, product.commission),
                datetime.fromtimestamp(row['fetched'], VIETNAM), link['bps'])

    def history(self, owner):
        return [r['short'] for r in self.recent_links(owner)]

    def recent_links(self, owner):
        return self.db.execute('''
            SELECT l.short,l.created,l.bps,p.name,p.price,p.commission
            FROM live_links l LEFT JOIN live_previews p USING(tag)
            WHERE l.owner=? ORDER BY l.rowid DESC LIMIT 10
        ''', (owner,)).fetchall()

    def sync_reports(self):
        yield from self.sync_pages()
        # Order amounts and the ledger have already committed. Item rows only supply identifiers.
        missing = dict(self.db.execute("""
            SELECT checkout,tag FROM live_orders JOIN live_order_details USING(checkout)
            WHERE disputed=0 AND coalesce(order_sn,'')=''
              AND NOT EXISTS (SELECT 1 FROM live_checkout_codes c WHERE c.checkout=live_orders.checkout)
        """))
        if not missing:
            return
        yield
        account = self.settings()['account']
        start = self.db.execute('SELECT min(created) FROM live_links').fetchone()[0]
        codes, invalid, seen = {}, set(), {}
        try:
            for rows in self.provider.item_pages(account, start):
                for row in rows:
                    key = identifier(row.get('checkout_id'))
                    sn = row.get('order_sn')
                    if not isinstance(sn, str) or not re.fullmatch('[a-zA-Z0-9]{1,40}', sn):
                        invalid.add(key)
                        continue
                    sn = sn.upper()
                    other = seen.setdefault(sn, key)
                    if other != key:
                        invalid.update((key, other))
                    if key not in missing:
                        continue
                    tags = [str(row[k]).split('-',1)[0] for k in ('sub_id1','utm','utm_content') if row.get(k)]
                    if not tags or any(t != missing[key] for t in tags):
                        invalid.add(key)
                        continue
                    codes.setdefault(key, set()).add(sn)
                yield
        except ProviderError as exc:
            logging.warning('AddLiveTag items: %s. Sẽ thử lại ở lần đồng bộ tiếp theo.', exc.issue)
            return
        with self.db:
            self.db.execute('BEGIN IMMEDIATE')
            for key, values in codes.items():
                if key in invalid or not self.db.execute("""
                    SELECT 1 FROM live_orders JOIN live_order_details USING(checkout)
                    WHERE checkout=? AND tag=? AND disputed=0 AND coalesce(order_sn,'')=''
                """, (key,missing[key])).fetchone():
                    continue
                if any(self.db.execute("""SELECT 1 FROM live_order_details WHERE upper(order_sn)=?
                       UNION ALL SELECT 1 FROM live_checkout_codes WHERE code=?""",(v,v)).fetchone()
                       for v in values):
                    continue
                if len(values)==1:
                    self.db.execute('UPDATE live_order_details SET order_sn=? WHERE checkout=?',
                                    (next(iter(values)),key))
                else:
                    self.db.executemany('INSERT INTO live_checkout_codes(checkout,code) VALUES(?,?)',
                                        [(key,v) for v in values])

    def sync_pages(self):
        """Yield between API pages. Commit only after validating a complete snapshot."""
        account = self.settings()['account']
        if not account:
            return
        start = self.db.execute('SELECT min(created) FROM live_links').fetchone()[0]
        tags = dict(self.db.execute('SELECT tag,bps FROM live_links'))
        known = {row['checkout']: row for row in self.db.execute(
            '''SELECT checkout,tag,status,commission_status,share,legacy
               FROM live_orders LEFT JOIN live_order_details USING(checkout)''')}
        changes, seen, conflicts = {}, set(), set()
        breakdowns = []
        net_confirmed = set()
        unmatched = 0
        days = live_stats.Days()
        for rows in self.provider.pages(account, start):
            for row in rows:
                key = identifier(row.get('checkout_id'))
                if key in seen:
                    raise ProviderError('Báo cáo trùng mã checkout. Cần đồng bộ lại.')
                seen.add(key)
                day = days.add(row)
                utm = row.get('utm_content')
                tag = utm.split('-', 1)[0] if isinstance(utm, str) else ''
                if key in known and known[key]['tag'] != tag:
                    conflicts.add(key)
                    continue
                if tag not in tags:
                    unmatched += 1
                    continue
                status = row.get('status_code')
                label = row.get('commission_status') or ''
                if (not isinstance(status, str) or status not in STATES or not isinstance(label, str)
                        or len(label) > 80 or not re.fullmatch(r'[\w ,./()-]*', label)):
                    raise ProviderError()
                net = commission(row)
                if row.get('affiliate_net_commission') is not None:
                    net_confirmed.add(key)
                value = order_fees.calculate(net, tags[tag], key in known and known[key]['legacy'])
                day['share'] += value.final or 0
                changes[key] = (tag, status, label, net, value.final)
                breakdowns.append(order_fees.details(key, row, value, None if key in known else int(time.time())))
            yield
        # A checkout missing from the full window must not remain in customer totals.
        conflicts.update(known.keys() - seen)
        with self.db:
            self.db.executemany('UPDATE live_orders SET disputed=1 WHERE checkout=?', [(k,) for k in conflicts])
            self.db.executemany('''
                INSERT INTO live_orders(checkout,tag,status,commission_status,net,share)
                VALUES(?,?,?,?,?,?)
                ON CONFLICT(checkout) DO UPDATE SET status=excluded.status,
                    commission_status=excluded.commission_status, net=excluded.net,
                    share=excluded.share, disputed=0 WHERE tag=excluded.tag
            ''', [(key, *data) for key, data in changes.items()])
            self.db.executemany(order_fees.UPSERT, breakdowns)
            wallet_ledger.reconcile(self.db, settlement.entries(self.db))
            if net_confirmed:
                settlement.credit_approved(self.db, net_confirmed)
            live_notices.enqueue(self.db, known, changes, conflicts)
            now = int(time.time())
            days.save(self.db, start, now)
            self.db.execute('UPDATE live_settings SET last_sync=?, unmatched=?',
                            (now, unmatched + len(conflicts)))
            record(self.db, 'sync')

    def orders(self, owner):
        return self.db.execute('''
            SELECT o.*,l.short,l.bps,p.name,d.before_fee,d.service,d.withholding,d.purchased,d.recorded
            FROM live_orders o JOIN live_links l USING(tag) LEFT JOIN live_order_details d USING(checkout)
            LEFT JOIN live_previews p USING(tag)
            WHERE l.owner=? AND disputed=0 ORDER BY o.rowid DESC LIMIT 10
        ''', (owner,)).fetchall()

    def totals(self, owner=None):
        return self.db.execute('''
            SELECT count(*) AS n, sum(net) AS net, sum(share) AS share,
                   sum(net-coalesce(before_fee,share)) AS retained, count(*)-count(net) AS missing,
                   sum(service) AS service, sum(withholding) AS withholding
            FROM live_orders JOIN live_links USING(tag) LEFT JOIN live_order_details USING(checkout)
            WHERE disputed=0 AND status!='cancelled' AND (? IS NULL OR owner=?)
        ''', (owner, owner)).fetchone()
