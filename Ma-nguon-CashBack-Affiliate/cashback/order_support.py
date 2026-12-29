"""Manual support for verified app sessions. Tickets never change order attribution or money."""
from datetime import date, datetime
import base64
import hashlib
import io
import re
import secrets

from . import payout_cases, settlement
from .api_reader import ApiError, MAX_KEY, _integer, _orders
from .order_fees import attach
from .pairing import digest
from .product import VIETNAM

TOPICS = {'missing': 'Chưa thấy đơn', 'amount': 'Sai tiền hoàn', 'status': 'Sai trạng thái'}
STATES = {'open': 'Đã tiếp nhận', 'review': 'Đang kiểm tra', 'resolved': 'Đã xử lý', 'closed': 'Đã đóng',
          'success': 'Thành công', 'failed': 'Thất bại'}
SUCCESS = 'Đơn hàng của bạn đã được xác nhận thành công. Ứng dụng sẽ cập nhật thông tin đơn hàng khi có dữ liệu mới.'
FIELDS = 'reference,code,topic,ordered_on,note,state,reply,created,updated'


def _schema(db):
    db.execute("""CREATE TABLE IF NOT EXISTS support_tickets(
        id INTEGER PRIMARY KEY, reference TEXT UNIQUE NOT NULL, owner INTEGER NOT NULL,
        request_key TEXT NOT NULL, code TEXT NOT NULL, topic TEXT NOT NULL,
        ordered_on TEXT NOT NULL, note TEXT NOT NULL, state TEXT NOT NULL,
        reply TEXT NOT NULL DEFAULT '', created INTEGER NOT NULL, updated INTEGER NOT NULL,
        UNIQUE(owner,request_key))""")
    db.execute("""CREATE UNIQUE INDEX IF NOT EXISTS support_active
                  ON support_tickets(owner,code,topic) WHERE state IN ('open','review')""")
    db.execute("""CREATE TABLE IF NOT EXISTS support_photos(
        reference TEXT PRIMARY KEY REFERENCES support_tickets(reference) ON DELETE CASCADE,
        fingerprint TEXT NOT NULL, jpeg BLOB NOT NULL)""")


def clean_photo(value):
    from PIL import Image, ImageOps
    if not isinstance(value,str) or not 1 <= len(value) <= 1400000:
        raise ApiError(413,'invalid_photo')
    try:
        raw = base64.b64decode(value,validate=True)
        with Image.open(io.BytesIO(raw),formats=['JPEG']) as image:
            if max(image.size)>2400 or image.width*image.height>4000000:
                raise ValueError
            clean = ImageOps.exif_transpose(image).convert('RGB')
            clean.info.clear()
            out = io.BytesIO()
            clean.save(out,'JPEG',quality=90,optimize=True)
            if out.tell()>1600000:
                raise ValueError
            return hashlib.sha256(raw).hexdigest(),out.getvalue()
    except (OSError,ValueError,Image.DecompressionBombError,SyntaxError):
        raise ApiError(413,'invalid_photo') from None


def attach_photo(db,ticket,photo,now):
    ref = ticket['reference']
    prior = db.execute('SELECT fingerprint FROM support_photos WHERE reference=?',(ref,)).fetchone()
    if prior:
        if prior[0]!=photo[0]:
            raise ApiError(409,'photo_exists')
        return
    if ticket['state'] not in ('open','review'):
        raise ApiError(409,'ticket_closed')
    db.execute('INSERT INTO support_photos VALUES(?,?,?)',(ref,*photo))
    db.execute('UPDATE support_tickets SET updated=? WHERE reference=?',(now,ref))


def upload(links,subject,body):
    ref=body['reference']
    if not isinstance(ref,str) or not re.fullmatch('YC[A-F0-9]{10}',ref):
        raise ApiError(422,'invalid_request')
    with links.account(subject) as (_,owner,scope):
        if scope!=body['account_scope']:
            raise ApiError(403,'pair_required')
        photo=clean_photo(body['photo'])
        with links.pairs.transaction() as (db,now):
            binding=db.execute('SELECT receipt FROM bindings WHERE subject=? AND owner=?',(subject,owner)).fetchone()
            if not binding or digest(binding[0])!=scope:
                raise ApiError(403,'pair_required')
            _schema(db)
            ticket=db.execute('SELECT * FROM support_tickets WHERE reference=? AND owner=?',(ref,owner)).fetchone()
            if not ticket:
                raise ApiError(404,'ticket_missing')
            attach_photo(db,ticket,photo,now)
            return dict(mode='LIVE',account_scope=scope,attached=True)


