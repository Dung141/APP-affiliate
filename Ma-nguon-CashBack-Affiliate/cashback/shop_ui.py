"""Vietnamese Telegram menus for the mock shop and its private admin queue."""
import json
import re
import time
from datetime import datetime, timedelta

from .bot import TelegramError, dispatch, send_reply
from .core import InputError, LABELS, MOCK_HEADER, cashback, money
from .mock_wallet import (
    MOCK_COMMISSION, WITHDRAWAL_STATES, InsufficientBalance, purchase_buttons, purchase_text,
    withdrawal_buttons, withdrawal_status, withdrawal_text,
)


WELCOME = (
    'Chào mừng bạn đến với Hoàn phí Đại Ca Kỳ!\n\n'
    'Tỷ lệ thử hiện tại là {rate:g}% hoa hồng đủ điều kiện. '
    'Với 10.000 đ hoa hồng, tiền hoàn là {example}.\n\n'
    'Bạn có thể gửi link Shopee, thử tạo đơn, xem ví và gửi yêu cầu rút giả lập.'
)
MENU_HINT = ('Bạn muốn làm gì hôm nay?\n\n'
             'Gửi link Shopee để mua thử hoặc chọn một mục bên dưới.')
GUIDE = ('1. Tạo link hoàn phí bằng cách dán link sản phẩm Shopee vào chat.\n'
         '2. Bấm Mua thử và theo dõi cập nhật trong Đơn của tôi. '
         'Bot tính tiền hoàn theo phần trăm hoa hồng. Tiền vào ví sau khi quản trị duyệt.\n'
         '3. Rút thử bằng thông tin ngân hàng giả. Bạn có thể sửa từng ô trước khi gửi. '
         'Bot chỉ giữ tiền khi bạn xác nhận.\n'
         '4. Mở Lịch sử rút để xem kết quả, hủy yêu cầu còn chờ tiếp nhận hoặc báo chưa nhận tiền.')

STATES = {
    'pending': 'Chờ duyệt', 'approved': 'Đã cộng vào ví', 'rejected': 'Đã từ chối',
}
WITHDRAWAL_FIELDS = (
    ('Ngân hàng', 'DEMO BANK'),
    ('Số tài khoản', '123456789'),
    ('Tên chủ tài khoản', 'KHACH A'),
    ('Số tiền rút (đồng)', '10000'),
)
LINK_EXAMPLE = 'https://shopee.vn/product/123/456'
REPLY_ICONS = {
    'Mở menu': ('✨', 'primary'),
    'Tạo link đầu tiên': ('🔗', 'primary'),
    'Menu chính': ('🏠', None),
    'Tạo link hoàn phí': ('🔗', 'primary'),
    'Link đã tạo': ('📂', None),
    'Đơn của tôi': ('📦', None),
    'Ví của tôi': ('👛', None),
    'Rút tiền': ('💸', None),
    'Lịch sử rút': ('🧾', None),
    'Hướng dẫn': ('❔', None),
    'Quản trị': ('⚙️', None),
    'Hủy nhập': ('✕', 'danger'),
    'Quay lại': ('⬅️', None),
    'Rút toàn bộ': ('💸', 'primary'),
    'Tiếp tục': ('▶', None),
    'Nhập lại từ đầu': ('🔄', None),
}
REPLY_TEXT = {f'{icon} {label}': label for label, (icon, _) in REPLY_ICONS.items()}
REPLY_TEXT.update({f'📋 {example}': example for _, example in WITHDRAWAL_FIELDS})
REPLY_TEXT['📋 NGÂN HÀNG MẪU'] = 'NGÂN HÀNG MẪU'
ACTION_ICONS = {
    'menu': ('🏠', None),
    'admin': ('↩', None),
    'purchase': ('🛍️', 'primary'),
    'approve': ('✓', 'success'),
    'confirm': ('✓', 'success'),
    'pay': ('✓', 'success'),
    'reject': ('✕', 'danger'),
    'cancel': ('✕', 'danger'),
    'deny': ('✕', 'danger'),
    'take': ('▶', 'primary'),
    'orders': ('📦', None),
    'requests': ('🧾', None),
    'order': ('📦', None),
    'request': ('🧾', None),
    'wallet': ('👛', None),
    'newlink': ('🔗', 'primary'),
    'withdraw': ('💸', None),
    'myorder': ('📦', None),
    'myr': ('🧾', None),
    'find': ('🔍', None),
    'health': ('📊', None),
    'check': ('🔎', None),
    'cases': ('🔎', None),
    'dispute': ('🔎', None),
    'revoke': ('✕', 'danger'),
    'paidok': ('✓', 'success'),
    'verifiedok': ('✓', 'success'),
}

ORDER_REASONS = {'1': 'Đơn đã hủy.', '2': 'Đơn đã hoàn.', '3': 'Không ghi nhận hoa hồng.'}
ADMIN_INPUTS = {
    'reject': ('Nhập lý do từ chối đơn', 'Đơn mua không đủ điều kiện'),
    'deny': ('Nhập lý do từ chối rút và trả tiền giữ về ví', 'Tên chủ tài khoản chưa khớp'),
    'check': ('Nhập lý do tra soát. Khoản tiền tiếp tục được giữ', 'Kết quả chuyển thử chưa rõ'),
    'fail': ('Chỉ tiếp tục sau khi xác minh tiền chưa đi hoặc đã được trả lại', 'Đã xác minh chuyển thử thất bại'),
    'delivered': ('Nhập kết quả xác minh khách đã nhận tiền', 'Đã đối chiếu biên nhận giả lập'),
    'returned': ('Nhập kết quả xác minh tiền đã trả về để hoàn ví', 'Đã xác minh khoản chuyển được trả lại'),
    'adjust': ('Nhập số tiền chênh lệch có dấu và lý do', '-2000 | Điều chỉnh hoa hồng'),
    'find': ('Nhập mã đơn #25 hoặc mã rút R12', 'R12'),
    'rate': ('Nhập tỷ lệ phần trăm áp dụng cho link mới', '80 hoặc 80,25'),
}
WITHDRAWAL_ACTION_STATES = {
    'deny': {'pending'}, 'check': {'processing'}, 'fail': {'processing', 'checking'},
    'delivered': {'disputed'}, 'returned': {'disputed'},
}
LEGACY_ADMIN_NOTICE_ACTIONS = {'approve', 'reject', 'request', 'take', 'deny', 'pay', 'check',
                               'verified', 'fail', 'delivered', 'returned'}


