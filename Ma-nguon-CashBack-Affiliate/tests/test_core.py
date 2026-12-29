import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from http.client import IncompleteRead
from io import BytesIO
from pathlib import Path
from threading import Barrier
from unittest.mock import patch
from cashback.core import Service, extract_link, InputError, cashback, handle
from cashback.bot import TelegramError, dispatch
from cashback.telegram_api import Telegram

class TelegramRecorder:
    def __init__(self):
        self.calls = []
        self.expired_callbacks = False

    def call(self, method, payload):
        self.calls.append((method, payload))
        if self.expired_callbacks and method == 'answerCallbackQuery':
            raise TelegramError(400)

class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.path=Path(self.tmp.name)/'test.db'
        self.s=Service(self.path,8000)
        self.url='https://shopee.vn/product/123/456'
    def tearDown(self):
        self.s.close();self.tmp.cleanup()
    def link(self,owner=1,req='x'):
        return self.s.create_link(owner,self.url,req)
    def test_urls(self):
        self.assertEqual(extract_link('Mua hàng '+self.url),self.url)
        self.assertEqual(extract_link('https://s.shopee.vn/abc'),'https://s.shopee.vn/abc')
        for url in ('https://shopee.vn.evil.com/product/1/2','https://shopee.vn@evil.com/abc','https://evil.com/abc','http://shopee.vn/abc','https://shopee.vn:8080/abc','https://shopee.vn/','https://shopee.vn/a https://shopee.vn/b'):
            with self.subTest(url=url), self.assertRaises(InputError):extract_link(url)
    def test_link_idempotency(self):
        a=self.link();b=self.link();c=self.link(req='y')
        self.assertEqual(a['id'],b['id']);self.assertNotEqual(a['id'],c['id']);self.assertTrue(a['affiliate'].startswith('MOCK-'))
    def test_live_provider_cannot_fall_back_to_mock(self):
        class LiveProvider:
            mode = 'LIVE'

            def __bool__(self):
                return False

            def create_link(self, url, tracking):
                raise AssertionError('Live provider must not be called')

        live_path = self.path.with_name('live.db')
        with self.assertRaisesRegex(ValueError, 'Live mode'):
            Service(live_path, provider=LiveProvider())
        self.assertFalse(live_path.exists())

    def test_sync_and_cancel(self):
        lid=self.link()['id'];self.s.stage_demo(1,lid,'pending',20000)
        self.assertEqual(self.s.sync(1),(1,1));self.assertEqual(self.s.sync(1),(1,0));self.assertEqual(self.s.balance(1)['pending'],16000)
        self.s.stage_demo(1,lid,'validated',18000);self.s.sync(1)
        self.assertEqual(self.s.balance(1)['pending'],0);self.assertEqual(self.s.balance(1)['validated'],14400)
        self.s.stage_demo(1,lid,'paid',17000);self.s.sync(1);self.assertEqual(self.s.balance(1)['paid'],13600)
        self.s.stage_demo(1,lid,'cancelled',17000);self.s.sync(1);self.assertEqual(sum(self.s.balance(1).values()),0)
    def test_multiple_orders(self):
        lid=self.link()['id'];self.s.stage_demo(1,lid,'pending',10000,'a');self.s.stage_demo(1,lid,'pending',20000,'b');self.s.sync(1)
        self.assertEqual(self.s.balance(1)['pending'],24000)
    def test_owner_isolation(self):
        lid=self.link()['id']
        with self.assertRaises(InputError):self.s.stage_demo(2,lid,'pending',10000)
        self.s.stage_demo(1,lid,'paid',10000);self.assertEqual(self.s.sync(2),(0,0));self.s.sync(1);self.assertEqual(self.s.orders(2),[])
    def test_order_cannot_move(self):
        a=self.link()['id'];b=self.link(req='b')['id'];self.s.stage_demo(1,a,'pending',1,'same')
        with self.assertRaises(InputError):self.s.stage_demo(1,b,'paid',10,'same')

    def test_staging_preserves_order_owner_when_two_connections_compete(self):
        first = self.link(1)['id']
        second = self.link(2)['id']
        ready = Barrier(2)

        def stage(pair):
            owner, link = pair
            service = Service(self.path)
            try:
                ready.wait(timeout=5)
                service.stage_demo(owner, link, 'pending', owner * 1000, 'shared-order')
                return owner
            except InputError:
                return None
            finally:
                service.close()

        with ThreadPoolExecutor(2) as pool:
            outcomes = list(pool.map(stage, ((1, first), (2, second))))
        self.assertEqual(outcomes.count(None), 1)
        winner = next(owner for owner in outcomes if owner is not None)
        self.assertEqual(self.s.sync(winner), (1, 1))
        self.assertEqual(self.s.sync(3 - winner), (0, 0))
        self.assertEqual(self.s.orders(winner)[0]['commission'], winner * 1000)

    def test_sync_reads_and_writes_in_one_transaction(self):
        self.s.stage_demo(1, self.link()['id'], 'validated', 20000)
        statements = []
        self.s.db.set_trace_callback(statements.append)
        self.s.sync(1)
        self.s.db.set_trace_callback(None)
        self.assertEqual(statements[0], 'BEGIN IMMEDIATE')
        self.assertIn('SELECT r.*', statements[1])
        self.assertEqual(statements[-1], 'COMMIT')

    def test_telegram_handles_malformed_or_incomplete_responses(self):
        api = Telegram('fake-test-token')
        for payload in (b'[]', b'{"ok": true}', b'{"ok": false, "parameters": null}',
                        b'{"ok": false, "error_code": 429, "parameters": {"retry_after": "bad"}}'):
            with self.subTest(payload=payload), patch('cashback.telegram_api.urllib.request.urlopen',
                                                      return_value=BytesIO(payload)):
                with self.assertRaises(TelegramError):
                    api.call('getMe')
        with patch('cashback.telegram_api.urllib.request.urlopen', side_effect=IncompleteRead(b'')):
            with self.assertRaises(TelegramError):
                api.call('getMe')
    def test_persistence_and_share_snapshot(self):
        lid=self.link()['id'];self.s.stage_demo(1,lid,'paid',10000);self.s.sync(1);self.s.save_cursor(42);self.s.close();self.s=Service(self.path,10000)
        self.assertEqual(self.s.balance(1)['paid'],8000);self.assertEqual(self.s.cursor(),42)
    def test_rounding(self):
        self.assertEqual(cashback(101,8000),80)
        with self.assertRaises(InputError):cashback(-1,8000)
    def test_invalid_demo(self):
        lid=self.link()['id']
        for s,a in [('bad',100),('paid',-1),('pending',1.5)]:
            with self.assertRaises(InputError):self.s.stage_demo(1,lid,s,a)
    def test_bot_access(self):
        api=TelegramRecorder();u={'update_id':1,'message':{'chat':{'type':'private','id':2},'from':{'id':2},'text':self.url}}
        dispatch(self.s,api,u,{1});self.assertEqual(api.calls,[])
        dispatch(self.s,api,u,{2});self.assertEqual(len(api.calls),1);self.assertEqual(len(self.s.history(2)),1)
        dispatch(self.s,api,u,{2});self.assertEqual(len(self.s.history(2)),1)
        u['message']['chat']['type']='group';dispatch(self.s,api,u,{2});self.assertEqual(len(api.calls),2)
    def test_help_and_invalid(self):
        self.assertIn('MOCK',handle(self.s,1,'/help','x'));self.assertIn('HTTPS',handle(self.s,1,'hello','x'))

    def telegram_message(self, api, text, update_id=1):
        dispatch(self.s, api, {'update_id': update_id, 'message': {
            'chat': {'type': 'private', 'id': 1}, 'from': {'id': 1}, 'text': text,
        }}, {1})
        return api.calls[-1][1]

    def test_telegram_menu_buttons(self):
        api = TelegramRecorder()
        start = self.telegram_message(api, '/start')
        buttons = {label for row in start['reply_markup']['keyboard'] for label in row}
        self.assertEqual(buttons, {
            'Tạo mã link', 'Lịch sử link', 'Xem đơn hàng', 'Xem số dư',
            'Đơn mẫu', 'Đồng bộ đơn', 'Trợ giúp',
        })
        self.assertTrue(start['reply_markup']['is_persistent'])
        self.assertIn('Chưa có', self.telegram_message(api, 'Xem đơn hàng')['text'])
        self.assertIn('chưa có mã link', self.telegram_message(api, 'Đơn mẫu')['text'])
        self.assertIn('Dán một link', self.telegram_message(api, 'Tạo mã link')['text'])
        self.assertEqual(self.s.history(1), [])
        link_reply = self.telegram_message(api, self.url, 2)['text']
        self.assertIn('Bấm Đơn mẫu', link_reply)
        self.assertIn('MOCK-cb', self.telegram_message(api, 'Lịch sử link')['text'])
        self.assertIn('Chờ duyệt: 0 đ', self.telegram_message(api, 'Xem số dư')['text'])
        self.assertEqual(start['text'], self.telegram_message(api, 'Trợ giúp')['text'])

    def test_telegram_demo_buttons_update_the_selected_link(self):
        api = TelegramRecorder()
        link = self.link()
        self.s.stage_demo(1, link['id'], 'pending', 20000)
        self.s.sync(1)
        buttons = self.telegram_message(api, 'Đơn mẫu')['reply_markup']['inline_keyboard']
        self.link(req='newer')
        for index, (expected_balance, expected_status) in enumerate((
            (14400, 'validated'), (13600, 'paid'), (0, 'cancelled'),
        ), start=1):
            button = buttons[index][0]
            self.assertLessEqual(len(button['callback_data'].encode('utf-8')), 64)
            callback = {'id': str(index), 'data': button['callback_data'], 'from': {'id': 1},
                        'message': {'chat': {'type': 'private', 'id': 1}}}
            dispatch(self.s, api, {'update_id': index + 1, 'callback_query': callback}, {1})
            self.assertEqual(api.calls[-2][0], 'answerCallbackQuery')
            self.assertIn('Đồng bộ đơn', api.calls[-1][1]['text'])
            self.assertIn('thêm/cập nhật 1', self.telegram_message(api, 'Đồng bộ đơn')['text'])
            self.assertIn('thêm/cập nhật 0', self.telegram_message(api, 'Đồng bộ đơn')['text'])
            [order] = self.s.orders(1)
            self.assertEqual((order['link_id'], order['status']), (link['id'], expected_status))
            self.assertEqual(self.s.balance(1)[expected_status], expected_balance)

    def test_telegram_demo_callback_permissions_and_expiration(self):
        api = TelegramRecorder()
        owner_link = self.link()['id']
        callback = {'id': 'demo', 'data': f'demo:pending:{owner_link}', 'from': {'id': 2},
                    'message': {'chat': {'type': 'private', 'id': 2}}}
        update = {'update_id': 1, 'callback_query': callback}
        dispatch(self.s, api, update, {1})
        dispatch(self.s, api, update, {2}, discovery=True)
        self.assertEqual(api.calls, [])
        dispatch(self.s, api, update, {1, 2})
        self.assertIn('Không tìm thấy mã link', api.calls[-1][1]['text'])
        self.assertEqual(self.s.sync(1), (0, 0))

        api.expired_callbacks = True
        callback['from']['id'] = callback['message']['chat']['id'] = 1
        dispatch(self.s, api, update, {1})
        self.assertIn('Đồng bộ đơn', api.calls[-1][1]['text'])
        self.assertEqual(self.s.sync(1), (1, 1))

if __name__=='__main__':unittest.main()
