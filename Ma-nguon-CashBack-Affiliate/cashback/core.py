import re
import sqlite3
import uuid
from pathlib import Path
from urllib.parse import urlsplit

from .mock_reports import ImportResult, MockConversion, STATUSES
from .shopee_connector import MockProvider, ShopeeConnector

HOSTS = {'shopee.vn', 'www.shopee.vn', 's.shopee.vn', 'shope.ee', 'shp.ee', 'vn.shp.ee'}
CASHBACK_RATE_KEY = 'mock_cashback_share_bps'
LABELS = {'pending': 'Chờ duyệt', 'validated': 'Đã xác thực, chưa nhận tiền', 'paid': 'Đã nhận hoa hồng (giả lập)', 'cancelled': 'Hủy/không hợp lệ'}

class InputError(ValueError):
    pass

def extract_link(text):
    matches = re.findall(r'https?://[^\s<>"\']+', text, flags=re.I)
    if len(matches) > 1:
        raise InputError('Bạn vừa gửi nhiều link. Hãy gửi từng link Shopee trong một tin nhắn riêng.')
    if not matches or not matches[0].lower().startswith('https://'):
        raise InputError('Hãy gửi một link HTTPS Shopee, bắt đầu bằng https://.')
    url = matches[0].rstrip('.,;!)]}')
    try:
        p = urlsplit(url)
        if (len(url) > 4096 or p.scheme.lower() != 'https' or p.hostname not in HOSTS
                or p.username is not None or p.password is not None or p.port not in (None, 443)
                or not p.path or p.path == '/' or '\\' in url):
            raise InputError('Link không thuộc miền Shopee được hỗ trợ.')
    except InputError:
        raise
    except ValueError as exc:
        raise InputError('Link Shopee không hợp lệ.') from exc
    return url

def money(n):
    return f'{n:,}'.replace(',', '.') + ' đ'

def cashback(amount, bps):
    if type(amount) is not int or amount < 0 or not 0 <= bps <= 10000:
        raise InputError('Số tiền hoặc tỷ lệ không hợp lệ.')
    return amount * bps // 10000

