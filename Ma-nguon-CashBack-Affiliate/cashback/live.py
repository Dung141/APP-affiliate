"""Telegram private chats for AddLiveTag. Manual LIVE withdrawals via local admin."""
import logging
import sqlite3
import os
import re
import sys
import time
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from getpass import getpass

from .addlivetag import AddLiveTag, EndpointUnavailable, ProviderError, STATES
from .bot import send_reply
from .core import InputError, money
from .order_fees import calculate
from .product import estimated_commission
from .trial_wallet import TrialWallet
from . import trial_ui, order_support, settlement, settlement_ui, android_wallet, ledger_ui
from .live_rates import RateControl, parse_percent, percent
from .live_health import Health
from . import payout_telegram, accounts, admin_auth, live_notices, live_stats, order_slip
from .live_store import LiveStore
from .pairing import PairStore
from .pair_telegram import PairTelegram
from .telegram_api import TelegramError

AFFILIATE_ID = '17396480480'
CUSTOMER_ROWS = (
    (('🔗 Tạo link Shopee', '/link'), ('🕘 Link đã tạo', '/history')),
    (('📦 Đơn của tôi', '/orders'), ('💰 Ví của tôi', '/balance')),
    (('🔔 Thông báo', '/notify'), ('📖 Hướng dẫn', '/help')),
    (('🏠 Menu', '/menu'),),
)
ADMIN_ROW = (('📊 Thống kê', '/stats'), ('🔄 Đồng bộ đơn', '/sync'))
RATE_BUTTON = '⚙️ Tỷ lệ hoàn'
STATUS_BUTTON = '🖥 Trạng thái hệ thống'
COMMANDS = dict(button for row in (*CUSTOMER_ROWS, ADMIN_ROW) for button in row)
COMMANDS[settlement_ui.BUTTON] = '/settle'
COMMANDS[ledger_ui.BUTTON] = '/ledger'
COMMANDS[trial_ui.BUTTON] = '/testwallet'
COMMANDS[admin_auth.BUTTON] = '/admin'
COMMANDS[RATE_BUTTON] = '/rate'
COMMANDS[STATUS_BUTTON] = '/status'
COMMANDS.update({'💰 Hoàn dự kiến': '/balance', '💸 Rút tiền': '/rut',
                 '🏦 Ngân hàng': '/nganhang', '📱 Liên kết App': '/pair'})
COMMANDS.update({'🔗 Tạo link': '/link', '📂 Link đã tạo': '/history',
                 '🛍 Đơn của tôi': '/orders', '📊 Tiền hoàn dự kiến': '/balance'})
LINK_PROMPT = ('🔗 Tạo link mua hàng\n\n'
               '1. Mở sản phẩm trên Shopee, chọn Chia sẻ → Sao chép liên kết.\n'
               '2. Dán link vào đây. Mỗi tin nhắn chỉ gửi một link.\n'
               '3. Bấm 🛍 Mở Shopee trong tin nhắn bot gửi lại để đặt hàng.')
ORDER_DELAY = 'Nếu bạn vừa đặt hàng, đơn có thể mất 24–48 giờ để hiển thị.'


def welcome(bps):
    benefit = (f'🎁 Khi có đơn, phần của bạn là {percent(bps)} hoa hồng sau phí MCN, trước các khoản tạm trừ.'
               if bps else 'Tỷ lệ hoàn cho link mới là 0%. Hiện chưa áp dụng hoàn tiền.')
    return ('🛍 Hoàn phí Đại Ca Kỳ\n\n'
            f'{benefit}\n'
            'Link cũ giữ nguyên tỷ lệ lúc tạo. Khi có đơn, trừ 2% phí dịch vụ rồi tạm trừ 10% trên phần còn lại.\n\n'
            'Gửi một link sản phẩm Shopee vào đây, rồi bấm 🛍 Mở Shopee để mua hàng.\n\n'
            '🕘 Link đã tạo · Mở lại 10 link gần nhất\n'
            '📦 Đơn của tôi · Theo dõi từng đơn hàng\n'
            '💰 Ví của tôi · Xem tiền hoàn và số dư\n'
            '🔔 Thông báo đơn hàng · /notify\n\n'
            'Hoa hồng ước tính khi tạo link là toàn bộ hoa hồng sản phẩm. Xem tiền hoàn của bạn trong Đơn của tôi.')


def command_for(text):
    if text in COMMANDS:
        return COMMANDS[text]
    return text.split(maxsplit=1)[0].split('@', 1)[0].lower() if text else ''


LINK_MENU = 'link:menu'


NAV = {'link':'/link', 'orders':'/orders', 'details':'/orders_detail', 'wallet':'/balance',
       'help':'/help', 'on':'/notify on', 'off':'/notify off', 'unpair':'/unpair',
       'withdraw':'/rut', 'bank':'/nganhang', 'history':'/withdrawals'}


def nav(label, key):
    return {'text': label, 'callback_data': 'nav:' + key}


def link_actions(short):
    return {'inline_keyboard': [
        [{'text': '🛍 Mở Shopee', 'url': short},
         {'text': '📋 Sao chép link', 'copy_text': {'text': short}}],
        [nav('🔗 Tạo link khác', 'link'), nav('📦 Đơn của tôi', 'orders')],
        [nav('📖 Hướng dẫn', 'help'), {'text': '🏠 Menu', 'callback_data': LINK_MENU}],
    ]}


