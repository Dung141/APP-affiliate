"""Private Telegram controls for the isolated test account."""
from datetime import datetime
import re
import secrets
import time

from . import trial_qr, trial_requests
from .core import InputError, money
from .telegram_api import TelegramError
from .product import VIETNAM
from .trial_wallet import START, CEILING

BUTTON = '🧪 Ví TEST'
PATTERN = r'trial:(show|invite|revoke|remove|confirm:[a-f0-9]{24}|list:[0-9]{1,2}|req:[1-9][0-9]{0,17}:(?:view|[a-f0-9]{24}:(?:process|askpaid|askdecline|qr))|[a-f0-9]{24}:(?:ask|apply):(?:reset|[1-9][0-9]{0,12}))'
LABEL = {'initial':'Khởi tạo', 'add':'Cộng thử', 'reset':'Đặt lại','hold':'Giữ tiền rút thử','cancel':'Hủy rút thử',
         'process':'Nhận xử lý','decline':'Hoàn tiền thử','paid':'Đã chi mô phỏng'}


def button(label, data):
    return {'text':label, 'callback_data':'trial:'+data}


def view(wallet, actor, panel, *, text=None, callback='show'):
    if not wallet or not wallet.allowed(actor):
        raise InputError('Ví TEST chỉ dành cho quản trị viên.')
    if callback.startswith('confirm:'):
        draft = wallet.drafts.get(actor)
        if not draft or callback != 'confirm:'+draft[0] or time.monotonic() >= draft[1]:
            raise InputError('Xác nhận đã hết hạn. Mở lại yêu cầu từ /testwallet.')
        _, _, target, note = wallet.drafts.pop(actor)
        return requests_panel(wallet,actor,panel,target,note=note)
    # Any new wallet screen, including Back, abandons that admin's old preview.
    wallet.drafts.pop(actor, None)
    if text is not None and text != BUTTON:
        args = text.split()[1:]
        if args:
            if len(args) == 1 and re.fullmatch('[Tt][1-9][0-9]{0,17}', args[0]):
                return requests_panel(wallet,actor,panel,f'req:{args[0][1:]}:view')
            if len(args) >= 3 and re.fullmatch('[Tt][1-9][0-9]{0,17}',args[0]) and args[1] in ('chi','tu-choi'):
                step = 'askpaid' if args[1]=='chi' else 'askdecline'
                token = wallet.access(actor)['revision']
                return requests_panel(wallet,actor,panel,f'req:{args[0][1:]}:{token}:{step}',note=' '.join(args[2:]))
            if args == ['reset']:
                value = 'reset'
            elif len(args) == 2 and args[0] == 'add' and re.fullmatch('[1-9][0-9]{0,12}',args[1]):
                value = args[1]
            else:
                raise InputError('Dùng /testwallet, /testwallet add 100000 hoặc /testwallet reset.')
            callback = wallet.access(actor)['revision'] + ':ask:' + value
    if callback.startswith(('req:', 'list:')):
        return requests_panel(wallet,actor,panel,callback)
    if callback == 'invite':
        code = wallet.invite(actor)
        return panel('🧪 TEST-01 · Mã kết nối app\n\n' + code +
                     '\n\nNhập mã trong Hồ sơ → Cài đặt → Kết nối Ví TEST. Mã dùng một lần trong 5 phút.'
                     '\nLiên kết thử đầu tiên được rút giả lập. Liên kết mới sau đó chỉ được xem. Khi kích hoạt, quyền cũ sẽ bị thay thế.'
                     '\nKhách không thể cấp tiền. Không chia sẻ mã này trong nhóm.',
                     {'inline_keyboard':[[button('Quay lại','show'),button('Thu hồi','revoke')]]})
    if callback == 'revoke':
        return panel('🧪 Thu hồi quyền xem TEST-01 của khách và hủy mọi mã đang chờ?',
                     {'inline_keyboard':[[button('Xác nhận thu hồi','remove'),button('Hủy','show')]]})
    if callback == 'remove':
        wallet.invite(actor,revoke=True)
        callback = 'show'
    if callback != 'show':
        revision, step, value = callback.split(':')
        reset = value == 'reset'
        if step == 'apply':
            data = wallet.access(actor,action='reset' if reset else 'add',
                                 amount=0 if reset else int(value),revision=revision)
        else:
            data = wallet.access(actor)
            if data['revision'] != revision:
                raise InputError('Ví TEST đã thay đổi. Mở lại /testwallet.')
            old = data['balance_vnd']
            new = START if reset else old + int(value)
            if new > CEILING:
                raise InputError('Số dư TEST vượt giới hạn mô phỏng.')
            label = 'Đặt lại Ví TEST' if reset else 'Cộng ' + money(int(value)) + ' giả lập'
            return panel(f'🧪 TEST-01 · {label}\n{money(old)} → {money(new)}\n'
                         'Chỉ thay đổi số dư thử. Giữ nguyên lịch sử và Ví thật.',
                         {'inline_keyboard': [[button('Xác nhận TEST', f'{revision}:apply:{value}'),
                                               button('Hủy', 'show')]]})
    else:
        data = wallet.access(actor)
    lines = ['🧪 TEST-01 · Ví mô phỏng', 'Số dư TEST · '+money(data['balance_vnd']),
             f"Đang giữ · {money(data['held_vnd'])} · Đã chi thử · {money(data['paid_vnd'])}",
             'Tiền giả lập, không thể chuyển hoặc rút thật.', '', 'Giao dịch thử gần đây']
    for r in data['items'][:5]:
        when = datetime.fromtimestamp(r['happened'], VIETNAM)
        lines.append(f"#{r['id']} · {when:%d/%m %H:%M} · {LABEL[r['kind']]} · {money(r['delta_vnd'])}")
    lines += ['', 'Cộng số khác bằng /testwallet add 200000']
    key = data['revision'] + ':ask:'
    return panel('\n'.join(lines), {'inline_keyboard': [
        [button('+100.000 đ',key+'100000'),button('+500.000 đ',key+'500000')],
        [button('Đặt lại 1.000.000 đ',key+'reset'),button('Tải lại','show')],
        [button('Yêu cầu rút thử','list:0')],
        [button('Mã kết nối app','invite'),button('Thu hồi quyền xem','revoke')]]})