class PollingStore:
    def close(self):
        self.db.close()

    def cursor(self):
        row = self.db.execute("SELECT value FROM runtime WHERE key='offset'").fetchone()
        return int(row[0]) if row else 0
    def save_cursor(self, offset):
        with self.db:
            self.db.execute("INSERT INTO runtime VALUES('offset',?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (str(max(offset,self.cursor())),))
    def record_runtime(self, key, value):
        with self.db:
            self.db.execute('INSERT INTO runtime(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value',
                            (key, value))


class Service(PollingStore):
    def __init__(self, path, share_bps=10000, provider: ShopeeConnector | None = None):
        if type(share_bps) is not int or not 0 <= share_bps <= 10000:
            raise ValueError('CASHBACK_BPS must be 0..10000')
        self._default_share_bps = share_bps
        self.provider = MockProvider() if provider is None else provider
        if self.provider.mode != 'MOCK':
            raise ValueError('Live mode is not implemented or authorized in this release.')
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path, timeout=10)
        if self.db.execute("SELECT 1 FROM sqlite_master WHERE name='live_settings'").fetchone():
            self.db.close()
            raise ValueError('LIVE database cannot be opened in MOCK mode.')
        self.db.row_factory = sqlite3.Row
        self.db.execute('PRAGMA foreign_keys=ON')
        self.db.execute('PRAGMA journal_mode=WAL')
        self.db.executescript('''
        CREATE TABLE IF NOT EXISTS links(
          id TEXT PRIMARY KEY, owner INTEGER NOT NULL, request_id TEXT NOT NULL,
          origin TEXT NOT NULL, affiliate TEXT NOT NULL, share_bps INTEGER NOT NULL CHECK(share_bps BETWEEN 0 AND 10000),
          created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, UNIQUE(owner, request_id));
        CREATE TABLE IF NOT EXISTS mock_reports(
          order_key TEXT PRIMARY KEY, link_id TEXT NOT NULL REFERENCES links(id),
          status TEXT NOT NULL CHECK(status IN ('pending','validated','paid','cancelled')),
          commission INTEGER NOT NULL CHECK(commission>=0));
        CREATE TABLE IF NOT EXISTS orders(
          order_key TEXT PRIMARY KEY, link_id TEXT NOT NULL REFERENCES links(id),
          status TEXT NOT NULL CHECK(status IN ('pending','validated','paid','cancelled')),
          commission INTEGER NOT NULL CHECK(commission>=0), updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS mock_conversion_rows(
          source_key TEXT PRIMARY KEY, revision INTEGER NOT NULL CHECK(revision>0),
          tracking TEXT, link_id TEXT REFERENCES links(id),
          status TEXT NOT NULL CHECK(status IN ('pending','validated','paid','cancelled')),
          commission INTEGER NOT NULL CHECK(commission>=0));
        CREATE TABLE IF NOT EXISTS runtime(key TEXT PRIMARY KEY, value TEXT NOT NULL);
        ''')

    @property
    def share_bps(self):
        stored = self.db.execute('SELECT value FROM runtime WHERE key=?', (CASHBACK_RATE_KEY,)).fetchone()
        return int(stored['value']) if stored is not None else self._default_share_bps

    def create_link(self, owner, text, request_id):
        url = extract_link(text)
        prior = self.db.execute('SELECT * FROM links WHERE owner=? AND request_id=?', (owner,request_id)).fetchone()
        if prior:
            return prior
        tracking = 'cb' + uuid.uuid4().hex[:18]
        aff = self.provider.create_link(url, tracking)
        with self.db:
            self.db.execute('''
                INSERT INTO links(id,owner,request_id,origin,affiliate,share_bps)
                VALUES(?,?,?,?,?,COALESCE((SELECT CAST(value AS INTEGER) FROM runtime WHERE key=?),?))
                ON CONFLICT(owner,request_id) DO NOTHING
            ''', (tracking, owner, request_id, url, aff, CASHBACK_RATE_KEY, self._default_share_bps))
        return self.db.execute('SELECT * FROM links WHERE owner=? AND request_id=?', (owner,request_id)).fetchone()
    def history(self, owner):
        return self.db.execute('SELECT * FROM links WHERE owner=? ORDER BY rowid DESC LIMIT 10', (owner,)).fetchall()
    def stage_demo(self, owner, link_id, status, amount, order_key=None):
        if status not in STATUSES or type(amount) is not int or not 0 <= amount <= 10**12:
            raise InputError('Trạng thái hoặc số tiền không hợp lệ (số nguyên VND, không âm).')
        if not self.db.execute('SELECT 1 FROM links WHERE id=? AND owner=?', (link_id,owner)).fetchone():
            raise InputError('Không tìm thấy mã link của bạn.')
        order_key = order_key or link_id + '-1'
        if not re.fullmatch(r'[A-Za-z0-9_-]{1,80}',order_key):
            raise InputError('Mã đơn chỉ gồm chữ, số, _ và -.')
        with self.db:
            staged = self.db.execute('''INSERT INTO mock_reports VALUES(?,?,?,?) ON CONFLICT(order_key)
                DO UPDATE SET status=excluded.status, commission=excluded.commission
                WHERE mock_reports.link_id=excluded.link_id''', (order_key,link_id,status,amount))
            if not staged.rowcount:
                raise InputError('Mã đơn đã thuộc link khác.')
        return order_key
    def sync(self, owner):
        changed = 0
        with self.db:
            self.db.execute('BEGIN IMMEDIATE')
            rows = self.db.execute('''SELECT r.* FROM mock_reports r JOIN links l ON l.id=r.link_id
                WHERE l.owner=?''', (owner,)).fetchall()
            for r in rows:
                changed += self._upsert_order(r['order_key'], r['link_id'], r['status'], r['commission'])
        return len(rows),changed

    def _upsert_order(self, key, link_id, status, commission):
        result = self.db.execute('''
            INSERT INTO orders(order_key,link_id,status,commission) VALUES(?,?,?,?)
            ON CONFLICT(order_key) DO UPDATE SET status=excluded.status,
                commission=excluded.commission, updated_at=CURRENT_TIMESTAMP
            WHERE orders.link_id=excluded.link_id
                AND (orders.status<>excluded.status OR orders.commission<>excluded.commission)
        ''', (key, link_id, status, commission))
        return result.rowcount

    def import_mock_conversions(self, rows: list[MockConversion]) -> ImportResult:
        result = ImportResult()
        with self.db:
            self.db.execute('BEGIN IMMEDIATE')
            for number, row in enumerate(rows, 1):
                prior = self.db.execute('SELECT * FROM mock_conversion_rows WHERE source_key=?',
                                        (row.key,)).fetchone()
                if prior is not None and row.revision < prior['revision']:
                    result.stale += 1
                    continue

                link = self.db.execute('SELECT id FROM links WHERE id=?', (row.tracking,)).fetchone()
                link_id = link['id'] if link else None
                if prior is not None:
                    if prior['link_id'] is not None and prior['link_id'] != link_id:
                        raise InputError(f'Dòng {number}: báo cáo đã gắn với một mã link khác.')
                    if row.revision == prior['revision']:
                        if (row.tracking, row.status, row.commission_vnd) != (
                                prior['tracking'], prior['status'], prior['commission']):
                            raise InputError(f'Dòng {number}: một revision có hai nội dung khác nhau.')
                        if prior['link_id'] == link_id:
                            result.unchanged += 1
                            continue

                self.db.execute('''
                    INSERT INTO mock_conversion_rows(source_key,revision,tracking,link_id,status,commission)
                    VALUES(?,?,?,?,?,?) ON CONFLICT(source_key) DO UPDATE SET revision=excluded.revision,
                        tracking=excluded.tracking, link_id=excluded.link_id,
                        status=excluded.status, commission=excluded.commission
                ''', (row.key, row.revision, row.tracking, link_id, row.status, row.commission_vnd))
                if link_id is None:
                    result.unmatched += 1
                else:
                    self._upsert_order(f'fixture:{row.key}', link_id, row.status, row.commission_vnd)
                    result.matched += 1
        return result

    def unmatched_mock_conversions(self) -> int:
        return self.db.execute('SELECT COUNT(*) FROM mock_conversion_rows WHERE link_id IS NULL').fetchone()[0]

    def orders(self, owner, limit=10):
        sql = 'SELECT o.*, l.share_bps FROM orders o JOIN links l ON l.id=o.link_id WHERE l.owner=? ORDER BY o.rowid DESC'
        return self.db.execute(sql + (' LIMIT ?' if limit is not None else ''), (owner,limit) if limit is not None else (owner,)).fetchall()
    def balance(self, owner):
        result = {s: 0 for s in STATUSES}
        for r in self.orders(owner,None):
            if r['status'] != 'cancelled':
                result[r['status']] += cashback(r['commission'],r['share_bps'])
        return result

