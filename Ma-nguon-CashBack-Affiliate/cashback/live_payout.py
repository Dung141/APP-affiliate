"""Local LIVE reservations. Only a human operating the bank app can move money."""
from contextlib import closing, contextmanager
import json
import os
import re
import sqlite3
import time
import tempfile

from . import accounts, payout_cases, settlement, wallet_ledger
from .api_reader import ApiError
from .core import InputError
from .pairing import digest

# VietQR transferSupported=1, https://api.vietqr.io/v2/banks (16/12/2026).
# Keep the display order stable for the Telegram picker.
BANK_CODES = {
    'MB Bank': '970422',
    'Vietcombank': '970436',
    'Techcombank': '970407',
    'BIDV': '970418',
    'VietinBank': '970415',
    'Agribank': '970405',
    'VPBank': '970432',
    'ACB': '970416',
    'TPBank': '970423',
    'Sacombank': '970403',
    'VIB': '970441',
    'HDBank': '970437',
    'SHB': '970443',
    'MSB': '970426',
    'OCB': '970448',
    'SeABank': '970440',
    'Eximbank': '970431',
    'LPBank': '970449',
    'Nam A Bank': '970428',
    'Bac A Bank': '970409',
    'Shinhan Bank': '970424',
    'Woori': '970457',
    'CIMB': '422589',
    'CAKE': '546034',
    'Timo': '963388',
    'ABBANK': '970425',
    'PVcomBank': '970412',
    'KienLongBank': '970452',
    'NCB': '970419',
    'VietBank': '970433',
}
BANK_NAMES = {name.lower().replace(' ', ''): name for name in BANK_CODES}
BANK_NAMES.update(mb='MB Bank', vcb='Vietcombank', tcb='Techcombank',
                  shinhan='Shinhan Bank', wooribank='Woori', cimbbank='CIMB')
BANKS = {key: BANK_CODES[name] for key, name in BANK_NAMES.items()}
OPEN = ('pending', 'processing', 'transferring', 'uncertain')
FIELDS = 'id,amount,bank,suffix,state,created,updated,reason'
SCHEMA = """CREATE TABLE IF NOT EXISTS live_payouts(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    owner INTEGER NOT NULL REFERENCES live_users(owner),
    request TEXT NOT NULL UNIQUE,
    amount INTEGER NOT NULL CHECK(amount BETWEEN 1 AND 1000000000000),
    bank TEXT NOT NULL, suffix TEXT NOT NULL, destination BLOB,
    state TEXT NOT NULL CHECK(state IN ('pending','processing','transferring','uncertain','cancelled','declined','paid')),
    created INTEGER NOT NULL, updated INTEGER NOT NULL,
    handler INTEGER REFERENCES live_users(owner), shown INTEGER,
    reference TEXT UNIQUE, reason TEXT,
    CHECK((state='paid')=(reference IS NOT NULL)),
    CHECK((state IN ('pending','processing','transferring','uncertain'))=(destination IS NOT NULL))
)"""


def bin_for(bank):
    return BANKS.get(bank.lower().replace(' ', ''))


def installed(db):
    return db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='live_payouts'").fetchone()


def migrate_legacy(db, path):
    """Rebuild the old CHECK constraint under a write lock before accepting actions."""
    if not installed(db):
        return
    def legacy():
        return 'transferring' not in db.execute(
            "SELECT sql FROM sqlite_master WHERE name='live_payouts'").fetchone()[0]
    if not legacy():
        return
    db.execute('BEGIN IMMEDIATE')
    if not legacy():
        db.commit()
        return
    # A second read-only connection sees the last committed state, including WAL.
    with tempfile.NamedTemporaryFile(dir=path.parent, prefix=path.name+'.pre035-',
                                     suffix='.sqlite3', delete=False) as tmp:
        backup = tmp.name
    with closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True)) as src, \
            closing(sqlite3.connect(backup)) as dst:
        src.backup(dst)
        if dst.execute('PRAGMA integrity_check').fetchone()[0] != 'ok':
            raise sqlite3.DatabaseError('Invalid backup')
    db.execute(SCHEMA.replace('IF NOT EXISTS live_payouts','payouts_035'))
    columns = lambda table: [r[1] for r in db.execute('PRAGMA table_info('+table+')')]
    if columns('live_payouts') != columns('payouts_035'):
        raise sqlite3.DatabaseError('Unexpected payout schema')
    extras = db.execute("""SELECT name FROM sqlite_master WHERE tbl_name='live_payouts'
        AND type IN ('index','trigger') AND sql IS NOT NULL AND name NOT IN
        ('one_open_payout','payout_start','payout_change','payout_guard','payout_no_delete')""").fetchall()
    if extras:
        raise sqlite3.DatabaseError('Unexpected payout indexes or triggers')
    db.execute('INSERT INTO payouts_035 SELECT * FROM live_payouts')
    db.execute('DROP TABLE live_payouts')
    db.execute('ALTER TABLE payouts_035 RENAME TO live_payouts')
    # A legacy QR may already have been used. Do not offer a second transfer.
    now = int(time.time())
    db.execute("""UPDATE live_payouts SET state='uncertain',updated=?
                  WHERE state='processing' AND shown IS NOT NULL""", (now,))
    db.execute("""INSERT INTO live_payout_events(payout,state,happened,actor)
                  SELECT id,state,updated,handler FROM live_payouts WHERE state='uncertain'""")
    if db.execute('PRAGMA foreign_key_check').fetchone():
        raise sqlite3.IntegrityError('Payout migration failed')
    install_guards(db)
    db.commit()