STATUS = {'pending':'Chờ xử lý','processing':'Đang xử lý','paid':'Đã chi thử',
          'cancelled':'Khách đã hủy','declined':'Đã từ chối'}


def requests_panel(wallet, actor, panel, callback, *, notice=False, note=None):
    parts = callback.split(':')
    number = int(parts[1])
    if parts[0] == 'list':
        data = wallet.access(actor)
        rows = data['withdrawals']
        start = number * 6
        lines = ['🧪 TEST-01 · Yêu cầu rút thử', 'Chỉ mô phỏng. Không chuyển khoản.']
        lines.extend([f"Đang giữ · {money(data['held_vnd'])}   |   Đã chi thử · {money(data['paid_vnd'])}",
                      'Chọn yêu cầu để đối soát hoặc gõ /testwallet T1.'])
        controls = []
        for r in rows[start:start+6]:
            text = f"T{r['id']} · {money(r['amount'])} · {STATUS[r['state']]}"
            controls.append([button(text, f"req:{r['id']}:view")])
        if not controls:
            lines.append('Chưa có yêu cầu ở trang này.')
        if number:
            controls.append([button('Trang trước',f'list:{number-1}')])
        if len(rows)>start+6:
            controls.append([button('Trang sau',f'list:{number+1}')])
        controls.append([button('Về Ví TEST','show')])
        return panel('\n'.join(lines),{'inline_keyboard':controls})
    action = parts[-1]
    mutate = action in ('process','decline','paid')
    data = wallet.access(actor, review_id=number, action=action if mutate else 'read',
                         number=number, revision=parts[2] if mutate else None, note=note if mutate else None)
    if not mutate and action != 'view' and parts[2] != data['revision']:
        raise InputError(f'Ví TEST đã thay đổi. Gửi /testwallet T{number} để mở lại yêu cầu.')
    row = data['review']
    if notice and row['state'] != 'pending':
        return None
    processing = row['state'] == 'processing'
    if (action in ('qr','askpaid','askdecline') and
            (not row['can_handle'] or (action != 'askdecline' and not processing))):
        raise InputError('Yêu cầu đã đóng hoặc chưa do bạn nhận xử lý.')
    if action in ('askpaid','askdecline'):
        paid = action == 'askpaid'
        decision = 'paid' if paid else 'decline'
        code, reason = wallet.preview_decision(actor,number,decision,note)
        token = secrets.token_hex(12)
        target = f"req:{number}:{data['revision']}:{decision}"
        wallet.drafts[actor] = (token,time.monotonic()+600,target,code or reason)
        value = money(row['amount'])
        title = 'Xác nhận chi thử' if paid else 'Xác nhận từ chối'
        lines = [f"🧪 {title} · T{number}", f"{value} · {row['bank']} · {row['number']}", '']
        if paid:
            lines += [f'Mã giao dịch mô phỏng · {code}', 'Để đổi mã, gửi',
                      f'/testwallet T{number} chi TEST-GD{number:04d}', '',
                      'Xác nhận sẽ ghi nhận chi thử từ khoản giữ. Không chuyển tiền thật.']
        else:
            lines += [f'Lý do gửi khách · {reason}', 'Để đổi lý do, gửi',
                      f'/testwallet T{number} tu-choi Tài khoản mẫu chưa phù hợp', '',
                      f'Chỉ khi xác nhận, bot mới từ chối T{number} và hoàn {value} vào Ví TEST.']
        lines.append('Nút xác nhận có hiệu lực trong 10 phút.')
        return panel('\n'.join(lines), {'inline_keyboard': [
            [button(title,'confirm:'+token)], [button('Quay lại',f'req:{number}:view')]]})
    held = row['amount'] if row['state'] in ('pending','processing') else 0
    lines = [f'🧪 Đối soát TEST-01 · T{number}', 'MÔ PHỎNG · Không chuyển khoản',
             '', f"{STATUS[row['state']]} · {money(row['amount'])}",
             f"{row['bank']} · {row['number']} · {row['holder']}",
             f"Nội dung · {trial_qr.reference(row)}",
             '', 'Biến động số dư khả dụng',
             f"Trước và sau khi giữ · {money(row['before_vnd'])} → {money(row['after_vnd'])}",
             f"Đang giữ riêng T{number} · {money(held)}",
             '', 'Lịch sử yêu cầu']
    for event in row['events']:
        when = datetime.fromtimestamp(event['happened'],VIETNAM)
        label = LABEL[event['kind']]
        if event['kind'] in ('cancel','decline'):
            label = ('Hủy' if event['kind']=='cancel' else 'Từ chối') + ' · Hoàn ' + money(event['delta'])
        elif event['kind'] == 'paid':
            label += ' · Không trừ thêm'
        lines.append(f"{when:%d/%m/%Y %H:%M} · #{event['id']} · {label}")
    lines.extend(['', 'Đối chiếu toàn ví',
                  f"Nguồn tiền sau điều chỉnh · {money(data['funded_vnd'])}",
                  f"Khả dụng · {money(data['balance_vnd'])}",
                  f"Đang giữ · {money(data['held_vnd'])}   |   Đã chi thử · {money(data['paid_vnd'])}",
                  '✓ Khớp số dư, lịch sử và nơi nhận mẫu.'])
    if row['state'] == 'paid':
        lines.append('Mã chi thử · ' + (row['reference'] or 'Yêu cầu cũ chưa lưu mã'))
    if row['state'] == 'declined':
        lines.append('Lý do · ' + (row['reason'] or 'Yêu cầu cũ chưa lưu lý do'))
    controls = []
    key = f"req:{number}:{data['revision']}:"
    if row['can_handle']:
        primary = (button('Nhận xử lý',key+'process') if not processing
                   else button('Mô phỏng đã chi',key+'askpaid'))
        controls.append([primary,button('Từ chối',key+'askdecline')])
        if processing:
            controls.append([button('Xem lại QR TEST',key+'qr')])
        else:
            lines.append('\nNhận xử lý để xem QR TEST.')
    elif processing:
        lines.append('\nAdmin khác đang xử lý yêu cầu này.')
    else:
        lines.append('\nYêu cầu đã đóng. Không cấp lại QR.')
    controls.append([button('Tải lại',f'req:{number}:view'),button('Danh sách','list:0')])
    qr = (number,data['revision']) if action in ('process','qr') else None
    return panel('\n'.join(lines),{'inline_keyboard':controls},trial_qr=qr)


