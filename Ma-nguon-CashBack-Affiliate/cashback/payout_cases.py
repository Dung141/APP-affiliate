"""Customer reports that a transferred withdrawal has not arrived.

The administrator looks the transfer up and either answers, or returns the amount to the
wallet because it was never sent. A return is recorded once for each payout and is final.
One payout has at most one report, which can be opened again after an answer.
"""
import hashlib
import hmac
import json
import re
import time

from .api_reader import ApiError
from .core import InputError, money

WINDOW = 30*86400   # counted from the time the transfer was recorded
REPLY_GOAL = 86400  # a goal shown to the customer, not a deadline enforced here
# The app refuses a response over 64 KiB, and the list holds 30 payouts.
REPLY_BYTES = 900
SHOWN_EVENTS = 8
RELEASED = 'HOAN:L'  # replaces the bank code of a returned payout, never a code that can be typed
# Older reports may still hold 'check' or 'bank'. Both are shown as sent.
STATES = {'new': 'Đã gửi', 'done': 'Đã trả lời', 'refund': 'Đã hoàn ví'}
REASONS = {'unseen': 'Đúng tài khoản, chưa thấy tiền', 'account': 'Không phải tài khoản của tôi'}
SCHEMA = (
    """CREATE TABLE IF NOT EXISTS payout_cases(
        payout INTEGER PRIMARY KEY REFERENCES live_payouts(id),
        state TEXT NOT NULL CHECK(state IN ('new','check','bank','done')),
        why TEXT NOT NULL CHECK(why IN ('unseen','account')),
        note TEXT NOT NULL, via TEXT NOT NULL CHECK(via IN ('app','telegram')),
        opened INTEGER NOT NULL, reply TEXT NOT NULL DEFAULT '', result TEXT,
        memo TEXT NOT NULL DEFAULT '', returned TEXT UNIQUE, version INTEGER NOT NULL DEFAULT 1,
        CHECK(returned IS NULL OR state='check'),
        CHECK((state='done')=(result IS NOT NULL)))""",
    """CREATE TABLE IF NOT EXISTS payout_case_events(
        id INTEGER PRIMARY KEY, payout INTEGER NOT NULL REFERENCES payout_cases(payout),
        kind TEXT NOT NULL CHECK(kind IN ('sent','again','check','bank','done','returned')),
        happened INTEGER NOT NULL, actor INTEGER NOT NULL, detail TEXT NOT NULL DEFAULT '')""",
    'CREATE INDEX IF NOT EXISTS case_events ON payout_case_events(payout,id)',
    """CREATE TABLE IF NOT EXISTS payout_marks(
        payout INTEGER PRIMARY KEY REFERENCES live_payouts(id), mark BLOB NOT NULL)""",
    """CREATE TRIGGER IF NOT EXISTS case_paid_only BEFORE INSERT ON payout_cases
       WHEN coalesce((SELECT state FROM live_payouts WHERE id=NEW.payout),'')!='paid'
       BEGIN SELECT RAISE(ABORT,'payout is not paid'); END""",
    """CREATE TRIGGER IF NOT EXISTS case_keep BEFORE UPDATE ON payout_cases
       WHEN NEW.payout!=OLD.payout OR NEW.version!=OLD.version+1
         OR (OLD.returned IS NOT NULL AND NEW.returned IS NOT OLD.returned)
       BEGIN SELECT RAISE(ABORT,'invalid case change'); END""",
    """CREATE TRIGGER IF NOT EXISTS case_no_delete BEFORE DELETE ON payout_cases
       BEGIN SELECT RAISE(ABORT,'cases are kept'); END""",
    """CREATE TRIGGER IF NOT EXISTS case_event_no_update BEFORE UPDATE ON payout_case_events
       BEGIN SELECT RAISE(ABORT,'immutable event'); END""",
    """CREATE TRIGGER IF NOT EXISTS case_event_no_delete BEFORE DELETE ON payout_case_events
       BEGIN SELECT RAISE(ABORT,'immutable event'); END""",
    # What the customer is told about. A refund here is what returns the money to the wallet.
    """CREATE TABLE IF NOT EXISTS payout_results(
        id INTEGER PRIMARY KEY, payout INTEGER NOT NULL REFERENCES live_payouts(id),
        kind TEXT NOT NULL CHECK(kind IN ('done','refund')),
        happened INTEGER NOT NULL, actor INTEGER NOT NULL, reference TEXT,
        CHECK((kind='refund')=(reference IS NOT NULL)))""",
    "CREATE UNIQUE INDEX IF NOT EXISTS refund_once ON payout_results(payout) WHERE kind='refund'",
    'CREATE INDEX IF NOT EXISTS result_latest ON payout_results(payout,id)',
    """CREATE TRIGGER IF NOT EXISTS result_paid_only BEFORE INSERT ON payout_results
       WHEN coalesce((SELECT state FROM live_payouts WHERE id=NEW.payout),'')!='paid'
         OR EXISTS(SELECT 1 FROM payout_results WHERE payout=NEW.payout AND kind='refund')
       BEGIN SELECT RAISE(ABORT,'payout is not open for a result'); END""",
    """CREATE TRIGGER IF NOT EXISTS result_no_update BEFORE UPDATE ON payout_results
       BEGIN SELECT RAISE(ABORT,'immutable result'); END""",
    """CREATE TRIGGER IF NOT EXISTS result_no_delete BEFORE DELETE ON payout_results
       BEGIN SELECT RAISE(ABORT,'immutable result'); END""",
)