@contextmanager
def writer(path):
    with closing(sqlite3.connect(path.as_uri()+'?mode=rw', uri=True, timeout=5)) as db, db:
        db.row_factory = sqlite3.Row
        db.execute('PRAGMA foreign_keys=OFF')
        migrate_legacy(db, path)
        db.execute('PRAGMA foreign_keys=ON')
        db.execute('BEGIN IMMEDIATE')
        db.execute(SCHEMA)
        db.execute("""CREATE TABLE IF NOT EXISTS live_tg_banks(
            owner INTEGER PRIMARY KEY REFERENCES live_users(owner), payload BLOB NOT NULL)""")
        db.execute('''CREATE TABLE IF NOT EXISTS live_payout_events(
            id INTEGER PRIMARY KEY, payout INTEGER NOT NULL REFERENCES live_payouts(id),
            state TEXT NOT NULL, happened INTEGER NOT NULL, actor INTEGER NOT NULL,
            UNIQUE(payout,state))''')
        db.execute('''CREATE TABLE IF NOT EXISTS live_payout_notices(
            payout INTEGER PRIMARY KEY REFERENCES live_payouts(id), due INTEGER NOT NULL)''')
        payout_cases.install(db)
        install_guards(db)
        yield db


def install_guards(db):
    # BEGIN IMMEDIATE serializes the balance check and the hold for each new request.
    db.execute("DROP INDEX IF EXISTS one_open_payout")
    db.execute("CREATE INDEX IF NOT EXISTS payout_owner_state ON live_payouts(owner,state)")
    db.execute('''CREATE TRIGGER IF NOT EXISTS payout_start AFTER INSERT ON live_payouts
                  BEGIN INSERT INTO live_payout_events(payout,state,happened,actor)
                  VALUES(NEW.id,NEW.state,NEW.created,NEW.owner); END''')
    db.execute('''CREATE TRIGGER IF NOT EXISTS payout_change AFTER UPDATE OF state ON live_payouts
                  BEGIN INSERT INTO live_payout_events(payout,state,happened,actor)
                  VALUES(NEW.id,NEW.state,NEW.updated,coalesce(NEW.handler,NEW.owner)); END''')
    guard = db.execute("SELECT sql FROM sqlite_master WHERE type='trigger' AND name='payout_guard'").fetchone()
    if guard and 'payout_results' not in guard[0]:
        db.execute('DROP TRIGGER payout_guard')
    # A returned payout may only give up its bank code. Everything else about a finished payout is fixed.
    db.execute('''CREATE TRIGGER IF NOT EXISTS payout_guard BEFORE UPDATE ON live_payouts
                  WHEN NOT (OLD.state='paid' AND NEW.state='paid' AND NEW.reference='HOAN:L'||OLD.id
                    AND NEW.id=OLD.id AND NEW.amount=OLD.amount AND NEW.owner=OLD.owner AND NEW.request=OLD.request
                    AND NEW.bank=OLD.bank AND NEW.suffix=OLD.suffix AND NEW.destination IS OLD.destination
                    AND NEW.created=OLD.created AND NEW.updated=OLD.updated AND NEW.handler IS OLD.handler
                    AND NEW.shown IS OLD.shown AND NEW.reason IS OLD.reason
                    AND EXISTS(SELECT 1 FROM payout_results WHERE payout=OLD.id AND kind='refund')) AND (
                  OLD.state NOT IN ('pending','processing','transferring','uncertain') OR NEW.amount!=OLD.amount
                  OR NEW.owner!=OLD.owner OR NEW.request!=OLD.request OR NEW.bank!=OLD.bank
                  OR NEW.suffix!=OLD.suffix OR (NEW.destination IS NOT NULL AND NEW.destination IS NOT OLD.destination)
                  OR (OLD.handler IS NOT NULL AND NEW.handler IS NOT OLD.handler)
                  OR (OLD.shown IS NOT NULL AND NEW.shown IS NOT OLD.shown)
                  OR (NEW.state IN ('processing','transferring','uncertain','paid') AND NEW.handler IS NULL)
                  OR NOT (
                    (OLD.state='pending' AND NEW.state IN ('processing','cancelled','declined'))
                    OR (OLD.state='processing' AND NEW.state IN ('processing','declined'))
                    OR (OLD.state='processing' AND OLD.shown IS NOT NULL AND NEW.state='transferring')
                    OR (OLD.state='transferring' AND NEW.state IN ('uncertain','paid'))
                    OR (OLD.state='uncertain' AND NEW.state IN ('paid','declined'))))
                  BEGIN SELECT RAISE(ABORT,'invalid payout change'); END''')
    db.execute('''CREATE TRIGGER IF NOT EXISTS payout_no_delete BEFORE DELETE ON live_payouts
                  BEGIN SELECT RAISE(ABORT,'immutable payout'); END''')



