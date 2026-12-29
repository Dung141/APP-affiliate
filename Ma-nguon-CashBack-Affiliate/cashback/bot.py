import logging
import os
import re
import sqlite3
import time
from datetime import datetime, timezone
from pathlib import Path
from .telegram_api import Telegram, TelegramError
from .core import InputError, LABELS, MOCK_HEADER, Service, handle, money

MENU_COMMANDS = {
    'Lịch sử link': '/history',
    'Xem đơn hàng': '/orders',
    'Xem số dư': '/balance',
    'Đồng bộ đơn': '/sync',
}
MAIN_MENU = {
    'keyboard': [
        ['Tạo mã link', 'Lịch sử link'],
        ['Xem đơn hàng', 'Xem số dư'],
        ['Đơn mẫu', 'Đồng bộ đơn'],
        ['Trợ giúp'],
    ],
    'resize_keyboard': True,
    'is_persistent': True,
    'input_field_placeholder': 'Chọn một nút hoặc dán link Shopee',
}
MENU_HELP = (
    'Tạo mã link: dán một link sản phẩm Shopee để lấy mã mô phỏng.\n'
    'Lịch sử link: xem 10 mã link gần nhất.\n'
    'Đơn mẫu: chọn trạng thái thử cho link gần nhất.\n'
    'Đồng bộ đơn: áp dụng thay đổi trên đơn mẫu.\n'
    'Xem đơn hàng: xem trạng thái và cashback từng đơn.\n'
    'Xem số dư: xem tổng cashback theo trạng thái.'
)
DEMO_CHOICES = {
    'pending': ('Chờ duyệt · 20.000 đ', 20000),
    'validated': ('Đã xác thực · 18.000 đ', 18000),
    'paid': ('Đã nhận hoa hồng · 17.000 đ', 17000),
    'cancelled': ('Hủy đơn', 0),
}


def load_env():
    path=Path('.env')
    if path.is_file():
        for line in path.read_text(encoding='utf-8-sig').splitlines():
            line=line.strip()
            if not line or line.startswith('#') or '=' not in line:
                continue
            k,v=line.split('=',1)
            os.environ.setdefault(k.strip(),v.strip().strip('"\''))

def send_reply(api, chat_id, text, markup=MAIN_MENU, *, admin=False, show_role=True):
    first_line, newline, rest = text.partition('\n')
    role = 'Admin' if admin else 'User'
    payload = {
        'chat_id': chat_id,
        'text': f'{first_line} ({role}){newline}{rest}' if show_role else text,
        'link_preview_options': {'is_disabled': True},
    }
    if markup is not None:
        payload['reply_markup'] = markup
    api.call('sendMessage', payload)


def show_demo_menu(service, api, owner, chat_id):
    links = service.history(owner)
    if not links:
        send_reply(api, chat_id, MOCK_HEADER + 'Bạn chưa có mã link. Bấm Tạo mã link rồi gửi một link Shopee.',
                   admin=True)
        return
    link_id = links[0]['id']
    keyboard = [[{'text': label, 'callback_data': f'demo:{status}:{link_id}'}]
                for status, (label, _) in DEMO_CHOICES.items()]
    send_reply(
        api, chat_id,
        MOCK_HEADER + f'Đơn mẫu của link {link_id}\n'
        'Mỗi nút cập nhật cùng một đơn mẫu. Các số tiền là hoa hồng giả lập.\n'
        'Sau khi chọn trạng thái, bấm Đồng bộ đơn để áp dụng.',
        {'inline_keyboard': keyboard},
        admin=True,
    )


