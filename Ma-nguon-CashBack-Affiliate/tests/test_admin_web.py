import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from cashback import admin_auth, admin_server
from cashback.admin_console import Console
from cashback.core import InputError
from cashback.live import LiveUI
from cashback.live_store import LiveStore
from cashback.pairing import PairStore


class ConsoleTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / 'live.sqlite3'
        provider = Mock(aff_id='123')
        self.store = LiveStore(self.path, provider, 8000, '1')
        self.addCleanup(self.store.close)
        for owner in (3, 42, 43):
            self.store.register(owner)
        self.app = Console(self.path, {42, 43}, 8000)
        self.wallet = self.app.wallet
        self.sessions = admin_auth.Sessions(self.app.pairs, self.app.admins)
        self.ui = LiveUI(self.store, self.app.admins, pairing=self.app.pairs)

    def code(self):
        return self.ui.reply(42, '/admin', 1).splitlines()[-2]

    def test_support_queue_and_customer_reply(self):
        from cashback import order_support
        from contextlib import nullcontext
        links = Mock(pairs=self.app.pairs)
        links.account.side_effect=lambda subject:nullcontext((self.store.db,3,'test'))
        self.assertEqual(self.app.snapshot(42)['support'],[])
        with self.app.pairs.transaction() as (db,now):
            order_support._schema(db)
            db.execute("""INSERT INTO support_tickets(reference,owner,request_key,code,topic,
                ordered_on,note,state,created,updated) VALUES('YC123',3,'k','ABC','missing',
                '','customer note','open',?,?)""",(now,now))
        snap=self.app.snapshot(42)
        self.assertEqual(snap['support'][0]['reference'],'YC123')
        self.assertNotIn('customer note',str(snap['support']))
        with self.assertRaises(PermissionError):
            self.app.support_ticket(3,dict(reference='YC123'))
        detail=self.app.support_ticket(42,dict(reference='YC123'))
        self.assertEqual(detail['note'],'customer note')
        body=dict(reference='YC123',revision=detail['revision'],state='review',reply='Checking')
        self.app.support_ticket(42,body)
        self.assertNotEqual(snap['supportVersion'],self.app.snapshot(42)['supportVersion'])
        with self.assertRaises(InputError):
            self.app.support_ticket(43,dict(body,reply='Stale'))
        self.assertEqual(order_support.history(links,'test',None)['items'][0]['reply'],'Checking')

    def test_same_admin_allowlist_as_telegram(self):
        single = dict(ALLOWED_USER_IDS='42')
        self.assertEqual(admin_server.configured_admins(single), {42})
        self.assertEqual(admin_server.configured_admins(dict(ALLOWED_USER_IDS='42,3')), set())
        self.assertEqual(admin_server.configured_admins(dict(single, ADMIN_USER_IDS='43')), {43})
        with self.assertRaises(ValueError):
            admin_server.configured_admins(dict(single, ADMIN_USER_IDS='bad'))

    def test_login_private_admin_single_use_and_revocation(self):
        with patch.object(admin_auth, 'issue') as issue:
            self.ui.reply(3, '/admin', 2)
            self.ui.dispatch(Mock(), {'message': {'chat': {'id':42, 'type':'group'},
                'from': {'id':42}, 'text':'/admin'}})
            issue.assert_not_called()
        first, code = self.code(), self.code()
        with self.assertRaises(PermissionError):
            self.sessions.login(first)
        other = admin_auth.Sessions(PairStore(self.path, '2', '123'), {42})
        with self.assertRaises(PermissionError):
            other.login(code)
        token = self.sessions.login(code)
        self.assertEqual(self.sessions.check(token), 42)
        with self.assertRaises(PermissionError):
            self.sessions.login(code)
        self.app.admins.clear()
        with self.assertRaises(PermissionError):
            self.sessions.check(token)

    def test_expiry_and_logout(self):
        pairs = self.app.pairs
        pairs.now = lambda: 10
        code = self.code()
        pairs.now = lambda: 310
        with self.assertRaises(PermissionError):
            self.sessions.login(code)
        token = self.sessions.login(self.code())
        self.sessions.check(token, True)
        with self.assertRaises(PermissionError):
            self.sessions.check(token)
        # One sign-in lasts two hours and not a second more.
        with patch('cashback.admin_auth.time.monotonic', return_value=1000):
            token = self.sessions.login(self.code())
        with patch('cashback.admin_auth.time.monotonic', return_value=1000 + 2 * 3600 - 1):
            self.assertEqual(self.sessions.check(token), 42)
        with patch('cashback.admin_auth.time.monotonic', return_value=1000 + 2 * 3600):
            with self.assertRaises(PermissionError):
                self.sessions.check(token)

    def test_readonly_no_implicit_test_account_or_live_write(self):
        with self.assertRaises(PermissionError):
            self.app.snapshot(3)
        with self.assertRaises(ValueError):
            Console(self.path, {42}, 8000, '456')
        before = self.path.read_bytes()
        result = self.app.snapshot(42)
        self.assertIsNone(result['trial'])
        self.assertFalse(self.wallet.path.exists())
        self.assertEqual(before, self.path.read_bytes())
        self.assertTrue(result['audit']['balanced'])
        self.assertEqual(len(result['users']), 3)

    def test_ready_credit_and_correction(self):
        self.store.provider.create_link.return_value = ('https://s.shopee.vn/abc', '12')
        self.store.create_link(3, 'https://shopee.vn/product/123/456', 'test')
        tag = self.store.db.execute('SELECT tag FROM live_links').fetchone()[0]
        row = dict(checkout_id='101', utm_content=tag, status_code='completed',
                   commission_status='approved', affiliate_net_commission='10000', complete_time=1767225600)
        self.store.provider.pages.return_value = [[row]]
        from unittest.mock import patch
        with patch('cashback.settlement.credit_approved'):
            list(self.store.sync_pages())
        snap = self.app.snapshot(42)
        self.assertEqual(snap['orders'][0]['phase'], 'ready')
        self.assertEqual(snap['audit']['available'], 0)
        self.assertNotIn(tag, json.dumps(snap))
        service = self.ui.settlements
        draft = service.preview(42, '/settle KY01 GD001 9000 1000\n101 10000')
        service.finish(42, draft.token, True)
        snap = self.app.snapshot(42)
        self.assertEqual(snap['orders'][0]['phase'], 'credited')
        self.assertEqual(snap['audit']['available'], 7056)
        self.assertEqual(snap['batches'][0]['received'], 9000)
        row['status_code'] = 'cancelled'
        list(self.store.sync_pages())
        snap = self.app.snapshot(42)
        self.assertEqual(snap['orders'][0]['phase'], 'review')
        self.assertEqual(snap['audit']['held'], 7056)
        self.assertEqual(snap['audit']['available'], 0)

    def withdraw(self):
        state = self.wallet.access(3, viewer_scope='test', code=self.wallet.invite(42))
        self.wallet.access(3, viewer_scope='test', action='withdraw', amount=20000,
                           destination='demo1', revision=state['revision'])
        return self.app.snapshot(42)['trial']['revision']

    def test_testwallet_reject_and_stale_double_click(self):
        rev = self.withdraw()
        for actor, action, error in [(3,'process',PermissionError),(42,'reset',InputError),
                                     (42,'paid',InputError),(42,'decline',InputError)]:
            with self.assertRaises(error):
                self.app.change(actor, 1, rev, action)
        self.app.change(42, 1, rev, 'process')
        snap = self.app.snapshot(43)['trial']
        self.assertFalse(snap['rows'][0]['can_handle'])
        with self.assertRaises(InputError):
            self.app.change(43, 1, snap['revision'], 'decline', 'Sai thông tin')
        with self.assertRaises(InputError):
            self.app.change(42, 1, rev, 'decline', 'Sai thông tin')
        self.app.change(42, 1, snap['revision'], 'decline', 'Sai thông tin')
        with self.assertRaises(InputError):
            self.app.change(42, 1, snap['revision'], 'decline', 'Sai thông tin')
        result = self.app.snapshot(42)['trial']
        self.assertEqual((result['balance'], result['held'], result['queue']), (1000000, 0, 2))
        self.assertEqual(result['rows'][0]['reason'], 'Sai thông tin')

    def test_payment_only_test(self):
        self.app.change(42, 1, self.withdraw(), 'process')
        self.app.change(42, 1, self.app.snapshot(42)['trial']['revision'], 'paid', 'TEST-GD01')
        result = self.app.snapshot(42)
        self.assertEqual(result['trial']['paid'], 20000)
        self.assertEqual(result['audit']['credited'], 0)
        self.assertEqual(result['batches'], [])

    def test_http_boundaries_without_network(self):
        def request(path, data, token='', origin=admin_auth.ORIGIN, host='127.0.0.1:8765'):
            body = json.dumps(data).encode()
            raw = (f'POST {path} HTTP/1.1\r\nHost: {host}\r\nOrigin: {origin}\r\n'
                   f'Content-Type: application/json\r\nContent-Length: {len(body)}\r\n'
                   f'X-Session: {token}\r\n\r\n').encode() + body
            sock = Mock()
            sock.makefile.return_value = io.BytesIO(raw)
            admin_server.Handler(sock, ('127.0.0.1', 1), Mock(origin=admin_auth.ORIGIN,
                                  sessions=self.sessions, console=self.app))
            response = b''.join(c.args[0] for c in sock.sendall.call_args_list)
            self.assertIn(b'Cache-Control: no-store', response)
            return int(response.split()[1]), json.loads(response.split(b'\r\n\r\n')[1])
        self.assertEqual(request('/payout-status', {})[0], 401)
        self.assertEqual(request('/snapshot', {})[0], 401)
        self.assertEqual(request('/payout-case', dict(number=1, version=1, action='check'))[0], 401)
        body = dict(code=self.code())
        self.assertEqual(request('/login', body, origin='https://example.org')[0], 403)
        self.assertEqual(request('/login', body, host='example.org')[0], 403)
        token = request('/login', body)[1]['token']
        self.assertEqual(request('/payout-status', {}, token), (200, {'version':0,'pending':[],'cases':0,'statsVersion':''}))
        self.assertEqual(request('/payout-case', {}, token)[0], 400)
        self.assertEqual(request('/payout-case', dict(number=1, version=1, action='check'), token)[0], 409)
        month = dict(month='2026-12', revision='x', checked=True)
        self.assertEqual(request('/ranking', month)[0], 401)
        self.assertEqual(request('/ranking', dict(month, checked=False), token)[0], 400)
        self.assertEqual(request('/ranking', dict(month='2026-12', revision='x'), token)[0], 400)
        self.assertEqual(request('/ranking', month, token)[0], 409)
        self.assertEqual(request('/snapshot', {}, token)[0], 200)
        self.assertEqual(request('/logout', {}, token)[0], 200)
        self.assertEqual(request('/snapshot', {}, token)[0], 401)
