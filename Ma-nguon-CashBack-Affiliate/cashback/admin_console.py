"""Local dashboard with scoped account edits and isolated TEST-01 operations."""
from contextlib import closing, contextmanager
import hmac
import base64
import secrets
import sqlite3
import time

from . import accounts, settlement, trial_requests, wallet_ledger
from .core import InputError
from .pairing import PairStore, digest
from .trial_wallet import START, TrialWallet


@contextmanager
def reader(path):
    if path.is_symlink():
        raise ValueError('Invalid database')
    with closing(sqlite3.connect(path.as_uri() + '?mode=ro', uri=True, timeout=2)) as db:
        db.row_factory = sqlite3.Row
        db.execute('BEGIN')
        yield db


def identity(db):
    if db.execute("""SELECT 1 FROM sqlite_master WHERE type='table'
                     AND name IN ('mock_reports','api_demo_marker')""").fetchone():
        raise ValueError('Wrong database')
    row = db.execute('SELECT * FROM live_settings WHERE singleton=1').fetchone()
    if not row or not row['bot'].isdigit() or not row['aff'].isdigit():
        raise ValueError('Invalid scope')
    return row


class Console:
    def __init__(self, path, admins, bps, affiliate=None):
        self.path = path.absolute()
        self.admins = admins
        self.bps = bps
        self.key = secrets.token_bytes(32)
        with reader(self.path) as db:
            row = identity(db)
            if not admins or not 0 <= bps <= 10000 or (affiliate and affiliate != row['aff']):
                raise ValueError('Invalid config')
            self.pairs = PairStore(path, row['bot'], row['aff'])
        self.wallet = TrialWallet(self.pairs, admins)

    def authorize(self, db, actor):
        row = identity(db)
        if (type(actor) is not int or actor not in self.admins
                or digest(f"{row['bot']}:{row['aff']}") != self.pairs.scope
                or accounts.locked(db, actor)
                or not db.execute('SELECT 1 FROM live_users WHERE owner=?', (actor,)).fetchone()):
            raise PermissionError
        return row

    def alias(self, owner):
        return 'KH-' + hmac.digest(self.key, str(owner).encode(), 'sha256').hex()[:10].upper()

    def resolve(self, db, alias):
        matches = [r[0] for r in db.execute('SELECT owner FROM live_users') if self.alias(r[0]) == alias]
        if len(matches) != 1:
            raise InputError('Mã khách không còn hiệu lực. Hãy tải lại.')
        return matches[0]

    def support_queue(self):
        if not self.pairs.path.is_file():
            return []
        with reader(self.pairs.path) as db:
            if [r[0] for r in db.execute('SELECT scope FROM pairing_scope')] != [self.pairs.scope]:
                raise PermissionError
            if not db.execute("SELECT 1 FROM sqlite_master WHERE name='support_tickets'").fetchone():
                return []
            photos = dict(db.execute('SELECT reference,fingerprint FROM support_photos')) if self.has_photos(db) else {}
            return [dict(user=self.alias(r['owner']),reference=r['reference'],topic=r['topic'],
                         code=r['code'],state=r['state'],created=r['created'],updated=r['updated'],
                         has_photo=r['reference'] in photos,
                         revision=self.ticket_revision(r,photos.get(r['reference']))) for r in db.execute("""
                    SELECT * FROM support_tickets ORDER BY CASE state WHEN 'open' THEN 0
                      WHEN 'review' THEN 1 ELSE 2 END,id DESC""")]

    @staticmethod
    def has_photos(db):
        return db.execute("SELECT 1 FROM sqlite_master WHERE name='support_photos'").fetchone()

    def ticket_revision(self, ticket, fingerprint=None):
        return hmac.digest(self.key,repr((tuple(ticket),fingerprint)).encode(),'sha256').hex()

    def support_ticket(self, actor, body):
        from .order_support import FIELDS, SUCCESS, save_reply
        with reader(self.path) as db:
            self.authorize(db, actor)
        if set(body) not in ({'reference'}, {'reference','revision','reply','state'}):
            raise ValueError
        with self.pairs.transaction() as (db, now):
            r = db.execute('SELECT * FROM support_tickets WHERE reference=?',(body['reference'],)).fetchone()
            if not r:
                raise InputError('Không tìm thấy yêu cầu.')
            photo = db.execute('SELECT fingerprint,jpeg FROM support_photos WHERE reference=?',
                               (r['reference'],)).fetchone() if self.has_photos(db) else None
            revision = self.ticket_revision(r,photo[0] if photo else None)
            if 'state' not in body:
                return dict({k:r[k] for k in FIELDS.split(',')}, user=self.alias(r['owner']),
                            photo=base64.b64encode(photo[1]).decode('ascii') if photo else None,
                            revision=revision,successMessage=SUCCESS)
            if r['state'] not in ('open','review') or body['revision'] != revision:
                raise InputError('Phiếu đã thay đổi. Đóng và mở lại để xem phản hồi mới nhất.')
            reply, state = body['reply'], body['state']
            if state not in ('review','closed','success','failed'):
                raise InputError('Hãy chọn kết quả xử lý.')
            try:
                save_reply(db,r,state,reply,now)
            except ValueError as exc:
                raise InputError(str(exc)) from None
            return {'changed': True}

    def profile(self, actor, alias):
        with reader(self.path) as db:
            self.authorize(db, actor)
            owner = self.resolve(db, alias)
            result = accounts.profile(db, owner)
            default = db.execute('SELECT new_bps FROM live_rate_changes ORDER BY revision DESC LIMIT 1').fetchone()
            result.update(user=alias, telegram=str(owner), admin=owner in self.admins,
                          default=default[0] if default else self.bps, linked=None, tickets=[])
        if self.pairs.path.is_file():
            with reader(self.pairs.path) as db:
                if [r[0] for r in db.execute('SELECT scope FROM pairing_scope')] != [self.pairs.scope]:
                    raise PermissionError
                binding = db.execute('SELECT linked_at FROM bindings WHERE owner=?',(owner,)).fetchone()
                result['linked'] = binding[0] if binding else None
                if db.execute("SELECT 1 FROM sqlite_master WHERE name='support_tickets'").fetchone():
                    result['tickets'] = [dict(r) for r in db.execute("""SELECT reference,code,topic,
                        state,updated,note,reply FROM support_tickets WHERE owner=? ORDER BY id DESC""",(owner,))]
        return result

    def snapshot(self, actor):
        with reader(self.path) as db:
            settings = self.authorize(db, actor)
            from . import leaderboard, live_payout, live_stats
            data = self.live(db)
            status = live_payout.queue_status(db)
            data['payoutVersion'], data['caseVersion'] = status['version'], status['cases']
            data['payouts'] = live_payout.snapshot(db, self, actor)
            data['ranking'] = leaderboard.snapshot(db, self)
            data['stats'], data['statsVersion'] = live_stats.snapshot(db), live_stats.version(db)
            data.update(sync=settings['last_sync'], unmatched=settings['unmatched'], now=int(time.time()))
        data['support'] = self.support_queue()
        data['supportVersion'] = self.support_version(data['support'])
        try:
            data['trial'] = self.trial(actor) if self.wallet.path.exists() else None
        except (InputError, sqlite3.Error, ValueError, OSError):
            data['trial'] = {'error': True}
        return data

    @staticmethod
    def support_version(queue):
        return digest(''.join(t['revision'] for t in queue)) if queue else ''

    def live(self, db):
        users = {}
        policies = {r['owner']: r for r in db.execute('SELECT owner,rate,locked FROM live_accounts')} if accounts.installed(db) else {}
        for row in db.execute("""SELECT u.owner,count(l.tag) AS links FROM live_users u
                                LEFT JOIN live_links l USING(owner) GROUP BY u.owner"""):
            owner = row['owner']
            policy = policies.get(owner)
            users[owner] = dict(user=self.alias(owner), suffix=str(owner)[-4:], admin=owner in self.admins,
                                locked=bool(policy and policy['locked']), rate=policy['rate'] if policy else None,
                                links=row['links'], orders=0, available=0, held=0)
        positions = list(settlement.entries(db))
        audit = wallet_ledger.audit(db, positions)
        credited = {}
        for credit, ok in positions:
            credited[credit['checkout']] = (credit['batch'], ok)
            users[credit['original_owner']]['available' if ok else 'held'] += credit['original_share']
        from . import live_payout, payout_cases
        for user in users.values():
            user.update(credited=user['available']+user['held'], adjustment=user['held'],
                        reserved=0, paid=0, deficit=0, mismatch=False, bonus=0)
        # Ranking prizes are withdrawable, but they are not part of the order journal.
        bonus = settlement.prizes(db)
        if bonus:
            for owner, prize in db.execute('SELECT owner,sum(prize) FROM live_board_rows GROUP BY owner'):
                users[owner]['bonus'] = prize
                users[owner]['available'] += prize
        if live_payout.installed(db):
            returned = payout_cases.refunded(db)
            for owner, held, paid in db.execute('''SELECT owner,
                sum(CASE WHEN state IN ('pending','processing','transferring','uncertain') THEN amount ELSE 0 END),
                sum(CASE WHEN state='paid' THEN amount ELSE 0 END) FROM live_payouts GROUP BY owner'''):
                u = users[owner]
                paid -= returned.get(owner, 0)
                net = u['available'] - held - paid
                u.update(available=max(0,net), reserved=held, paid=paid, deficit=max(0,-net))
                u['held'] += held
        # Independently compare wallet movements with the current order positions.
        ledger = dict(db.execute("""SELECT owner,sum(CASE WHEN kind='hold' THEN -amount ELSE amount END)
                                    FROM live_ledger GROUP BY owner"""))
        for owner,u in users.items():
            u['mismatch'] = ledger.get(owner,0) != u['credited'] - u['adjustment']
        available = sum(u['available'] for u in users.values())
        reserved = sum(u['reserved'] for u in users.values())
        paid = sum(u['paid'] for u in users.values())
        deficit = sum(u['deficit'] for u in users.values())
        reconciled = (audit.balanced and not deficit and not any(u['mismatch'] for u in users.values())
                      and audit.credited + bonus == available + audit.held + reserved + paid)
        if not audit.balanced:
            for user in users.values():
                user.update(available=None, held=None)

        orders = []
        query = settlement.SOURCE.format(extra='p.name,d.gmv,d.purchased,d.recorded,d.order_sn,')
        for row in db.execute(query + """ LEFT JOIN live_previews p ON p.tag=l.tag
                ORDER BY coalesce(d.recorded,d.purchased,0) DESC, o.rowid DESC"""):
            item = dict(row)
            user = users[item.pop('owner')]
            user['orders'] += 1
            del item['tag']
            batch, valid = credited.get(row['checkout'], (None, False))
            if batch is not None:
                phase = 'credited' if valid and audit.balanced else 'review'
            elif row['disputed']:
                phase = 'review'
            elif row['status'] == 'cancelled':
                phase = 'cancelled'
            elif settlement.eligible(row):
                phase = 'ready'
            else:
                phase = 'pending'
            orders.append(dict(item, user=user['user'], phase=phase, batch=batch))

        batches = [dict(r) for r in db.execute("""SELECT s.batch,s.confirmed,s.received,s.deductions,
            count(c.checkout) AS orders, coalesce(sum(c.share),0) AS credited
            FROM live_settlements s LEFT JOIN live_credits c USING(batch)
            WHERE s.received IS NOT NULL GROUP BY s.batch ORDER BY s.confirmed DESC""")]
        rate = db.execute('SELECT new_bps FROM live_rate_changes ORDER BY revision DESC LIMIT 1').fetchone()
        notices = db.execute("""SELECT (SELECT count(*) FROM live_order_subscribers),
                            (SELECT count(*) FROM live_order_notices),
                            (SELECT count(*) FROM live_settlement_notices)""").fetchone()
        return dict(orders=orders, users=list(users.values()), batches=batches,
                    audit=dict(balanced=audit.balanced, credited=audit.credited,
                               available=available, bonus=bonus, held=audit.held, reserved=reserved, paid=paid,
                               deficit=deficit, reconciled=reconciled),
                    bps=rate[0] if rate else self.bps, subscribed=notices[0],
                    orderQueue=notices[1], settlementQueue=notices[2])

    def trial(self, actor, number=None, revision=None):
        if actor not in self.admins:
            raise PermissionError
        with reader(self.wallet.path) as db:
            if [r[0] for r in db.execute('SELECT scope FROM trial_scope')] != [self.pairs.scope]:
                raise ValueError('Wrong TEST scope')
            held, paid, funded = trial_requests.reconcile(db, START)
            balance, current = db.execute('SELECT balance,revision FROM trial_entries ORDER BY id DESC LIMIT 1').fetchone()
            if number is not None:
                if revision != current:
                    raise InputError('Ví TEST đã thay đổi. Tải lại để kiểm tra.')
                row = trial_requests.detail(db, number, actor, self.admins)
                del row['handler']
                return row
            rows = trial_requests.history(db, None, True)
            for row in rows:
                row['can_handle'] = trial_requests.detail(db, row['id'], actor, self.admins)['can_handle']
            return dict(balance=balance, revision=current, held=held, paid=paid, funded=funded, rows=rows,
                        queue=db.execute('SELECT count(*) FROM trial_updates WHERE sent=0').fetchone()[0])

    def change(self, actor, number, revision, action, note=None):
        with reader(self.path) as db:
            self.authorize(db, actor)
        if type(number) is not int or action not in ('process', 'paid', 'decline'):
            raise InputError('Thao tác TEST không hợp lệ.')
        if action != 'process' and (not isinstance(note, str) or not note.strip()):
            raise InputError('Cần nhập mã giao dịch thử hoặc lý do từ chối.')
        self.trial(actor, number, revision)
        self.wallet.access(actor, action=action, number=number, revision=revision, note=note)
