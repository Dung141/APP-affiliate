"""Mock purchase and withdrawal records. Only approved purchases fund the wallet."""
import json
import re
import unicodedata
import uuid

from .core import CASHBACK_RATE_KEY, InputError, cashback, money


MOCK_COMMISSION = 20000
WITHDRAWAL_STATES = {
    'draft': 'Chờ xác nhận', 'pending': 'Chờ quản trị tiếp nhận', 'processing': 'Đang xử lý',
    'paid': 'Đã thanh toán giả lập', 'rejected': 'Đã từ chối', 'cancelled': 'Đã hủy',
    'checking': 'Chờ tra soát', 'failed': 'Chuyển thử thất bại',
    'disputed': 'Đang tra soát khoản đã chi', 'returned': 'Tiền đã trả về ví',
    'delivered': 'Đã xác minh khách nhận tiền',
}


class MockWallet:
    def __init__(self, service, admins):
        self.db = service.db
        self.admins = frozenset(admins)
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS mock_customers(owner INTEGER PRIMARY KEY);
            CREATE TABLE IF NOT EXISTS mock_purchases(
                id INTEGER PRIMARY KEY, link TEXT NOT NULL UNIQUE REFERENCES links(id),
                owner INTEGER NOT NULL, commission INTEGER NOT NULL, credit INTEGER NOT NULL,
                state TEXT NOT NULL DEFAULT 'pending' CHECK(state IN ('pending','approved','rejected')),
                reviewer INTEGER, created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
            CREATE TABLE IF NOT EXISTS mock_withdrawals(
                id INTEGER PRIMARY KEY, owner INTEGER NOT NULL, request TEXT NOT NULL,
                amount INTEGER NOT NULL CHECK(amount>0), bank TEXT NOT NULL, account TEXT NOT NULL,
                holder TEXT NOT NULL, state TEXT NOT NULL DEFAULT 'draft'
                CHECK(state IN ('draft','pending','processing','paid','rejected','cancelled')),
                reviewer INTEGER, receipt TEXT UNIQUE, created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(owner,request));
            CREATE TABLE IF NOT EXISTS mock_withdrawal_forms(
                owner INTEGER PRIMARY KEY, answers TEXT NOT NULL DEFAULT '[]',
                last_update INTEGER, draft_id INTEGER REFERENCES mock_withdrawals(id),
                active INTEGER NOT NULL DEFAULT 1);
            CREATE TABLE IF NOT EXISTS mock_notices(
                id INTEGER PRIMARY KEY, recipient INTEGER NOT NULL, body TEXT NOT NULL,
                buttons TEXT NOT NULL, attempts INTEGER NOT NULL DEFAULT 0,
                due INTEGER NOT NULL DEFAULT 0);
            CREATE TABLE IF NOT EXISTS mock_events(
                id INTEGER PRIMARY KEY, kind TEXT NOT NULL, subject INTEGER NOT NULL,
                actor INTEGER NOT NULL, action TEXT NOT NULL, reason TEXT,
                created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
            CREATE INDEX IF NOT EXISTS mock_events_subject ON mock_events(kind,subject,id);
            CREATE INDEX IF NOT EXISTS mock_notices_recipient ON mock_notices(recipient,id);
            CREATE TABLE IF NOT EXISTS mock_adjustments(
                id INTEGER PRIMARY KEY, purchase INTEGER NOT NULL REFERENCES mock_purchases(id),
                request INTEGER NOT NULL UNIQUE, delta INTEGER NOT NULL CHECK(delta!=0),
                reason TEXT NOT NULL, actor INTEGER NOT NULL,
                created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
            CREATE TABLE IF NOT EXISTS mock_admin_inputs(
                actor INTEGER PRIMARY KEY, action TEXT NOT NULL, subject INTEGER NOT NULL);
            CREATE INDEX IF NOT EXISTS purchases_owner ON mock_purchases(owner,state);
            CREATE INDEX IF NOT EXISTS withdrawals_owner ON mock_withdrawals(owner,state);
        """)
        with self.db:
            self.db.execute('BEGIN IMMEDIATE')
            for table, additions in (
                ('mock_withdrawal_forms', {'active': 'INTEGER NOT NULL DEFAULT 1', 'edit_field': 'INTEGER'}),
                ('mock_withdrawals', {'case_status': "TEXT NOT NULL DEFAULT ''"}),
                ('mock_notices', {'last_error': 'INTEGER', 'for_admin': 'INTEGER'}),
            ):
                columns = {row['name'] for row in self.db.execute(f'PRAGMA table_info({table})')}
                for name, declaration in additions.items():
                    if name not in columns:
                        self.db.execute(f'ALTER TABLE {table} ADD COLUMN {name} {declaration}')

    def require_admin(self, actor):
        if actor not in self.admins:
            raise InputError('Chỉ quản trị viên được xử lý yêu cầu.')

    def apply_cashback_rate(self, actor, share_bps):
        self.require_admin(actor)
        if type(share_bps) is not int or not 0 <= share_bps <= 10000:
            raise InputError('Tỷ lệ hoàn phải từ 0% đến 100%.')
        with self.db:
            prompt = self.db.execute("DELETE FROM mock_admin_inputs WHERE actor=? AND action='rate'", (actor,))
            if not prompt.rowcount:
                raise InputError('Mở lại mục Tỷ lệ hoàn để thay đổi.')
            self.db.execute('''INSERT INTO runtime(key,value) VALUES(?,?)
                ON CONFLICT(key) DO UPDATE SET value=excluded.value''', (CASHBACK_RATE_KEY, str(share_bps)))
            self.event('settings', 0, actor, 'cashback_rate', str(share_bps))

    def register_customer(self, owner):
        with self.db:
            self.db.execute('INSERT OR IGNORE INTO mock_customers VALUES(?)', (owner,))

    def is_customer(self, owner):
        return self.db.execute('SELECT 1 FROM mock_customers WHERE owner=?', (owner,)).fetchone() is not None

    def _notify(self, recipients, body, buttons=(), *, admin=False):
        self.db.executemany('INSERT INTO mock_notices(recipient,body,buttons,for_admin) VALUES(?,?,?,?)',
                            [(recipient, body, json.dumps(buttons), int(admin)) for recipient in recipients])

    def event(self, kind, subject, actor, action, reason=None):
        self.db.execute('INSERT INTO mock_events(kind,subject,actor,action,reason) VALUES(?,?,?,?,?)',
                        (kind, subject, actor, action, reason))

    def events(self, kind, subject):
        return self.db.execute('SELECT * FROM mock_events WHERE kind=? AND subject=? ORDER BY id DESC LIMIT 8',
                               (kind, subject)).fetchall()

    def purchase(self, number, owner=None):
        row = self.db.execute('SELECT * FROM mock_purchases WHERE id=?', (number,)).fetchone()
        if row is None or (owner is not None and row['owner'] != owner):
            raise InputError('Không tìm thấy đơn. Mở lại danh sách đơn để kiểm tra.')
        return row

    def withdrawal(self, number, owner=None):
        row = self.db.execute('SELECT * FROM mock_withdrawals WHERE id=?', (number,)).fetchone()
        if row is None or (owner is not None and row['owner'] != owner):
            raise InputError('Không tìm thấy yêu cầu. Mở lại Lịch sử rút để kiểm tra.')
        return row

    def buy(self, actor, link_id):
        with self.db:
            self.db.execute('BEGIN IMMEDIATE')
            link = self.db.execute('SELECT share_bps FROM links WHERE id=? AND owner=?',
                                   (link_id, actor)).fetchone()
            if not link:
                raise InputError('Link này không thuộc tài khoản của bạn.')
            commission = MOCK_COMMISSION
            credit = cashback(commission, link['share_bps'])
            inserted = self.db.execute('''INSERT INTO mock_purchases(link,owner,commission,credit)
                VALUES(?,?,?,?) ON CONFLICT(link) DO NOTHING''', (link_id, actor, commission, credit))
            row = self.db.execute('SELECT * FROM mock_purchases WHERE link=?', (link_id,)).fetchone()
            if inserted.rowcount:
                self._notify(self.admins, purchase_text(row), purchase_buttons(row), admin=True)
            return row

    def review_purchase(self, actor, number, approve, reason=None):
        self.require_admin(actor)
        state = 'approved' if approve else 'rejected'
        with self.db:
            self.db.execute('BEGIN IMMEDIATE')
            row = self.purchase(number)
            if row['state'] != 'pending':
                return row
            if not approve:
                reason = validate_reason(reason)
            self.db.execute('''UPDATE mock_purchases SET state=?, reviewer=?
                WHERE id=? AND state='pending' ''', (state, actor, number))
            self.event('order', number, actor, state, reason)
            message = (f'✅ Đơn #{number} đã duyệt. Ví được cộng {money(row["credit"])}. '
                       f'Có thể rút {money(max(0, self.balance(row["owner"])[0]))}.'
                       if approve else f'Đơn #{number} bị từ chối. {reason} · Tiền hoàn 0 đ.')
            self._notify([row['owner']], message, [('Xem đơn', f'myorder:{number}'), ('Ví của tôi', 'wallet:0')])
            return self.purchase(number)

    def adjustments(self, number):
        return self.db.execute('SELECT * FROM mock_adjustments WHERE purchase=? ORDER BY id DESC',
                               (number,)).fetchall()

    def adjust_purchase(self, actor, number, request, delta, reason):
        self.require_admin(actor)
        with self.db:
            self.db.execute('BEGIN IMMEDIATE')
            row = self.purchase(number)
            if self.db.execute('SELECT 1 FROM mock_adjustments WHERE request=?', (request,)).fetchone():
                return
            if row['state'] != 'approved':
                raise InputError('Chỉ điều chỉnh đơn đã cộng ví.')
            reason = validate_reason(reason)
            total = row['credit'] + sum(item['delta'] for item in self.adjustments(number))
            if not 1 <= abs(delta) <= 10**12 or total + delta < 0:
                raise InputError(f'Đơn #{number} đang ghi nhận {money(total)}. Nhập mức điều chỉnh để tổng không âm.')
            self.db.execute('INSERT INTO mock_adjustments(purchase,request,delta,reason,actor) VALUES(?,?,?,?,?)',
                            (number, request, delta, reason, actor))
            available = self.balance(row['owner'])[0]
            note = f' · Cần đối soát {money(-available)}' if available < 0 else ''
            self._notify([row['owner']], f'Đơn #{number} · Điều chỉnh {delta:+,} đ · {reason}{note}'.replace(',', '.'),
                         [('Xem đơn', f'myorder:{number}'), ('Ví của tôi', 'wallet:0')])

    def balance(self, owner):
        row = self.db.execute("""SELECT
            (SELECT COALESCE(SUM(credit),0) FROM mock_purchases WHERE owner=:owner AND state='approved')
            + (SELECT COALESCE(SUM(a.delta),0) FROM mock_adjustments a JOIN mock_purchases p ON p.id=a.purchase
               WHERE p.owner=:owner),
            COALESCE(SUM(CASE WHEN state IN ('pending','processing') THEN amount ELSE 0 END),0),
            COALESCE(SUM(CASE WHEN state='paid' AND case_status!='returned' THEN amount ELSE 0 END),0)
            FROM mock_withdrawals WHERE owner=:owner""", {'owner': owner}).fetchone()
        credits, held, paid = row
        return credits - held - paid, held, paid

    def pending_credit(self, owner):
        return self.db.execute("SELECT COALESCE(SUM(credit),0) FROM mock_purchases WHERE owner=? AND state='pending'",
                               (owner,)).fetchone()[0]

    def draft(self, owner, request, text, *, update_id=None):
        parts = [part.strip() for part in text.split('|')]
        if len(parts) != 4:
            raise InputError('Nhập đủ bốn mục như ví dụ trên nút Rút tiền.')
        amount, bank, account, holder = parts
        answers = [validate_withdrawal_field(step, value)
                   for step, value in enumerate((bank, account, holder, amount))]
        with self.db:
            self.db.execute('BEGIN IMMEDIATE')
            row = self._save_draft(owner, request, answers)
            if update_id is not None and row['state'] == 'draft':
                self.db.execute("""UPDATE mock_withdrawals SET state='cancelled',case_status='revised'
                    WHERE owner=? AND state='draft' AND id!=?""", (owner, row['id']))
                self.db.execute('''INSERT INTO mock_withdrawal_forms(owner,answers,last_update,draft_id) VALUES(?,?,?,?)
                    ON CONFLICT(owner) DO UPDATE SET answers=excluded.answers,last_update=excluded.last_update,
                    draft_id=excluded.draft_id,active=1,edit_field=NULL''',
                                (owner, json.dumps(answers), update_id, row['id']))
            return row

    def _save_draft(self, owner, request, answers):
        bank, account, holder, amount = answers
        self.db.execute('''INSERT INTO mock_withdrawals(owner,request,amount,bank,account,holder)
            VALUES(?,?,?,?,?,?) ON CONFLICT(owner,request) DO NOTHING''',
                        (owner, request, amount, bank, account, holder))
        return self.db.execute('SELECT * FROM mock_withdrawals WHERE owner=? AND request=?',
                               (owner, request)).fetchone()

    def withdrawal_form(self, owner):
        return self.db.execute('''SELECT f.*, w.amount, w.bank, w.account, w.holder
            FROM mock_withdrawal_forms f LEFT JOIN mock_withdrawals w ON w.id=f.draft_id
            WHERE f.owner=?''', (owner,)).fetchone()

    def start_withdrawal_form(self, owner):
        with self.db:
            self.db.execute('BEGIN IMMEDIATE')
            if self.withdrawal_form(owner) is None:
                self.db.execute("""UPDATE mock_withdrawals SET state='cancelled',case_status='revised'
                    WHERE owner=? AND state='draft'""", (owner,))
                self.db.execute('INSERT INTO mock_withdrawal_forms(owner) VALUES(?)', (owner,))
            else:
                self.db.execute('UPDATE mock_withdrawal_forms SET active=1 WHERE owner=?', (owner,))
        return self.withdrawal_form(owner)

    def pause_withdrawal_form(self, owner):
        with self.db:
            self.db.execute('UPDATE mock_withdrawal_forms SET active=0 WHERE owner=? AND active=1', (owner,))

    def fill_withdrawal_form(self, owner, update_id, text):
        with self.db:
            self.db.execute('BEGIN IMMEDIATE')
            form = self.withdrawal_form(owner)
            if form is None or not form['active']:
                raise InputError('Bấm Rút tiền để bắt đầu.')
            if form['draft_id'] is not None or (form['last_update'] is not None and form['last_update'] >= update_id):
                return form
            answers = json.loads(form['answers'])
            editing = form['edit_field']
            step = len(answers) if editing is None else editing
            available = max(0, self.balance(owner)[0])
            value = validate_withdrawal_field(step, str(available) if step == 3 and text == 'Rút toàn bộ' else text)
            if editing is None:
                answers.append(value)
            else:
                answers[editing] = value
            number = None
            if len(answers) == 4:
                if answers[3] > available and step == 3:
                    raise InputError(f'Số tiền vượt quá số dư. Bạn có thể rút tối đa {money(available)}.')
                if answers[3] > available:
                    self.db.execute('''UPDATE mock_withdrawal_forms SET answers=?,last_update=?,edit_field=3
                        WHERE owner=?''', (json.dumps(answers), update_id, owner))
                    return self.withdrawal_form(owner)
                number = self._save_draft(owner, f'form:{update_id}', answers)['id']
                self.db.execute("""UPDATE mock_withdrawals SET state='cancelled',case_status='revised'
                    WHERE owner=? AND state='draft' AND id!=?""", (owner, number))
            self.db.execute('''UPDATE mock_withdrawal_forms SET answers=?,last_update=?,draft_id=?,edit_field=NULL
                WHERE owner=?''', (json.dumps(answers), update_id, number, owner))
            return self.withdrawal_form(owner)

    def edit_withdrawal(self, owner, number, field):
        with self.db:
            self.db.execute('BEGIN IMMEDIATE')
            row = self.withdrawal(number, owner)
            if row['state'] == 'draft':
                answers = [row[name] for name in ('bank', 'account', 'holder', 'amount')]
                self.db.execute("UPDATE mock_withdrawals SET state='cancelled',case_status='revised' WHERE id=?", (number,))
                self.db.execute('''INSERT INTO mock_withdrawal_forms(owner,answers,edit_field) VALUES(?,?,?)
                    ON CONFLICT(owner) DO UPDATE SET answers=excluded.answers,edit_field=excluded.edit_field,
                    active=1,draft_id=NULL''', (owner, json.dumps(answers), field))
            return self.withdrawal_form(owner)

    def back_withdrawal_form(self, owner, update_id):
        with self.db:
            self.db.execute('BEGIN IMMEDIATE')
            form = self.withdrawal_form(owner)
            if form is None or not form['active']:
                raise InputError('Bấm Rút tiền để tiếp tục bản nháp.')
            if form['draft_id'] is not None or (form['last_update'] is not None and form['last_update'] >= update_id):
                return form
            answers = json.loads(form['answers'])
            field = form['edit_field']
            if field is None:
                answers = answers[:-1]
            else:
                field = max(0, field - 1)
            self.db.execute('UPDATE mock_withdrawal_forms SET answers=?,last_update=?,edit_field=? WHERE owner=?',
                            (json.dumps(answers), update_id, field, owner))
            return self.withdrawal_form(owner)

    def cancel_withdrawal_form(self, owner):
        with self.db:
            self.db.execute("UPDATE mock_withdrawals SET state='cancelled' WHERE owner=? AND state='draft'", (owner,))
            self.db.execute('DELETE FROM mock_withdrawal_forms WHERE owner=?', (owner,))

    def confirm(self, owner, number, cancel=False, pending_cancel=False):
        with self.db:
            self.db.execute('BEGIN IMMEDIATE')
            row = self.withdrawal(number, owner)
            if cancel and row['state'] == ('pending' if pending_cancel else 'draft'):
                self.db.execute("UPDATE mock_withdrawals SET state='cancelled' WHERE id=?", (number,))
                self.db.execute('DELETE FROM mock_withdrawal_forms WHERE owner=? AND draft_id=?', (owner, number))
                reason = 'Khoản giữ đã trở lại số có thể rút.' if row['state'] == 'pending' else None
                self.event('withdrawal', number, owner, 'cancelled', reason)
                if row['state'] == 'pending':
                    self._notify(self.admins, f'R{number} · Khách đã hủy yêu cầu rút {money(row["amount"])}.',
                                 [('Xem yêu cầu', f'request:{number}')], admin=True)
                return self.withdrawal(number, owner)
            if cancel or row['state'] != 'draft':
                return row
            if row['amount'] > self.balance(owner)[0]:
                raise InsufficientBalance('Số dư vừa thay đổi. Cập nhật số tiền và xác nhận lại.')
            self.db.execute("UPDATE mock_withdrawals SET state='pending' WHERE id=?", (number,))
            self.db.execute('DELETE FROM mock_withdrawal_forms WHERE owner=? AND draft_id=?', (owner, number))
            self.event('withdrawal', number, owner, 'pending')
            row = self.withdrawal(number, owner)
            self._notify(self.admins, withdrawal_text(row, admin=True), withdrawal_buttons(row), admin=True)
            return row

    def review_withdrawal(self, actor, number, action, reason=None):
        self.require_admin(actor)
        # The base state determines wallet arithmetic. The case status records reconciliation.
        transitions = {
            ('pending', 'take'): ('processing', ''),
            ('pending', 'deny'): ('rejected', ''),
            ('processing', 'pay'): ('paid', ''),
            ('processing', 'check'): ('processing', 'checking'),
            ('processing', 'fail'): ('rejected', 'failed'),
            ('checking', 'verified'): ('paid', ''),
            ('checking', 'fail'): ('rejected', 'failed'),
            ('disputed', 'delivered'): ('paid', 'delivered'),
            ('disputed', 'returned'): ('paid', 'returned'),
        }
        with self.db:
            self.db.execute('BEGIN IMMEDIATE')
            row = self.withdrawal(number)
            status = withdrawal_status(row)
            target = transitions.get((status, action))
            if action == 'claim' and self.can_claim_withdrawal(row):
                target = ('processing', 'checking')
                reason = f'Quản trị {row["reviewer"]} hết quyền. Kiểm tra kết quả trước khi xử lý tiếp.'
            if target is None:
                return row
            if action != 'claim' and row['state'] == 'processing' and row['reviewer'] not in (None, actor):
                raise InputError('Một quản trị viên khác đang xử lý yêu cầu.')
            if action == 'take' and self.balance(row['owner'])[0] < 0:
                raise InputError(f'R{number} · Ví có chênh lệch sau điều chỉnh. Hãy đối soát hoặc từ chối yêu cầu.')
            if action in ('deny', 'check', 'fail', 'delivered', 'returned'):
                reason = validate_reason(reason)
            state, case_status = target
            receipt = row['receipt']
            if state == 'paid' and receipt is None:
                receipt = 'MOCK-' + uuid.uuid4().hex[:12]
            self.db.execute('UPDATE mock_withdrawals SET state=?,case_status=?,reviewer=?,receipt=? WHERE id=?',
                            (state, case_status, actor, receipt, number))
            self.event('withdrawal', number, actor, case_status or state, reason)
            row = self.withdrawal(number)
            self._notify([row['owner']], withdrawal_text(row, reason=reason),
                         [('Xem yêu cầu', f'myr:{number}'), ('Ví của tôi', 'wallet:0')])
            return row

    def can_claim_withdrawal(self, row):
        reviewer = row['reviewer']
        return row['state'] == 'processing' and reviewer is not None and reviewer not in self.admins

    def dispute(self, owner, number):
        with self.db:
            self.db.execute('BEGIN IMMEDIATE')
            row = self.withdrawal(number, owner)
            if withdrawal_status(row) == 'paid':
                self.db.execute("UPDATE mock_withdrawals SET case_status='disputed' WHERE id=?", (number,))
                self.event('withdrawal', number, owner, 'disputed', 'Khách báo chưa nhận tiền.')
                row = self.withdrawal(number, owner)
                self._notify(self.admins, withdrawal_text(row, admin=True), withdrawal_buttons(row), admin=True)
            return row


class InsufficientBalance(InputError):
    pass


def validate_reason(reason):
    reason = ' '.join((reason or '').split())
    if not 3 <= len(reason) <= 160:
        raise InputError('Nhập lý do từ 3 đến 160 ký tự để khách biết vì sao trạng thái thay đổi.')
    return reason


def validate_withdrawal_field(step, value):
    value = ' '.join(unicodedata.normalize('NFC', value).split())
    if step == 1:
        value = value.upper()
        if not re.fullmatch(r'(?:[0-9]{4,20}|TEST-[0-9]{4,10})', value):
            raise InputError('Nhập số tài khoản thử từ 4 đến 20 chữ số, ví dụ 123456789.')
    elif step == 3:
        if not re.fullmatch(r'(?:[0-9]{1,12}|[0-9]{1,3}(?:\.[0-9]{3}){1,3}|[0-9]{1,3}(?: [0-9]{3}){1,3})', value):
            raise InputError('Nhập số tiền nguyên dương bằng đồng, ví dụ 10000, 10.000 hoặc 10 000.')
        amount = int(value.replace('.', '').replace(' ', ''))
        if amount == 0:
            raise InputError('Số tiền rút phải lớn hơn 0 đ.')
        return amount
    elif not (2 <= len(value) <= 48 and all(word.isalpha() for word in value.split())):
        label = 'ngân hàng' if step == 0 else 'chủ tài khoản'
        raise InputError(f'Nhập tên {label} giả bằng chữ.')
    return value


def purchase_text(row):
    return (f'Đơn #{row["id"]} · khách {row["owner"]}\nLink {row["link"]}\n'
            f'Hoa hồng giả lập {money(row["commission"])} · tiền hoàn {money(row["credit"])}')


def purchase_buttons(row):
    number = row['id']
    if row['state'] == 'pending':
        return [('Đã nhận hoa hồng', f'approve:{number}'), ('Từ chối đơn', f'reject:{number}')]
    if row['state'] == 'approved':
        return [('Điều chỉnh tiền hoàn', f'adjust:{number}')]
    return []


def withdrawal_status(row):
    return row['case_status'] or row['state']


def withdrawal_text(row, admin=False, reason=None):
    status = withdrawal_status(row)
    detail = {
        'pending': 'Tiền đang giữ. Khách có thể hủy trước khi quản trị nhận xử lý.',
        'processing': 'Tiền đang giữ trong khi quản trị xử lý.',
        'checking': 'Tiền tiếp tục được giữ trong khi kiểm tra kết quả chuyển.',
        'paid': 'Khoản giữ đã chuyển thành khoản đã chi. Xem biên nhận trong Lịch sử rút.',
        'rejected': 'Khoản giữ đã trở lại ví. Có thể gửi yêu cầu mới.',
        'cancelled': 'Yêu cầu đã hủy.',
        'failed': 'Khoản giữ đã trở lại ví sau khi xác minh chuyển thất bại.',
        'disputed': 'Đang kiểm tra khoản đã chi. Ví sẽ cập nhật khi có kết quả.',
        'delivered': 'Tra soát đã hoàn tất. Khoản chi đã được xác minh.',
        'returned': 'Khoản đã chi được hoàn về ví một lần.',
        'revised': 'Bản nháp đã thay đổi. Mở Rút tiền để xem bản mới.',
    }.get(status)
    lines = [f'R{row["id"]} · {money(row["amount"])} · {WITHDRAWAL_STATES.get(status, "Bản nháp đã sửa")}']
    if admin:
        lines.append(f'Khách {row["owner"]}')
    lines.append(f'{row["bank"]} · STK ••••{row["account"][-4:]} · {row["holder"]}')
    if row['receipt']:
        lines.append(f'Biên nhận {row["receipt"]}')
    if reason:
        lines.append(f'Lý do · {reason}')
    if detail:
        lines.append(detail)
    return '\n'.join(lines)


def withdrawal_buttons(row):
    number = row['id']
    status = withdrawal_status(row)
    if status == 'pending':
        return [('Bắt đầu xử lý', f'take:{number}'), ('Từ chối rút', f'deny:{number}')]
    if status == 'processing':
        return [('Đã chuyển khoản (giả lập)', f'pay:{number}'), ('Chờ tra soát', f'check:{number}'),
                ('Xác minh chuyển thất bại', f'fail:{number}')]
    if status == 'checking':
        return [('Xác minh đã chuyển', f'verified:{number}'), ('Xác minh chuyển thất bại', f'fail:{number}')]
    if status == 'disputed':
        return [('Xác minh khách đã nhận', f'delivered:{number}'), ('Xác minh tiền đã trả về', f'returned:{number}')]
    return []
