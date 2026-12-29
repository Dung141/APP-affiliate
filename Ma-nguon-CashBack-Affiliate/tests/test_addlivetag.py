import json
import os
import tempfile
import unittest
from io import BytesIO
from pathlib import Path
from unittest.mock import MagicMock, Mock, patch
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlsplit

from cashback.addlivetag import AddLiveTag, LINK, ProviderError
from cashback.bot import run_polling
from cashback.core import Service
from cashback.live import LiveUI, configure_live
from cashback.live_store import LiveStore

URL = 'https://shopee.vn/product/123/456'
SHORT = 'https://s.shopee.vn/Example1'
AFF = '17396480480'


def body(**fields):
    return BytesIO(json.dumps(dict(ok=True, **fields)).encode())


def link(short=SHORT, aff=AFF, account=31):
    return body(account={'id': account, 'aff_id': aff}, data=[dict(input=URL, ok=True, short_link=short)])


def page(*rows, number=1, size=200, total=None):
    return body(meta=dict(type='orders', page=number, page_size=size,
                          total=len(rows) if total is None else total), data=rows)


def item(tag, key='937', status='completed', net='6899', account=31):
    return dict(aff_id=account, checkout_id=key, utm_content=tag + '----',
                status_code=status, affiliate_net_commission=net, commission_status='Chưa chốt')


class LiveTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / 'test.sqlite3'
        self.provider = AddLiveTag('private-value', AFF)
        self.http = self.provider.http = Mock()
        self.store = LiveStore(self.path, self.provider, 8000, '77')
        self.addCleanup(self.store.close)
        self.ui = LiveUI(self.store, {42}, previews=False)
        self.api = Mock()
        self.ui.reply(1, '/start', 1)
        self.ui.reply(2, '/start', 2)

    def send(self, owner, text, uid=3, kind='private'):
        self.ui.dispatch(self.api, {'update_id': uid, 'message': {
            'from': {'id': owner}, 'chat': {'id': owner, 'type': kind}, 'text': text}})

    def create(self, owner=1, short=SHORT):
        self.http.open.return_value = link(short)
        self.send(owner, URL)
        return json.loads(self.http.open.call_args.args[0].data)['sub1']

    def sync(self, *pages):
        self.http.open.side_effect = pages
        list(self.store.sync_pages())

    def test_one_link_private_chat_replay_and_request(self):
        self.send(1, URL, kind='group')
        self.api.call.assert_not_called()
        self.send(3, URL)
        self.send(1, URL + ' ' + URL)
        self.send(1, 'https://shopee.vn.invalid/product/123/456')
        self.http.open.assert_not_called()
        tag = self.create()
        self.assertRegex(tag, r'^cb[a-z0-9]{24}$')
        req = self.http.open.call_args.args[0]
        self.assertEqual(req.full_url, LINK)
        self.assertEqual(req.get_header('X-api-key'), 'private-value')
        self.assertEqual(json.loads(req.data), dict(url=URL, aff_id=AFF, sub1=tag))
        self.send(1, URL)
        self.http.open.assert_called_once()
        self.assertEqual(self.api.call.call_args.args[1]['text'].count(SHORT), 1)
        self.assertNotIn(SHORT, self.ui.reply(2, '/history', 4))

    def test_wrong_account_or_link_fails_closed(self):
        for response in (link(aff='9'), link(short='https://s.shopee.vn.evil/ab'),
                         link(short=SHORT + '\nmore'), body(data=[]), body(data=[{'ok': False}])):
            self.http.open.return_value = response
            self.send(1, URL)
            self.assertNotIn('https://', self.api.call.call_args.args[1]['text'])
            self.assertEqual(self.store.history(1), [])
        self.create()
        self.http.open.return_value = link(short=SHORT + '2', account=8)
        self.send(2, URL)
        self.assertEqual(self.store.history(2), [])

    def test_errors_redacted_and_rate_limited(self):
        for code in (301, 401, 422, 429):
            self.http.open.side_effect = HTTPError(LINK, code, 'private-value', {'Retry-After': '45'}, None)
            with self.assertLogs(level='WARNING') as logs:
                self.send(1, URL)
            self.assertNotIn('private-value', str(logs.output) + str(self.api.call.call_args))
        self.send(1, URL)
        self.assertEqual(self.http.open.call_count, 4)

    def test_provider_identifies_app_for_both_routes(self):
        self.http.open.side_effect = [page(), link()]
        self.provider.check_key()
        self.provider.create_link(URL, 'cbtest')
        for call in self.http.open.call_args_list:
            req = call.args[0]
            self.assertTrue(req.get_header('User-agent').startswith('PersonalCashbackBot/'))
            self.assertNotIn('private-value', req.get_header('User-agent'))
            self.assertNotIn('private-value', req.full_url)

    def test_report_403_and_link_timeout_do_not_expose_secrets(self):
        self.http.open.side_effect = [
            HTTPError('https://example.org', 403, 'private-value', {}, BytesIO(b'private-value')),
            TimeoutError('private-value'),
        ]
        with self.assertRaisesRegex(ProviderError, 'báo cáo .*403') as report:
            self.provider.check_key()
        with self.assertRaisesRegex(ProviderError, 'tạo link .*Hết thời gian') as short:
            self.provider.create_link(URL, 'cbtest')
        for error in (report, short):
            self.assertNotIn('private-value', str(error.exception))
            self.assertNotIn('Tài khoản thiếu quyền', str(error.exception))

    def test_item_codes_scoped_paginated_and_no_duplicate_credit(self):
        from contextlib import nullcontext
        from types import SimpleNamespace
        from cashback.order_support import lookup
        tag = self.create()
        def details(n, *rows):
            return body(meta=dict(type='items',page=n,total=4,page_size=2),data=rows)
        first = dict(checkout_id=937,order_sn='code01',utm=tag+'----')
        self.http.open.side_effect = [
            page(item(tag),item(tag,'938')),
            details(1, first, first),
            details(2, dict(checkout_id='938',order_sn='CODE02',sub_id1=tag),
                    dict(checkout_id='938',order_sn='CODE03',sub_id1=tag))]
        list(self.store.sync_reports())
        self.assertEqual(self.store.totals(1)['share'],4868*2)
        self.assertEqual(parse_qs(urlsplit(self.http.open.call_args.args[0].full_url).query)['type'],['items'])
        db = self.store.db
        links = SimpleNamespace(account=lambda owner:nullcontext((db,owner,'scope')),
                                summary=lambda *_:dict(last_sync_at=1,sync_failed=False))
        for sn,key in [('code01','937'),('code02','938'),('code03','938')]:
            row = lookup(links,1,dict(code=sn))['order']
            self.assertEqual((row['order_sn'],row['checkout_id']),(sn.upper(),key))
            self.assertIsNone(lookup(links,2,dict(code=sn))['order'])
        self.http.open.side_effect = [page(item(tag),item(tag,'938'))]
        list(self.store.sync_reports())
        self.assertEqual(self.store.totals(1)['n'],2)

    def test_item_codes_retry_and_skip_wrong_tag(self):
        tag = self.create()
        for response,expected in [(ProviderError(),None),('wrong',None),(tag,'CODE01')]:
            if isinstance(response,str):
                response=body(meta=dict(type='items',page=1,total=1,page_size=200),
                              data=[dict(checkout_id='937',sub_id1=response,order_sn='CODE01')])
            self.http.open.side_effect = [page(item(tag)),response]
            list(self.store.sync_reports())
            self.assertEqual(self.store.db.execute('SELECT order_sn FROM live_order_details').fetchone()[0],expected)
            self.assertEqual(self.store.totals(1)['share'],4868)

    def test_pages_share_snapshot_corrections_and_cancel(self):
        tag = self.create()
        self.store.share = 900
        self.sync(page(item(tag), size=1, total=2), page(item(tag, '938', 'paid'), number=2, size=1, total=2))
        req = self.http.open.call_args.args[0]
        self.assertNotIn('private-value', req.full_url)
        self.assertEqual(parse_qs(urlsplit(req.full_url).query)['account_id'], ['31'])
        self.assertEqual(self.store.totals(1)['share'], 4868 * 2)
        self.assertEqual(self.store.totals(2)['n'], 0)
        self.assertIn('Chưa chốt', self.ui.reply(1, '/orders', 9))
        for _ in range(2):
            self.sync(page(item(tag, net='1000.00'), item(tag, '938', 'cancelled')))
        self.assertEqual(self.store.totals(1)['share'], 706)
        self.assertEqual(self.store.totals()['net'], 1000)
        self.assertEqual(len(self.store.orders(1)), 2)
        self.assertNotIn('Đã nhận hoa hồng', self.ui.reply(1, '/orders', 9))

    def test_missing_and_changed_tracking(self):
        first = self.create()
        second = self.create(2, SHORT + '2')
        self.sync(page(item(first), item('', '3')))
        self.assertEqual(self.store.settings()['unmatched'], 1)
        self.sync(page(item(second)))
        self.assertEqual(self.store.totals()['n'], 0)
        self.assertEqual(self.store.settings()['unmatched'], 1)
        self.sync(page(item(first)))
        self.assertEqual(self.store.totals(1)['n'], 1)
        self.assertFalse(self.store.orders(2))

    def test_missing_commission_is_not_zero(self):
        tag = self.create()
        self.sync(page(item(tag, net=None)))
        self.assertIn('chưa có số liệu', self.ui.reply(1, '/balance', 5))
        self.assertIsNone(self.store.orders(1)[0]['net'])

    def test_invalid_second_page_rolls_back(self):
        tag = self.create()
        for bad in (item(tag, '2', net='1.5'), item(tag, '2', net='-5'), item(tag, '2', account=99),
                    item(tag, '2', net='NaN'), item(tag), item(tag, '2', status='other')):
            with self.assertRaises(ProviderError):
                self.sync(page(item(tag), size=1, total=2), page(bad, number=2, size=1, total=2))
            self.assertIsNone(self.store.settings()['last_sync'])
            self.assertEqual(self.store.totals()['n'], 0)

    def test_auto_sync_restart_and_no_payout(self):
        tag = self.create()
        self.http.open.return_value = page(item(tag))
        with patch('cashback.live.time.monotonic', side_effect=lambda: 500):
            self.ui.deliver_notices(self.api)
        self.ui.next_sync = 0
        self.ui.deliver_notices(self.api)
        self.assertIsNotNone(self.store.settings()['last_sync'])
        for cmd in ('/withdraw', '/demo bad', '/stats', '/sync'):
            self.assertNotIn('4.868', self.ui.reply(1, cmd, 5))
        self.ui.reply(42, '/start', 9)
        self.assertIn('6.899', self.ui.reply(42, '/stats', 10))
        self.store.save_cursor(787)
        self.store.close()
        reopened = LiveStore(self.path, self.provider, 1, '77')
        self.addCleanup(reopened.close)
        self.assertEqual(reopened.cursor(), 787)
        self.assertEqual(reopened.totals(1)['share'], 4868)

    def test_no_mixed_database_or_bot(self):
        with self.assertRaises(ValueError):
            Service(self.path)
        with self.assertRaises(ValueError):
            LiveStore(self.path, self.provider, 0, '78')
        other = self.path.with_name('mock.db')
        Service(other).close()
        with self.assertRaises(ValueError):
            LiveStore(other, self.provider, 0, '77')

    def test_webhook_not_deleted(self):
        self.api.call.side_effect = [{}, {'url': 'https://example.org/webhook'}]
        with self.assertRaises(SystemExit):
            run_polling(self.store, self.api, self.ui, set(), False)
        self.assertEqual([c.args[0] for c in self.api.call.call_args_list], ['getMe', 'getWebhookInfo'])

    def test_no_key_no_network(self):
        with patch.dict(os.environ, {}, clear=True), patch('cashback.live.sys.stdin.isatty', return_value=False):
            with self.assertRaisesRegex(SystemExit, 'ADDLIVETAG_API_KEY'):
                configure_live({42})

    def test_unavailable_report_does_not_disable_verified_links(self):
        config = dict(ADDLIVETAG_API_KEY='test', LIVE_DB_PATH=str(self.path.with_name('standalone.db')),
                      TELEGRAM_BOT_TOKEN='123:fake')
        with patch.dict(os.environ, config, clear=True), patch('cashback.addlivetag.build_opener', return_value=self.http):
            self.http.open.side_effect = [HTTPError('report', 403, '', {}, None), link(),
                                          HTTPError('report', 401, '', {}, None)]
            with self.assertLogs(level='WARNING'):
                store, ui = configure_live({42})
            self.addCleanup(store.close)
            self.assertIn('403', ui.error)
            ui.reply(42, '/start', 1)
            self.assertIn(SHORT, ui.reply(42, URL, 2))
            self.assertIsNone(store.settings()['last_sync'])
            with self.assertRaisesRegex(SystemExit, '401'):
                configure_live({42})
            broken = MagicMock()
            broken.__enter__.return_value.read.return_value = b'<html>'
            for reply in (HTTPError('report', 429, '', {}, None), broken):
                self.http.open.side_effect = [reply]
                with self.assertLogs(level='WARNING'):
                    store, ui = configure_live({42})
                self.addCleanup(store.close)
                self.assertTrue(ui.error)

    def test_missing_checkout_is_held_until_it_returns(self):
        tag = self.create()
        self.sync(page(item(tag)))
        self.sync(page())
        self.assertEqual(self.store.totals(1)['n'], 0)
        self.assertEqual(self.store.settings()['unmatched'], 1)
        self.sync(page(item(tag, net='345')))
        self.assertEqual(self.store.totals(1)['net'], 345)

    def test_config_and_polling_with_mock_transports(self):
        config = dict(ADDLIVETAG_API_KEY='test', PRODUCT_PREVIEW='0', LIVE_DB_PATH=str(self.path.with_name('live.db')),
                      TELEGRAM_BOT_TOKEN='123:fake')
        with patch.dict(os.environ, config, clear=True), patch('cashback.addlivetag.build_opener', return_value=self.http):
            self.http.open.side_effect = [page(), link()]
            store, ui = configure_live({42})
            self.addCleanup(store.close)
            updates = [{'update_id': i, 'message': {'from': {'id': 9}, 'chat': {'id': 9, 'type': 'private'},
                                                    'text': text}} for i, text in enumerate(['/start', URL], 1)]
            self.api.call.side_effect = [{}, {'url': ''}, updates, True, True, KeyboardInterrupt()]
            # Polling begins an automatic sync before the next getUpdates.
            self.http.open.side_effect = [link(), page()]
            with self.assertRaises(KeyboardInterrupt):
                run_polling(store, self.api, ui, set(), False)
            self.assertEqual(store.cursor(), 3)
            self.assertEqual(store.history(9), [SHORT])
            self.assertIn(SHORT, self.api.call.call_args_list[4].args[1]['text'])

    def test_cookie_export_is_not_a_key(self):
        with patch.dict(os.environ, {'ADDLIVETAG_API_KEY': '[{}]'}, clear=True):
            with self.assertRaisesRegex(SystemExit, 'cookie'):
                configure_live({42})
