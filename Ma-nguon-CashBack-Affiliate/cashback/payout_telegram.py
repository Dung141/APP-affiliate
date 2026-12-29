"""Private Telegram customer controls. No bank information in callbacks."""
import json
import os
import re
import secrets
import sqlite3
import time
import unicodedata

from . import accounts, live_payout as payouts, payout_case_telegram as case_view, payout_cases, settlement
from .core import money, InputError
from .api_reader import ApiError
from .telegram_api import TelegramError

STATES = dict(pending='Chờ tiếp nhận', processing='Đang xử lý',
              transferring='Đang chuyển khoản', uncertain='Đang kiểm tra giao dịch', paid='Đã chuyển khoản',
              declined='Từ chối · đã hoàn ví', cancelled='Đã hủy · đã hoàn ví')
BUTTON = '🏦 Rút tiền LIVE'


def state_name(r):
    return 'Đã hoàn vào ví' if r.get('refunded') else STATES[r['state']]


def button(text, code):
    return dict(text=text,callback_data='rut:'+code)


def withdrawal_history(db, api, owner):
    history = payout_cases.attach(db, [dict(r) for r in db.execute('SELECT '+payouts.FIELDS+' FROM live_payouts '
                         'WHERE owner=? ORDER BY id DESC LIMIT 5', (owner,))]) if payouts.installed(db) else []
    lines = ['📜 Lịch sử rút tiền · 5 phiếu gần nhất' if history else 'Chưa có phiếu rút tiền.']
    for item in history:
        lines.append(f"L{item['id']} · {money(item['amount'])} · {state_name(item)} · "
                     f"{item['bank']} ••••{item['suffix']}")
    rows = [[button(f"L{item['id']} · {state_name(item)}", f"case:{item['id']}")]
            for item in history if item['state'] == 'paid']
    return api.call('sendMessage', dict(chat_id=owner, text='\n'.join(lines), protect_content=True,
                    reply_markup={'inline_keyboard':[*rows, [dict(text='💰 Ví của tôi',callback_data='nav:wallet')]]}))


def holder_name(raw):
    # Only Vietnamese/Latin letters and whitespace. Never silently drop digits or punctuation.
    name = ' '.join(unicodedata.normalize('NFC', raw).split())
    if not 2 <= len(name) <= 100 or not all(c.isalpha() or c == ' ' for c in name):
        raise ApiError(422, 'invalid_recipient')
    plain = unicodedata.normalize('NFD', name.replace('đ', 'd').replace('Đ', 'D'))
    plain = ''.join(c for c in plain if not unicodedata.combining(c))
    if not re.fullmatch('[a-zA-Z ]+', plain):
        raise ApiError(422, 'invalid_recipient')
    return plain.upper()


def has_bank(db, owner):
    return bool(db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='live_tg_banks'").fetchone()
                and db.execute('SELECT 1 FROM live_tg_banks WHERE owner=?', (owner,)).fetchone())


def destination_text(target):
    bank = payouts.BANK_NAMES.get(target['bank'].lower().replace(' ', ''), target['bank'])
    return (f"🏦 Ngân hàng: {bank}\n💳 Số tài khoản: {target['number']}\n"
            f"👤 Chủ tài khoản: {target['holder']}")


def show_result(api, owner, text, buttons, review_id=None):
    panel = dict(chat_id=owner, text=text, reply_markup={'inline_keyboard':buttons})
    if review_id:
        try:
            api.call('editMessageText', dict(panel, message_id=review_id))
            return
        except TelegramError as exc:
            if exc.not_modified:
                return
            if exc.code not in (0, 400):
                raise
    try:
        api.call('sendMessage', dict(panel, protect_content=True))
    except TelegramError as exc:
        if exc.code != 400:
            raise
        # Keep a usable receipt even if Telegram rejects the inline keyboard.
        api.call('sendMessage', dict(chat_id=owner, text=text+'\n\nMở /rut để kiểm tra tài khoản nhận tiền.',
                                     protect_content=True))


