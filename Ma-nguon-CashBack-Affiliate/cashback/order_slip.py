"""Private Telegram order summaries. Only read locally synced LIVE data."""
from dataclasses import dataclass
from datetime import datetime, timezone, timedelta
import re

from . import accounts, settlement
from .core import money
from .telegram_api import TelegramError

VN = timezone(timedelta(hours=7))
SIZE = 6
LABELS = {'all':'Tất cả', 'paid':'Đã ghi có', 'wait':'Chờ hoàn', 'cancel':'Đã hủy', 'hold':'Tạm giữ'}
DETAIL = 'Xem chi tiết phí của 10 đơn gần nhất với /orders_detail'
DELAY = 'Đơn mới có thể mất 24–48 giờ để hiển thị.'


def stamp(ts, fmt='%d/%m/%Y · %H:%M'):
    try:
        return datetime.fromtimestamp(ts, VN).strftime(fmt) if ts else 'Chưa có thời gian'
    except (OSError, ValueError, OverflowError):
        return 'Chưa có thời gian'


@dataclass(frozen=True)
class Item:
    title: str
    info: str
    group: str
    value: int | None

    @property
    def amount(self):
        return money(self.value) if self.value is not None else 'Chờ số liệu'


@dataclass(frozen=True)
class Page:
    items: tuple
    number: int
    pages: int
    group: str
    updated: str

    def count(self, key):
        return sum(i.group == key for i in self.items)

    def total(self, key):
        values = [i.value for i in self.items if i.group == key]
        if values and not any(v is not None for v in values):
            return 'Chờ số liệu'
        return money(sum(v or 0 for v in values)) + (f' · {values.count(None)} đơn chưa rõ' if None in values else '')

    @property
    def scope(self):
        return f'{LABELS[self.group]} · Trang {self.number + 1}/{self.pages}'

    @property
    def empty(self):
        return 'Chưa có đơn hàng nào được ghi nhận.' if self.group == 'all' else 'Chưa có đơn phù hợp.'

    def text(self):
        lines = ['Hoàn Phí · ' + self.scope, 'Cập nhật ' + self.updated,
                 f"Trên trang này · Đã ghi có {self.total('paid')} · Chờ hoàn {self.total('wait')}"]
        for item in self.items:
            lines.extend(['', item.title[:70], item.info, LABELS[item.group] + ' · ' + item.amount])
        if not self.items:
            lines.extend([self.empty, DELAY])
        return '\n'.join(lines + ['', 'Tiền chờ có thể thay đổi.', DETAIL])


def read_page(db, owner, number=0, group='all'):
    # Checkout and both joined detail keys are unique. Never count product lines.
    credits = {r['checkout']: 'paid' if ok else 'hold'
               for r, ok in settlement.entries(db, owner)}
    rows = db.execute("""
        SELECT o.checkout, o.status, o.share, o.net, p.name, d.order_sn, d.purchased, d.recorded
        FROM live_orders o JOIN live_links l USING(tag)
        LEFT JOIN live_previews p USING(tag) LEFT JOIN live_order_details d USING(checkout)
        WHERE l.owner=? AND o.disputed=0
        ORDER BY coalesce(d.purchased,d.recorded) DESC, o.rowid DESC
    """, (owner,))
    items = []
    for row in rows:
        key = row['checkout']
        state = credits.get(key, 'cancel' if row['status'] == 'cancelled' else 'wait')
        if group != 'all' and state != group:
            continue
        value = row['share'] if row['net'] is not None else None
        if row['status'] == 'cancelled':
            value = 0
        ref = row['order_sn'] or key
        label = 'Đơn' if row['order_sn'] else 'Checkout'
        suffix = ref[-min(6, len(ref)//2):] if len(ref) > 1 else ''
        when = stamp(row['purchased'] or row['recorded'], '%d/%m/%y · %H:%M')
        if not row['purchased'] and row['recorded']:
            when = 'Ghi nhận ' + when
        title = ' '.join((row['name'] or '').split()) or 'Đơn Shopee'
        items.append(Item(title[:256], f'{label} •••{suffix}  ·  {when}', state, value))
    pages = max(1, (len(items)+SIZE-1)//SIZE)
    number = max(0, min(number, pages-1))
    sync = db.execute('SELECT last_sync FROM live_settings WHERE singleton=1').fetchone()[0]
    return Page(tuple(items[number*SIZE:(number+1)*SIZE]), number, pages, group,
                stamp(sync) if sync else 'Chưa có báo cáo')


def keyboard(owner, page, filters=False):
    def button(label, index, key=page.group, mode='show'):
        return {'text': label, 'callback_data': f'slip:{owner}:{index}:{key}:{mode}'}
    n = page.number
    if filters:
        options = [button(label, 0, key) for key, label in LABELS.items()]
        return {'inline_keyboard': [options[:2], options[2:4], [options[4], button('Quay lại', n)]]}
    nav = []
    if n:
        nav.append(button('‹ Trước', n-1))
    if n+1 < page.pages:
        nav.append(button('Sau ›', n+1))
    return {'inline_keyboard': ([nav] if nav else []) + [
        [button('Lọc · ' + LABELS[page.group], n, mode='filter'), button('↻ Cập nhật', n)],
        [{'text':'📋 Chi tiết đơn', 'callback_data':'nav:details'},
         {'text':'💰 Ví của tôi', 'callback_data':'nav:wallet'}],
        [{'text':'🔗 Tạo link', 'callback_data':'nav:link'},
         {'text':'🏠 Menu', 'callback_data':'link:menu'}]]}


def send(api, store, owner, name, number=0, group='all'):
    page = read_page(store.db, owner, number, group)
    markup = keyboard(owner, page)
    try:
        from .slip_image import render
        png = render(page, name)
    except Exception:
        # An optional renderer or a font may be missing. Never log customer data.
        png = None
    if accounts.locked(store.db, owner):
        return api.call('sendMessage', {'chat_id':owner, 'text':accounts.LOCKED})
    if png:
        try:
            return api.send_png(owner, png, page.scope + '\n' + DETAIL,
                                reply_markup=markup, protect_content=False)
        except TelegramError as exc:
            if exc.code != 400:
                raise
    return api.call('sendMessage', {'chat_id':owner, 'text':page.text(),
                                    'protect_content':True, 'reply_markup':markup})


def callback(api, store, query):
    actor = query.get('from') or {}
    owner = actor.get('id')
    msg = query.get('message') or {}
    chat = msg.get('chat') or {}
    match = re.fullmatch(r'slip:([0-9]{1,20}):([0-9]{1,9}):([a-z]+):(show|filter)', query['data'])
    answer = {'callback_query_id':query.get('id')}
    if (not match or type(owner) is not int or str(owner) != match[1]
            or chat.get('type') != 'private' or chat.get('id') != owner
            or type(msg.get('message_id')) is not int or match[3] not in LABELS
            or not store.registered(owner) or accounts.locked(store.db, owner)):
        return api.call('answerCallbackQuery', dict(answer, text='Phiếu không hợp lệ.', show_alert=True))
    api.call('answerCallbackQuery', answer)
    number, group = int(match[2]), match[3]
    if match[4] == 'filter':
        page = read_page(store.db, owner, number, group)
        return api.call('editMessageReplyMarkup', {'chat_id':owner, 'message_id':msg['message_id'],
                                                  'reply_markup':keyboard(owner, page, True)})
    return send(api, store, owner, actor.get('first_name'), number, group)