def local_time(value):
    return (datetime.fromisoformat(value) + timedelta(hours=7)).strftime('%d/%m/%Y %H:%M:%S')


def button(label, icon, style=None):
    result = {'text': f'{icon} {label}' if icon else label}
    if style:
        result['style'] = style
    return result


def keyboard(admin):
    rows = [['Tạo link hoàn phí'], ['Link đã tạo', 'Đơn của tôi'],
            ['Ví của tôi', 'Rút tiền'], ['Lịch sử rút', 'Hướng dẫn']]
    if admin:
        rows.append(['Quản trị'])
    return {
        'keyboard': [[button(label, *REPLY_ICONS[label]) for label in row] for row in rows],
        'resize_keyboard': True,
        'is_persistent': True,
        'input_field_placeholder': f'Ví dụ: {LINK_EXAMPLE}',
    }


def inline(buttons):
    rows = [*buttons, ('Menu chính', 'menu:0')]
    return {'inline_keyboard': [
        [dict(button(name, *ACTION_ICONS.get(value.partition(':')[0], ('', None))), callback_data=value)]
        for name, value in rows
    ]}


class ShopUI:
    def __init__(self, service, wallet, allowed):
        self.service = service
        self.wallet = wallet
        self.allowed = allowed

    def reply(self, api, actor, text, buttons=(), *, admin=False):
        markup = inline(buttons) if buttons else keyboard(actor in self.wallet.admins)
        send_reply(api, actor, MOCK_HEADER + text, markup, admin=admin)

    def show_main_menu(self, api, actor):
        self.wallet.pause_withdrawal_form(actor)
        self.clear_admin_input(actor)
        self.reply(api, actor, MENU_HINT)

    def show_admin_menu(self, api, actor):
        self.wallet.require_admin(actor)
        self.clear_admin_input(actor)
        self.reply(api, actor, 'Chọn công việc quản trị.',
                   [('Đơn chờ hoa hồng', 'orders:0'), ('Yêu cầu rút chưa xong', 'requests:0'),
                    ('Tra soát giao dịch', 'cases:0'), ('Tìm theo mã', 'find:0'),
                    ('Tổng tiền báo cáo mẫu', 'reportbalance:0'),
                    ('Tỷ lệ hoàn', 'rate:0'),
                    ('Tình trạng bot', 'health:0')], admin=True)

    def withdrawal_preview(self, api, actor, row, number, notice=None):
        remaining = self.wallet.balance(actor)[0] - row['amount']
        self.reply(
            api, actor,
            (f'{notice}\n' if notice else '') + 'Kiểm tra thông tin trước khi gửi.\n'
            f'Ngân hàng: {row["bank"]}\nSố tài khoản: ••••{row["account"][-4:]}\n'
            f'Tên chủ tài khoản: {row["holder"]}\nSố tiền rút: {money(row["amount"])}\n'
            + (f'Có thể rút sau khi gửi: {money(remaining)}' if remaining >= 0 else 'Số dư đã đổi. Hãy sửa số tiền.'),
            [('Xác nhận yêu cầu rút', f'confirm:{number}'),
             *((f'Sửa {label.lower()}', f'edit{field}:{number}') for field, (label, _) in enumerate(WITHDRAWAL_FIELDS)),
             ('Hủy bản nháp', f'cancel:{number}')],
        )

    def start_withdrawal(self, api, actor, resume=False):
        form = self.wallet.withdrawal_form(actor)
        if form is None and self.wallet.balance(actor)[0] <= 0:
            self.reply(api, actor, f'Có thể rút 0 đ · Chờ duyệt {money(self.wallet.pending_credit(actor))}.\n'
                       'Xem đơn và ví để kiểm tra khi nào có tiền khả dụng.',
                       [('Đơn của tôi', 'myorders:0'), ('Ví của tôi', 'wallet:0')])
            return
        if form is not None and not form['active'] and not resume:
            step = form['edit_field'] if form['edit_field'] is not None else len(json.loads(form['answers']))
            prompt = 'Bản nháp đang chờ xác nhận.' if form['draft_id'] else f'Bản nháp đang ở bước {step + 1}/4.'
            send_reply(api, actor, MOCK_HEADER + prompt, {
                'keyboard': [[button(label, *REPLY_ICONS[label]) for label in ('Tiếp tục', 'Nhập lại từ đầu')],
                             [button('Menu chính', *REPLY_ICONS['Menu chính'])]],
                'is_persistent': True, 'resize_keyboard': True,
            })
            return
        self.withdrawal_prompt(api, actor, self.wallet.start_withdrawal_form(actor))

    def withdrawal_prompt(self, api, actor, form, error=None):
        if form['draft_id'] is not None:
            self.withdrawal_preview(api, actor, form, form['draft_id'], error)
            return
        answers = json.loads(form['answers'])
        editing = form['edit_field']
        step = len(answers) if editing is None else editing
        label, example = WITHDRAWAL_FIELDS[step]
        markup = {
            'keyboard': [
                [button(example, '📋', 'primary')],
                [button(label, *REPLY_ICONS[label]) for label in ('Menu chính', 'Hủy nhập')],
            ],
            'resize_keyboard': True,
            'is_persistent': True,
            'input_field_placeholder': f'Ví dụ: {example}',
        }
        lines = [f'Rút tiền · Bước {step + 1}/4', label, f'Nhập hoặc bấm mẫu {example}.']
        if step == 0:
            lines.append('Dùng thông tin ngân hàng giả lập.')
            markup['keyboard'][0].append(button('NGÂN HÀNG MẪU', '📋'))
        if step or editing is not None:
            markup['keyboard'].append([button('Quay lại', *REPLY_ICONS['Quay lại']),
                                       button('Nhập lại từ đầu', *REPLY_ICONS['Nhập lại từ đầu'])])
            lines.append('Bản nháp được lưu. Bạn có thể tiếp tục nhập hoặc chọn Nhập lại từ đầu.')
        if step in (0, 3):
            available = max(0, self.wallet.balance(actor)[0])
            lines.append(f'Có thể rút: {money(available)}')
            if step == 3 and available:
                markup['keyboard'][0].append(button('Rút toàn bộ', *REPLY_ICONS['Rút toàn bộ']))
            if step == 3 and not available:
                lines.append('Bạn có thể quay lại ví và tiếp tục bản nháp khi có số dư.')
        if error:
            lines.insert(0, error)
        send_reply(api, actor, MOCK_HEADER + '\n'.join(lines), markup)

    def dispatch(self, api, update):
        callback = update.get('callback_query') or {}
        message = callback.get('message') or update.get('message') or {}
        actor = ((callback or message).get('from') or {}).get('id')
        chat = message.get('chat') or {}
        if not actor or chat.get('type') != 'private' or chat.get('id') != actor:
            return
        text = (message.get('text') or '').strip()
        command = text.split()[0].partition('@')[0].lower() if text else ''
        if not (actor in self.wallet.admins or actor in self.allowed or self.wallet.is_customer(actor)):
            if callback:
                self.answer_callback(api, callback['id'])
                self.reply(api, actor, 'Bấm Start hoặc gửi /start để mở menu khách.')
                return
            if command != '/start':
                prompt = 'Bấm Start hoặc gửi /start để mở menu khách.'
                if command == '/id':
                    prompt = f'ID của bạn: {actor}. {prompt}'
                send_reply(api, actor, MOCK_HEADER + prompt, None)
                return
            self.wallet.register_customer(actor)
        if actor in self.wallet.admins and (
                (callback.get('data') or '').startswith('demo:') or
                (not callback and (command in ('/demo', '/sync') or text in ('Đơn mẫu', 'Đồng bộ đơn')))):
            self.wallet.pause_withdrawal_form(actor)
            self.clear_admin_input(actor)
            dispatch(self.service, api, update, self.wallet.admins)
            return
        try:
            if callback:
                self.answer_callback(api, callback['id'])
                self.on_button(api, actor, callback.get('data') or '')
            elif not text:
                form = self.wallet.withdrawal_form(actor)
                if form is not None and form['active']:
                    self.withdrawal_prompt(api, actor, form, 'Hãy nhập bằng chữ hoặc bấm mẫu ở bước hiện tại.')
                else:
                    admin_input = self.admin_input(actor)
                    if admin_input:
                        self.ask_admin(api, actor, admin_input['action'], admin_input['subject'])
                    else:
                        self.show_link_prompt(api, actor, 'Hãy dán URL vào chat dưới dạng văn bản.')
            else:
                self.on_text(api, actor, text, update['update_id'])
        except InputError as exc:
            self.reply(api, actor, str(exc), admin=not callback and REPLY_TEXT.get(text, text) == 'Quản trị')

    def answer_callback(self, api, callback_id):
        try:
            api.call('answerCallbackQuery', {'callback_query_id': callback_id})
        except TelegramError as exc:
            if exc.code != 400:
                raise

    def show_link_prompt(self, api, actor, error=None):
        self.wallet.pause_withdrawal_form(actor)
        self.clear_admin_input(actor)
        prompt = f'Dán một link sản phẩm Shopee vào ô chat.\nVí dụ: {LINK_EXAMPLE}'
        self.reply(api, actor, f'{error}\n{prompt}' if error else prompt)

    def link_detail(self, api, actor, link):
        row = self.wallet.db.execute('SELECT * FROM mock_purchases WHERE link=? AND owner=?',
                                     (link['id'], actor)).fetchone()
        rate = link['share_bps'] / 100
        estimate = cashback(MOCK_COMMISSION, link['share_bps'])
        text = (f'Mã link {link["id"]} · {local_time(link["created_at"])}\n'
                f'Mã AFF giả lập {link["affiliate"]}\n'
                f'{link["origin"][:700]}\nTỷ lệ hoàn {rate:g}% hoa hồng\n'
                f'Hoa hồng mẫu {money(MOCK_COMMISSION)} · Tiền hoàn dự kiến {money(estimate)}')
        if row:
            text += f'\nĐơn #{row["id"]} · {STATES[row["state"]]}'
            buttons = [('Xem đơn', f'myorder:{row["id"]}')]
        else:
            text += '\nChưa có đơn. Bấm Mua thử để tạo một đơn chờ duyệt.'
            buttons = [('Mua thử', f'purchase:{link["id"]}')]
        self.reply(api, actor, text, buttons)

    def show_balance(self, api, actor):
        available, held, paid = self.wallet.balance(actor)
        text = (f'👛 Ví của tôi\nChờ duyệt: {money(self.wallet.pending_credit(actor))}\n'
                f'Có thể rút: {money(max(0, available))}\nĐang giữ để chi: {money(held)}\n'
                f'Đã thanh toán: {money(paid)}')
        if available < 0:
            text += f'\nChênh lệch cần đối soát: {money(-available)}'
        self.reply(api, actor, text, [('Rút tiền', 'withdraw:0'), ('Đơn của tôi', 'myorders:0'),
                                    ('Lịch sử rút', 'myrs:0')])

    def on_text(self, api, actor, text, update_id):
        text = REPLY_TEXT.get(text, text)
        command_parts = text.split(maxsplit=1)
        cmd = command_parts[0].split('@')[0].lower()
        is_navigation = text in REPLY_ICONS or text in ('Tạo mã link', 'Lịch sử link', 'Xem số dư', 'Xem đơn hàng', 'Trợ giúp')
        if is_navigation or cmd.startswith('/'):
            if cmd not in ('/cancel', '/withdraw') and text not in (
                    'Quay lại', 'Rút tiền', 'Tiếp tục', 'Rút toàn bộ', 'Nhập lại từ đầu', 'Hủy nhập'):
                self.wallet.pause_withdrawal_form(actor)
                self.clear_admin_input(actor)
        if cmd == '/start':
            share = self.service.share_bps
            welcome = WELCOME.format(rate=share/100, example=money(cashback(10000, share)))
            send_reply(api, actor, MOCK_HEADER + welcome, {
                'keyboard': [[button(label, *REPLY_ICONS[label]) for label in ('Mở menu', 'Tạo link đầu tiên')]],
                'resize_keyboard': True,
                'one_time_keyboard': True,
            })
        elif text in ('Mở menu', 'Menu chính') or cmd == '/menu':
            self.show_main_menu(api, actor)
        elif cmd == '/help' or text in ('Hướng dẫn', 'Trợ giúp'):
            self.reply(api, actor, GUIDE)
        elif cmd == '/id':
            self.reply(api, actor, f'ID của bạn: {actor}')
        elif (text in ('Tạo link hoàn phí', 'Tạo link đầu tiên', 'Tạo mã link')
              or (cmd == '/link' and len(command_parts) == 1)):
            self.show_link_prompt(api, actor)
        elif text in ('Link đã tạo', 'Lịch sử link') or cmd == '/history':
            links = self.service.history(actor)
            self.reply(api, actor, 'Chọn link để xem chi tiết.' if links else 'Chưa có link.',
                       [(r['id'], 'link:' + r['id']) for r in links] + [('Tạo link hoàn phí', 'newlink:0')])
        elif text in ('Ví của tôi','Xem số dư') or cmd in ('/balance', '/wallet'):
            self.show_balance(api, actor)
        elif text in ('Đơn của tôi','Xem đơn hàng') or cmd == '/orders':
            self.customer_history(api, actor, 'myorders', 0)
        elif text in ('Rút tiền', 'Tiếp tục') or cmd == '/withdraw':
            self.clear_admin_input(actor)
            self.start_withdrawal(api, actor, resume=text == 'Tiếp tục')
        elif text == 'Nhập lại từ đầu':
            self.wallet.cancel_withdrawal_form(actor)
            self.start_withdrawal(api, actor)
        elif text == 'Quay lại':
            self.withdrawal_prompt(api, actor, self.wallet.back_withdrawal_form(actor, update_id))
        elif text == 'Hủy nhập' or cmd == '/cancel':
            if self.admin_input(actor) is not None:
                self.show_admin_menu(api, actor)
            else:
                self.wallet.cancel_withdrawal_form(actor)
                self.reply(api, actor, 'Đã thoát phần nhập yêu cầu rút. Bấm Rút tiền nếu muốn bắt đầu lại.')
        elif text == 'Lịch sử rút':
            self.customer_history(api, actor, 'myrs', 0)
        elif text == 'Quản trị':
            self.show_admin_menu(api, actor)
        elif (admin_input := self.admin_input(actor)) is not None:
            try:
                self.accept_admin_input(api, actor, admin_input, text, update_id)
            except InputError as exc:
                self.ask_admin(api, actor, admin_input['action'], admin_input['subject'], str(exc))
        elif (form := self.wallet.withdrawal_form(actor)) is not None and form['active'] and not text.startswith('/'):
            try:
                form = self.wallet.fill_withdrawal_form(actor, update_id, text)
            except InputError as exc:
                self.withdrawal_prompt(api, actor, form, str(exc))
            else:
                self.withdrawal_prompt(api, actor, form)
        elif cmd == '/link' or re.search(r'https?://|(?:^|\s)(?:[\w-]+\.)?shopee\.vn/', text, re.I):
            try:
                row = self.service.create_link(actor, text, f'tg:{update_id}')
            except InputError as exc:
                self.show_link_prompt(api, actor, str(exc))
            else:
                self.link_detail(api, actor, row)
        elif '|' in text and not text.startswith('/'):
            row = self.wallet.draft(actor, str(update_id), text, update_id=update_id)
            if row['state'] == 'draft':
                self.withdrawal_preview(api, actor, row, row['id'])
            else:
                self.show_withdrawal(api, actor, row)
        else:
            self.show_link_prompt(api, actor, 'Chọn một nút trong menu hoặc gửi link Shopee.')

    def on_button(self, api, actor, data):
        action, _, value = data.partition(':')
        if data == 'menu:0':
            self.show_main_menu(api, actor)
            return
        self.clear_admin_input(actor)
        # Earlier menus used buy for both history rows and explicit purchase buttons.
        if action in ('buy', 'link', 'purchase'):
            self.wallet.pause_withdrawal_form(actor)
            if action == 'purchase':
                self.show_order(api, actor, self.wallet.buy(actor, value))
            else:
                link = self.wallet.db.execute('SELECT * FROM links WHERE id=? AND owner=?',
                                              (value, actor)).fetchone()
                if link is None:
                    raise InputError('Không tìm thấy link. Mở lại Link đã tạo để kiểm tra.')
                self.link_detail(api, actor, link)
            return
        if not re.fullmatch(r'[0-9]{1,16}', value):
            raise InputError('Nút đã cũ hoặc không hợp lệ. Hãy chọn lại từ menu.')
        number = int(value)
        if action in ('confirm', 'cancel', 'revoke', 'dispute', 'myr') or action in {'edit0', 'edit1', 'edit2', 'edit3'}:
            self.withdrawal_action(api, actor, action, number)
            return
        if action != 'withdraw':
            self.wallet.pause_withdrawal_form(actor)
        if action in ('myorders', 'myrs'):
            self.customer_history(api, actor, action, number)
        elif action == 'myorder':
            self.show_order(api, actor, self.wallet.purchase(number, actor))
        elif action == 'wallet':
            self.show_balance(api, actor)
        elif action == 'withdraw':
            self.start_withdrawal(api, actor)
        elif action == 'newlink':
            self.show_link_prompt(api, actor)
        else:
            try:
                self.wallet.require_admin(actor)
                self.admin_button(api, actor, action, number)
            except InputError as exc:
                self.reply(api, actor, str(exc), admin=True)

    def withdrawal_action(self, api, actor, action, number):
        row = self.wallet.withdrawal(number, actor)
        if withdrawal_status(row) == 'revised' and action != 'myr':
            form = self.wallet.withdrawal_form(actor)
            if form is not None:
                self.withdrawal_prompt(api, actor, self.wallet.start_withdrawal_form(actor),
                                       'Bản nháp đã thay đổi. Kiểm tra lại thông tin mới nhất.')
                return
        if action.startswith('edit') and row['state'] == 'draft':
            form = self.wallet.edit_withdrawal(actor, number, int(action[-1]))
            if form is None:
                self.show_withdrawal(api, actor, self.wallet.withdrawal(number, actor))
            else:
                self.withdrawal_prompt(api, actor, form)
            return
        if action in ('confirm', 'cancel', 'revoke'):
            try:
                row = self.wallet.confirm(actor, number, cancel=action != 'confirm', pending_cancel=action == 'revoke')
            except InsufficientBalance as exc:
                form = self.wallet.edit_withdrawal(actor, number, 3)
                if form is None:
                    self.show_withdrawal(api, actor, self.wallet.withdrawal(number, actor))
                else:
                    self.withdrawal_prompt(api, actor, form, str(exc))
                return
        if action == 'dispute':
            row = self.wallet.dispute(actor, number)
        self.wallet.pause_withdrawal_form(actor)
        self.show_withdrawal(api, actor, row)

    def show_order(self, api, actor, row, admin=False):
        number = row['id']
        adjustments = self.wallet.adjustments(number)
        events = self.wallet.events('order', number)
        if admin:
            lines = [purchase_text(row), STATES[row['state']]]
            deficit = -self.wallet.balance(row['owner'])[0]
            if deficit > 0:
                lines.append(f'Ví khách có chênh lệch {money(deficit)} cần đối soát.')
        else:
            lines = [f'📦 Đơn #{number} · {STATES[row["state"]]}', f'Mã link {row["link"]}']
        if row['state'] == 'pending':
            lines.append(f'Dự kiến {money(row["credit"])}. Tiền vào ví khi quản trị duyệt đơn.')
        elif row['state'] == 'approved':
            total = row['credit'] + sum(item['delta'] for item in adjustments)
            lines.append(f'Đã ghi nhận {money(total)} · Ban đầu cộng {money(row["credit"])}.')
        else:
            lines.append('Tiền hoàn 0 đ.')
        if events:
            review = events[0]
            lines.append(f'Cập nhật {local_time(review["created"])}'
                         + (f' · Quản trị {review["actor"]}' if admin else ''))
            if review['reason']:
                lines.append(f'Lý do · {review["reason"]}')
        elif admin and row['reviewer'] is not None:
            lines.append(f'Quản trị {row["reviewer"]}')
        for item in adjustments[:5]:
            delta = f'{item["delta"]:+,}'.replace(',', '.')
            lines.append(f'Điều chỉnh {delta} đ · {item["reason"]} · {local_time(item["created"])}'
                         + (f' · Quản trị {item["actor"]}' if admin else ''))
        if len(adjustments) > 5:
            lines.append(f'Hiển thị 5 lượt điều chỉnh gần nhất trong tổng số {len(adjustments)} lượt.')
        buttons = ([*purchase_buttons(row), ('Về danh sách đơn', 'orders:0')] if admin else
                   [('Đơn của tôi', 'myorders:0'), ('Ví của tôi', 'wallet:0')])
        self.reply(api, actor, '\n'.join(lines), buttons, admin=admin)

    def show_withdrawal(self, api, actor, row, admin=False, notice=None):
        number = row['id']
        status = withdrawal_status(row)
        events = self.wallet.events('withdrawal', number)
        lines = [withdrawal_text(row, admin, events[0]['reason'] if events else None)]
        if notice:
            lines.append(notice)
        buttons = []
        if admin:
            deficit = -self.wallet.balance(row['owner'])[0]
            if deficit > 0:
                lines.append(f'Ví khách có chênh lệch {money(deficit)} cần đối soát.')
            if self.wallet.can_claim_withdrawal(row):
                lines.append('Quản trị trước đã hết quyền. Tiếp nhận sẽ chuyển yêu cầu sang Chờ tra soát.')
                buttons.append(('Tiếp nhận để tra soát', f'claim:{number}'))
            elif row['state'] == 'processing' and row['reviewer'] not in (None, actor):
                lines.append(f'Quản trị {row["reviewer"]} đang phụ trách yêu cầu.')
            else:
                buttons.extend(withdrawal_buttons(row))
            buttons.extend([('Yêu cầu đang mở', 'requests:0'), ('Về quản trị', 'admin:0')])
            for event in events:
                label = WITHDRAWAL_STATES.get(event['action'], event['action'])
                lines.append(f'{local_time(event["created"])} · {event["actor"]} · {label}'
                             + (f' · {event["reason"]}' if event['reason'] else ''))
        else:
            if events:
                lines.append(f'Cập nhật {local_time(events[0]["created"])}')
            if status == 'pending':
                buttons.append(('Hủy yêu cầu và trả tiền về ví', f'revoke:{number}'))
            if status == 'paid':
                buttons.append(('Báo chưa nhận tiền', f'dispute:{number}'))
            buttons.extend([('Lịch sử rút', 'myrs:0'), ('Ví của tôi', 'wallet:0')])
        self.reply(api, actor, '\n'.join(lines), buttons, admin=admin)

    def customer_history(self, api, actor, action, before):
        db = self.wallet.db
        boundary = before or 2**63 - 1
        if action == 'myorders':
            rows = db.execute('SELECT * FROM mock_purchases WHERE owner=? AND id<? ORDER BY id DESC LIMIT 11',
                              (actor, boundary)).fetchall()
            buttons = [(f'#{r["id"]} · {STATES[r["state"]]}', f'myorder:{r["id"]}') for r in rows[:10]]
            text = 'Chọn đơn để xem tiền hoàn và trạng thái.' if rows else 'Chưa có đơn. Gửi link rồi bấm Mua thử.'
            if not before:
                reports = self.service.orders(actor)
                if reports:
                    text += '\nBáo cáo đối soát mẫu\n' + '\n'.join(
                        f'{row["order_key"]} · {LABELS[row["status"]]} · '
                        f'{money(0 if row["status"] == "cancelled" else cashback(row["commission"], row["share_bps"]))}'
                        for row in reports)
            fallback = ('Tạo link hoàn phí', 'newlink:0')
        else:
            rows = db.execute("""SELECT * FROM mock_withdrawals WHERE owner=? AND id<?
                AND state!='draft' AND case_status!='revised' ORDER BY id DESC LIMIT 11""", (actor, boundary)).fetchall()
            buttons = [(f'R{r["id"]} · {money(r["amount"])} · {WITHDRAWAL_STATES[withdrawal_status(r)]}',
                        f'myr:{r["id"]}') for r in rows[:10]]
            text = 'Chọn yêu cầu để xem trạng thái và biên nhận.' if rows else 'Chưa có yêu cầu rút.'
            if rows:
                receipts = [f'R{r["id"]} · {r["receipt"]}' for r in rows[:10] if r['receipt']]
                if receipts:
                    text += '\n' + '\n'.join(receipts)
            fallback = ('Rút tiền', 'withdraw:0')
        if len(rows) > 10:
            buttons.append(('Xem tiếp', f'{action}:{rows[9]["id"]}'))
        self.reply(api, actor, text, [*buttons, fallback])

    def admin_button(self, api, actor, action, number):
        if action == 'admin':
            self.show_admin_menu(api, actor)
        elif action == 'invite':
            self.reply(api, actor, 'Chia sẻ bot cho khách. Khách bấm Start trong chat riêng để dùng ngay.', admin=True)
        elif action in ('orders', 'requests', 'cases'):
            self.queue(api, actor, action, number)
        elif action == 'health':
            self.show_health(api, actor)
        elif action == 'reportbalance':
            totals = self.service.balance(actor)
            lines = ['Tổng tiền hoàn từ báo cáo mẫu của bạn.']
            lines.extend(f'{LABELS[status]} · {money(totals[status])}' for status in ('pending', 'validated', 'paid'))
            lines.append(f'Tổng dòng chưa ghép của tệp báo cáo MOCK: {self.service.unmatched_mock_conversions()}')
            self.reply(api, actor, '\n'.join(lines), [('Về quản trị', 'admin:0')], admin=True)
        elif action == 'debts':
            self.show_debts(api, actor, number)
        elif action in ('find', 'rate'):
            self.ask_admin(api, actor, action, number)
        elif action in ('order', 'approve', 'reject', 'adjust') or action in {'reason1', 'reason2', 'reason3', 'reason4'}:
            row = self.wallet.purchase(number)
            if action == 'approve':
                row = self.wallet.review_purchase(actor, number, True)
            elif action == 'reject' and row['state'] == 'pending':
                reasons = [(reason, f'reason{code}:{number}') for code, reason in ORDER_REASONS.items()]
                self.reply(api, actor, f'Đơn #{number} · Chọn lý do từ chối.',
                           [*reasons, ('Nhập lý do khác', f'reason4:{number}'), ('Quay lại', f'order:{number}')],
                           admin=True)
                return
            elif action.startswith('reason') and row['state'] == 'pending':
                if action == 'reason4':
                    self.ask_admin(api, actor, 'reject', number)
                    return
                row = self.wallet.review_purchase(actor, number, False, ORDER_REASONS[action[-1]])
            elif action == 'adjust' and row['state'] == 'approved':
                self.ask_admin(api, actor, action, number)
                return
            self.show_order(api, actor, row, admin=True)
        elif action in ('request', 'take', 'claim', 'pay', 'verified', 'paidok', 'verifiedok') or action in WITHDRAWAL_ACTION_STATES:
            self.admin_withdrawal(api, actor, action, number)
        else:
            raise InputError('Nút đã cũ. Hãy mở lại menu.')

    def admin_withdrawal(self, api, actor, action, number):
        row = self.wallet.withdrawal(number)
        status = withdrawal_status(row)
        if action == 'claim':
            self.show_withdrawal(api, actor, self.wallet.review_withdrawal(actor, number, 'claim'), admin=True)
            return
        if row['state'] == 'processing' and row['reviewer'] not in (None, actor):
            self.show_withdrawal(api, actor, row, admin=True)
            return
        if (action, status) in (('pay', 'processing'), ('verified', 'checking')):
            confirmation = 'paidok' if action == 'pay' else 'verifiedok'
            text = ('Kiểm tra trước khi xác nhận chi giả lập.\n' + withdrawal_text(row, admin=True))
            self.reply(api, actor, text, [(f'Xác nhận chuyển thử {money(row["amount"])}', f'{confirmation}:{number}'),
                                          ('Quay lại yêu cầu', f'request:{number}')], admin=True)
            return
        if status in WITHDRAWAL_ACTION_STATES.get(action, ()):
            self.ask_admin(api, actor, action, number)
            return
        if action in ('take', 'paidok', 'verifiedok'):
            transition = {'take': 'take', 'paidok': 'pay', 'verifiedok': 'verified'}[action]
            row = self.wallet.review_withdrawal(actor, number, transition)
        self.show_withdrawal(api, actor, row, admin=True)

    def admin_input(self, actor):
        if actor in self.wallet.admins:
            return self.wallet.db.execute('SELECT * FROM mock_admin_inputs WHERE actor=?', (actor,)).fetchone()
        return None

    def clear_admin_input(self, actor):
        if actor in self.wallet.admins:
            with self.wallet.db:
                self.wallet.db.execute('DELETE FROM mock_admin_inputs WHERE actor=?', (actor,))

    def ask_admin(self, api, actor, action, number, error=None):
        self.wallet.require_admin(actor)
        prompt, example = ADMIN_INPUTS[action]
        with self.wallet.db:
            self.wallet.db.execute('''INSERT INTO mock_admin_inputs(actor,action,subject) VALUES(?,?,?)
                ON CONFLICT(actor) DO UPDATE SET action=excluded.action,subject=excluded.subject''',
                                   (actor, action, number))
        target = f'Đơn #{number} · ' if action in ('reject', 'adjust') else f'R{number} · ' if number else ''
        message = f'{target}{prompt}.\nVí dụ: {example}'
        if action == 'rate':
            message = f'Tỷ lệ hiện tại {self.service.share_bps / 100:g}%\n{message}'
        if error:
            message = f'{error}\n{message}'
        send_reply(api, actor, MOCK_HEADER + message, {
            'keyboard': [[button(label, *REPLY_ICONS[label]) for label in ('Quản trị', 'Hủy nhập')]],
            'is_persistent': True, 'resize_keyboard': True, 'input_field_placeholder': f'Ví dụ: {example}',
        }, admin=True)

    def accept_admin_input(self, api, actor, admin_input, text, update_id):
        action, number = admin_input['action'], admin_input['subject']
        if action == 'rate':
            match = re.fullmatch(r'([0-9]{1,3})(?:[.,]([0-9]{1,2}))?%?', text)
            if not match:
                raise InputError('Nhập tỷ lệ từ 0% đến 100%, tối đa hai chữ số thập phân.')
            bps = int(match[1]) * 100 + int((match[2] or '').ljust(2, '0'))
            self.wallet.apply_cashback_rate(actor, bps)
            self.reply(api, actor, f'Tỷ lệ hoàn cho link mới đã đặt thành {bps / 100:g}%.',
                       [('Về quản trị', 'admin:0')], admin=True)
            return
        if action == 'find':
            match = re.fullmatch(r'([#Rr])?\s*([0-9]{1,16})', text)
            if not match:
                raise InputError('Nhập mã như #25 cho đơn hoặc R12 cho yêu cầu rút.')
            number = int(match[2])
            if match[1] and match[1].upper() == 'R':
                row = self.wallet.withdrawal(number)
                self.show_withdrawal(api, actor, row, admin=True)
                self.clear_admin_input(actor)
                return
            row = self.wallet.purchase(number)
        elif action == 'adjust':
            match = re.fullmatch(r'([+-][0-9]{1,13})\s*\|\s*(.+)', text)
            if not match:
                raise InputError('Nhập số tiền có dấu và lý do, ví dụ -2000 | Điều chỉnh hoa hồng.')
            self.wallet.adjust_purchase(actor, number, update_id, int(match[1]), match[2])
            row = self.wallet.purchase(number)
        elif action == 'reject':
            row = self.wallet.review_purchase(actor, number, False, text)
        else:
            row = self.wallet.review_withdrawal(actor, number, action, text)
            self.show_withdrawal(api, actor, row, admin=True)
            self.clear_admin_input(actor)
            return
        self.show_order(api, actor, row, admin=True)
        self.clear_admin_input(actor)

    def queue(self, api, actor, action, after):
        if action == 'orders':
            sql = "SELECT * FROM mock_purchases WHERE state='pending' AND id>? ORDER BY id LIMIT 9"
            target = 'order'
        elif action == 'cases':
            sql = "SELECT * FROM mock_withdrawals WHERE case_status IN ('checking','disputed') AND id>? ORDER BY id LIMIT 9"
            target = 'request'
        else:
            sql = "SELECT * FROM mock_withdrawals WHERE state IN ('pending','processing') AND id>? ORDER BY id LIMIT 9"
            target = 'request'
        rows = self.wallet.db.execute(sql, (after,)).fetchall()
        if target == 'order':
            buttons = [(f'Đơn #{r["id"]} · {money(r["credit"])}', f'order:{r["id"]}') for r in rows[:8]]
        else:
            buttons = [(f'R{r["id"]} · {money(r["amount"])} · {WITHDRAWAL_STATES[withdrawal_status(r)]}',
                        f'request:{r["id"]}') for r in rows[:8]]
        if len(rows) > 8:
            buttons.append(('Xem tiếp', f'{action}:{rows[7]["id"]}'))
        message = 'Chọn một mục để xử lý.' if buttons else 'Đã hết mục cần xử lý.'
        self.reply(api, actor, message, [*buttons, ('Về quản trị', 'admin:0')], admin=True)

    def show_health(self, api, actor):
        db = self.wallet.db
        orders, oldest_order = db.execute(
            "SELECT COUNT(*),MIN(created) FROM mock_purchases WHERE state='pending'").fetchone()
        requests, oldest_request, cases = db.execute("""SELECT
            COUNT(CASE WHEN state IN ('pending','processing') THEN 1 END),
            MIN(CASE WHEN state IN ('pending','processing') THEN COALESCE(
                (SELECT created FROM mock_events WHERE kind='withdrawal' AND subject=w.id AND action='pending'
                 ORDER BY id DESC LIMIT 1), w.created) END),
            COUNT(CASE WHEN case_status IN ('checking','disputed') THEN 1 END)
            FROM mock_withdrawals w""").fetchone()
        waiting, retrying, parked, unreachable = db.execute("""SELECT COUNT(CASE WHEN due>=0 THEN 1 END),
            COUNT(CASE WHEN due>=0 AND attempts>0 THEN 1 END),
            COUNT(CASE WHEN due<0 THEN 1 END), COUNT(CASE WHEN due<0 AND last_error=403 THEN 1 END)
            FROM mock_notices""").fetchone()
        runtime = dict(db.execute("SELECT key,value FROM runtime WHERE key IN ('telegram_ok','telegram_error')"))
        oldest_order = local_time(oldest_order) if oldest_order else '—'
        oldest_request = local_time(oldest_request) if oldest_request else '—'
        last_ok = local_time(runtime['telegram_ok']) if runtime.get('telegram_ok') else 'Chưa có'
        self.reply(api, actor, f'📊 Tình trạng bot\nKết nối Telegram gần nhất · {last_ok}\n'
                   f'Lỗi gần nhất · {runtime.get("telegram_error") or "Chưa có"}\n'
                   f'Đơn chờ · {orders} · Cũ nhất {oldest_order}\n'
                   f'Yêu cầu rút đang mở · {requests} · Cũ nhất {oldest_request}\n'
                   f'Giao dịch chờ tra soát · {cases}\nThông báo chờ gửi · {waiting} ({retrying} đang thử lại)\n'
                   f'Thông báo ngừng gửi · {parked} ({unreachable} bị từ chối quyền gửi).',
                   [('Chênh lệch ví cần đối soát', 'debts:0'), ('Về quản trị', 'admin:0')], admin=True)

    def show_debts(self, api, actor, after):
        candidates = self.wallet.db.execute("""SELECT p.owner,MAX(p.id) AS purchase FROM mock_adjustments a
            JOIN mock_purchases p ON p.id=a.purchase WHERE p.owner>? GROUP BY p.owner ORDER BY p.owner""", (after,))
        buttons = []
        for owner, purchase in candidates:
            available = self.wallet.balance(owner)[0]
            if available < 0:
                buttons.append((f'Khách {owner} · {money(-available)}', f'order:{purchase}'))
                if len(buttons) == 8:
                    buttons.append(('Xem tiếp', f'debts:{owner}'))
                    break
        self.reply(api, actor, 'Chọn khách để xem đơn có điều chỉnh.' if buttons else 'Không có chênh lệch ví cần xử lý.',
                   [*buttons, ('Tình trạng bot', 'health:0')], admin=True)

    def deliver_notices(self, api):
        db = self.wallet.db
        now = int(time.time())
        rows = db.execute('''SELECT n.* FROM mock_notices n WHERE n.due BETWEEN 0 AND ?
            AND NOT EXISTS (SELECT 1 FROM mock_notices earlier
                WHERE earlier.recipient=n.recipient AND earlier.id<n.id AND earlier.due>?)
            ORDER BY n.id LIMIT 20''', (now, now)).fetchall()
        deferred = set()
        for row in rows:
            recipient = row['recipient']
            if recipient in deferred:
                continue
            buttons = json.loads(row['buttons'])
            admin = row['for_admin']
            if admin is None:
                # Notices already queued before the migration identify their audience through their buttons.
                admin = any(value.partition(':')[0] in LEGACY_ADMIN_NOTICE_ACTIONS for _, value in buttons)
            try:
                if admin and recipient not in self.wallet.admins:
                    raise TelegramError(403)
                self.reply(api, recipient, row['body'], buttons, admin=bool(admin))
            except TelegramError as exc:
                if exc.code in (401, 409):
                    raise
                delay = max(exc.retry_after, min(3600, 5 * 2 ** min(row['attempts'], 10)))
                due = -1 if exc.code in (400, 403) else int(time.time()) + delay
                with db:
                    db.execute('UPDATE mock_notices SET attempts=attempts+1,due=?,last_error=? WHERE id=?',
                               (due, exc.code, row['id']))
                if exc.code == 429:
                    raise
                if due >= 0:
                    deferred.add(recipient)
                if exc.code == 0:
                    break
            else:
                with db:
                    db.execute('DELETE FROM mock_notices WHERE id=?', (row['id'],))
        next_due = db.execute('''SELECT MIN(n.due) FROM mock_notices n WHERE n.due>=0
            AND NOT EXISTS (SELECT 1 FROM mock_notices earlier
                WHERE earlier.recipient=n.recipient AND earlier.id<n.id AND earlier.due>=0)''').fetchone()[0]
        return 25 if next_due is None else max(1, min(25, next_due - int(time.time())))