def send_qr(wallet, actor, api, result, panel):
    number, revision = result.trial_qr
    try:
        data = wallet.access(actor, review_id=number)
        if data['revision'] != revision:
            raise InputError('Ví TEST đã thay đổi. Tải lại yêu cầu.')
        row = data['review']
        api.send_png(actor, trial_qr.render(row), trial_qr.caption(row))
        return result
    except InputError as exc:
        warning = str(exc)
    except TelegramError as exc:
        if exc.code in (401,409,429):
            raise
        warning = 'Chưa xác nhận gửi ảnh. Bấm Xem lại QR TEST để thử lại.'
    except (OSError,ValueError,TypeError,OverflowError):
        warning = 'Không tạo được ảnh. Kiểm tra thư viện QR của bot.'
    return panel(result.text+'\n\n⚠️ '+warning,result.markup)


def deliver_one(wallet, store, api, panel):
    notice = wallet.pending_notice()
    if not notice:
        return deliver_customer(wallet,store,api)
    number, actor = notice
    if not store.registered(actor):
        return False
    try:
        result = requests_panel(wallet,actor,panel,f'req:{number}:view',notice=True)
        if result is None:
            return False
        api.call('sendMessage',{'chat_id':actor,'text':result.text,'reply_markup':result.markup},timeout=5)
    except InputError:
        wallet.notice_result(number,actor,False,300)
    except TelegramError as exc:
        wallet.notice_result(number,actor,False,exc.retry_after)
        if exc.code in (401,409,429):
            raise
    else:
        wallet.notice_result(number,actor,True)
    return True


