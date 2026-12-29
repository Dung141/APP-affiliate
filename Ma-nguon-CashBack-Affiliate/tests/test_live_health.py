import json
import os
import tempfile
import time
import unittest
from io import BytesIO
from pathlib import Path
from unittest.mock import Mock, patch
from urllib.error import HTTPError

from cashback.addlivetag import AddLiveTag, LINK, ProviderError
from cashback.bot import run_polling
from cashback.live import LiveUI, STATUS_BUTTON, configure_live
from cashback.live_store import LiveStore
from cashback.telegram_api import TelegramError

URL = 'https://shopee.vn/product/123/456'
SHORT = 'https://s.shopee.vn/Test1'
SECRET = 'private-test-key'


def error(code, name):
    return HTTPError(LINK, code, SECRET, {}, BytesIO(json.dumps({'error': name, 'msg': SECRET}).encode()))


def success():
    return BytesIO(json.dumps(dict(ok=True, account=dict(id=12, aff_id='123'),
                                   data=[dict(input=URL, ok=True, short_link=SHORT)])).encode())


class HealthTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / 'isolated.db'
        self.provider = AddLiveTag(SECRET, '123')
        self.http = self.provider.http = Mock()
        self.admins = {42, 77}
        self.open_store()
        self.store.register(42)
        self.store.register(9)
        self.api = Mock()

    def open_store(self):
        self.store = LiveStore(self.path, self.provider, 8000, '12')
        self.addCleanup(self.store.close)
        self.ui = LiveUI(self.store, self.admins, previews=False)

    def status(self):
        return self.ui.reply(42, STATUS_BUTTON, 30)

    def test_status_private_no_active_probe(self):
        for actor, chat_type in [(9, 'private'), (42, 'group'), (77, 'private'), (42, 'private')]:
            self.api.reset_mock()
            self.ui.dispatch(self.api, {'update_id': 5, 'message': {'text': '/status',
                'chat': {'type': chat_type, 'id': actor}, 'from': {'id': actor}}})
            if chat_type == 'group':
                self.api.call.assert_not_called()
                continue
            payload = self.api.call.call_args.args[1]
            if actor == 42:
                self.assertIn('Chưa có kết quả', payload['text'])
                self.assertIn('Tổng số link đã tạo · 0', payload['text'])
                self.assertIn(STATUS_BUTTON, str(payload['reply_markup']))
            else:
                self.assertNotIn('Tổng số link', payload['text'])
                self.assertNotIn(STATUS_BUTTON, str(payload))
        self.http.open.assert_not_called()

    def test_expired_link_alert_survives_restart_and_recovers_only_after_new_link(self):
        self.http.open.side_effect = [success(), error(422, 'cookie_expired'),
                                      error(404, 'no_cookie_account'), success()]
        self.ui.reply(9, URL, 1)
        self.ui.next_sync = time.monotonic() + 3600
        with self.assertLogs(level='WARNING') as logged:
            reply = self.ui.reply(9, URL, 2)
        self.assertNotIn(SECRET, reply + str(logged.output))
        self.assertNotIn('cookie', reply)
        self.ui.deliver_notices(self.api)
        msg = self.api.call.call_args.args[1]
        self.assertEqual(msg['chat_id'], 42)
        self.assertIn('đã hết hạn', msg['text'])
        self.assertIn('affiliate.php', str(msg['reply_markup']))
        self.assertNotIn(SECRET, str(msg))
        self.store.close()
        self.open_store()
        self.ui.next_sync = time.monotonic() + 3600
        self.ui.health.startup(None)
        self.ui.reply(9, URL, 1)  # cached response must not imply recovery
        self.ui.deliver_notices(self.api)
        self.assertIn('đã hết hạn', self.status())
        with self.assertLogs(level='WARNING'):
            self.ui.reply(9, URL, 3)
        self.ui.deliver_notices(self.api)
        self.assertEqual(self.api.call.call_count, 1)
        self.http.open.side_effect = None
        self.http.open.return_value = BytesIO(success().read().replace(b'Test1', b'Test2'))
        self.ui.reply(9, URL, 4)
        self.ui.deliver_notices(self.api)
        self.ui.deliver_notices(self.api)
        self.assertEqual(self.api.call.call_count, 2)
        self.assertIn('Tạo link đã hoạt động trở lại', self.api.call.call_args.args[1]['text'])
        self.assertIn('Tổng số link đã tạo · 2', self.status())

    def test_ambiguous_422_is_not_proof_of_expiry(self):
        self.http.open.side_effect = error(422, 'other')
        with self.assertLogs(level='WARNING'):
            self.ui.reply(9, URL, 4)
        self.ui.deliver_notices(self.api)
        msg = self.api.call.call_args.args[1]['text']
        self.assertNotIn('đã hết hạn', msg)
        self.assertIn('Kiểm tra tài khoản', msg)
        self.assertNotIn(SECRET, msg + self.status())

    def test_bad_product_does_not_alert_admin(self):
        self.http.open.return_value = BytesIO(b'{"ok":true,"account":{"id":12,"aff_id":"123"},'
                                             b'"data":[{"ok":false,"error":"dead_link"}]}')
        with self.assertLogs(level='WARNING'):
            self.ui.reply(9, URL, 1)
        self.ui.deliver_notices(self.api)
        self.api.call.assert_not_called()

    def test_sync_threshold_restart_and_recovery_only_on_complete_snapshot(self):
        self.http.open.return_value = success()
        self.ui.reply(9, URL, 1)
        self.provider.pages = Mock(side_effect=ProviderError(issue='network'))
        for attempt in range(3):
            self.ui.next_sync = 0
            with self.assertLogs(level='WARNING'):
                self.ui.deliver_notices(self.api)
            self.assertEqual(self.api.call.call_count, int(attempt >= 1))
            if attempt == 0:
                self.store.close()
                self.open_store()
                self.ui.health.startup(None)
        self.assertIn('3 lần lỗi', self.status())
        self.provider.pages = Mock(return_value=[[]])
        self.ui.next_sync = 0
        self.ui.deliver_notices(self.api)
        self.assertIn('Đang đồng bộ', self.status())
        self.assertEqual(self.api.call.call_count, 1)
        self.ui.next_sync = 0
        self.ui.deliver_notices(self.api)
        self.assertEqual(self.api.call.call_count, 2)
        self.assertIn('Đồng bộ đơn đã hoạt động trở lại', self.api.call.call_args.args[1]['text'])
        self.assertIsNotNone(self.store.settings()['last_sync'])
        self.assertIn('gồm cả đơn hủy · 0', self.status())

    def test_failed_telegram_delivery_retries_only_unsent_recipient(self):
        self.store.register(77)
        self.ui.health.outcome('link', 'network', 'tg:1')
        self.api.call.side_effect = [TelegramError(403), True, True, True]
        with self.assertLogs(level='WARNING'):
            self.ui.deliver_notices(self.api)
        self.ui.deliver_notices(self.api)
        self.assertEqual(self.api.call.call_count, 2)
        self.ui.health.retry_at.clear()
        self.ui.deliver_notices(self.api)
        self.assertEqual([c.args[1]['chat_id'] for c in self.api.call.call_args_list], [42, 77, 42])
        self.admins.remove(42)
        self.ui.health.outcome('link')
        self.ui.deliver_notices(self.api)
        self.assertEqual(self.api.call.call_count, 4)
        self.assertEqual(self.api.call.call_args.args[1]['chat_id'], 77)

    def test_api_key_rejection_and_partial_recovery(self):
        self.ui.health.outcome('link', 'key', 'tg:3')
        self.ui.health.outcome('sync', 'key')
        self.ui.deliver_notices(self.api)
        self.assertIn('401', self.api.call.call_args.args[1]['text'])
        self.ui.health.outcome('sync')
        self.ui.health.outcome('link', 'network', 'tg:4')
        self.ui.deliver_notices(self.api)
        self.assertNotIn('trở lại', self.api.call.call_args.args[1]['text'])
        self.assertIn('401', self.status())
        self.ui.health.outcome('link')
        self.ui.deliver_notices(self.api)
        self.assertIn('API Key AddLiveTag đã hoạt động trở lại', self.api.call.call_args.args[1]['text'])

    def test_startup_bad_key_notifies_registered_admin_once_and_stops(self):
        env = dict(ADDLIVETAG_API_KEY=SECRET, ADDLIVETAG_AFF_ID='123',
                   TELEGRAM_BOT_TOKEN='12:test', LIVE_DB_PATH=str(self.path))
        self.http.open.side_effect = [error(401, 'unauthorized'), error(401, 'unauthorized'),
                                      BytesIO(b'{"ok":true,"data":[]}')]
        with patch.dict(os.environ, env, clear=True), patch('cashback.addlivetag.build_opener', return_value=self.http):
            for _ in range(2):
                with self.assertRaisesRegex(SystemExit, '401'):
                    configure_live(self.admins, api=self.api)
            self.assertEqual(self.api.call.call_count, 1)
            store, ui = configure_live(self.admins, api=self.api)
            self.addCleanup(store.close)
            ui.deliver_notices(self.api)
        self.assertEqual(self.api.call.call_count, 2)
        self.assertIn('trở lại', self.api.call.call_args.args[1]['text'])
        self.assertNotIn(SECRET, str(self.api.call.call_args_list))

    def test_polling_keeps_serving_customer_and_delivers_one_private_alert(self):
        self.http.open.side_effect = [error(422, 'cookie_expired'), error(422, 'cookie_expired')]
        updates = [{'update_id': i, 'message': {'text': URL, 'from': {'id': 9},
                    'chat': {'type': 'private', 'id': 9}}} for i in (5, 6)]
        self.api.call.side_effect = [{}, {'url': ''}, updates, True, True, True, KeyboardInterrupt()]
        with self.assertLogs(level='WARNING'), self.assertRaises(KeyboardInterrupt):
            run_polling(self.store, self.api, self.ui, set(), False)
        sent = [c.args[1] for c in self.api.call.call_args_list if c.args[0] == 'sendMessage']
        self.assertEqual([m['chat_id'] for m in sent], [9, 9, 42])
        self.assertIn('đã hết hạn', sent[-1]['text'])
        for message in sent[:-1]:
            self.assertNotIn('cookie', str(message))
            self.assertNotIn('affiliate.php', str(message))
        self.assertEqual(self.store.cursor(), 7)
        self.assertEqual(self.store.history(9), [])

    def test_retry_after_respected_and_failed_message_not_marked_sent(self):
        self.ui.health.outcome('link', 'failure', 'tg:9')
        self.api.call.side_effect = [TelegramError(429, 120), True]
        with patch('cashback.live_health.time.monotonic', return_value=1000):
            with self.assertLogs(level='WARNING'), self.assertRaises(TelegramError):
                self.ui.deliver_notices(self.api)
        with patch('cashback.live_health.time.monotonic', return_value=1119):
            self.ui.deliver_notices(self.api)
            self.assertEqual(self.api.call.call_count, 1)
        with patch('cashback.live_health.time.monotonic', return_value=1120):
            self.ui.deliver_notices(self.api)
            self.ui.deliver_notices(self.api)
            self.assertEqual(self.api.call.call_count, 2)