def context(r):
    return f"live:v1:{r['owner']}:{r['request']}:{r['amount']}".encode()


def check(db, owner):
    if accounts.locked(db, owner):
        raise InputError('Tài khoản đang khóa.')
    audit = wallet_ledger.audit(db, settlement.entries(db, owner), owner)
    if not audit.balanced:
        raise InputError('Sổ ví chưa khớp. Kiểm tra trước khi chuyển.')
    return settlement.wallet(db, owner)


# A transfer that was never sent passes through review and rejection in one transaction.
# The administrator keeps both steps. The customer sees only the result.
SKIPPED = """(e.state='uncertain' AND EXISTS(SELECT 1 FROM live_payout_events d
    WHERE d.payout=e.payout AND d.state='declined' AND d.happened=e.happened AND d.id=e.id+1))"""


def with_steps(db, rows):
    """Add the recorded time of each step and any report. The administrator who made them stays private."""
    rows, steps = [dict(r) for r in rows], {}
    ids = list({r['id'] for r in rows})
    for number, state, happened in db.execute(f"""SELECT payout,state,happened FROM live_payout_events e
            WHERE payout IN ({','.join('?'*len(ids))}) AND NOT {SKIPPED} ORDER BY id""", ids):
        steps.setdefault(number, []).append(dict(state=state, happened=happened))
    return payout_cases.attach(db, [dict(r, events=steps.get(r['id'], [])) for r in rows])


def inbox(db, owner, steps=False):
    """Return event state and the current masked receipt in the same read snapshot.

    Long polling reads this repeatedly and needs no steps.
    """
    if not installed(db):
        return []
    rows = db.execute(f"""
        SELECT e.id AS event,e.happened,e.state AS transition,
               p.id,p.bank,p.suffix,p.amount,p.created,p.updated,p.state,p.reason,p.reference
        FROM live_payout_events e JOIN live_payouts p ON p.id=e.payout
        WHERE p.owner=? AND NOT {SKIPPED} ORDER BY e.id DESC LIMIT 30""",(owner,)).fetchall()
    return payout_cases.brief(with_steps(db, rows)) if steps else [dict(r) for r in rows]


