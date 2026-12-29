"""Telegram presentation for the private admin reconciliation flow."""
import re
from datetime import datetime

from .core import InputError, money
from .product import VIETNAM
from .settlement import SOURCE, eligible, entries, valid_code

BUTTON = '🧾 Đối soát'
HELP = ('🧾 Đối soát hoa hồng\n'
        'Chỉ xác nhận khi đã kiểm tra bảng kê và tiền vào ngân hàng. Bot không đọc tài khoản ngân hàng.\n\n'
        'Gửi một tin theo mẫu, mỗi checkout một dòng\n'
        '/settle MA_KY MA_GIAO_DICH THUC_NHAN KHAU_TRU\n'
        'MA_CHECKOUT HOA_HONG_SAU_MCN\n\n'
        'Nhập số nguyên đồng. Khấu trừ lấy từ bảng kê, không nhập phí của khách. '
        'Dùng mã tham chiếu duy nhất, không gửi số tài khoản, sao kê hay OTP.\n'
        'Xem các kỳ đã xác nhận với /settle history.\nĐơn tạm giữ sau điều chỉnh · /settle review')


def page_number(parts):
    if len(parts) == 2:
        return 1
    if len(parts) != 3 or not re.fullmatch('[1-9][0-9]{0,6}', parts[2]):
        raise InputError('Số trang không hợp lệ.')
    return int(parts[2])


def pending(db, page):
    rows = db.execute(SOURCE.format(extra='') + """
        LEFT JOIN live_credits c ON c.checkout=o.checkout
        WHERE c.checkout IS NULL AND o.disputed=0 AND o.status='completed'
        ORDER BY d.completed,o.checkout""")
    items = [r for r in rows if eligible(r)]
    offset = (page-1)*20
    lines = [HELP, f"{len(items)} checkout đủ điều kiện kiểm tra · Trang {page}"]
    for row in items[offset:offset+20]:
        lines.append(f"{row['checkout']} {row['net']}  ·  Hoàn {money(row['share'])}")
    if len(items) > offset+20:
        lines.append(f'Xem tiếp bằng /settle list {page+1}')
    if not items:
        lines.append('Chưa có đơn hoàn thành, đã duyệt hoa hồng và đủ số liệu chờ đối soát.')
    return '\n'.join(lines)


def review(db, page):
    items = [row for row, ok in entries(db) if not ok]
    offset = (page-1)*15
    lines = [f'Đang giữ để kiểm tra lại · {len(items)} đơn', 'Xem kỳ gốc bằng /settle view MA_KY']
    for row in items[offset:offset+15]:
        lines.append(f"{row['batch']} · {row['checkout']} · Đã ghi có {money(row['original_share'])}")
    if len(items) > offset+15:
        lines.append(f'/settle review {page+1}')
    return '\n'.join(lines)


def history(db, page):
    rows = db.execute("""SELECT batch,confirmed,received FROM live_settlements WHERE received IS NOT NULL
                         ORDER BY confirmed DESC,rowid DESC LIMIT 16 OFFSET ?""", ((page-1)*15,)).fetchall()
    lines = ['🧾 Lịch sử đối soát', 'Xem chi tiết bằng /settle view MA_KY']
    for row in rows[:15]:
        saved = datetime.fromtimestamp(row['confirmed'], VIETNAM)
        lines.append(f"{saved:%d/%m/%Y} · {row['batch']} · {money(row['received'])}")
    if len(rows)>15:
        lines.append(f'/settle history {page+1}')
    if not rows:
        lines.append('Chưa có kỳ nào ở trang này.')
    return '\n'.join(lines)


def receipt(db, batch, page=1):
    row = db.execute('SELECT * FROM live_settlements WHERE batch=?', (batch,)).fetchone()
    if not row:
        raise InputError('Không tìm thấy kỳ đã xác nhận.')
    saved = datetime.fromtimestamp(row['confirmed'], VIETNAM)
    credits = list(entries(db, batch=batch))
    total = sum(c['original_share'] for c, _ in credits)
    held = sum(not ok for _, ok in credits)
    lines = [f'✅ Đã xác nhận kỳ {batch}', f'{saved:%H:%M %d/%m/%Y} · Giờ Việt Nam',
             'Tự động cộng ví theo hoa hồng, chưa xác nhận tiền về' if row['received'] is None else f"Thực nhận {money(row['received'])} · Khấu trừ {money(row['deductions'])}",
             f'Ghi có ban đầu cho {len(credits)} đơn · {money(total)}',
             f'Đang giữ để kiểm tra lại · {held} đơn',
             'Chưa chuyển tiền cho khách.', f'Xem sổ · /ledger batch {batch}']
    start = (page-1)*20
    for c, ok in credits[start:start+20]:
        state = 'Khớp' if ok else 'Cần kiểm tra'
        lines.append(f"{c['checkout']} · {money(c['original_share'])} · {state}")
    if len(credits)>start+20:
        lines.append(f'/settle view {batch} {page+1}')
    return '\n'.join(lines)


def command(service, actor, text, panel):
    service.authorize(actor)
    parts = text.split()
    db = service.db
    if text == BUTTON or len(parts) == 1:
        return pending(db, 1)
    views = {'history': history, 'list': pending, 'review': review}
    if parts[1] in views and len(parts) <= 3:
        return views[parts[1]](db, page_number(parts))
    if parts[1] == 'view' and len(parts) in (3,4) and valid_code(parts[2]):
        return receipt(db, parts[2].upper(), page_number(parts[1:]))
    draft = service.preview(actor, text)
    customer_count = len({c.owner for c in draft.credits})
    lines = [f'🧾 Kiểm tra kỳ {draft.batch}', f'Mã giao dịch · …{parts[2][-4:]}',
             f'{len(draft.credits)} đơn · {customer_count} khách',
             f'Hoa hồng sau MCN · {money(draft.received + draft.deductions)}',
             f'Khấu trừ theo bảng kê · {money(draft.deductions)}',
             f'Thực nhận · {money(draft.received)}',
             f'Ghi có cho khách · {money(draft.total)}',
             f'Chênh lệch · {money(draft.received - draft.total)}', '']
    for c in draft.credits:
        lines.append(f'{c.checkout} · {money(c.net)} → {money(c.share)}')
    lines += ['', 'Đối chiếu đúng kỳ, từng mã đơn và giao dịch báo có trước khi bấm. '
              'Xác nhận chỉ ghi có trong Ví. Bản xem trước có hiệu lực 10 phút.']
    preview = '\n'.join(lines)
    if len(preview.encode('utf-16-le')) > 7900:
        service.pending.pop(actor, None)
        raise InputError('Kỳ này quá dài để kiểm tra trọn vẹn trong một tin. Chưa ghi có. Không tách cùng một giao dịch.')
    return panel(preview, {'inline_keyboard': [[
        {'text': '✅ Đã nhận tiền', 'callback_data': f'settle:{draft.token}:confirm'},
        {'text': 'Hủy', 'callback_data': f'settle:{draft.token}:cancel'}]]})
