"""Pairing checks: real SQLite, stub Google keys and Telegram. No external calls."""
import base64
import concurrent.futures
import importlib.util
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import time
import unittest
from unittest.mock import Mock, patch

from cashback.live import LiveUI
from cashback.live_store import LiveStore
from cashback.pairing import PairError, PairStore, digest

HAS_API = all(importlib.util.find_spec(p) for p in ('fastapi', 'cryptography', 'httpx'))
if HAS_API:
    from cryptography.hazmat.primitives import serialization, hashes
    from cryptography.hazmat.primitives.asymmetric import padding
    import httpx
    from cashback.firebase_tokens import FirebaseTokens, CERTS
    from cashback.pair_api import configured_store, create_pair_app, local_tls


class PairingTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / 'test.sqlite3'
        self.now = 100
        self.pairs = PairStore(self.path, '42', '55', now=lambda: self.now)
        self.provider = Mock(aff_id='55')
        self.live = LiveStore(self.path, self.provider, 8000, '42')
        self.addCleanup(self.live.close)
        self.live.register(10123)
        self.live.register(20456)
        self.ui = LiveUI(self.live, {99}, pairing=self.pairs)
        self.api = Mock()
        self.alice = digest('test:alice')
        self.bob = digest('test:bob')

    def send(self, text, owner=10123, kind='private'):
        self.api.reset_mock()
        self.ui.dispatch(self.api, {'update_id': 3, 'message': {'from': {'id': owner},
                         'chat': {'id': owner, 'type': kind}, 'text': text}})
        if self.api.call.called:
            return self.api.call.call_args.args[1]

    def click(self, panel, index=0, owner=10123, kind='private', chat=None):
        self.api.reset_mock()
        data = panel['reply_markup']['inline_keyboard'][0][index]['callback_data']
        self.ui.dispatch(self.api, {'callback_query': {'id': 'cb', 'from': {'id': owner},
                         'message': {'message_id': 123, 'chat': {'id': chat or owner, 'type': kind}},
                         'data': data}})
        return self.api.call.call_args.args[1]

    def test_confirm_replay_isolation_and_remove(self):
        issued = self.pairs.issue(self.alice)
        panel = self.send('/pair ' + issued['code'])
        self.assertNotIn(issued['code'], panel['text'])
        self.assertIn(issued['check_number'], panel['text'])
        self.assertEqual(self.pairs.status(self.alice)['state'], 'confirm')
        self.assertEqual(self.pairs.status(self.bob)['state'], 'unlinked')
        self.assertIn('Đã liên kết', self.click(panel)['text'])
        self.assertIn('Đã liên kết', self.click(panel, 1)['text'])
        self.assertEqual(self.pairs.status(self.alice), {'state': 'linked', 'suffix': '0123'})
        self.assertNotIn('reply_markup', self.send('/pair ' + issued['code'], 20456))
        with self.assertRaisesRegex(PairError, 'already_linked'):
            self.pairs.issue(self.alice)
        self.assertIn('đã liên kết', self.send('/pair ' + self.pairs.issue(self.bob)['code'])['text'])
        first = self.send('/unpair')
        self.click(first, 1)
        self.click(first)
        self.assertEqual(self.pairs.status(self.alice)['state'], 'linked')
        second = self.send('/unpair')
        self.click(second, owner=20456)
        self.assertEqual(self.pairs.status(self.alice)['state'], 'linked')
        self.click(second)
        self.click(panel)
        self.assertEqual(self.pairs.status(self.alice)['state'], 'unlinked')
        self.assertTrue(self.live.registered(10123))
        self.provider.create_link.assert_not_called()

    def test_group_registration_forgery_and_cancel(self):
        code = self.pairs.issue(self.alice)['code']
        self.assertIsNone(self.send('/pair ' + code, kind='group'))
        self.assertIn('/start', self.send('/pair ' + code, 33)['text'])
        self.assertEqual(self.pairs.status(self.alice)['state'], 'pending')
        panel = self.send('/pair ' + code)
        self.click(panel, kind='group')
        self.click(panel, owner=20456)
        self.click(panel, chat=20456)
        self.assertEqual(self.pairs.status(self.alice)['state'], 'confirm')
        self.click(panel, 1)
        self.click(panel)
        self.assertEqual(self.pairs.status(self.alice)['state'], 'unlinked')
        self.assertNotIn('reply_markup', self.send('/pair ' + code))

    def test_expiry_reissue_and_api_cancel(self):
        first = self.pairs.issue(self.alice)
        old = self.send('/pair ' + first['code'])
        second = self.pairs.issue(self.alice)
        self.click(old)
        self.assertEqual(self.pairs.status(self.alice)['state'], 'pending')
        current = self.send('/pair ' + second['code'])
        self.now += 300
        self.click(current)
        self.assertEqual(self.pairs.status(self.alice)['state'], 'unlinked')
        panel = self.send('/pair ' + self.pairs.issue(self.alice)['code'])
        self.pairs.cancel(self.alice)
        self.click(panel)
        self.assertEqual(self.pairs.status(self.alice)['state'], 'unlinked')

    def test_no_raw_code_or_uid_and_limits_survive_restart(self):
        code = self.pairs.issue(self.alice)['code']
        content = self.pairs.path.read_bytes()
        self.assertNotIn(code.encode(), content)
        self.assertNotIn(b'test:alice', content)
        for _ in range(5):
            self.send('/pair AAAAAAAAAAAA')
        self.assertIn('một phút', self.send('/pair ' + code)['text'])
        for _ in range(4):
            self.pairs.issue(self.bob)
        other = PairStore(self.path, '42', '55', now=lambda: self.now)
        other.issue(self.bob)
        with self.assertRaisesRegex(PairError, 'rate_limited'):
            self.pairs.issue(self.bob)
        self.now += 60
        self.assertIn('reply_markup', self.send('/pair ' + code))
        with self.assertRaisesRegex(PairError, 'scope_mismatch'):
            PairStore(self.path, '43', '55').status(self.alice)

    def test_competing_claims_and_duplicate_confirmation(self):
        code = self.pairs.issue(self.alice)['code']
        def claim(owner):
            try:
                return owner, self.pairs.claim(owner, code)[0]
            except PairError:
                return None
        with concurrent.futures.ThreadPoolExecutor(2) as pool:
            winners = list(filter(None, pool.map(claim, (10123, 20456))))
            self.assertEqual(len(winners), 1)
            owner, token = winners[0]
            outcomes = list(pool.map(lambda _: self.pairs.decide(owner, token, True), range(2)))
            self.assertEqual(outcomes, ['linked', 'linked'])
        self.assertEqual(self.pairs.status(self.alice)['suffix'], str(owner)[-4:])

    def test_private_confirmation_survives_restart_and_old_buttons_stay_invalid(self):
        first = self.pairs.issue(self.alice)
        panel = self.send('/pair ' + first['code'])
        fresh = PairStore(self.path, '42', '55', now=lambda: self.now)
        self.ui = LiveUI(self.live, set(), pairing=fresh)
        self.assertEqual(panel, self.send('/pair ' + first['code']))
        self.click(panel)
        self.assertEqual(self.pairs.status(self.alice)['state'], 'linked')
        old = self.send('/unpair')
        self.now += 301
        self.click(old)
        self.assertEqual(fresh.status(self.alice)['state'], 'linked')
        self.click(self.send('/unpair'))
        second = fresh.issue(self.bob)
        self.click(self.send('/pair ' + second['code']))
        self.click(old)
        self.click(panel)
        self.assertEqual(fresh.status(self.alice)['state'], 'unlinked')
        self.assertEqual(fresh.status(self.bob)['state'], 'linked')

    def test_replacing_request_cannot_transfer_another_owners_confirmation(self):
        first = self.pairs.issue(self.alice)
        old = self.send('/pair ' + first['code'])
        second = self.pairs.issue(self.bob)
        new = self.send('/pair ' + second['code'])
        self.click(old)
        self.assertEqual(self.pairs.status(self.alice)['state'], 'unlinked')
        self.assertEqual(self.pairs.status(self.bob)['state'], 'confirm')
        self.click(new)
        self.assertEqual(self.pairs.status(self.bob)['state'], 'linked')