def deliver_customer(wallet, store, api):
    event = wallet.customer_notice()
    if not event or not store.registered(event['customer']):
        return False
    from . import accounts
    if accounts.locked(store.db, event['customer']):
        wallet.mark_update(event['event'], False, 300)
        return True
    kind = event['kind']
    title = {'process':'Admin đã nhận xử lý','paid':'Đã chi thử','decline':'Đã từ chối'}[kind]
    text = f"🧪 Ví TEST · T{event['number']} · {title}\n{money(event['amount'])}"
    if kind == 'paid':
        text += f"\nMã chi thử · {event['reference']}\nĐã chi từ khoản giữ, không trừ thêm."
    elif kind == 'decline':
        text += f"\nLý do · {event['reason']}\nĐã hoàn lại vào số dư TEST."
    else:
        text += ' đang được giữ trong Ví TEST.'
    text += '\nChỉ mô phỏng. Xem chi tiết trong Hồ sơ → Ví TEST.'
    try:
        api.call('sendMessage',{'chat_id':event['customer'],'text':text,'protect_content':True},timeout=5)
    except TelegramError as exc:
        wallet.mark_update(event['event'],exc.code in (400,403),exc.retry_after)
        if exc.code in (401,409,429):
            raise
    else:
        wallet.mark_update(event['event'],True)
    return True