def _code(value):
    if not isinstance(value,str) or not re.fullmatch(r'[A-Za-z0-9]{1,40}', value):
        raise ApiError(422,'invalid_code')
    return value.upper()


def lookup(links, subject, body):
    if set(body) != {'code'}:
        raise ApiError(422,'invalid_request')
    code = _code(body['code'])
    with links.account(subject) as (db, owner, scope):
        alias = None
        if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='live_checkout_codes'").fetchone():
            match = db.execute('SELECT checkout FROM live_checkout_codes WHERE code=?',(code,)).fetchone()
            alias = match[0] if match else None
        rows = db.execute("""SELECT o.checkout FROM live_orders o JOIN live_links l USING(tag)
                    LEFT JOIN live_order_details d USING(checkout)
                    WHERE l.owner=? AND o.disputed=0 AND (o.checkout=? OR upper(d.order_sn)=? OR o.checkout=?)
                    LIMIT 2""", (owner, code, code, alias)).fetchall()
        order = None
        if len(rows) == 1:
            items = _orders(db,owner,1,MAX_KEY,'all',checkout=rows[0][0])['items']
            attach(db,items)
            settlement.attach(db,owner,items)
            order = items[0] if items else None
            if order and rows[0][0] == alias:
                order['order_sn'] = code
        summary = links.summary(db, owner)
        return dict(mode='LIVE',account_scope=scope,order=order,ambiguous=len(rows)>1,
                    last_sync_at=summary['last_sync_at'],sync_failed=summary['sync_failed'])


def _text(value, limit):
    return (isinstance(value,str) and len(value)<=limit and value.isprintable()
            and not re.search(r'https?://|www\.|[\u202a-\u202e]',value,re.I))


def create(links, subject, body):
    if set(body)=={'reference','photo','account_scope'}:
        return upload(links,subject,body)
    if set(body)-{'photo'} != {'code','topic','ordered_on','note','key','account_scope'}:
        raise ApiError(422,'invalid_request')
    code = _code(body['code'])
    topic, day, note, key = (body[k] for k in ('topic','ordered_on','note','key'))
    if (not isinstance(topic,str) or topic not in TOPICS or not _text(note,300)
            or not isinstance(key,str) or not re.fullmatch('[a-f0-9]{32}',key)
            or not isinstance(day,str)):
        raise ApiError(422,'invalid_request')
    if day:
        try:
            placed = date.fromisoformat(day)
            if placed.isoformat()!=day or placed > datetime.now(VIETNAM).date():
                raise ValueError()
        except ValueError:
            raise ApiError(422,'invalid_date') from None
    note = note.strip()
    with links.account(subject) as (_, owner, scope):
        if body['account_scope'] != scope:
            raise ApiError(403,'pair_required')
        photo = clean_photo(body['photo']) if 'photo' in body else None
        with links.pairs.transaction() as (db, now):
            # Revalidate under the same write lock as unpair/rebind.
            row = db.execute("SELECT receipt FROM bindings WHERE subject=? AND owner=?", (subject,owner)).fetchone()
            if not row or digest(row[0]) != scope:
                raise ApiError(403,'pair_required')
            _schema(db)
            prior = db.execute(f"SELECT {FIELDS} FROM support_tickets WHERE owner=? AND request_key=?",
                               (owner,key)).fetchone()
            if prior and (prior['code'],prior['topic'],prior['ordered_on'],prior['note']) != (code,topic,day,note):
                raise ApiError(409,'key_reused')
            if not prior:
                prior = db.execute(f"""SELECT {FIELDS} FROM support_tickets WHERE owner=? AND code=?
                                  AND topic=? AND state IN ('open','review')""",(owner,code,topic)).fetchone()
            if prior:
                if photo:
                    if (day,note)!=(prior['ordered_on'],prior['note']):
                        raise ApiError(409,'ticket_exists')
                    attach_photo(db,prior,photo,now)
                return dict(mode='LIVE',account_scope=scope,ticket=customer_ticket(prior,db),existing=True)
            links.pairs.limit(db,f'support:{owner}',now)
            ref = 'YC' + secrets.token_hex(5).upper()
            db.execute("""INSERT INTO support_tickets(reference,owner,request_key,code,topic,ordered_on,
                       note,state,created,updated) VALUES(?,?,?,?,?,?,?,'open',?,?)""",
                       (ref,owner,key,code,topic,day,note,now,now))
            ticket = db.execute(f'SELECT {FIELDS} FROM support_tickets WHERE reference=?',(ref,)).fetchone()
            if photo:
                attach_photo(db,ticket,photo,now)
            return dict(mode='LIVE',account_scope=scope,ticket=customer_ticket(ticket,db),existing=False)


