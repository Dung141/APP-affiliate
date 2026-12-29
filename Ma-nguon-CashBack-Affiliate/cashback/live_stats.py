"""Daily affiliate totals for the admin's performance page. Display only: never read by wallets,
settlement or payouts. Holds no customer, order or tracking identifiers."""
import logging
import threading
import time

from .addlivetag import ProviderError, commission, whole

DAY, OFFSET = 86400, 25200  # Days follow Vietnam time, as on AddLiveTag.
RECENT, AGAIN = 7, 3000     # Clicks arrive late, so recent days are asked again about once an hour.
CALLS = 30                  # Per hour, across syncs and restarts.
PATIENCE = 60               # Seconds before a hanging request is abandoned.

SCHEMA = """
CREATE TABLE IF NOT EXISTS live_report_days(
    day INTEGER PRIMARY KEY, orders INTEGER NOT NULL, cancelled INTEGER NOT NULL,
    qty INTEGER NOT NULL, qty_cancelled INTEGER NOT NULL, gmv INTEGER NOT NULL,
    gmv_cancelled INTEGER NOT NULL, net INTEGER NOT NULL, share INTEGER NOT NULL,
    incomplete INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS live_report_extras(
    day INTEGER PRIMARY KEY, clicks INTEGER, net INTEGER, gross INTEGER,
    reported INTEGER NOT NULL, fetched INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS live_report_state(
    singleton INTEGER PRIMARY KEY CHECK(singleton=1), start INTEGER NOT NULL, synced INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS live_report_calls(at REAL NOT NULL);
"""
FIELDS = ('orders', 'cancelled', 'qty', 'qty_cancelled', 'gmv', 'gmv_cancelled', 'net', 'share', 'incomplete')


def day_of(timestamp):
    return (timestamp + OFFSET) // DAY


class Days:
    """Totals of one complete report, including orders that belong to no customer."""
    def __init__(self):
        self.rows = {}

    def add(self, row):
        """Must never reject a report: money validation stays with the caller."""
        bought = whole(row.get('purchase_time')) or 0
        if bought > time.time() + DAY:
            bought = 0
        total = self.rows.setdefault(day_of(bought) if bought else 0, dict.fromkeys(FIELDS, 0))
        cancelled = row.get('status_code') == 'cancelled'
        count = whole(row.get('order_count')) or 1
        qty, gmv = whole(row.get('item_qty')), whole(row.get('gmv'))
        try:
            net = commission({'status_code': '', **row})
        except ProviderError:
            net = None
        total['orders'] += count
        total['qty'] += qty or 0
        total['gmv'] += gmv or 0
        total['net'] += net or 0
        total['incomplete'] += count if None in (qty, gmv, net) else 0
        if cancelled:
            total['cancelled'] += count
            total['qty_cancelled'] += qty or 0
            total['gmv_cancelled'] += gmv or 0
        return total

    def save(self, db, start, now):
        """Part of the sync transaction. A report always covers the full window."""
        db.execute('DELETE FROM live_report_days')
        db.executemany(f"INSERT INTO live_report_days(day,{','.join(FIELDS)}) VALUES(?{',?' * len(FIELDS)})",
                       [(day, *(total[k] for k in FIELDS)) for day, total in self.rows.items()])
        db.execute('INSERT OR REPLACE INTO live_report_state VALUES(1,?,?)', (start, now))


