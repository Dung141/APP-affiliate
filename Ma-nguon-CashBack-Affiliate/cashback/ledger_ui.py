"""Read-only private admin views of settlement movements."""
from datetime import datetime
import re

from .core import InputError, money
from .product import VIETNAM
from .settlement import entries, prizes, valid_code, wallet
from .wallet_ledger import REASONS, audit

BUTTON = '📒 Sổ giao dịch'
PAGE_SIZE = 10
HELP = ('/ledger history · Giao dịch gần đây\n'
        '/ledger held · Các đơn đang tạm giữ\n'
        '/ledger user ID · Đối chiếu Ví của khách\n'
        '/ledger order CHECKOUT · Truy nguồn một đơn\n'
        '/ledger batch MA_KY · Xem một kỳ\n'
        '/ledger check ID SO_TIEN · Kiểm tra thử, nhập nguyên đồng')
LABEL = {'credit': 'Ghi có', 'hold': 'Tạm giữ', 'restore': 'Khôi phục'}


def timestamp(value):
    return datetime.fromtimestamp(value, VIETNAM).strftime('%d/%m/%Y %H:%M')


def number(value, limit=18):
    if not re.fullmatch('[1-9][0-9]{0,' + str(limit-1) + '}', value):
        raise InputError('Dùng số nguyên dương, không có dấu phân cách. Xem /ledger.')
    return int(value)


def summary(db, owner, syncing, amount=None):
    report = audit(db, entries(db, owner), owner)
    lines = ['📒 Sổ giao dịch' + (f' · Khách {owner}' if owner else ' · Toàn hệ thống')]
    if owner is None:
        batches, received = db.execute('SELECT count(*),coalesce(sum(received),0) FROM live_settlements WHERE received IS NOT NULL').fetchone()
        lines.append(f'Thực nhận do Admin xác nhận · {money(received)} · {batches} kỳ')
    bonus = prizes(db, owner)
    available = report.available + bonus
    if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='live_payouts'").fetchone():
        owners = [owner] if owner is not None else [r[0] for r in db.execute('SELECT DISTINCT owner FROM live_credits')]
        funds = [wallet(db, uid) for uid in owners]
        available = sum(f['available_vnd'] for f in funds)
        lines.extend([f"Giữ để rút · {money(sum(f.get('reserved_vnd',0) for f in funds))}",
                      f"Đã chuyển · {money(sum(f.get('paid_vnd',0) for f in funds))}",
                      f"Thiếu sau điều chỉnh · {money(sum(f.get('deficit_vnd',0) for f in funds))}"])
    lines += [f'Ghi có ban đầu · {money(report.credited)} · {report.orders} đơn',
              f'Tạm giữ sau điều chỉnh · {money(report.held)} · {report.reviews} đơn',
              f'Ghi có còn hiệu lực · {money(report.available)}',
              f'Khả dụng theo Ví · {money(available)}']
    if bonus:
        lines.insert(-1, f'Thưởng xếp hạng đã cộng · {money(bonus)}')
    if not report.balanced:
        lines += ['🔴 Lệch dữ liệu. Tạm dừng ghi có và kiểm tra lại.',
                  'Cần kiểm tra · ' + ', '.join(sorted(report.issues)[:6])]
    elif report.reviews:
        lines.append('🟡 Sổ khớp Ví. Có đơn đang giữ, xem /settle review.')
    elif report.orders:
        lines.append('🟢 Sổ khớp Ví theo từng đơn.')
    else:
        lines.append('Chưa có đơn đã ghi có.')
    last = db.execute('SELECT last_sync FROM live_settings WHERE singleton=1').fetchone()[0]
    failed = db.execute("SELECT 1 FROM live_health WHERE channel='sync' AND failures>0").fetchone()
    lines.append('Đồng bộ gần nhất · ' + (timestamp(last) if last else 'Chưa có dữ liệu'))
    if syncing or failed:
        lines.append('Đang đồng bộ, vui lòng đợi.' if syncing else 'Lần đồng bộ mới nhất bị lỗi. Xem /status.')
    if amount is not None:
        lines.append(f'\nKiểm tra thử · {money(amount)}')
        if not report.balanced or report.reviews or syncing or failed or not last:
            lines.append('Chưa đủ điều kiện kiểm tra số dư.')
        elif amount > available:
            lines.append(f'🔴 Vượt số dư {money(amount - available)}.')
        else:
            lines.append(f'Đủ số dư. Dự kiến còn {money(available - amount)}.')
        lines.append('Chỉ kiểm tra số dư. Chưa xác minh ngân hàng, chưa giữ hoặc chuyển tiền.')
    return lines


