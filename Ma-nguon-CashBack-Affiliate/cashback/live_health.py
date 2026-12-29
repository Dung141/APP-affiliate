"""Persist observed LIVE outcomes. No test links or provider calls in the dashboard."""
import logging
import time
from datetime import datetime

from .product import VIETNAM
from .telegram_api import TelegramError

LABEL = {'link': 'Tạo link', 'sync': 'Đồng bộ đơn', 'key': 'API Key AddLiveTag'}
ISSUES = {
    'expired': 'Phiên Shopee Affiliate đã hết hạn. Cập nhật cookie trên AddLiveTag.',
    'session': 'Kiểm tra tài khoản và phiên Shopee Affiliate trên AddLiveTag.',
    'key': 'AddLiveTag từ chối API Key (401). Kiểm tra khóa và khởi động lại bot.',
    'denied': 'Yêu cầu bị từ chối (403). Kiểm tra quyền truy cập.',
    'network': 'Không kết nối được với AddLiveTag. Kiểm tra mạng.',
    'limit': 'Đã đạt giới hạn yêu cầu. Chờ trước khi thử lại.',
    'account': 'Tài khoản Affiliate không khớp. Bot đã chặn link.',
    'failure': 'Thao tác thất bại. Kiểm tra AddLiveTag và thử lại.',
}


def local_time(ts):
    return datetime.fromtimestamp(ts, VIETNAM).strftime('%H:%M %d/%m/%Y') if ts else 'Chưa có'


def record(db, channel, issue='', request=None):
    """Caller owns the transaction. Only a new provider operation changes health."""
    if issue == 'item':
        return
    if issue and issue not in ISSUES:
        issue = 'failure'
    prior = db.execute('SELECT * FROM live_health WHERE channel=?', (channel,)).fetchone()
    if request and prior and prior['request'] == request and issue:
        return
    failures = 0 if not issue else 1 + (prior['failures'] if prior else 0)
    # A timeout after a 401 is not evidence of a working key.
    key_failed = issue == 'key' or bool(issue and prior and prior['key_failed'])
    alert = ''
    if issue:
        alert = prior['alert'] if prior else ''
        if issue in ('expired', 'account', 'session'):
            # A disabled account may return 404 immediately after cookie_expired.
            if not (alert == 'expired' and issue == 'session'):
                alert = issue
        elif issue != 'key' and not alert and (channel == 'link' or failures >= 2):
            alert = issue
    db.execute('''INSERT OR REPLACE INTO live_health(channel,issue,failures,checked,request,alert,key_failed)
                  VALUES(?,?,?,?,?,?,?)''', (channel, issue, failures, int(time.time()), request, alert, key_failed))


class Health:
    def __init__(self, store, admins):
        self.store = store
        self.db = store.db
        self.admins = admins
        self.retry_at = {}
        self.probe = None

    def outcome(self, channel, issue='', request=None):
        with self.db:
            record(self.db, channel, issue, request)

    def startup(self, error):
        self.probe = error is None
        if error is None:
            with self.db:
                self.db.execute("DELETE FROM live_health WHERE channel='probe'")
        elif error.issue == 'key':
            self.outcome('probe', 'key')

    def dashboard(self, syncing):
        states = {r['channel']: r for r in self.db.execute('SELECT * FROM live_health')}
        counts = self.db.execute('''SELECT (SELECT count(*) FROM live_links) links,
                              (SELECT max(created) FROM live_links) created,
                              (SELECT count(*) FROM live_orders WHERE disputed=0) orders,
                              (SELECT count(*) FROM live_order_notices) notices''').fetchone()
        settings = self.store.settings()
        lines = ['🖥 Trạng thái hệ thống', '🟢 Telegram đang nhận tin nhắn']
        if any(r['key_failed'] for r in states.values()):
            lines.append('🔴 ' + ISSUES['key'])
        if self.probe is not None:
            lines.append('Kiểm tra API báo cáo lúc khởi động · ' + ('Thành công' if self.probe else 'Thất bại'))
        for channel in ('link', 'sync'):
            row = states.get(channel)
            if row and row['issue']:
                lines.append(f"🔴 {LABEL[channel]} · {row['failures']} lần lỗi liên tiếp, gần nhất lúc {local_time(row['checked'])}")
                if row['issue'] != 'key':
                    lines.append(ISSUES[row['issue']])
            elif row:
                lines.append(f"🟢 {LABEL[channel]} · Lần gần nhất thành công")
            else:
                lines.append(f"⚪ {LABEL[channel]} · Chưa có kết quả từ khi bật giám sát")
        if syncing:
            lines.append('🔄 Đang đồng bộ đơn…')
        lines.extend(['', 'Lần gần nhất thành công (giờ Việt Nam)',
                      '🔗 Tạo link · ' + local_time(counts['created']),
                      '📦 Đồng bộ đơn · ' + local_time(settings['last_sync']),
                      f"Tổng số link đã tạo · {counts['links']}",
                      f"Đơn đã ghép, gồm cả đơn hủy · {counts['orders']}",
                      f"Cần đối soát · {settings['unmatched']}",
                      f"Thông báo đơn chờ gửi · {counts['notices']}",
                      '', 'Kết quả dựa trên thao tác đã thực hiện. Bot không kiểm tra hạn cookie trực tiếp.'])
        return '\n'.join(lines)

    def deliver(self, api):
        """Compare current incidents to what each registered admin actually received."""
        active = {}
        for row in self.db.execute("SELECT channel,key_failed,alert FROM live_health"):
            if row['key_failed']:
                active['key'] = 'key'
            if row['alert']:
                active[row['channel']] = row['alert']
        for owner in sorted(self.admins):
            if type(owner) is not int or owner <= 0 or not self.store.registered(owner):
                continue
            if self.retry_at.get(owner, 0) > time.monotonic():
                continue
            sent = dict(self.db.execute('SELECT channel,alert FROM live_health_sent WHERE owner=?', (owner,)))
            if sent == active:
                continue
            changes = [f'🔴 {LABEL[k]} · {ISSUES[v]}' for k, v in active.items() if sent.get(k) != v]
            changes += [f'✅ {LABEL[k]} đã hoạt động trở lại.' for k in sent if k not in active]
            payload = {'chat_id': owner, 'text': '🖥 Thông báo hệ thống (Admin)\n\n' + '\n\n'.join(changes)}
            if active.get('link') in ('expired', 'session'):
                payload['reply_markup'] = {'inline_keyboard': [[
                    {'text': 'Quản lý tài khoản', 'url': 'https://addlivetag.com/affiliate.php'}]]}
            try:
                api.call('sendMessage', payload, timeout=5)
            except TelegramError as exc:
                logging.warning('Chưa gửi được thông báo hệ thống. Mã Telegram %s.', exc.code)
                self.retry_at[owner] = time.monotonic() + max(3600 if exc.code in (400, 403) else 60, exc.retry_after)
                if exc.code == 429:
                    raise
                continue
            self.retry_at.pop(owner, None)
            with self.db:
                self.db.execute('DELETE FROM live_health_sent WHERE owner=?', (owner,))
                self.db.executemany('INSERT INTO live_health_sent VALUES(?,?,?)',
                                    [(owner, k, v) for k, v in active.items()])