def save_reply(db, ticket, state, reply, now):
    if state == 'success':
        reply = SUCCESS
    elif state == 'failed':
        if not _text(reply, 450) or not reply.strip():
            raise ValueError('Nhập lý do thất bại, tối đa 450 ký tự, không kèm liên kết.')
        reply = 'Kiểm tra đơn hàng thất bại. Lý do: ' + reply.strip()
    elif state not in ('review','closed','resolved') or not _text(reply,500) or not reply.strip():
        raise ValueError('Nhập phản hồi một dòng, tối đa 500 ký tự, không kèm liên kết.')
    db.execute('UPDATE support_tickets SET state=?,reply=?,updated=? WHERE reference=?',
               (state,reply.strip(),now,ticket['reference']))
    if state in ('success','failed'):
        db.execute("""CREATE TABLE IF NOT EXISTS support_results(
            id INTEGER PRIMARY KEY, reference TEXT NOT NULL UNIQUE REFERENCES support_tickets(reference))""")
        db.execute('INSERT INTO support_results(reference) VALUES(?)',(ticket['reference'],))


def customer_ticket(row,db):
    item = {k:row[k] for k in FIELDS.split(',')}
    if db.execute('SELECT 1 FROM support_photos WHERE reference=?',(row['reference'],)).fetchone():
        item['has_photo']=True
    if item['state'] in ('success','failed'):
        item['outcome'] = item['state']
        item['state'] = 'resolved'  # Older apps validate the original four states.
    return item


def history(links, subject, cursor):
    before = MAX_KEY if cursor is None else _integer(cursor,MAX_KEY)
    with links.account(subject) as (live, owner, scope):
        payouts = payout_cases.support(live, owner) if cursor is None else None
        with links.pairs.transaction() as (db, _):
            _schema(db)
            rows = db.execute(f"""SELECT id,{FIELDS} FROM support_tickets WHERE owner=? AND id<?
                                 ORDER BY id DESC LIMIT 11""",(owner,before)).fetchall()
            items = [customer_ticket(r,db) for r in rows[:10]]
            return dict(dict(payouts=payouts) if payouts else {}, mode='LIVE',account_scope=scope,items=items,
                        next_cursor=str(rows[9]['id']) if len(rows)>10 else None)


def admin(pairs, admins, actor, text):
    if actor not in admins or not pairs:
        return 'Chỉ quản trị viên mới có thể kiểm tra phiếu.'
    args = text.split(maxsplit=3)
    usage = ('/tickets để xem phiếu đang mở.\n/ticket MÃ để xem chi tiết.\n'
            '/ticket MÃ success hoặc /ticket MÃ review|failed|closed Nội dung phản hồi')
    with pairs.transaction() as (db, now):
        _schema(db)
        if args[0].split('@')[0].lower() == '/tickets':
            if len(args)>2 or len(args)==2 and not re.fullmatch('[1-9][0-9]{0,15}',args[1]):
                return usage
            after = int(args[1]) if len(args)==2 else 0
            rows = db.execute("""SELECT id,reference,topic,state FROM support_tickets
                               WHERE state IN ('open','review') AND id>? ORDER BY id LIMIT 11""",(after,)).fetchall()
            if not rows:
                return 'Không có phiếu đang chờ ở trang này.'
            lines = [f"{r['reference']} · {TOPICS[r['topic']]} · {STATES[r['state']]}" for r in rows[:10]]
            if len(rows)>10:
                lines.append(f"Trang sau /tickets {rows[9]['id']}")
            return '\n'.join(lines) + '\n' + usage
        if len(args)==3 and args[2]=='success':
            args.append('')
        if len(args) not in (2,4):
            return usage
        ref = args[1].upper()
        ticket = db.execute('SELECT * FROM support_tickets WHERE reference=?',(ref,)).fetchone()
        if not ticket:
            return 'Không tìm thấy mã phiếu.'
        if len(args)==2:
            return (f"{ref} · {STATES[ticket['state']]}\n{TOPICS[ticket['topic']]} · {ticket['code']}\n"
                    f"Tài khoản Telegram {ticket['owner']} · Ngày đặt {ticket['ordered_on'] or 'chưa rõ'}\n"
                    f"Ghi chú của khách · {ticket['note'] or 'Không có'}\n"
                    f"Phản hồi · {ticket['reply'] or 'Chưa có'}")
        state, reply = args[2], args[3].strip()
        if ticket['state'] not in ('open','review'):
            return 'Phiếu này đã kết thúc.'
        try:
            save_reply(db,ticket,state,reply,now)
        except ValueError as exc:
            return usage + '\n' + str(exc)
        return f"{ref} · {STATES[state]}. Đã lưu phản hồi để khách xem trong ứng dụng."