def customer(links, subject, body=None, number=None):
    """The latest withdrawals. number also returns one older payout of the same customer."""
    from . import recipient
    if body is None:
        result = recipient.access(links, subject)
        with links.account(subject) as (db, owner, scope):
            if scope != result['account_scope']:
                raise ApiError(409, 'binding_changed')
            history = [] if not installed(db) else with_steps(db, db.execute(
                f'SELECT {FIELDS},reference,request FROM live_payouts WHERE owner=? ORDER BY id DESC LIMIT 30', (owner,)))
            if number is not None:
                found = payout_cases.find(db, owner, number)
                if not found:
                    raise ApiError(404, 'payout_missing')
                result = dict(result, found=found)
            return dict(result, funds=settlement.wallet(db, owner), withdrawals=history,
                        supported=bool(result['recipient'] and bin_for(result['recipient']['bank'])))
    owner, receipt = links.binding(subject)
    scope = digest(receipt)
    if body.get('account_scope') != scope:
        raise ApiError(409, 'binding_changed')
    if body.get('action') in ('find', 'report'):
        number = body.get('id')
        if type(number) is not int or not 1 <= number <= 2**63-1:
            raise ApiError(422, 'invalid_id')
        if body['action'] == 'find':
            return customer(links, subject, number=number)
    with links.pairs.transaction() as (pairs, now):
        if not pairs.execute('SELECT 1 FROM bindings WHERE subject=? AND receipt=? AND owner=?',
                             (subject, receipt, owner)).fetchone():
            raise ApiError(403, 'pair_required')
        with writer(links.path) as db:
            bot, aff = db.execute('SELECT bot,aff FROM live_settings').fetchone()
            if digest(f'{bot}:{aff}') != links.pairs.scope or accounts.locked(db, owner):
                raise ApiError(403, 'pair_required')
            if body.get('action') == 'cancel' and type(body.get('id')) is int:
                if not 1 <= body['id'] <= 2**63-1:
                    raise ApiError(422, 'invalid_id')
                if not db.execute("""UPDATE live_payouts SET state='cancelled',updated=?,destination=NULL
                          WHERE id=? AND owner=? AND state='pending'""", (now, body['id'], owner)).rowcount:
                    raise ApiError(409, 'request_changed')
            elif body.get('action') == 'report':
                payout_cases.report(db, owner, number, body.get('why'), body.get('note'),
                                    body.get('version'), 'app', now)
            elif body.get('action') == 'withdraw':
                amount, key = body.get('amount'), body.get('key')
                if (type(amount) is not int or not 1 <= amount <= 10**12 or not isinstance(key, str)
                        or not re.fullmatch('[a-f0-9]{32}', key)):
                    raise ApiError(422, 'invalid_amount')
                request = digest(scope + ':' + key)
                previous = db.execute('SELECT owner,amount FROM live_payouts WHERE request=?',(request,)).fetchone()
                if previous:
                    if tuple(previous) != (owner, amount):
                        raise ApiError(409, 'duplicate')
                else:
                    row = pairs.execute('SELECT * FROM bank_recipients WHERE receipt=?',(receipt,)).fetchone()
                    if not row or not row['payload'] or row['revision'] != body.get('revision'):
                        raise ApiError(409, 'recipient_changed')
                    target = recipient.decode(links, pairs, subject, owner, scope, row)
                    reserve(db,links.path,owner,request,amount,target,now)
            else:
                raise ApiError(422, 'invalid_action')
    return customer(links, subject, number=number)


def queue_status(db):
    if not installed(db):
        return dict(version=0, pending=[], cases=0)
    return dict(version=db.execute('SELECT coalesce(max(id),0) FROM live_payout_events').fetchone()[0],
                pending=[r[0] for r in db.execute("SELECT id FROM live_payouts WHERE state='pending'")],
                cases=payout_cases.version(db))


def snapshot(db, console, actor):
    if not installed(db):
        return []
    history = {}
    for event in db.execute('SELECT payout,state,happened,actor FROM live_payout_events ORDER BY id'):
        history.setdefault(event['payout'], []).append(dict(state=event['state'],
            happened=event['happened'], actor=console.alias(event['actor'])))
    cases, refunds, marks = payout_cases.snapshot(db, console)
    return [dict({k:r[k] for k in FIELDS.split(',')}, events=history.get(r['id'],[]), user=console.alias(r['owner']),
                 mine=r['handler']==actor, shown=bool(r['shown']), reference=r['reference'],
                 case=cases.get(r['id']), refund=refunds.get(r['id']), marked=r['id'] in marks)
            for r in db.execute(f"""SELECT {FIELDS},owner,handler,shown,reference FROM live_payouts
                                  ORDER BY state IN ('pending','processing','transferring','uncertain') DESC,id DESC""")]