def history(db, action, value, page, buttons):
    columns = {'user':'owner', 'order':'checkout', 'batch':'batch'}
    query = 'SELECT * FROM live_ledger'
    args = []
    command = '/ledger ' + action
    if action == 'held':
        query += """ WHERE kind='hold' AND id IN
                     (SELECT max(id) FROM live_ledger GROUP BY checkout)"""
    if action in columns:
        query += ' WHERE ' + columns[action] + '=?'
        args.append(value)
        command += ' ' + str(value)
    rows = db.execute(query + ' ORDER BY id DESC LIMIT ? OFFSET ?',
                      (*args, PAGE_SIZE+1, (page-1)*PAGE_SIZE)).fetchall()
    lines = [f'📋 Biến động số dư · Trang {page} · Giờ Việt Nam']
    for row in rows[:PAGE_SIZE]:
        kind = row['kind']
        sign = '−' if kind == 'hold' else '+'
        actor = f"Admin {row['actor']}" if row['actor'] is not None else 'Hệ thống'
        lines.extend([f"#{row['id']} · {LABEL[kind]} {sign}{money(row['amount'])} · {timestamp(row['happened'])}",
                      f"Khách {row['owner']} · Đơn {row['checkout']} · Kỳ {row['batch']}",
                      f"{actor} · {REASONS.get(row['reason'], 'Cần kiểm tra')}"])
    if not rows:
        lines.append('Chưa có giao dịch ở trang này.')
    if len(rows)>PAGE_SIZE:
        lines.append(f'Xem tiếp · {command} {page+1}')
    guests = list(dict.fromkeys(r['owner'] for r in rows[:PAGE_SIZE])) if action != 'user' else []
    for i in range(0,len(guests),2):
        buttons.append([button(f'Ví khách {uid}', f'user:{uid}:1') for uid in guests[i:i+2]])
    if action in ('history','held','user'):
        target = f'user:{value}' if action == 'user' else action
        pages = []
        if page > 1:
            pages.append(button('‹ Trang trước', f'{target}:{page-1}'))
        if len(rows) > PAGE_SIZE:
            pages.append(button('Trang sau ›', f'{target}:{page+1}'))
        if pages:
            buttons.append(pages)
    return lines


def button(label, target):
    return {'text': label, 'callback_data': 'ledger:' + target}


def command(service, actor, text, syncing, buttons):
    service.authorize(actor)
    db = service.db
    parts = text.split()
    if text == BUTTON or len(parts) == 1:
        return '\n'.join(summary(db, None, syncing) + ['', HELP])
    action = parts[1].lower()
    if action in ('history', 'held') and len(parts) in (2,3):
        return '\n'.join(history(db, action, None, number(parts[2],7) if len(parts)==3 else 1, buttons))
    if action not in ('user','check','order','batch') or len(parts) not in (3,4):
        raise InputError(HELP)
    value = parts[2]
    lines = []
    if action in ('user','check'):
        value = number(value, 19)
        if value > 2**63-1 or not service.store.registered(value):
            raise InputError('Không tìm thấy khách đã đăng ký.')
        if action == 'check':
            if len(parts) != 4:
                raise InputError(HELP)
            return '\n'.join(summary(db, value, syncing, number(parts[3],16)))
        lines = summary(db, value, syncing) + ['']
    elif action == 'batch':
        if not valid_code(value):
            raise InputError(HELP)
        value = value.upper()
    else:
        number(value,32)
    return '\n'.join(lines + history(db, action, value, number(parts[3],7) if len(parts)==4 else 1, buttons))


def view(service, actor, text, syncing, panel):
    buttons = []
    content = command(service, actor, text, syncing, buttons)
    if panel is None:
        return content
    buttons.append([button('Lịch sử', 'history:1'), button('Đang giữ', 'held:1')])
    buttons.append([button('Tổng quan', 'overview')])
    return panel(content, {'inline_keyboard': buttons})