def install(db):
    for statement in SCHEMA:
        db.execute(statement)


def installed(db):
    return bool(db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='payout_cases'").fetchone())


def has_results(db):
    return bool(db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='payout_results'").fetchone())


def refunded(db, owner=None):
    """Money returned after a transfer was recorded by mistake, by owner."""
    if not has_results(db):
        return {}
    where, values = ('', ()) if owner is None else (' AND p.owner=?', (owner,))
    return dict(tuple(r) for r in db.execute(f"""SELECT p.owner,sum(p.amount) FROM payout_results x
        JOIN live_payouts p ON p.id=x.payout WHERE x.kind='refund'{where} GROUP BY p.owner""", values))


def _refunds(db, numbers):
    if not numbers or not has_results(db):
        return {}
    return {r['payout']: r for r in db.execute(f"""SELECT payout,happened,actor,reference FROM payout_results
        WHERE kind='refund' AND payout IN ({','.join('?'*len(numbers))})""", numbers)}


def refund_text(amount=None):
    """Without the amount for the app, which may be hiding all amounts."""
    return f"Khoản này thực tế chưa được chuyển. {'Tiền' if amount is None else money(amount)} đã được cộng lại vào ví."


def one_line(value, limit):
    """Return the text on one line, or None when it is not acceptable."""
    if not isinstance(value, str):
        return None
    value = ' '.join(value.split())
    if len(value) > limit or not value.isprintable() or re.search(r'https?://|www\.', value, re.I):
        return None
    return value


# ---- the account the customer declared ----

def _mark(path, payout, code, number):
    # A key derived from the payout key, so no other secret file has to be backed up.
    # The payout number keeps the same account from being linked across payouts.
    secret = (path.parent/'usb'/(path.name+'.payout.key')).read_bytes()
    key = hmac.digest(secret, b'payout-mark:v1', 'sha256')
    # The first bytes name the key. After the key is replaced, an old mark cannot be compared.
    return hmac.digest(key, b'key', 'sha256')[:8]+hmac.digest(key, f'{payout}:{code}:{number}'.encode(), 'sha256')


def remember_account(db, path, payout):
    """Keep a one-way mark before the receiving account is erased.

    Recording a transfer must never fail because of this. Without a mark the
    administrator sees that there is not enough data to compare.
    """
    from . import live_payout
    try:
        from cryptography.exceptions import InvalidTag
    except ImportError:
        return
    try:
        blob = payout['destination']
        target = json.loads(live_payout.cipher(path).decrypt(blob[:12], blob[12:], live_payout.context(payout)))
        code = live_payout.bin_for(target['bank'])
        if code:
            db.execute('INSERT OR IGNORE INTO payout_marks VALUES(?,?)',
                       (payout['id'], _mark(path, payout['id'], code, target['number'])))
    except (InvalidTag, ApiError, OSError, ValueError, TypeError, KeyError):
        pass


def same_account(db, path, number, account):
    """Compare the number at the bank the customer declared. None when there is no usable mark."""
    from . import live_payout
    account = re.sub(r'[\s.-]', '', account) if isinstance(account, str) else ''
    if not re.fullmatch('[0-9]{6,20}', account):
        raise InputError('Nhập đủ số tài khoản trên biên lai, từ 6 đến 20 chữ số.')
    row = db.execute('SELECT p.bank,m.mark FROM payout_marks m JOIN live_payouts p ON p.id=m.payout WHERE p.id=?',
                     (number,)).fetchone() if installed(db) else None
    if not row:
        return None
    try:
        mark = _mark(path, number, live_payout.bin_for(row['bank']), account)
        return hmac.compare_digest(row['mark'], mark) if row['mark'][:8] == mark[:8] else None
    except OSError:
        return None


# ---- customer ----

def _events(db, numbers):
    found = {}
    for r in db.execute(f"""SELECT payout,kind,happened,actor,detail FROM payout_case_events
                            WHERE payout IN ({','.join('?'*len(numbers))}) ORDER BY id""", numbers):
        found.setdefault(r['payout'], []).append(r)
    return found


def attach(db, rows, now=None):
    """Add the report and whether a new one is accepted. Internal notes and names stay private."""
    now = int(time.time()) if now is None else now
    numbers = list({r['id'] for r in rows if r['state'] == 'paid'})
    cases, events, refunds = {}, {}, _refunds(db, numbers)
    if numbers and installed(db):
        cases = {c['payout']: c for c in db.execute(
            f"SELECT * FROM payout_cases WHERE payout IN ({','.join('?'*len(numbers))})", numbers)}
        events = _events(db, numbers)
    for r in rows:
        if r['state'] != 'paid':
            continue
        c, back = cases.get(r['id']), refunds.get(r['id'])
        if back:
            r['refunded'] = back['happened']
        r['can_report'] = not back and (c['state'] == 'done' if c else now <= r['updated']+WINDOW)
        if c:
            steps = [dict(kind=e['kind'], happened=e['happened']) for e in events.get(r['id'], [])
                     if e['kind'] in ('sent', 'again', 'done')]
            if back:
                # An app from before the return reads this step as an answer.
                steps.append(dict(kind='done', refund=True, happened=back['happened']))
            closed = back or c['state'] == 'done'
            r['case'] = dict(state='done' if closed else 'new', why=c['why'], due=c['opened']+REPLY_GOAL,
                             reply=refund_text() if back else c['reply'] if closed else '',
                             returned=False, version=c['version'], events=steps[-SHOWN_EVENTS:])
    return rows


def brief(rows):
    """Updates may repeat a payout, so they only say that a report exists."""
    for r in rows:
        if 'case' in r:
            r['case'] = dict(state=r['case']['state'])
    return rows


def find(db, owner, number):
    """One payout of this customer, however old it is."""
    from . import live_payout
    row = db.execute(f'SELECT {live_payout.FIELDS},reference FROM live_payouts WHERE id=? AND owner=?',
                     (number, owner)).fetchone() if live_payout.installed(db) else None
    return live_payout.with_steps(db, [row])[0] if row else None


def support(db, owner, now=None):
    """This customer's reports, and the transfers that can still be reported from Support."""
    from . import live_payout
    now = int(time.time()) if now is None else now
    if not live_payout.installed(db):
        return dict(reports=[], choices=[])
    fields = 'p.id,p.amount,p.bank,p.suffix,p.state,p.updated,p.reference'
    if not installed(db):
        # The table comes with the first change. Until then nothing has been reported.
        rows = db.execute(f"""SELECT {fields} FROM live_payouts p WHERE owner=? AND state='paid' AND updated>=?
                              ORDER BY id DESC LIMIT 30""", (owner, now-WINDOW))
        return dict(reports=[], choices=[{k: r[k] for k in ('id', 'amount', 'bank', 'suffix', 'updated')} for r in rows])
    # A refund is not a step of the report, so its time is looked up on its own.
    latest = '(SELECT max(happened) FROM payout_case_events e WHERE e.payout=c.payout)'
    if has_results(db):
        latest = f'max({latest},coalesce((SELECT max(happened) FROM payout_results x WHERE x.payout=c.payout),0))'
    rows = attach(db, [dict(r) for r in db.execute(f"""SELECT {fields} FROM payout_cases c
        JOIN live_payouts p ON p.id=c.payout WHERE p.owner=? ORDER BY c.state='done',{latest} DESC LIMIT 30""", (owner,))])
    reports = []
    for r in rows:
        c = r['case']
        # An app may show this list without loading the withdrawal itself.
        latest = c['events'][-1]['happened'] if c['events'] else r['updated']
        reports.append(dict({k: r[k] for k in ('id', 'amount', 'bank', 'suffix')}, state=c['state'],
                            updated=latest, reply=c['reply'][:160], refunded=bool(r.get('refunded'))))
    reports.sort(key=lambda r: r['state'] == 'done')
    kept = "AND NOT EXISTS(SELECT 1 FROM payout_results x WHERE x.payout=p.id AND x.kind='refund')" if has_results(db) else ''
    choices = attach(db, [dict(r) for r in db.execute(f"""SELECT {fields} FROM live_payouts p
        LEFT JOIN payout_cases c ON c.payout=p.id WHERE p.owner=? AND p.state='paid' {kept}
        AND (c.state='done' OR c.state IS NULL AND p.updated>=?) ORDER BY p.id DESC LIMIT 30""", (owner, now-WINDOW))], now)
    return dict(reports=reports, choices=[{k: r[k] for k in ('id', 'amount', 'bank', 'suffix', 'updated')}
                                          for r in choices if r['can_report']])


def results(db, owner):
    """The current outcome of each payout, newest first. No account or bank details leave with them.

    An answer stops counting once the customer reports again.
    """
    if not has_results(db):
        return []
    return [dict(r) for r in db.execute("""SELECT x.id,x.payout,x.kind,x.happened,p.amount
        FROM payout_results x JOIN live_payouts p ON p.id=x.payout LEFT JOIN payout_cases c ON c.payout=p.id
        WHERE p.owner=? AND x.id=(SELECT max(id) FROM payout_results WHERE payout=p.id)
        AND (x.kind='refund' OR c.state='done') ORDER BY x.id DESC LIMIT 20""", (owner,))]


def report(db, owner, number, why, note, version, via, now):
    """Open or reopen a report. Repeating a request that was received changes nothing."""
    note = one_line(note, 300)
    if not isinstance(why, str) or why not in REASONS or note is None or type(version) is not int:
        raise ApiError(422, 'invalid_report')
    payout = db.execute('SELECT state,updated FROM live_payouts WHERE id=? AND owner=?', (number, owner)).fetchone()
    if not payout:
        raise ApiError(404, 'payout_missing')
    if payout['state'] != 'paid':
        raise ApiError(409, 'not_paid')
    if _refunds(db, [number]):
        raise ApiError(409, 'refunded')
    case = db.execute('SELECT * FROM payout_cases WHERE payout=?', (number,)).fetchone()
    if case and case['state'] != 'done':
        return
    if version != (case['version'] if case else 0):
        raise ApiError(409, 'case_changed')
    if case:
        db.execute("""UPDATE payout_cases SET state='new',why=?,note=?,via=?,opened=?,result=NULL,version=version+1
                      WHERE payout=?""", (why, note, via, now, number))
    else:
        if now > payout['updated']+WINDOW:
            raise ApiError(409, 'report_closed')
        db.execute("INSERT INTO payout_cases(payout,state,why,note,via,opened) VALUES(?,'new',?,?,?,?)",
                   (number, why, note, via, now))
    _log(db, number, 'again' if case else 'sent', now, owner, REASONS[why]+(' · '+note if note else ''))


def reference_used(db, reference):
    """One bank transaction proves either one transfer or one return."""
    return bool(db.execute('SELECT 1 FROM live_payouts WHERE reference=?', (reference,)).fetchone()
                or db.execute('SELECT 1 FROM payout_cases WHERE returned=?', (reference,)).fetchone()
                # The bank sent this one back, so unlike a mistyped code it belongs to a real transfer.
                or has_results(db) and db.execute("""SELECT 1 FROM payout_results x JOIN payout_cases c USING(payout)
                    WHERE x.reference=? AND c.returned IS NOT NULL""", (reference,)).fetchone())


def _log(db, number, kind, now, actor, detail=''):
    db.execute('INSERT INTO payout_case_events(payout,kind,happened,actor,detail) VALUES(?,?,?,?,?)',
               (number, kind, now, actor, detail))


# ---- administrator ----

def version(db):
    """Grows with every change, so an open page can see that something is new."""
    if not installed(db):
        return 0
    total = db.execute('SELECT coalesce(sum(version),0) FROM payout_cases').fetchone()[0]
    return total + (db.execute('SELECT count(*) FROM payout_results').fetchone()[0] if has_results(db) else 0)


def snapshot(db, console):
    """Reports and returns by payout number, and the payouts whose account can be compared."""
    if not installed(db):
        return {}, {}, set()
    cases = {c['payout']: c for c in db.execute('SELECT * FROM payout_cases')}
    events = _events(db, list(cases))
    back = {r['payout']: dict(happened=r['happened'], actor=console.alias(r['actor']), reference=r['reference'])
            for r in db.execute("SELECT * FROM payout_results WHERE kind='refund'")} if has_results(db) else {}
    return ({n: dict({k: c[k] for k in ('why', 'note', 'via', 'opened', 'reply', 'memo', 'version')},
                     # A transaction code noted by an earlier version stays visible to the administrator.
                     returned=c['returned'], state='refund' if n in back else 'done' if c['state'] == 'done' else 'new',
                     due=c['opened']+REPLY_GOAL,
                     events=[dict(kind=e['kind'], happened=e['happened'], detail=e['detail'],
                                  actor=console.alias(e['actor'])) for e in events.get(n, [])])
             for n, c in cases.items()}, back,
            {r[0] for r in db.execute('SELECT payout FROM payout_marks')})


def _tell(db, number, owner, kind, now, actor, reference=None):
    """Record the outcome and queue it for Telegram. The app reads outcomes by their number."""
    db.execute('INSERT INTO payout_results(payout,kind,happened,actor,reference) VALUES(?,?,?,?,?)',
               (number, kind, now, actor, reference))
    db.execute("""INSERT OR REPLACE INTO live_payout_notices(payout,due)
                  SELECT ?,0 FROM live_order_subscribers WHERE owner=?""", (number, owner))


def admin(console, actor, body):
    """Answer one report, or return a payout that was recorded but never sent."""
    from . import live_payout
    from .admin_console import reader
    number, action = body.get('number'), body.get('action')
    if type(number) is not int or not isinstance(action, str):
        raise ValueError
    if action == 'match':
        with reader(console.path) as db:
            console.authorize(db, actor)
            return {'match': same_account(db, console.path, number, body.get('account'))}
    with live_payout.writer(console.path) as db:
        console.authorize(db, actor)
        payout = db.execute('SELECT * FROM live_payouts WHERE id=?', (number,)).fetchone()
        case = db.execute('SELECT * FROM payout_cases WHERE payout=?', (number,)).fetchone()
        if (not payout or not case and action != 'refund' or type(body.get('version')) is not int
                or body['version'] != (case['version'] if case else 0)):
            raise InputError('Yêu cầu đã thay đổi. Đóng và mở lại lệnh để xem nội dung mới nhất.')
        now = int(time.time())
        if action == 'memo':
            memo = one_line(body.get('text'), 300)
            if memo is None:
                raise InputError('Ghi chú tối đa 300 ký tự, không kèm liên kết.')
            db.execute('UPDATE payout_cases SET memo=?,version=version+1 WHERE payout=?', (memo, number))
            return {'changed': True}
        if payout['state'] != 'paid' or _refunds(db, [number]):
            raise InputError('Lệnh này đã hoàn ví hoặc chưa được ghi nhận đã chuyển.')
        if body.get('checked') is not True:
            raise InputError('Tích ô xác nhận trước khi tiếp tục.')
        if action == 'done' and case['state'] != 'done':
            if case['returned']:
                raise InputError('Lệnh này từng ghi nhận tiền về. Hoàn vào ví khách để kết thúc.')
            text = one_line(body.get('text'), 500)
            if not text or len(text) < 5:
                raise InputError('Nhập câu trả lời từ 5 đến 500 ký tự, không kèm liên kết.')
            if len(text.encode()) > REPLY_BYTES:
                raise InputError('Câu trả lời hơi dài. Rút ngắn rồi gửi lại.')
            db.execute("UPDATE payout_cases SET state='done',reply=?,result='sent',version=version+1 WHERE payout=?",
                       (text, number))
            _log(db, number, 'done', now, actor, text)
            _tell(db, number, payout['owner'], 'done', now, actor)
        elif action == 'refund':
            # Another administrator cannot see the bank history this transfer would be in.
            if payout['handler'] != actor:
                raise InputError('Chỉ người đã ghi nhận chuyển lệnh này mới hoàn ví được.')
            _tell(db, number, payout['owner'], 'refund', now, actor, payout['reference'])
            # The code was typed for a transfer that never happened, so the payout it belongs to may use it.
            db.execute('UPDATE live_payouts SET reference=? WHERE id=?', (RELEASED+str(number), number))
            if case and not case['returned']:
                db.execute("UPDATE payout_cases SET state='done',result='refund',version=version+1 WHERE payout=?", (number,))
            elif case:
                db.execute('UPDATE payout_cases SET version=version+1 WHERE payout=?', (number,))
        else:
            raise InputError('Yêu cầu đã được trả lời. Đóng và mở lại lệnh để xem.')
        return {'changed': True}