def installed(db):
    return bool(db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='live_report_state'").fetchone())


def fee_of(extra, net, orders):
    """The summary's fee, only while it describes the commission shown beside it.
    The two sources round differently, by less than 1 dong per order."""
    if extra['reported'] != net or None in (extra['net'], extra['gross']) or extra['gross'] < extra['net']:
        return None
    return extra['gross'] - extra['net'] if abs(extra['net'] - net) <= orders else None


def due(db, now):
    """Changed days first, then recent days, days never fetched, and days still missing a value."""
    today, first = day_of(now), day_of(db.execute('SELECT start FROM live_report_state').fetchone()[0])
    known = {r['day']: r for r in db.execute('SELECT * FROM live_report_extras')}
    totals = {r['day']: (r['net'], r['orders']) for r in db.execute('SELECT * FROM live_report_days')}
    changed, recent, unseen, partial = [], [], [], []
    for day in range(today, first - 1, -1):
        extra, total = known.get(day), totals.get(day, (0, 0))
        if extra is None:
            (recent if day > today - RECENT else unseen).append(day)
        elif extra['reported'] != total[0]:
            changed.append(day)
        elif extra['fetched'] <= now - AGAIN:
            if day > today - RECENT:
                recent.append(day)
            elif extra['clicks'] is None or fee_of(extra, *total) is None:
                partial.append(day)
    return changed + recent + unseen + sorted(partial, key=lambda d: known[d]['fetched'])


class Refresh:
    """Clicks and the Shopee fee exist only in the provider's summary: one small request per day.
    Requests run on a worker thread, so a slow provider never holds up Telegram. The database is
    only used by the caller's thread."""
    def __init__(self, store):
        self.db, self.provider = store.db, store.provider
        self.account = store.settings()['account']
        self.start = self.db.execute('SELECT start FROM live_report_state').fetchone()[0]
        self.days = due(self.db, int(time.time()))
        self.worker = self.day = self.result = None
        self.started = float('-inf')

    def busy(self, clock):
        return self.worker is not None and self.worker.is_alive() and clock < self.started + PATIENCE

    def fetch(self, begin):
        try:
            self.result = self.provider.summary(self.account, max(begin, self.start), begin + DAY - 1)
        except Exception as exc:
            self.result = exc

    def step(self, clock):
        """Seconds until the next step, or None when finished."""
        if self.busy(clock):
            return 1
        if self.worker is not None:
            # A request past its time is left behind and its result is never used.
            result = TimeoutError() if clock >= self.started + PATIENCE else self.result
            self.worker = None
            if isinstance(result, Exception):
                logging.warning('AddLiveTag summary: %s. Sẽ thử lại sau lần đồng bộ tiếp theo.',
                                getattr(result, 'issue', type(result).__name__))
                return None
            clicks, net, gross = result
            total = self.db.execute('SELECT net FROM live_report_days WHERE day=?', (self.day,)).fetchone()
            with self.db:
                self.db.execute('INSERT OR REPLACE INTO live_report_extras VALUES(?,?,?,?,?,?)',
                                (self.day, clicks, net, gross, total[0] if total else 0, int(time.time())))
        if not self.days:
            return None
        if clock < self.started + 2:
            return 1
        now = time.time()
        with self.db:
            # A clock set back a little keeps the history; one that was far ahead must not block forever.
            self.db.execute('DELETE FROM live_report_calls WHERE at<=? OR at>?', (now - 3600, now + 3600))
            if self.db.execute('SELECT count(*) FROM live_report_calls').fetchone()[0] >= CALLS:
                return None
            self.db.execute('INSERT INTO live_report_calls VALUES(?)', (now,))
        self.started, self.result = clock, None
        self.day = self.days.pop(0)
        self.worker = threading.Thread(target=self.fetch, args=(self.day * DAY - OFFSET,), daemon=True)
        self.worker.start()
        return 1


def ready(db):
    """The last sync, unless it came from a bot that does not write these totals."""
    if not installed(db):
        return None
    return db.execute("""SELECT start,synced FROM live_report_state JOIN live_settings USING(singleton)
                         WHERE synced=last_sync""").fetchone()


def version(db):
    state = ready(db)
    if state is None:
        return ''
    count, fetched = db.execute('SELECT count(*),coalesce(sum(fetched),0) FROM live_report_extras').fetchone()
    return f"{state['synced']}-{count}-{fetched}"


def snapshot(db):
    """None until the bot has completed a sync with this version."""
    state = ready(db)
    if state is None:
        return None
    extras = {r['day']: r for r in db.execute('SELECT * FROM live_report_extras')}
    totals = {r['day']: dict(r) for r in db.execute('SELECT * FROM live_report_days')}
    undated = totals.pop(0, None)
    days = []
    for day in sorted(totals.keys() | extras.keys()):
        row, extra = totals.get(day) or dict.fromkeys(FIELDS, 0), extras.get(day)
        days.append({**row, 'day': day, 'clicks': extra['clicks'] if extra else None,
                     'fee': fee_of(extra, row['net'], row['orders']) if extra else None})
    return dict(days=days, first=day_of(state['start']), synced=state['synced'],
                undated=undated['orders'] if undated else 0)
