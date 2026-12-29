"""Telegram view of one withdrawal and its report. Buttons carry only numbers."""
import sqlite3
import time

from . import accounts, live_payout as payouts, payout_cases as cases
from .api_reader import ApiError
from .core import InputError, money
from .live_health import local_time as stamp

STEPS = {'sent': 'Đã gửi yêu cầu', 'again': 'Bạn báo vẫn chưa nhận được', 'done': 'Đã trả lời'}
ERRORS = {'case_changed': 'Yêu cầu đã có thay đổi. Dưới đây là nội dung mới nhất.',
          'refunded': 'Lệnh này đã được hoàn vào ví.',
          'report_closed': 'Đã quá 30 ngày từ lúc ghi nhận chuyển khoản.',
          'not_paid': 'Lệnh này chưa được ghi nhận đã chuyển.'}


def shortcuts(db, history, button):
    """Buttons under the wallet: every open or answered report, and the two latest transfers."""
    rows, fresh = [], 0
    for r in cases.attach(db, [dict(r) for r in history]):
        if 'case' in r:
            rows.append([button(f"Xem yêu cầu L{r['id']}", f"case:{r['id']}")])
        elif r.get('can_report') and fresh < 2:
            fresh += 1
            rows.append([button(f"Chưa nhận được tiền · L{r['id']}", f"ask:{r['id']}")])
    return rows


def describe(r, state):
    lines = [f"🧾 Lệnh rút L{r['id']}", f"{money(r['amount'])} · {state}\n{r['bank']} ••••{r['suffix']}"]
    if r.get('refunded'):
        lines.append(f"Đã hoàn vào ví · {stamp(r['refunded'])}\n{cases.refund_text(r['amount'])}")
    elif r['state'] == 'paid':
        lines.append(f"Ghi nhận đã chuyển · {stamp(r['updated'])}\nNội dung · HOANPHI L{r['id']}\n"
                     f"Mã giao dịch · {r['reference']}")
    elif r['reason']:
        lines.append('Lý do: '+r['reason'])
    return lines


def progress(c, refunded):
    lines = [f"🔎 Báo chưa nhận tiền · {cases.STATES['refund' if refunded else c['state']]}",
             '\n'.join(f"✓ {cases.STATES['refund'] if e.get('refund') else STEPS[e['kind']]} · {stamp(e['happened'])}"
                       for e in c['events'])]
    if c['state'] == 'new':
        lines.append(f"Hoàn Phí sẽ kiểm tra lại lệnh này. Dự kiến phản hồi trước {stamp(c['due'])}.")
    elif not refunded:
        lines.append('💬 '+c['reply'])
    return lines


def show(ui, api, owner, action, arg, review_id=None):
    from .payout_telegram import button, show_result, state_name
    number, _, version = arg.partition(':')
    number, notice, buttons = int(number), '', []
    try:
        with payouts.writer(ui.pair_store.live_path) as db:
            if accounts.locked(db, owner) or not ui.store.registered(owner):
                raise InputError('Kiểm tra tài khoản bằng /start.')
            if action in cases.REASONS:
                try:
                    cases.report(db, owner, number, action, '', int(version), 'telegram', int(time.time()))
                except ApiError as exc:
                    notice = ERRORS.get(exc.code, '')
            r = cases.find(db, owner, number)
        if not r:
            raise InputError(f'Không tìm thấy lệnh L{number} trong ví của bạn.')
        lines, c = [notice, *describe(r, state_name(r))], r.get('case')
        if action == 'ask' and r.get('can_report'):
            lines.append('Trước khi gửi, hãy tìm giao dịch này trong ứng dụng ngân hàng. '
                         'Nếu không thấy, chọn một mục bên dưới để gửi yêu cầu kiểm tra.')
            buttons += [[button(text, f"{why}:{number}:{c['version'] if c else 0}")]
                        for why, text in cases.REASONS.items()]
            buttons.append([button('⬅️ Quay lại', f'case:{number}')])
        else:
            if c:
                lines += progress(c, r.get('refunded'))
            if r.get('can_report'):
                buttons.append([button('Vẫn chưa nhận được tiền' if c else 'Chưa nhận được tiền', f'ask:{number}')])
            elif c and c['state'] == 'new':
                buttons.append([button('Cập nhật', f'case:{number}')])
            elif r['state'] == 'paid' and not r.get('refunded'):
                lines.append('Đã quá 30 ngày nên không gửi được yêu cầu mới. Hãy liên hệ trực tiếp Hoàn Phí.')
            buttons.append([button('⬅️ Về ví', 'refresh')])
    except (InputError, sqlite3.Error, OSError) as exc:
        lines = [str(exc) if isinstance(exc, InputError) else 'Chưa thể thực hiện. Mở lại bằng /rut.']
        buttons = []
    show_result(api, owner, '\n\n'.join(filter(None, lines)), buttons, review_id)