def payout_code(arg):
    """'L87' names a payout. A bare number stays an amount."""
    match = re.fullmatch('[Ll]([1-9][0-9]{0,17})', arg.strip())
    return match[1] if match else ''


def handle(ui, api, owner, action, arg='', *, destination=None, review_id=None):
    if action == '/rut' and (code := payout_code(arg)):
        return case_view.show(ui, api, owner, 'case', code, review_id)
    from .recipient import validate
    from cryptography.exceptions import InvalidTag
    path = ui.pair_store.live_path
    now = int(time.time())
    aad = f'tg-bank:{owner}'.encode()
    buttons, notice = [], ''
    ui.payout_drafts = {k:v for k,v in ui.payout_drafts.items() if v[1]>now}
    try:
        with payouts.writer(path) as db:
            if accounts.locked(db,owner) or not ui.store.registered(owner):
                raise InputError('Kiểm tra tài khoản bằng /start.')
            row = db.execute('SELECT payload FROM live_tg_banks WHERE owner=?',(owner,)).fetchone()
            if action=='/nganhang':
                if destination is None and arg.lower()=='xoa':
                    db.execute('DELETE FROM live_tg_banks WHERE owner=?',(owner,))
                    row=None
                    notice='Đã xóa nơi nhận trên Telegram. Phiếu đã gửi giữ nguyên tài khoản.'
                elif destination is not None:
                    target=validate(destination)
                    if not payouts.bin_for(target['bank']):
                        raise InputError('Ngân hàng không được hỗ trợ.')
                    target['holder'] = holder_name(target['holder'])
                    nonce=os.urandom(12)
                    blob=nonce+payouts.cipher(path,db).encrypt(nonce,json.dumps(target).encode(),aad)
                    db.execute('INSERT OR REPLACE INTO live_tg_banks VALUES(?,?)',(owner,blob))
                    row=db.execute('SELECT payload FROM live_tg_banks WHERE owner=?',(owner,)).fetchone()
                    if not row or row[0] != blob:
                        raise InputError('Chưa lưu được tài khoản. Hãy thử lại bằng /nganhang.')
                    notice='✅ Đã lưu tài khoản ngân hàng'
                ui.payout_drafts.pop(owner,None)
                if destination is not None and arg:
                    action = '/rut'
            target=None
            if row:
                blob=row[0]
                target=validate(json.loads(payouts.cipher(path).decrypt(blob[:12],blob[12:],aad)))
                if action in ('confirm', '/rut'):
                    try:
                        target['holder'] = holder_name(target['holder'])
                    except ApiError:
                        raise InputError('Tên chủ tài khoản chưa hợp lệ. Chọn /nganhang để sửa trước khi rút.') from None
            if action=='cancel':
                if not db.execute("""UPDATE live_payouts SET state='cancelled',updated=?,destination=NULL
                                  WHERE owner=? AND id=? AND state='pending'""",(now,owner,int(arg))).rowcount:
                    raise InputError('Không thể hủy phiếu đã xử lý. Xem /rut.')
                notice='Đã hủy phiếu và trả tiền giữ về ví.'
            if action=='confirm':
                draft=ui.payout_drafts.get(owner)
                if not draft or draft[0]!=arg or draft[1]<=now or not row or draft[3]!=row[0]:
                    raise InputError('Xác nhận hết hạn hoặc đã dùng. Kiểm tra /rut.')
                number=payouts.reserve(db,path,owner,arg,draft[2],target,now)
                ui.payout_drafts.pop(owner,None)
                notice=f'Đã giữ {money(draft[2])} cho phiếu L{number}.'
            funds=settlement.wallet(db,owner)
            available=funds['available_vnd']
            lines=['🏦 Ví LIVE · Rút tiền',notice,f'Khả dụng · {money(available)}',
                   'Đang giữ để rút · '+money(funds.get('reserved_vnd',0)),
                   'Đã chuyển · '+money(funds.get('paid_vnd',0))]
            history=payout_cases.attach(db, [dict(r) for r in db.execute(
                'SELECT '+payouts.FIELDS+' FROM live_payouts WHERE owner=? ORDER BY id DESC LIMIT 5',(owner,))])
            if destination is not None:
                lines = [notice, destination_text(target),
                         'Đây là tài khoản nhận tiền cho các lệnh rút mới trên Telegram. '
                         'Các lệnh đã gửi vẫn giữ nguyên tài khoản.',
                         'Chưa tạo lệnh rút. Số dư không thay đổi.']
                if arg:
                    lines.append(f'Khả dụng · {money(available)}')
            elif target:
                lines.append('Tài khoản nhận tiền cho lệnh rút mới trên Telegram\n'+destination_text(target))
            else:
                lines.append('Chọn 🏦 Ngân hàng để lưu nơi nhận. Hoặc nhập /nganhang TENBANK STK HO TEN. '
                             'Tên ngân hàng viết liền như MB, Vietcombank, Techcombank. Không gửi số thẻ, PIN hoặc OTP.')
            if destination is not None and not arg:
                buttons.append([dict(text='💸 Rút tiền',callback_data='nav:withdraw')])
            elif target and action=='/rut' and arg:
                if not re.fullmatch('[1-9][0-9]{0,12}',arg) or int(arg)>available:
                    if destination is None:
                        raise InputError('Nhập số nguyên đồng trong số dư khả dụng. Ví dụ /rut 1000.')
                    lines.append('Số tiền chưa hợp lệ. Nhập /rut kèm số nguyên đồng trong số dư khả dụng.')
                    arg = ''
            if target and action=='/rut' and arg:
                token=secrets.token_hex(16)
                ui.payout_drafts[owner]=(token,now+300,int(arg),row[0])
                lines.append(f"Xác nhận rút {money(int(arg))} tới tài khoản trên? "
                             "Ví giữ tiền ngay khi xác nhận. Có hiệu lực 5 phút.")
                buttons.append([button('Xác nhận rút '+money(int(arg)),'confirm:'+token)])
                buttons.append([button('✏️ Sửa tài khoản nhận tiền','edit:'+token)])
            elif destination is None and target and available:
                lines.append('Nhập /rut 1000 hoặc chọn số tiền. Có thể rút tiếp phần khả dụng.')
                options=[button(money(x),'amount:'+str(x)) for x in (1000,2000) if x<=available]
                if options:
                    buttons.append(options)
            if target and destination is None:
                lines.append('Sửa tài khoản bằng /nganhang · Xóa bằng /nganhang xoa')
            for r in (history if destination is None else []):
                if r['state']=='pending':
                    buttons.append([button('Hủy phiếu L'+str(r['id']),'cancel:'+str(r['id']))])
                lines.append(f"L{r['id']} · {money(r['amount'])} · {state_name(r)} · {r['bank']} ••••{r['suffix']}"
                             + (' · '+r['reason'] if r['reason'] else ''))
            if destination is not None:
                if not arg:
                    buttons.append([dict(text='✏️ Sửa tài khoản',callback_data='nav:bank')])
            else:
                buttons.append([button('Cập nhật ví','refresh'),
                                dict(text='✏️ Sửa tài khoản' if target else '🏦 Thêm tài khoản',callback_data='nav:bank')])
                if not arg and (reports := case_view.shortcuts(db, history, button)):
                    buttons += reports
                    lines.append('Xem lệnh cũ hơn bằng /rut kèm mã, ví dụ /rut L87.')
    except (ApiError,InvalidTag,ValueError,sqlite3.Error,OSError,InputError) as exc:
        lines=[str(exc) if isinstance(exc,InputError) else
               'Chưa thể thực hiện. Kiểm tra ngân hàng, số dư và phiếu đang mở bằng /rut.']
        buttons=[]
    # Only report success after the writer has committed.
    show_result(api, owner, '\n\n'.join(filter(None,lines)), buttons, review_id)