HELP = '''Gửi 1 link Shopee để tạo mã AFF giả lập.
/history — 10 link gần nhất
/orders — 10 đơn gần nhất
/balance — tổng hoàn tiền theo trạng thái
/sync — đối soát dữ liệu MOCK
/demo <mã link> <pending|validated|paid|cancelled> <hoa hồng VND> [mã đơn] — tạo/cập nhật báo cáo giả lập
/help — hướng dẫn
Không có giao dịch thật, không có chức năng rút tiền.'''
MOCK_HEADER = '[MOCK — KHÔNG PHẢI TIỀN THẬT]\n'

def handle(service, owner, text, request_id, *, menu=False):
    prefix = MOCK_HEADER
    text = text.strip()
    try:
        if text.startswith('/'):
            cmd, *args = text.split()
            cmd = cmd.split('@')[0].lower()
            if cmd in ('/start','/help'):
                return prefix+HELP
            if cmd == '/history':
                rows=service.history(owner)
                return prefix+('\n'.join(f"{r['id']} | {r['affiliate']}" for r in rows) or 'Chưa có link.')
            if cmd == '/orders':
                rows=service.orders(owner)
                empty = 'Chưa có đơn. Bấm Đơn mẫu rồi bấm Đồng bộ đơn.' if menu else 'Chưa có đơn. Dùng /demo rồi /sync.'
                return prefix+('\n'.join(f"{r['order_key']} | {LABELS[r['status']]} | {money(cashback(r['commission'],r['share_bps']) if r['status']!='cancelled' else 0)}" for r in rows) or empty)
            if cmd == '/balance':
                b=service.balance(owner)
                return prefix+'\n'.join(f'{LABELS[s]}: {money(b[s])}' for s in ('pending','validated','paid'))
            if cmd == '/sync':
                seen, changed=service.sync(owner)
                return prefix+f'Đã đọc {seen} bản ghi; thêm/cập nhật {changed}. Không ghi nhận trùng.'
            if cmd == '/demo':
                if len(args) not in (3,4) or not re.fullmatch(r'[0-9]{1,13}',args[2]):
                    raise InputError('Cú pháp: /demo <mã link> <trạng thái> <hoa hồng VND> [mã đơn]')
                key=service.stage_demo(owner,args[0],args[1],int(args[2]),args[3] if len(args)==4 else None)
                return prefix+f'Đã tạo báo cáo {key}. Dùng /sync để cập nhật đơn.'
            return prefix+'Lệnh không hỗ trợ. Dùng /help.'
        row=service.create_link(owner,text,request_id)
        hint = 'Bấm Đơn mẫu để thử cập nhật đơn cho link này.' if menu else f"Thử: /demo {row['id']} pending 20000 rồi /sync."
        return prefix+f"Mã link: {row['id']}\nMã AFF demo: {row['affiliate']}\nTỷ lệ chia: {row['share_bps']/100:g}%\nChưa có báo giá hoa hồng.\n{hint}"
    except InputError as exc:
        return prefix+str(exc)