def dispatch_demo_callback(service, api, callback, allowed):
    chat = (callback.get('message') or {}).get('chat') or {}
    owner = (callback.get('from') or {}).get('id')
    if chat.get('type') != 'private' or owner not in allowed:
        return

    data = callback.get('data')
    match = re.fullmatch(r'demo:([a-z]+):(cb[0-9a-f]{18})', data) if isinstance(data, str) else None
    valid = match is not None and match[1] in DEMO_CHOICES
    answer = {'callback_query_id': callback['id']}
    if not valid:
        answer['text'] = 'Nút này không hợp lệ. (Admin)'
    try:
        api.call('answerCallbackQuery', answer)
    except TelegramError as exc:
        # On retry the acknowledgment may have already reached Telegram or expired.
        if exc.code != 400:
            raise
    if not valid:
        return

    status, link_id = match.groups()
    _, amount = DEMO_CHOICES[status]
    try:
        key = service.stage_demo(owner, link_id, status, amount)
    except InputError as exc:
        send_reply(api, chat['id'], MOCK_HEADER + str(exc), admin=True)
        return
    amount_line = f'\nHoa hồng giả lập: {money(amount)}' if status != 'cancelled' else '\nCashback: 0 đ'
    send_reply(api, chat['id'], MOCK_HEADER + f'Đã chọn cho đơn mẫu {key}\n{LABELS[status]}'
               + amount_line + '\nBấm Đồng bộ đơn để áp dụng.', admin=True)


def dispatch(service, api, update, allowed, discovery=False):
    callback = update.get('callback_query')
    if callback:
        if not discovery:
            dispatch_demo_callback(service, api, callback, allowed)
        return
    message=update.get('message') or {}
    chat=message.get('chat') or {}
    user=message.get('from') or {}
    if chat.get('type')!='private' or not user.get('id') or not isinstance(message.get('text'),str):
        return
    owner=int(user['id'])
    if discovery:
        if message['text'].strip()=='/id':
            send_reply(api, chat['id'], f'Telegram user ID: {owner}. Dừng bot và cấu hình ALLOWED_USER_IDS.',
                       None, admin=True)
        return
    if owner not in allowed:
        return
    text = message['text'].strip()
    command = text.split(maxsplit=1)[0].split('@', 1)[0].lower() if text else ''
    if text == 'Trợ giúp' or command in ('/start', '/help'):
        send_reply(api, chat['id'], MOCK_HEADER + MENU_HELP)
    elif text == 'Tạo mã link':
        send_reply(api, chat['id'], MOCK_HEADER + 'Dán một link sản phẩm Shopee vào chat, ví dụ https://shopee.vn/product/123/456')
    elif text == 'Đơn mẫu':
        show_demo_menu(service, api, owner, chat['id'])
    else:
        reply = handle(service, owner, MENU_COMMANDS.get(text, text), f'tg:{update["update_id"]}', menu=True)
        send_reply(api, chat['id'], reply, admin=command in ('/demo', '/sync') or text == 'Đồng bộ đơn')


def utc_timestamp():
    return datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S')


def run_polling(service, api, shop, allowed, discovery):
    offset = service.cursor()
    ready = False
    failures = 0
    while True:
        retry_after = 0
        try:
            if not ready:
                api.call('getMe')
                if getattr(service, 'live', False):
                    webhook = api.call('getWebhookInfo')
                    if not isinstance(webhook, dict) or webhook.get('url') != '':
                        raise SystemExit('Webhook đang bật hoặc chưa xác minh được. Dừng polling LIVE.')
                else:
                    api.call('deleteWebhook', {'drop_pending_updates': False})
                ready = True
                logging.info('Bot %s đã chạy. Discovery=%s', 'LIVE' if getattr(service, 'live', False) else 'MOCK', discovery)
            poll_timeout = 25 if discovery else shop.deliver_notices(api)
            updates = api.call('getUpdates', {'offset': offset, 'timeout': poll_timeout,
                                              'allowed_updates': ['message', 'callback_query']})
            if not isinstance(updates, list) or any(not isinstance(item, dict) or type(item.get('update_id')) is not int
                                                    for item in updates):
                raise TelegramError()
            service.record_runtime('telegram_ok', utc_timestamp())
            for update in sorted(updates, key=lambda item: item['update_id']):
                if update['update_id'] < offset:
                    continue
                try:
                    if discovery:
                        dispatch(service, api, update, allowed, True)
                    else:
                        shop.dispatch(api, update)
                except TelegramError as exc:
                    if exc.code not in (400, 403):
                        raise
                    service.record_runtime('telegram_error', f'{utc_timestamp()} UTC · Telegram {exc.code}')
                    logging.warning('Telegram từ chối phản hồi cập nhật %s · mã %s', update['update_id'], exc.code)
                next_offset = update['update_id'] + 1
                service.save_cursor(next_offset)
                offset = next_offset
            failures = 0
            continue
        except TelegramError as exc:
            error = f'Telegram {exc.code}' if exc.code else 'Mất kết nối Telegram'
            retry_after = exc.retry_after
            if exc.code in (401, 403, 409):
                service.record_runtime('telegram_error', f'{utc_timestamp()} UTC · {error}')
                logging.error('Dừng bot do lỗi xác thực, quyền hoặc có phiên polling khác · %s', error)
                if getattr(service, 'live', False):
                    raise SystemExit('Kiểm tra token và dừng các phiên bot khác trước khi chạy lại.') from None
                return
        except sqlite3.OperationalError as exc:
            code = getattr(exc, 'sqlite_errorcode', 0)
            if code:
                unavailable = (code & 0xff) in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED, sqlite3.SQLITE_IOERR,
                                                sqlite3.SQLITE_FULL)
            else:
                unavailable = any(detail in str(exc).lower() for detail in ('locked', 'disk i/o', 'disk is full'))
            if not unavailable:
                raise
            error = f'Không ghi được vào SQLite · mã {code}'
        try:
            service.record_runtime('telegram_error', f'{utc_timestamp()} UTC · {error}')
        except sqlite3.OperationalError:
            logging.warning('SQLite chưa lưu được tình trạng bot.')
        delay = max(retry_after, min(60, 3 * 2 ** min(failures, 5)))
        logging.warning('%s · thử lại sau %s giây', error, delay)
        failures += 1
        time.sleep(delay)