def callback(ui,api,cb):
    owner=cb.get('from',{}).get('id')
    chat=cb.get('message',{}).get('chat',{})
    match=re.fullmatch(r'rut:(refresh|amount:(?:1000|2000)|cancel:[1-9][0-9]{0,17}|(?:confirm|edit):[0-9a-f]{32}'
                       r'|(?:case|ask):[1-9][0-9]{0,17}|(?:unseen|account):[1-9][0-9]{0,17}:[0-9]{1,9})',cb['data'])
    if not match or type(owner) is not int or chat.get('type')!='private' or chat.get('id')!=owner:
        return
    try:
        api.call('answerCallbackQuery',{'callback_query_id':cb['id']})
    except TelegramError:
        pass
    action,_,arg=match[1].partition(':')
    if action in ('case','ask','unseen','account'):
        return case_view.show(ui,api,owner,action,arg,cb['message'].get('message_id'))
    if action == 'edit':
        draft = ui.payout_drafts.get(owner)
        if draft and draft[0] == arg and draft[1] > time.time():
            return bank_step(ui, api, owner, 'start', resume=str(draft[2]))
        return api.call('sendMessage',dict(chat_id=owner,text='Phiên đã hết hạn. Hãy mở lại /rut.'))
    handle(ui,api,owner,'/rut' if action=='amount' else action,arg)



