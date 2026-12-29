"""Private-chat confirmation for an authenticated Android pairing request."""
import re
import sqlite3

from .bot import send_reply
from .pairing import ALPHABET, PairError
from .telegram_api import TelegramError

HELP = ('📱 Liên kết Android\nMở app CashBack Affiliate → Liên kết Telegram. '
        'Sao chép lệnh /pair từ ứng dụng và gửi trong chat riêng này. '
        'Chỉ xác nhận nếu 6 số trên hai màn hình trùng nhau.\n'
        'Muốn gỡ liên kết? Gửi /unpair.')
ERRORS = {
    'already_linked': 'Telegram này đã liên kết. Dùng /unpair nếu muốn gỡ.',
    'not_linked': 'Bạn chưa liên kết ứng dụng. Dùng /pair để xem hướng dẫn.',
    'rate_limited': 'Bạn đã thử nhiều lần. Hãy chờ một phút.',
    'invalid_request': 'Mã hoặc nút không hợp lệ, đã dùng hoặc hết hạn. Hãy tạo yêu cầu mới.',
}
RESULTS = {
    'linked': '✅ Đã liên kết Telegram. Quay lại ứng dụng để kiểm tra. Gỡ liên kết bằng /unpair.',
    'cancelled': 'Đã hủy yêu cầu liên kết.',
    'removed': 'Đã gỡ liên kết ứng dụng. Link và đơn hàng của bạn trên Telegram vẫn được giữ.',
    'kept': 'Đã giữ liên kết hiện tại.',
}


def error_message(exc):
    return ERRORS.get(str(exc), 'Chưa truy cập được dịch vụ liên kết. Vui lòng thử lại.')


def buttons(token, action, label):
    return {'inline_keyboard': [[
        {'text': label, 'callback_data': f'pair:{token}:{action}'},
        {'text': 'Hủy', 'callback_data': f'pair:{token}:cancel_{action}'},
    ]]}


class PairTelegram:
    def __init__(self, store, registered):
        self.store = store
        self.registered = registered

    def command(self, api, owner, text):
        markup = None
        try:
            if not self.registered(owner):
                reply = 'Bấm /start rồi gửi lại lệnh liên kết.'
            elif re.fullmatch(r'/unpair(?:@\w+)?', text, re.I):
                token = self.store.request_removal(owner)
                reply = ('Gỡ liên kết với ứng dụng Android?\n'
                         'Gỡ liên kết sẽ xóa tài khoản nhận tiền đã lưu trên app. Đơn hàng, link và số dư vẫn được giữ. Xác nhận trong 5 phút.')
                markup = buttons(token, 'remove', 'Gỡ liên kết')
            elif match := re.fullmatch(r'/pair(?:@\w+)?\s+([' + ALPHABET + ']{12})', text, re.I | re.ASCII):
                token, check = self.store.claim(owner, match[1].upper())
                reply = (f'📱 Liên kết ứng dụng Android\n\nSố đối chiếu  ·  {check}\n\n'
                         'Chỉ bấm xác nhận nếu bạn tự tạo yêu cầu và thấy đúng 6 số này trong ứng dụng '
                         'của mình. Tài khoản đó sẽ được dùng để xem link, đơn hàng và tiền hoàn của bạn. '
                         'Nếu nhận mã từ người khác, hãy bấm Hủy.')
                markup = buttons(token, 'link', 'Xác nhận liên kết')
            else:
                reply = HELP
                markup = {'inline_keyboard': [[{'text':'🔓 Hủy liên kết', 'callback_data':'nav:unpair'},
                                               {'text':'🏠 Menu', 'callback_data':'link:menu'}]]}
        except (PairError, sqlite3.Error) as exc:
            reply = error_message(exc)
        send_reply(api, owner, reply, markup, show_role=False)

    def callback(self, api, callback):
        owner = (callback.get('from') or {}).get('id')
        message = callback.get('message') or {}
        chat = message.get('chat') or {}
        match = re.fullmatch(r'pair:([0-9a-f]{32}):(cancel_)?(link|remove)', callback['data'])
        result = None
        try:
            if (not match or type(owner) is not int or chat.get('type') != 'private'
                    or chat.get('id') != owner or not self.registered(owner)):
                raise PairError('invalid_request')
            action = self.store.decide if match[3] == 'link' else self.store.remove
            result = action(owner, match[1], not match[2])
            answer = 'Đã xử lý yêu cầu.'
        except (PairError, sqlite3.Error) as exc:
            answer = error_message(exc)
        try:
            api.call('answerCallbackQuery', {'callback_query_id': callback['id'], 'text': answer}, timeout=3)
        except TelegramError as exc:
            if exc.code == 429:
                raise
        if result:
            try:
                api.call('editMessageText', {'chat_id': owner, 'message_id': message.get('message_id'),
                                             'text': RESULTS[result], 'reply_markup': {'inline_keyboard': []}})
            except TelegramError as exc:
                if exc.code != 400:
                    raise
                if not exc.not_modified:
                    send_reply(api, owner, RESULTS[result], None, show_role=False)