GUIDE = ('⚠️ Lưu ý để được hoàn tiền\n'
         '🛒 Xóa sản phẩm đã có sẵn trong giỏ hàng trước khi tạo link.\n'
         '🔗 Mở link bot gửi và thêm lại sản phẩm vào giỏ hàng hoặc mua ngay.\n'
         '🎬 Hạn chế bấm vào sản phẩm trên Shopee Video hoặc Livestream trong 7 ngày trước khi mua.\n'
         '🚫 Không bấm link tiếp thị của người khác trước khi đặt hàng.\n'
         '✅ Nên đặt hàng ngay sau khi mở link bot gửi.\n\n'
         'Shopee quyết định việc ghi nhận hoa hồng. Mốc 7 ngày là khuyến nghị.')


def purchase_guide(short):
    return f'🔗 Link mua hàng\n{short}\n\n{GUIDE}'


def product_rate(product, estimated):
    if not product.price or estimated is None:
        return 'chưa có số liệu'
    xtra, base = product.xtra_bps, product.shopee_bps
    if xtra is not None and base is not None and (xtra + base) * product.price == estimated * 10000:
        return f'{percent(xtra)} Xtra + {percent(base)} Sản phẩm = {percent(xtra + base)}'
    bps, remainder = divmod(estimated * 10000, product.price)
    if remainder:
        return '<0,01%' if not bps else '≈ ' + percent(bps + int(2 * remainder >= product.price))
    return percent(bps)


def amount(value):
    return 'chưa có số liệu' if value is None else money(value)


@dataclass(frozen=True)
class AdminPanel:
    text: str
    markup: dict
    trial_qr: tuple[int, str] | None = None

    @classmethod
    def build(cls, draft):
        def button(label, action):
            return {'text': label, 'callback_data': f'rate:{draft.token}:{action}'}

        current = percent(draft.previous)
        if draft.proposed is None:
            text = (f'⚙️ Tỷ lệ hoàn cho khách\nHiện tại: {current} hoa hồng.\n\n'
                    'Chọn một mức bên dưới hoặc nhập tỷ lệ khác, ví dụ 82,5.\n'
                    'Tỷ lệ chỉ đổi sau khi xác nhận và chỉ áp dụng cho link mới.')
            rows = [[button(f'{n}%', str(n)) for n in (70, 80, 90, 100)],
                    [button('Đóng', 'cancel')]]
        else:
            estimate = calculate(10000, draft.proposed)
            share = estimate.before_fee
            text = (f'Xác nhận tỷ lệ hoàn\n{current} → {percent(draft.proposed)}\n\n'
                    f'Ví dụ với 10.000 đ hoa hồng\nTrước phí {money(share)}\n'
                    f'Khách dự kiến nhận {money(estimate.final)} sau các khoản tạm trừ.\n'
                    f'Bạn giữ lại {money(10000-share)} trước thuế và chi phí khác.\n\n'
                    'Link đã tạo giữ nguyên tỷ lệ. Xác nhận trong 10 phút.')
            rows = [[button('✅ Xác nhận ' + percent(draft.proposed), 'confirm'),
                     button('Hủy', 'cancel')]]
        return cls(text, {'inline_keyboard': rows})