def deliver(db,api):
    if not db.execute("SELECT 1 FROM sqlite_master WHERE name='live_payout_notices'").fetchone():
        return False
    now=int(time.time())
    r=db.execute("""SELECT p.* FROM live_payout_notices n JOIN live_payouts p ON p.id=n.payout
                    WHERE n.due<=? ORDER BY p.id LIMIT 1""",(now,)).fetchone()
    if not r:
        return False
    with db:
        if not db.execute('UPDATE live_payout_notices SET due=? WHERE payout=? AND due<=?',
                          (now+120,r['id'],now)).rowcount:
            return False
        # Read in the same transaction as the claim. A later outcome queues a message of its own.
        r=db.execute('SELECT * FROM live_payouts WHERE id=?',(r['id'],)).fetchone()
        shown=payout_cases.attach(db,[dict(r)])[0]
    if (not accounts.locked(db,r['owner']) and db.execute(
            'SELECT 1 FROM live_order_subscribers WHERE owner=?',(r['owner'],)).fetchone()):
        report=shown.get('case')
        panel={}
        text=f"Rút LIVE · L{r['id']} · {money(r['amount'])}\n{state_name(shown)}\nXem chi tiết bằng /rut"
        if shown.get('refunded'):
            text=f"💰 Lệnh rút L{r['id']}\n{payout_cases.refund_text(r['amount'])}"
        elif report:
            text=f"💬 Yêu cầu kiểm tra lệnh rút L{r['id']} đã có trả lời."
        if shown.get('refunded') or report:
            panel=dict(reply_markup={'inline_keyboard':[[button('Xem yêu cầu' if report else 'Xem lệnh rút',f"case:{r['id']}")]]})
        if r['state']=='declined' and r['reason']:
            text += "\nLý do từ quản trị viên: " + r['reason']
        try:
            # The customer reported again before the answer was sent, so there is no outcome to tell.
            if shown.get('refunded') or not report or report['state']=='done':
                api.call('sendMessage',dict(panel,chat_id=r['owner'],text=text,protect_content=True),timeout=5)
        except TelegramError as exc:
            if exc.code!=403:
                with db:
                    db.execute('UPDATE live_payout_notices SET due=? WHERE payout=? AND due=?',
                               (now+max(120,exc.retry_after),r['id'],now+120))
                return True
    with db:
        # A newer outcome that was queued meanwhile stays in the queue.
        db.execute('DELETE FROM live_payout_notices WHERE payout=? AND due=?',(r['id'],now+120))
    return True


BANK_OPTIONS = tuple(payouts.BANK_CODES)
PAGE_SIZE = 10


BACK = '⬅️ Quay lại'
CANCEL = '❌ Hủy bỏ'