def b64(data):
    return base64.urlsafe_b64encode(data).decode().rstrip('=')


@unittest.skipUnless(HAS_API, 'Requires requirements-api.txt')
class FirebaseApiTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        folder = Path(tmp.name)
        path = folder / 'live.sqlite3'
        self.live = LiveStore(path, Mock(aff_id='111'), 8100, '123')
        self.addCleanup(self.live.close)
        self.live.register(876543)
        self.path = path
        self.before = path.read_bytes()
        self.store = configured_store(path)
        cert, key = local_tls(folder / 'usb')
        self.assertEqual(local_tls(folder / 'usb'), (cert, key))
        self.private = serialization.load_pem_private_key(key.read_bytes(), None)
        mock = patch('cashback.firebase_tokens.httpx.get')
        self.get = mock.start()
        self.addCleanup(mock.stop)
        self.get.return_value = httpx.Response(200, request=httpx.Request('GET', CERTS),
                headers={'cache-control': 'public, max-age=300'}, json={'test-key': cert.read_text()})
        self.project = 'test-firebase'
        self.app = create_pair_app(self.store, FirebaseTokens(self.project))
        self.client = httpx.AsyncClient(transport=httpx.ASGITransport(app=self.app), trust_env=False,
                                        base_url='https://127.0.0.1')
        self.addAsyncCleanup(self.client.aclose)
        self.route = '/v1/telegram'
        self.headers = self.auth()

    def auth(self, alg='RS256', kid='test-key', **updates):
        now = int(time.time())
        payload = {'aud': self.project, 'iss': 'https://securetoken.google.com/' + self.project,
                   'sub': 'alice', 'iat': now - 20, 'auth_time': now - 30, 'exp': now + 3500,
                   'firebase': {'sign_in_provider': 'google.com'}, **updates}
        header = {'alg': alg, 'kid': kid, 'typ': 'JWT'}
        message = '.'.join(b64(json.dumps(obj).encode()) for obj in (header, payload))
        signature = self.private.sign(message.encode(), padding.PKCS1v15(), hashes.SHA256())
        return {'Authorization': 'Bearer ' + message + '.' + b64(signature)}

    async def test_https_to_bot_and_back(self):
        issued = await self.client.post(self.route, headers=self.headers)
        self.assertEqual(issued.status_code, 200, issued.text)
        data = issued.json()
        self.assertEqual(data['state'], 'pending')
        self.assertEqual(issued.headers['cache-control'], 'no-store')
        ui = LiveUI(self.live, set(), pairing=self.store)
        telegram = Mock()
        ui.dispatch(telegram, {'update_id': 5, 'message': {'chat': {'type': 'private', 'id': 876543},
                              'from': {'id': 876543}, 'text': '/pair ' + data['code']}})
        panel = telegram.call.call_args.args[1]
        self.assertIn(data['check_number'], panel['text'])
        self.assertNotIn('code', (await self.client.get(self.route, headers=self.headers)).json())
        ui.dispatch(telegram, {'callback_query': {'id': 'id', 'from': {'id': 876543},
                               'message': {'chat': {'type': 'private', 'id': 876543}, 'message_id': 2},
                               'data': panel['reply_markup']['inline_keyboard'][0][0]['callback_data']}})
        self.assertEqual((await self.client.get(self.route, headers=self.headers)).json(),
                         {'state': 'linked', 'suffix': '6543'})
        self.assertEqual((await self.client.delete(self.route, headers=self.headers)).json()['state'], 'linked')
        self.assertEqual((await self.client.post(self.route, headers=self.headers)).status_code, 409)
        self.assertEqual((await self.client.get(self.route, headers=self.auth(sub='bob'))).json()['state'], 'unlinked')
        self.assertEqual(self.get.call_count, 1)
        self.assertEqual(self.path.read_bytes(), self.before)

    async def test_signature_and_claims_fail_closed(self):
        now = int(time.time())
        for case in ({'aud': 'wrong'}, {'iss': 'wrong'}, {'exp': now}, {'iat': now+60},
                     {'auth_time': now+5}, {'sub': ''}, {'sub': 12}, {'alg': 'none'},
                     {'kid': 'other'}, {'firebase': {'sign_in_provider': 'anonymous'}},
                     {'firebase': {'sign_in_provider': 'password', 'tenant': 'other'}}):
            with self.subTest(fields=tuple(case)):
                self.assertEqual((await self.client.post(self.route, headers=self.auth(**case))).status_code, 401)
        raw = self.headers['Authorization']
        prefix, sig = raw.rsplit('.', 1)
        changed = prefix + '.' + ('B' if sig[0] == 'A' else 'A') + sig[1:]
        for token in ('', 'Bearer local-demo', 'Bearer a.b.c', changed):
            self.assertEqual((await self.client.post(self.route, headers={'Authorization': token})).status_code, 401)
        self.assertFalse(self.store.path.exists())

    async def test_no_identity_injection_and_https_only(self):
        self.assertEqual((await self.client.get('http://localhost' + self.route, headers=self.headers)).status_code, 400)
        self.assertEqual((await self.client.post(self.route + '?owner=77', headers=self.headers)).status_code, 400)
        self.assertEqual((await self.client.post(self.route, json={'uid': 'alice'}, headers=self.headers)).status_code, 400)
        self.assertEqual((await self.client.post(self.route, headers=list(self.headers.items()) * 2)).status_code, 401)
        self.assertEqual((await self.client.get('/v1/orders', headers=self.headers)).status_code, 404)
        self.assertEqual((await self.client.get('/docs')).status_code, 404)
        self.get.assert_not_called()

    async def test_unavailable_signing_keys_never_verify(self):
        self.get.side_effect = httpx.ConnectError('offline')
        result = await self.client.post(self.route, headers=self.headers)
        self.assertEqual((result.status_code, result.json()['error']), (503, 'verification_unavailable'))
        self.assertFalse(self.store.path.exists())

    async def test_refresh_expired_key_cache_and_reject_stale_key_on_outage(self):
        with patch('cashback.firebase_tokens.time', wraps=time) as clock:
            clock.monotonic.return_value = 0
            self.assertEqual((await self.client.get(self.route, headers=self.headers)).status_code, 200)
            clock.monotonic.return_value = 299
            self.assertEqual((await self.client.get(self.route, headers=self.headers)).status_code, 200)
            self.assertEqual(self.get.call_count, 1)
            self.get.side_effect = httpx.ConnectError('offline')
            clock.monotonic.return_value = 300
            self.assertEqual((await self.client.get(self.route, headers=self.headers)).status_code, 503)
            self.assertEqual(self.get.call_count, 2)

    async def test_password_user_cancel_and_limit(self):
        headers = self.auth(firebase={'sign_in_provider': 'password'})
        for _ in range(5):
            self.assertEqual((await self.client.post(self.route, headers=headers)).status_code, 200)
        self.assertEqual((await self.client.post(self.route, headers=headers)).status_code, 429)
        self.assertEqual((await self.client.delete(self.route, headers=headers)).json()['state'], 'unlinked')

    async def test_demo_db_or_missing_file_rejected(self):
        with self.live.db:
            self.live.db.execute('CREATE TABLE api_demo_marker(id INTEGER)')
        with self.assertRaises(ValueError):
            configured_store(self.path)
        missing = self.path.with_name('unknown.sqlite3')
        with self.assertRaises(sqlite3.Error):
            configured_store(missing)
        self.assertFalse(missing.exists())