@dataclass(frozen=True)
class ProductCard:
    caption: str
    photo: str | None
    short: str

    @classmethod
    def build(cls, short, preview):
        product, estimated, _, bps = preview
        warning = '' if bps else '\n⚠️ Tỷ lệ hoàn 0% nên bạn sẽ không nhận tiền hoàn.'
        note = 'Xem tiền hoàn của bạn trong Đơn của tôi.\n'
        details = (
            f'💰 Giá tham khảo: {amount(product.price)}\n'
            f'📊 Tỷ lệ hoa hồng: {product_rate(product, estimated)}\n'
            f'💸 Hoa hồng ước tính: {amount(estimated)}{warning}\n'
            f'{note}\n'
            f'{purchase_guide(short)}'
        )
        name = product.name
        if product.image:
            # Reserve the entire link, guide and amounts within the photo caption budget.
            remaining = 2048 - len(f'🛍 \n\n{details}'.encode('utf-16-le'))
            encoded = name.encode('utf-16-le')
            if len(encoded) > remaining:
                details = details.replace(note, '', 1)
                remaining += len(note.encode('utf-16-le'))
            if len(encoded) > remaining:
                name = encoded[:max(0, remaining - 2)].decode('utf-16-le', errors='ignore').rstrip() + '…'
        caption = f'🛍 {name}\n\n{details}'
        return cls(caption, product.image, short)

    def send(self, api, owner, menu):
        actions = link_actions(self.short)
        entities = []
        marker = '💸 Hoa hồng ước tính: '
        if marker in self.caption:
            prefix, _, tail = self.caption.rpartition(marker)
            entities.append(dict(type='bold', offset=len((prefix + marker).encode('utf-16-le')) // 2,
                                 length=len(tail.splitlines()[0].encode('utf-16-le')) // 2))
        if self.photo:
            try:
                api.call('sendPhoto', {'chat_id': owner, 'photo': self.photo, 'caption': self.caption, 'caption_entities': entities,
                                       'reply_markup': actions})
                return
            except TelegramError as exc:
                if exc.code != 400:
                    raise
                logging.info('Telegram từ chối ảnh. Gửi nội dung bằng văn bản.')
        try:
            api.call('sendMessage', dict(chat_id=owner, text=self.caption, entities=entities,
                                         reply_markup=actions, link_preview_options={'is_disabled':True}))
        except TelegramError as exc:
            if exc.code != 400:
                raise
            send_reply(api, owner, self.caption, menu, show_role=False)


class LiveUI:
    def __init__(self, store, admins, *, previews=True, pairing=None):
        self.store = store
        self.pair_store = pairing
        self.payout_drafts = {}
        self.bank_drafts = {}
        self.trial = TrialWallet(pairing, admins) if pairing else None
        self.pairing = PairTelegram(pairing, store.registered) if pairing else None
        self.admins = admins
        self.rates = RateControl(store, admins)
        self.settlements = settlement.Settlements(store, admins)
        self.health = Health(store, admins)
        self._admin_delivery = None
        self.previews = previews
        self.job = None
        self.stats = None
        self.next_sync = 0
        self.error = None

    def menu(self, owner):
        if not self.store.registered(owner):
            return {'remove_keyboard': True}
        rows = [[label for label, _ in row] for row in CUSTOMER_ROWS]
        if self.pair_store:
            rows.insert(2, ['💸 Rút tiền', '🏦 Ngân hàng'])
            rows[3:] = [['🔔 Thông báo', '📱 Liên kết App'], ['📖 Hướng dẫn', '🏠 Menu']]
        if owner in self.admins:
            ready = bool(self.store.settings()['account'])
            rows.append([label for label, cmd in ADMIN_ROW if cmd != '/sync' or ready])
            rows.append([RATE_BUTTON, STATUS_BUTTON])
            rows.append([settlement_ui.BUTTON, ledger_ui.BUTTON])
            if self.trial:
                rows.append([trial_ui.BUTTON, admin_auth.BUTTON])
        return {'keyboard': rows, 'resize_keyboard': True, 'is_persistent': True,
                'input_field_placeholder': 'Dán link Shopee hoặc chọn chức năng'}

    def history(self, owner):
        rows = self.store.recent_links(owner)
        if not rows:
            return '🕘 Link đã tạo\nChưa có link nào. Gửi một link sản phẩm Shopee vào đây để bắt đầu.'
        lines = ['🕘 Link đã tạo\nKhi sẵn sàng mua, mở lại link dưới đúng sản phẩm rồi đặt hàng từ trang vừa mở.']
        for row in rows:
            local = datetime.fromtimestamp(row['created'], timezone(timedelta(hours=7)))
            title = row['name'] or 'Link Shopee'
            estimate = estimated_commission(row['price'], row['commission'])
            lines.append(f"{local:%d/%m · %H:%M}  {title[:70]}\nHoa hồng ước tính: {amount(estimate)}\n"
                         f"Tỷ lệ khi có đơn: {percent(row['bps'])} · {row['short']}")
        return '\n\n'.join(lines)

    def deliver_notices(self, api):
        """One page per polling iteration to avoid blocking Telegram on long reports."""
        delay = self.sync_step()
        self.health.deliver(api)
        if payout_telegram.deliver(self.store.db,api):
            return 1
        if self.trial and trial_ui.deliver_one(self.trial, self.store, api, AdminPanel):
            return 1
        if self.job is None and not self.error and live_notices.deliver_one(self.store.db, api):
            return 1
        return min(delay, self.stats_step())

    def stats_step(self):
        """Admin totals come last: they never hold back an order sync or a customer message."""
        now = time.monotonic()
        if self.stats is None or self.job is not None or now >= self.next_sync:
            return 25
        try:
            delay = self.stats.step(now)
        except Exception as exc:
            logging.warning('Admin totals: %s. Sẽ thử lại sau lần đồng bộ tiếp theo.', type(exc).__name__)
            delay = None
        if delay is None:
            self.stats = None
            return 25
        return delay

    def new_stats(self):
        try:
            return live_stats.Refresh(self.store)
        except Exception as exc:
            logging.warning('Admin totals: %s. Sẽ thử lại sau lần đồng bộ tiếp theo.', type(exc).__name__)

    def sync_step(self):
        if not self.store.settings()['account']:
            return 25
        now = time.monotonic()
        if now < self.next_sync:
            return max(1, min(25, int(self.next_sync - now)))
        if self.job is None:
            if self.stats is not None and self.stats.busy(now):
                return 1
            self.stats = None
            # The totals use the same endpoint, so a sync starts only after a cooldown they ran into.
            # A sync that has started is never held here: its last step only saves what it has.
            pause = self.store.provider.report_pause()
            if isinstance(pause, (int, float)) and pause > 0:
                return max(1, min(25, int(pause)))
            self.job = self.store.sync_reports()
        try:
            next(self.job)
            self.next_sync = time.monotonic() + 2
            return 2
        except StopIteration:
            self.error = None
            self.next_sync = time.monotonic() + 3600
            self.stats = self.new_stats()
        except ProviderError as exc:
            self.error = str(exc)
            self.health.outcome('sync', exc.issue)
            logging.warning('AddLiveTag: %s', exc)
            self.next_sync = time.monotonic() + max(300, exc.retry)
        except Exception:
            self.job = None
            raise
        self.job = None
        return 25

    def stamp(self, *, customer=False):
        last = self.store.settings()['last_sync']
        if customer and not last:
            return 'Chưa cập nhật được đơn hàng. Bạn vui lòng xem lại sau.' if self.error else ''
        if not last:
            result = 'Chưa có lần đồng bộ thành công.'
        else:
            local = datetime.fromtimestamp(last, timezone(timedelta(hours=7)))
            result = f'Cập nhật lúc {local:%H:%M %d/%m/%Y} (giờ Việt Nam).'
        if self.error:
            result += ' Chưa lấy được dữ liệu mới nhất.' if customer else ' Đồng bộ lỗi, số liệu có thể cũ.'
        return result

    def customer_balance(self, totals, owner):
        lines = ['💰 Ví của tôi · Hoàn dự kiến']
        if not totals['n']:
            lines.extend(['Chưa có đơn nào được tính tiền hoàn.', ORDER_DELAY])
        else:
            counted = totals['n'] - totals['missing']
            if counted:
                lines.append(f"Tổng dự kiến từ {counted} đơn: {amount(totals['share'])}")
            else:
                lines.append('Tiền hoàn dự kiến: chưa có số liệu.')
            if totals['missing']:
                lines.append(f"Còn {totals['missing']} đơn đang chờ thông tin hoa hồng.")
            lines.append('Tổng tiền sẽ được cập nhật khi Shopee xác nhận hoa hồng. Đơn đã hủy không được tính.')
        funds = settlement.wallet(self.store.db, owner)
        if funds is not None:
            split = android_wallet.breakdown(self.store.db, owner)
            lines.append(f"Chờ duyệt · {amount(split['pending_vnd'])}\n"
                         f"Đã duyệt, chờ đối soát · {amount(split['approved_vnd'] - funds.get('credited_vnd', funds['available_vnd']))}\n"
                         f"Khả dụng trong Ví · {amount(funds['available_vnd'])}\n"
                         f"Giữ để rút · {amount(funds.get('reserved_vnd',0))} · Đã chi · {amount(funds.get('paid_vnd',0))}")
            if funds.get('bonus_vnd'):
                lines.append(f"🏆 Thưởng xếp hạng đã cộng · {amount(funds['bonus_vnd'])}")
            if funds['review_orders']:
                lines.append(f"Cần kiểm tra lại {funds['review_orders']} đơn. Tạm loại khỏi số dư khả dụng.")
        lines.append(self.stamp(customer=True))
        lines.append('Xem từng đơn ở 📦 Đơn của tôi.')
        return '\n\n'.join(filter(None, lines))

    def report(self, owner):
        totals = self.store.totals(owner)
        if owner is not None:
            return self.customer_balance(totals, owner)
        lines = ['📊 Thống kê toàn bot', self.stamp(),
                 'Tỷ lệ cho link mới: ' + percent(self.store.current_rate()[1]),
                 f"Lượt đặt hàng chưa hủy: {totals['n']}"]
        if totals['n'] > totals['missing']:
            lines.extend(['', 'Ước tính theo tỷ lệ của từng link',
                          'Hoa hồng sau phí MCN: ' + amount(totals['net']),
                          'Hoàn cho khách: ' + amount(totals['share']),
                          'Phí dịch vụ: ' + amount(totals['service']),
                          'Tạm trừ VAT + TNCN: ' + amount(totals['withholding']),
                          'Bạn giữ lại: ' + amount(totals['retained']),
                          'Phần giữ lại chưa cộng phí dịch vụ. Khoản tạm trừ được theo dõi riêng.'])
        lines.append(f"Chưa ghép hoặc cần đối soát: {self.store.settings()['unmatched']}")
        if self.error:
            lines.append(self.error)
        if not totals['n']:
            lines.append('Chưa có đơn để tính tiền hoàn.')
        if totals['missing']:
            lines.append(f"Chưa tính {totals['missing']} lượt đặt hàng thiếu hoa hồng.")
        lines.append('Tổng này chỉ tính đơn đã ghi nhận và có thể thay đổi khi đối soát.')
        return '\n'.join(lines)

    def rate_panel(self, owner, value=''):
        try:
            self.rates.authorize(owner)
            proposed = parse_percent(value) if value else None
            return AdminPanel.build(self.rates.begin(owner, proposed))
        except InputError as exc:
            return str(exc)

    def rate_receipt(self, row):
        before, after = percent(row['previous_bps']), percent(row['new_bps'])
        saved = datetime.fromtimestamp(row['changed_at'], timezone(timedelta(hours=7)))
        current = percent(self.store.current_rate()[1])
        return (f'✅ Đã lưu tỷ lệ hoàn {after} (Admin)\n{before} → {after} lúc {saved:%H:%M:%S %d/%m/%Y}\n'
                f'Tỷ lệ hiện tại cho link mới: {current}\nLink đã tạo giữ nguyên tỷ lệ.')

    def rate_action(self, owner, token, action):
        # A second click, including Cancel, must never reverse a committed change.
        receipt = self.rates.receipt(owner, token)
        if receipt:
            return self.rate_receipt(receipt)
        draft = self.rates.active(owner, token)
        if action == 'cancel':
            self.rates.cancel(owner, token)
            return ('Đã hủy thay đổi (Admin)\nTỷ lệ cho link mới vẫn là '
                    + percent(self.store.current_rate()[1]) + '.')
        if action == 'confirm':
            saved = self.rates.confirm(owner, token)
            if saved.previous == saved.proposed:
                return f'✅ Giữ nguyên tỷ lệ hoàn {percent(saved.previous)} (Admin)'
            return self.rate_receipt(self.rates.receipt(owner, token))
        if draft.proposed is not None:
            raise InputError('Nút không hợp lệ.')
        return self.rate_panel(owner, action)

    def show_admin_result(self, api, owner, message_id, response):
        panel = isinstance(response, AdminPanel)
        text = response.text if panel else response
        markup = response.markup if panel else {'inline_keyboard': []}
        if message_id:
            try:
                edited = text.replace('\n', ' (Admin)\n', 1) if panel else text
                api.call('editMessageText', {'chat_id': owner, 'message_id': message_id,
                                            'text': edited, 'reply_markup': markup})
                return
            except TelegramError as exc:
                if exc.code != 400:
                    raise
                if exc.not_modified:
                    return
                # The old message may be too old, deleted or otherwise uneditable.
                try:
                    api.call('editMessageReplyMarkup', {'chat_id': owner, 'message_id': message_id,
                                                        'reply_markup': {'inline_keyboard': []}})
                except TelegramError as cleanup:
                    if cleanup.code == 429:
                        raise
        if panel:
            send_reply(api, owner, text, markup, admin=True)
        else:
            api.call('sendMessage', {'chat_id': owner, 'text': text, 'reply_markup': self.menu(owner)})

    def admin_callback(self, api, callback):
        owner = (callback.get('from') or {}).get('id')
        message = callback.get('message') or {}
        chat = message.get('chat') or {}
        message_id = message.get('message_id')
        data = callback.get('data')
        is_settlement = isinstance(data, str) and data.startswith('settle:')
        is_ledger = isinstance(data, str) and data.startswith('ledger:')
        is_trial = isinstance(data, str) and data.startswith('trial:')
        pattern = (trial_ui.PATTERN if is_trial
                   else r'ledger:(overview|(?:history|held|user:[1-9][0-9]{0,18}):[1-9][0-9]{0,6})' if is_ledger
                   else r'settle:([a-f0-9]{24}):(confirm|cancel)' if is_settlement
                   else r'rate:([a-f0-9]{20}):(70|80|90|100|confirm|cancel)')
        match = re.fullmatch(pattern, data) if isinstance(data, str) else None
        answer = {'callback_query_id': callback['id']}
        response = None
        try:
            if not match:
                raise InputError('Nút cũ đã hết hiệu lực. Dùng /start.')
            if chat.get('type') != 'private' or chat.get('id') != owner:
                raise InputError('Chỉ dùng trong chat riêng.')
            self.rates.authorize(owner)
            key = (owner, message_id, callback['id'], data)
            # Polling retries one update at a time. Retry the edit, never the mutation.
            if is_trial:
                response = trial_ui.view(self.trial, owner, AdminPanel, callback=match.group(1))
                if data.endswith((':askdecline', ':askpaid')):
                    # The QR sits below the original message. Keep the decision visible.
                    message_id = None
                    answer['text'] = 'Xem tin xác nhận mới ở cuối cuộc trò chuyện.'
            elif is_ledger:
                target = match.group(1)
                text = '/ledger' if target == 'overview' else '/ledger ' + target.replace(':', ' ')
                response = ledger_ui.view(self.settlements, owner, text, self.job is not None, AdminPanel)
            elif is_settlement:
                token, action = match.groups()
                if action == 'confirm' and self.job is not None and not self.store.db.execute(
                        "SELECT 1 FROM live_settlements WHERE token=? AND actor=?", (token, owner)).fetchone():
                    raise InputError('Đang đồng bộ đơn hàng. Đợi đồng bộ xong rồi bấm lại.')
                batch = self.settlements.finish(owner, token, action == 'confirm')
                response = (settlement_ui.receipt(self.store.db, batch) if batch else
                            'Đã hủy đối soát. Chưa ghi có.')
            elif self._admin_delivery and self._admin_delivery[0] == key:
                response = self._admin_delivery[1]
            else:
                response = self.rate_action(owner, *match.groups())
                self._admin_delivery = (key, response)
            if isinstance(response, str):
                answer['text'] = response.splitlines()[0].removesuffix(' (Admin)')
        except InputError as exc:
            answer['text'] = str(exc)
            if is_trial:
                answer['show_alert'] = True
        try:
            api.call('answerCallbackQuery', answer, timeout=3)
        except TelegramError as exc:
            # An expired or lost toast must not suppress the durable result.
            if exc.code == 429:
                raise
            if exc.code != 400:
                logging.warning('Telegram chưa xác nhận thao tác. Mã %s.', exc.code)
        if response is not None:
            if is_trial and isinstance(response, AdminPanel) and response.trial_qr:
                response = trial_ui.send_qr(self.trial, owner, api, response, AdminPanel)
            self.show_admin_result(api, owner, message_id, response)
            self._admin_delivery = None

    def reply(self, owner, text, update_id, *, with_card=False):
        if accounts.locked(self.store.db, owner):
            return accounts.LOCKED
        command = command_for(text)
        if command == '/start':
            self.store.register(owner)
        if not self.store.registered(owner):
            return 'Bấm /start để bắt đầu.'
        if command == '/admin':
            if owner not in self.admins or not self.pair_store:
                return 'Chỉ quản trị viên được mở trang quản trị.'
            try:
                code = admin_auth.issue(self.pair_store, owner, self.admins)
            except (OSError, ValueError, sqlite3.Error):
                return 'Không tạo được mã đăng nhập. Kiểm tra thư mục dữ liệu rồi thử lại.'
            return (f'🌐 Quản trị CashBack Affiliate\nMở run-admin.cmd trên máy chạy bot, vào {admin_auth.ORIGIN}\n'
                    f'Mã đăng nhập dùng một lần trong 5 phút\n{code}\nKhông chia sẻ mã này với người khác.')
        if command == '/testwallet':
            try:
                panel = trial_ui.view(self.trial, owner, AdminPanel, text=text)
                return panel if with_card else panel.text
            except InputError as exc:
                return str(exc)
        if command == '/ledger':
            try:
                return ledger_ui.view(self.settlements, owner, text, self.job is not None,
                                      AdminPanel if with_card else None)
            except InputError as exc:
                return str(exc)
        if command == '/settle':
            try:
                return settlement_ui.command(self.settlements, owner, text, AdminPanel)
            except InputError as exc:
                return str(exc)
        if command in ('/tickets', '/ticket'):
            return order_support.admin(self.pair_store, self.admins, owner, text)
        if command == '/rate':
            parts = text.split(maxsplit=1)
            value = parts[1] if text != RATE_BUTTON and len(parts) == 2 else ''
            return self.rate_panel(owner, value)
        draft = self.rates.pending.get(owner)
        if draft and draft.proposed is None and re.fullmatch(r'[0-9.,%+\s-]+', text):
            try:
                self.rates.active(owner, draft.token)
            except InputError as exc:
                return str(exc)
            return self.rate_panel(owner, text)
        if draft:
            self.rates.pending.pop(owner)
        if command in ('/start', '/help', '/menu'):
            hint = '\n\n' + GUIDE if command == '/help' else ''
            funds = settlement.wallet(self.store.db, owner)
            if funds is not None and command != '/help':
                split = android_wallet.breakdown(self.store.db, owner)
                pending = split['pending_vnd'] + split['approved_vnd'] - funds.get('credited_vnd', funds['available_vnd'])
                hint = (f"\n\n💳 Ví của tôi\n🟢 Khả dụng: {money(funds['available_vnd'])}"
                        f"\n🟡 Chờ duyệt và đối soát: {money(pending)}"
                        f"\n🎁 Đã cộng ví: {money(funds.get('credited_vnd', funds['available_vnd']))}")
                if funds.get('bonus_vnd'):
                    hint += f"\n🏆 Thưởng xếp hạng: {money(funds['bonus_vnd'])}"
            return welcome(accounts.effective(self.store.db, owner, self.store.current_rate()[1])) + hint
        if command == '/link' and (text in COMMANDS or len(text.split(maxsplit=1)) == 1):
            return LINK_PROMPT + '\n\nKhi có đơn, tỷ lệ chia cho bạn là ' + percent(accounts.effective(self.store.db, owner, self.store.current_rate()[1])) + ' hoa hồng sau phí MCN.'
        if command in ('/sync', '/stats', '/status'):
            if owner not in self.admins:
                return 'Lệnh dành cho quản trị viên.'
            if command == '/status':
                return self.health.dashboard(self.job is not None)
            if command == '/stats':
                return self.report(None)
            if not self.store.settings()['account']:
                return 'Tạo link đầu tiên để xác minh tài khoản trước khi đồng bộ.'
            if self.job is not None:
                return 'Đang đồng bộ đơn. Chọn Thống kê để xem lần cập nhật gần nhất.'
            self.next_sync = 0
            return 'Đã lên lịch đồng bộ. Chọn Thống kê để xem thời điểm cập nhật.'
        if command == '/notify':
            return live_notices.preference(self.store.db, owner, text)
        if command == '/history':
            return self.history(owner)
        if command in ('/orders', '/orders_detail'):
            rows = self.store.orders(owner)
            credits = settlement.states(self.store.db, owner, [r['checkout'] for r in rows])
            lines = ['📦 Đơn của tôi', self.stamp(customer=True)]
            for row in rows:
                title = (row['name'] or 'Đơn Shopee')[:60]
                detail = f"Hoàn dự kiến: {amount(row['share'])}"
                if row['status'] == 'cancelled':
                    detail = 'Đơn này không được tính tiền hoàn.'
                elif row['share'] is None:
                    detail = 'Đang chờ thông tin hoa hồng để tính tiền hoàn.'
                elif row['before_fee'] is not None:
                    detail += (f"\nTỷ lệ {percent(row['bps'])} · Trước phí {amount(row['before_fee'])} · Phí {amount(row['service'])}"
                               f" · Tạm trừ {amount(row['withholding'])}")
                if row['checkout'] in credits:
                    detail += ('\nVí · Đã đối soát' if credits[row['checkout']] == 'available'
                               else '\nVí · Tạm giữ để kiểm tra lại')
                if row['commission_status']:
                    detail += f"\nHoa hồng: {row['commission_status']}"
                for field, title_date in (('purchased', 'Đặt'), ('recorded', 'Ghi nhận')):
                    if row[field]:
                        date = datetime.fromtimestamp(row[field], timezone(timedelta(hours=7)))
                        detail += f"\n{title_date} {date:%d/%m · %H:%M}"
                ref = live_notices.reference(row['checkout'])
                lines.append(f"{ref} · {title}\nTrạng thái đơn: {STATES[row['status']]}\n{detail}\n{row['short']}")
            if not rows:
                lines.extend(['Chưa có đơn hàng nào được ghi nhận.', ORDER_DELAY,
                              'Khi mua hàng, hãy mở đúng link bot gửi cho bạn.'])
            return '\n\n'.join(filter(None, lines))
        if command == '/balance':
            return self.report(owner)
        if command.startswith('/') and command != '/link':
            return 'Bạn hãy gửi một link sản phẩm Shopee hoặc chọn một nút bên dưới.'
        try:
            short = self.store.create_link(owner, text, f'tg:{update_id}')
        except InputError as exc:
            return str(exc)
        except ProviderError as exc:
            self.health.outcome('link', exc.issue, f'tg:{update_id}')
            logging.warning('AddLiveTag: %s', exc)
            if owner in self.admins:
                return str(exc)
            return 'Chưa tạo được link. Kiểm tra link sản phẩm hoặc thử lại sau.'
        if with_card and self.previews:
            try:
                preview = self.store.preview(owner, f'tg:{update_id}', text)
                if preview:
                    return ProductCard.build(short, preview)
                logging.info('Không có thông tin sản phẩm đủ tin cậy. Đã giữ link gốc của bot.')
            except (ProviderError, InputError) as exc:
                logging.warning('Không lấy được thông tin sản phẩm. %s', exc)
        caption = purchase_guide(short)
        if self.previews and with_card:
            caption = 'Hoa hồng ước tính: chưa có số liệu.\n\n' + caption
        return ProductCard(caption, None, short) if with_card else caption

    def link_menu_callback(self, api, callback, update_id):
        owner = (callback.get('from') or {}).get('id')
        chat = (callback.get('message') or {}).get('chat') or {}
        answer = {'callback_query_id': callback['id']}
        private = chat.get('type') == 'private' and type(owner) is int and chat.get('id') == owner
        if not private:
            answer['text'] = 'Hãy mở menu trong chat riêng với bot.'
        try:
            api.call('answerCallbackQuery', answer, timeout=3)
        except TelegramError as exc:
            if exc.code != 400:
                raise
        if private:
            self.bank_drafts.pop(owner, None)
            response = self.reply(owner, '/menu', update_id)
            send_reply(api, owner, response, self.menu(owner), show_role=False)

    def dispatch(self, api, update):
        callback = update.get('callback_query')
        if callback:
            actor = (callback.get('from') or {}).get('id')
            if type(actor) is int and accounts.locked(self.store.db, actor):
                api.call('answerCallbackQuery', {'callback_query_id':callback.get('id'),
                                                  'text':accounts.LOCKED, 'show_alert':True})
                return
            data = str(callback.get('data', ''))
            if data.startswith(('nav:', 'bank:')):
                chat = (callback.get('message') or {}).get('chat') or {}
                try:
                    api.call('answerCallbackQuery', {'callback_query_id': callback.get('id')}, timeout=3)
                except TelegramError as exc:
                    # A stale acknowledgement must not swallow a valid, unexpired bank draft.
                    if exc.code not in (0, 400):
                        raise
                if (type(actor) is not int or chat.get('type') != 'private' or chat.get('id') != actor
                        or not self.store.registered(actor)):
                    return
                if data.startswith('bank:'):
                    if self.pair_store:
                        payout_telegram.bank_step(self, api, actor, data[5:],
                                                  review_id=callback['message'].get('message_id'))
                    return
                command = NAV.get(data[4:])
                if command:
                    self.dispatch(api, {'update_id':update.get('update_id'), 'message':{
                        'from':callback['from'], 'chat':chat, 'text':command}})
                return
            if self.pair_store and str(callback.get('data','')).startswith('rut:'):
                payout_telegram.callback(self,api,callback)
                return
            if str(callback.get('data', '')).startswith('slip:'):
                order_slip.callback(api, self.store, callback)
                return
            if callback.get('data') == LINK_MENU:
                self.link_menu_callback(api, callback, update.get('update_id'))
                return
            if self.pairing and str(callback.get('data', '')).startswith('pair:'):
                self.pairing.callback(api, callback)
                return
            self.admin_callback(api, callback)
            return
        message = update.get('message') or {}
        chat = message.get('chat') or {}
        owner = (message.get('from') or {}).get('id')
        text = message.get('text')
        if (chat.get('type') != 'private' or type(owner) is not int or chat.get('id') != owner
                or not isinstance(text, str)):
            return
        if accounts.locked(self.store.db, owner):
            send_reply(api, owner, accounts.LOCKED, {'remove_keyboard':True}, show_role=False)
            return
        text = text.strip()
        if text in COMMANDS and COMMANDS[text] in ('/notify','/nganhang','/pair','/rut'):
            text = COMMANDS[text]
        if text == payout_telegram.BUTTON:
            text = '/rut'
        if self.pair_store:
            if text.startswith('/') or text in COMMANDS or 'https://' in text:
                self.bank_drafts.pop(owner, None)
            elif owner in self.bank_drafts:
                payout_telegram.bank_step(self, api, owner, 'input', message)
                return
        if self.pair_store and command_for(text) in ('/rut','/nganhang','/withdrawals'):
            command = command_for(text)
            arg = ' '.join(text.split()[1:])
            if command == '/withdrawals' and self.store.registered(owner):
                payout_telegram.withdrawal_history(self.store.db, api, owner)
                return
            if command=='/nganhang' and arg and message.get('message_id'):
                try:
                    api.call('deleteMessage',{'chat_id':owner,'message_id':message['message_id']})
                except TelegramError:
                    pass
            if self.store.registered(owner):
                if command == '/nganhang' and arg.lower() != 'xoa':
                    self.rates.pending.pop(owner, None)
                    return payout_telegram.bank_step(self, api, owner, 'start', quick=arg)
                if (command == '/rut' and not payout_telegram.payout_code(arg)
                        and not payout_telegram.has_bank(self.store.db, owner)):
                    self.rates.pending.pop(owner, None)
                    return payout_telegram.bank_step(self, api, owner, 'start', resume=arg)
            payout_telegram.handle(self,api,owner,command,arg)
            return
        if self.pairing and command_for(text) in ('/pair', '/unpair'):
            self.pairing.command(api, owner, text)
            return
        if command_for(text) == '/orders' and self.store.registered(owner):
            self.rates.pending.pop(owner, None)
            order_slip.send(api, self.store, owner, message['from'].get('first_name'))
            return
        response = self.reply(owner, text, update['update_id'], with_card=True)
        if isinstance(response, AdminPanel):
            send_reply(api, owner, response.text, response.markup, admin=True)
            return
        menu = self.menu(owner)
        if self.store.registered(owner) and command_for(text) in ('/balance','/notify'):
            if command_for(text) == '/notify':
                rows = [[nav('🔔 Bật', 'on'), nav('🔕 Tắt', 'off')]]
            else:
                rows = [[nav('🔄 Làm mới', 'wallet'), nav('📦 Xem đơn hàng', 'orders')]]
                if self.pair_store:
                    rows[:0] = [[nav('💸 Rút tiền', 'withdraw'), nav('🏦 Ngân hàng', 'bank')],
                                [nav('📜 Lịch sử rút tiền', 'history')]]
            rows.append([{'text':'🏠 Menu', 'callback_data':LINK_MENU}])
            menu = {'inline_keyboard':rows}
        if isinstance(response, ProductCard):
            response.send(api, owner, menu)
            return
        admin = owner in self.admins and command_for(text) in ('/stats', '/sync', '/rate', '/status', '/tickets', '/ticket', '/settle', '/ledger', '/testwallet', '/admin')
        if command_for(text) in ('/orders', '/orders_detail') and len(response.encode('utf-16-le')) > 8000:
            # Keep each order together even with ten long product titles and URLs.
            chunk = ''
            for part in response.split('\n\n'):
                if len((chunk + part).encode('utf-16-le')) > 8000:
                    send_reply(api, owner, chunk.rstrip(), menu, show_role=False)
                    chunk = ''
                chunk += part + '\n\n'
            response = chunk.rstrip()
        send_reply(api, owner, response, menu, admin=admin, show_role=admin)


def stop_for_key(exc, store, ui, api):
    try:
        if api is not None:
            ui.health.startup(exc)
            try:
                ui.health.deliver(api)
            except TelegramError:
                logging.warning('Không gửi được cảnh báo API Key khi khởi động.')
    finally:
        store.close()
    raise SystemExit(str(exc)) from None


def configure_live(admins, *, api=None):
    key = os.getenv('ADDLIVETAG_API_KEY') or os.getenv('ADDLIVETAG_KEY', '')
    if not key and sys.stdin.isatty():
        key = getpass('Nhập API Key AddLiveTag (ẩn, chỉ dùng cho lần chạy này): ').strip()
    if ';' in key or key.startswith(('[', '{')):
        raise SystemExit('Chỉ nhập API Key AddLiveTag, không dùng cookie.')
    if not key:
        raise SystemExit('Thiếu ADDLIVETAG_API_KEY trong .env. Không dùng cookie làm key.')
    try:
        provider = AddLiveTag(key, os.getenv('ADDLIVETAG_AFF_ID', AFFILIATE_ID))
        store = LiveStore(os.getenv('LIVE_DB_PATH', 'data/addlivetag-live.sqlite3'), provider,
                          int(os.getenv('CASHBACK_BPS', '10000')), os.environ['TELEGRAM_BOT_TOKEN'].strip().split(':')[0])
    except ProviderError as exc:
        raise SystemExit(str(exc)) from None
    except ValueError:
        raise SystemExit('Kiểm tra CASHBACK_BPS, bot, Affiliate ID và LIVE_DB_PATH riêng.') from None
    pairing = PairStore(os.getenv('LIVE_DB_PATH', 'data/addlivetag-live.sqlite3'),
                        store.settings()['bot'], store.settings()['aff'])
    ui = LiveUI(store, admins, previews=os.getenv('PRODUCT_PREVIEW', '1') == '1', pairing=pairing)
    report_error = None
    try:
        provider.check_key()
    except EndpointUnavailable as exc:
        report_error = exc
        logging.warning('%s Chưa kiểm tra được báo cáo. Tạo link sẽ được xác minh riêng.', exc)
    except ProviderError as exc:
        if exc.issue != 'key':
            # A rate limit or a broken reply passes on its own; only a refused key needs the owner.
            report_error = exc
            logging.warning('%s Bot vẫn chạy và sẽ thử lại khi đồng bộ.', exc)
        else:
            stop_for_key(exc, store, ui, api)
    ui.health.startup(report_error)
    if report_error is None:
        logging.info('API báo cáo đã kết nối. Affiliate ID sẽ được xác minh khi tạo link.')
    logging.info('Menu LIVE đã sẵn sàng. Tỷ lệ link mới: %s. Xem trước sản phẩm: %s',
                 percent(store.current_rate()[1]), 'bật' if ui.previews else 'tắt')
    ui.error = str(report_error) if report_error else None
    return store, ui