def bank_step(ui, api, owner, action, message=None, *, quick='', resume='', review_id=None):
    now = time.monotonic()
    ui.bank_drafts = {k:v for k,v in ui.bank_drafts.items() if v['until'] > now}
    draft = ui.bank_drafts.get(owner)
    if message and message.get('message_id'):
        try:
            api.call('deleteMessage', {'chat_id':owner, 'message_id':message['message_id']})
        except TelegramError:
            pass

    def send(text, markup):
        return api.call('sendMessage', dict(chat_id=owner, text=text, protect_content=True,
                                             reply_markup=markup))

    def inline(text, rows):
        return send(text, {'inline_keyboard':rows})

    def menu(text):
        return send(text, ui.menu(owner))

    if action == 'start':
        editing = has_bank(ui.store.db, owner)
        draft = dict(token=secrets.token_hex(8), until=now+300, step='choose',
                     title='Sửa tài khoản ngân hàng' if editing else 'Thêm tài khoản ngân hàng',
                     resume=resume)
        ui.bank_drafts[owner] = draft
        ui.payout_drafts.pop(owner, None)
    elif not draft:
        return menu('Phiên nhập đã hết hạn hoặc đã kết thúc. Mở /rut để xem tài khoản đang dùng, '
                    'hoặc /nganhang để nhập lại.')
    elif action != 'input':
        token, _, action = action.partition(':')
        if token != draft['token']:
            return inline('Nút cũ đã hết hiệu lực.', [[dict(text='🏦 Nhập lại', callback_data='nav:bank')]])

    def choice(label, code):
        return dict(text=label, callback_data=f"bank:{draft['token']}:{code}")

    def prompt(step, error=''):
        draft['step'] = step
        if step == 'manual':
            text = '🏦 Bước 1/3 · Nhập tên ngân hàng hoặc tên viết tắt.'
            example = 'MB Bank hoặc VCB'
        elif step == 'number':
            text = (f"💳 Bước 2/3 · {draft['bank']}\nNhập số tài khoản nhận tiền gồm 6–20 chữ số. "
                    "Không nhập số thẻ, PIN hoặc OTP.")
            example = '0123456789'
        else:
            text = ('👤 Bước 3/3 · Tên chủ tài khoản\nNhập họ và tên IN HOA, KHÔNG DẤU theo ngân hàng. '
                    'Bot sẽ tự chuyển thành chữ in hoa, bỏ dấu và khoảng trắng thừa.')
            example = 'NGUYEN VAN AN'
        return send((error+'\n\n' if error else '')+text,
                    dict(keyboard=[[BACK, CANCEL]], resize_keyboard=True, one_time_keyboard=True,
                         input_field_placeholder='Ví dụ: '+example))

    def review():
        # Rotate the token so an earlier confirmation cannot save a revised draft.
        draft.update(step='confirm', token=secrets.token_hex(8))
        menu('Kiểm tra kỹ tên và số tài khoản trước khi lưu. Chưa có tiền nào bị trừ.')
        return inline(f"✅ XÁC NHẬN TÀI KHOẢN NGÂN HÀNG\n\n🏦 Ngân hàng: {draft['bank']}\n"
                      f"💳 Số tài khoản: {draft['number']}\n👤 Chủ tài khoản: {draft['holder']}",
                      [[choice('✅ Xác nhận lưu','save')], [choice('✏️ Sửa thông tin','edit')],
                       [choice(CANCEL,'cancel')]])

    value = message['text'].strip() if message else ''
    if value == CANCEL or action == 'cancel':
        ui.bank_drafts.pop(owner, None)
        return menu('Đã hủy. Thông tin đã lưu vẫn giữ nguyên.')
    if value == BACK:
        if draft['step'] == 'holder':
            return prompt('number')
        menu('Chọn lại ngân hàng nhận tiền.')
        action = 'page0'
        draft['step'] = 'choose'
    if action == 'edit' and draft['step'] == 'confirm':
        draft.update(step='edit', token=secrets.token_hex(8))
        return inline('Bạn muốn sửa thông tin nào?', [
            [choice('🏦 Ngân hàng', 'changebank')], [choice('💳 Số tài khoản', 'number')],
            [choice('👤 Tên chủ tài khoản', 'holder')], [choice(CANCEL,'cancel')]])
    if draft['step'] == 'edit':
        if action in ('number','holder'):
            return prompt(action)
        if action == 'changebank':
            draft['step'] = 'choose'
            action = 'page0'
    if action == 'save' and draft['step'] == 'confirm':
        ui.bank_drafts.pop(owner)
        target = dict(bank=draft['bank'].replace(' ', ''), number=draft['number'], holder=draft['holder'])
        return handle(ui, api, owner, '/nganhang', draft['resume'], destination=target, review_id=review_id)

    if quick:
        # Allow both "MB" and multi-word bank names without losing leading zeros.
        parts = quick.split()
        for bank_words in range(min(3,len(parts)),0,-1):
            name = payouts.BANK_NAMES.get(''.join(parts[:bank_words]).lower())
            if name:
                value = name
                break
        else:
            return prompt('manual','Chưa hỗ trợ ngân hàng này. Hãy nhập lại.')
    elif draft['step'] == 'choose' and (action == 'start' or re.fullmatch(r'page[0-9]{1,2}', action)):
        pages = (len(BANK_OPTIONS) + PAGE_SIZE - 1) // PAGE_SIZE
        page = 0 if action == 'start' else int(action[4:])
        if page >= pages:
            return menu('Trang không hợp lệ.')
        start = page * PAGE_SIZE
        choices = [choice(name, str(i)) for i, name in enumerate(BANK_OPTIONS[start:start+PAGE_SIZE], start)]
        rows = [choices[i:i+2] for i in range(0, len(choices), 2)]
        nav = []
        if page:
            nav.append(choice('‹ Trước', f'page{page-1}'))
        if page + 1 < pages:
            nav.append(choice('Sau ›', f'page{page+1}'))
        if nav:
            rows.append(nav)
        rows.append([choice('⌨ Nhập tên', 'manual'), choice('✖ Hủy','cancel')])
        return inline(f"🏦 Bước 1/3 · {draft['title']}\nChọn ngân hàng nhận tiền · Trang {page+1}/{pages}\n"
                      "Chọn ⌨ Nhập tên để tìm ngân hàng khác. Phiên có hiệu lực 5 phút.", rows)
    elif draft['step'] == 'choose' and action == 'manual':
        return prompt('manual')
    elif draft['step'] == 'choose' and action in map(str, range(len(BANK_OPTIONS))):
        value = BANK_OPTIONS[int(action)]
    elif not message:
        return menu('Nút không còn hiệu lực.')

    if draft['step'] in ('choose','manual'):
        name = payouts.BANK_NAMES.get(''.join(value.lower().split()))
        if not name:
            return prompt('manual','Chưa hỗ trợ ngân hàng này. Nhập lại tên hoặc quay lại danh sách.')
        draft.update(bank=name, step='number')
        if not quick or len(parts) == bank_words:
            return prompt('number')
        value = parts[bank_words]
    if draft['step'] == 'number':
        if not re.fullmatch('[0-9]{6,20}', value) or not value.strip('0'):
            return prompt('number','Số tài khoản không hợp lệ. Vui lòng nhập lại.')
        draft.update(number=value, step='holder')
        if not quick or len(parts) == bank_words+1:
            return prompt('holder')
        value = ' '.join(parts[bank_words+1:])
    if draft['step'] == 'holder':
        try:
            draft['holder'] = holder_name(value)
        except ApiError:
            return prompt('holder','Tên chưa hợp lệ. Chỉ dùng chữ cái và khoảng trắng, từ 2 đến 100 ký tự.')
        return review()
    return menu('Hãy chọn Xác nhận lưu, Sửa thông tin hoặc Hủy bỏ ở trên.')