def admin(console, actor, number, action, note='', checked=False, expected=None):
    with writer(console.path) as db:
        console.authorize(db, actor)
        r = db.execute('SELECT * FROM live_payouts WHERE id=?',(number,)).fetchone()
        if expected is not None and (not r or expected != (r['state'], bool(r['shown']))):
            raise InputError('Phiếu đã thay đổi. Tải lại và kiểm tra giao dịch.')
        if not r or r['state'] not in OPEN or r['handler'] not in (None,actor):
            raise InputError('Phiếu đã kết thúc hoặc thuộc quản trị viên khác.')
        now = int(time.time())
        if action in ('process','qr','start'):
            funds = check(db, r['owner'])
            if funds.get('deficit_vnd',0):
                raise InputError('Số dư không đủ sau điều chỉnh. Không chuyển tiền.')
        if action == 'process' and r['state']=='pending':
            db.execute("UPDATE live_payouts SET state='processing',handler=?,updated=? WHERE id=?",
                       (actor,now,number))
        elif action == 'qr' and r['state']=='processing':
            from . import live_vietqr
            result = live_vietqr.preview(console.path, r, context(r))
            db.execute('UPDATE live_payouts SET shown=coalesce(shown,?) WHERE id=?',(now,number))
            # The scannable QR is released only after a durable transfer reservation.
            result.pop('png', None)
            return result
        elif action == 'start' and r['state']=='processing' and r['shown'] and checked is True:
            from . import live_vietqr
            result = live_vietqr.preview(console.path, r, context(r))
            db.execute("UPDATE live_payouts SET state='transferring',updated=? WHERE id=?", (now,number))
            return result
        elif action == 'uncertain' and r['state']=='transferring':
            db.execute("UPDATE live_payouts SET state='uncertain',updated=? WHERE id=?", (now,number))
        elif action == 'paid' and r['state'] in ('transferring','uncertain') and checked is True:
            ref = note.strip().upper() if isinstance(note,str) else ''
            if not re.fullmatch(r'[A-Z0-9][A-Z0-9._/-]{3,63}',ref) or ref.startswith('TEST-'):
                raise InputError('Nhập mã giao dịch ngân hàng hợp lệ, từ 4 đến 64 ký tự.')
            if payout_cases.reference_used(db, ref):
                raise InputError('Mã giao dịch đã dùng. Kiểm tra lịch sử chuyển khoản.')
            payout_cases.remember_account(db, console.path, r)
            db.execute("UPDATE live_payouts SET state='paid',reference=?,destination=NULL,updated=? WHERE id=?",
                       (ref,now,number))
        elif checked is True and (
                (action == 'decline' and r['state'] in ('pending','processing'))
                or (action == 'failed' and r['state']=='uncertain')
                or (action == 'unsent' and r['state']=='transferring')):
            if not isinstance(note,str) or not 5 <= len(note.strip()) <= 160:
                raise InputError('Nhập lý do từ 5 đến 160 ký tự.')
            if action == 'unsent':
                # A started transfer is always reviewed before its hold is released.
                db.execute("UPDATE live_payouts SET state='uncertain',updated=? WHERE id=?", (now,number))
            db.execute("""UPDATE live_payouts SET state='declined',handler=?,reason=?,destination=NULL,updated=?
                          WHERE id=?""",(actor,note.strip(),now,number))
        else:
            raise InputError('Kiểm tra trạng thái và xác nhận kết quả ngân hàng trước khi tiếp tục.')
        if action in ('paid','decline','failed','unsent'):
            db.execute('''INSERT INTO live_payout_notices(payout,due)
                          SELECT ?,0 FROM live_order_subscribers WHERE owner=?''',(number,r['owner']))
        return {'changed': True}


def cipher(path, db=None):
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    key = path.parent / 'usb' / (path.name + '.payout.key')
    if db is not None and not key.exists():
        if (db.execute('SELECT 1 FROM live_payouts WHERE destination IS NOT NULL').fetchone()
                or db.execute('SELECT 1 FROM live_tg_banks').fetchone()):
            raise ApiError(503, 'missing_key')
        key.parent.mkdir(parents=True, exist_ok=True)
        with os.fdopen(os.open(key,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600),'wb') as out:
            out.write(AESGCM.generate_key(bit_length=256))
            out.flush()
            os.fsync(out.fileno())
    return AESGCM(key.read_bytes())


def reserve(db,path,owner,request,amount,target,now):
    if not db.in_transaction or type(amount) is not int or not 1<=amount<=10**12:
        raise ApiError(422, 'invalid_amount')
    try:
        funds = check(db, owner)
    except InputError:
        raise ApiError(409, 'wallet_review') from None
    if amount > funds['available_vnd']:
        raise ApiError(409, 'insufficient')
    if not bin_for(target['bank']):
        raise ApiError(422, 'unsupported_bank')
    nonce = os.urandom(12)
    aad = context(dict(owner=owner, request=request, amount=amount))
    encrypted = nonce + cipher(path,db).encrypt(nonce, json.dumps(target).encode(), aad)
    return db.execute("""INSERT INTO live_payouts(owner,request,amount,bank,suffix,destination,state,created,updated)
               VALUES(?,?,?,?,?,?,'pending',?,?)""",
               (owner,request,amount,target['bank'],target['number'][-4:],encrypted,now,now)).lastrowid