def main():
    from .mock_wallet import MockWallet
    from .shop_ui import ShopUI
    load_env()
    logging.basicConfig(level=logging.INFO,format='%(asctime)s %(levelname)s %(message)s')
    mode = os.environ.get('APP_MODE', 'mock').lower()
    if mode not in ('live', 'mock'):
        raise SystemExit('APP_MODE phải là mock hoặc live.')
    token=os.environ.get('TELEGRAM_BOT_TOKEN','').strip()
    if not token or token=='YOUR_BOT_TOKEN':
        raise SystemExit('Thiếu TELEGRAM_BOT_TOKEN trong .env.')
    discovery=os.environ.get('DISCOVERY_MODE','0')=='1'
    try:
        allowed={int(x.strip()) for x in os.environ.get('ALLOWED_USER_IDS','').split(',') if x.strip()}
    except ValueError:
        raise SystemExit('ALLOWED_USER_IDS phải là các số nguyên, phân tách bằng dấu phẩy.') from None
    if not allowed and not discovery:
        if not os.environ.get('ADMIN_USER_IDS','').strip():
            raise SystemExit('Cấu hình ADMIN_USER_IDS hoặc bật DISCOVERY_MODE=1 để lấy ID.')
    try:
        admins = {int(v.strip()) for v in os.environ.get('ADMIN_USER_IDS','').split(',') if v.strip()}
    except ValueError:
        raise SystemExit('ADMIN_USER_IDS phải là ID Telegram dạng số.') from None
    if not admins and len(allowed) == 1:
        admins = allowed.copy()
    if not admins and not discovery:
        raise SystemExit('Chọn quản trị viên bằng ADMIN_USER_IDS trước khi chạy.')
    api = Telegram(token)
    if mode == 'live':
        from .live import configure_live
        if not re.fullmatch(r'[0-9]+:[a-zA-Z0-9_-]+', token):
            raise SystemExit('Kiểm tra định dạng TELEGRAM_BOT_TOKEN.')
        if discovery:
            raise SystemExit('Tắt DISCOVERY_MODE trước khi chạy LIVE.')
        service, shop = configure_live(admins, api=api)
    else:
        service = Service(os.environ.get('DB_PATH', 'data/mock.sqlite3'), int(os.environ.get('CASHBACK_BPS', '10000')))
        shop = ShopUI(service, MockWallet(service, admins), allowed)
    try:
        run_polling(service, api, shop, allowed, discovery)
    except KeyboardInterrupt:
        logging.info('Đã dừng bot.')
    finally:
        service.close()

if __name__=='__main__':
    from .service_control import exclusive
    with exclusive('bot'):
        main()
