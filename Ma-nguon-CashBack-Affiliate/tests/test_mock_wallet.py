import sqlite3
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier

from unittest.mock import patch

from cashback.bot import TelegramError, run_polling
from cashback.core import InputError, Service
from cashback.mock_reports import MockConversion
from cashback.mock_wallet import MockWallet
from cashback.shop_ui import ShopUI


class API:
    def __init__(self):
        self.sent = []
        self.blocked = set()
        self.failure = None

    def call(self, method, payload):
        if method == 'sendMessage':
            if self.failure:
                raise self.failure
            if payload['chat_id'] in self.blocked:
                raise TelegramError(403)
            self.sent.append(payload)


class WalletTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / 'test.db'
        self.open()
        self.api = API()
        self.seq = 0

    def open(self):
        self.core = Service(self.path, 8000)
        self.addCleanup(self.core.close)
        self.wallet = MockWallet(self.core, {1})
        self.ui = ShopUI(self.core, self.wallet, {1})

    def send(self, who, text, callback=False):
        self.seq += 1
        msg = {'chat': {'id': who, 'type': 'private'}, 'from': {'id': who}, 'text': text}
        update = {'update_id': self.seq, 'message': msg}
        if callback:
            update = {'update_id': self.seq, 'callback_query': {
                'id': str(self.seq), 'data': text, 'from': {'id': who}, 'message': msg}}
        self.ui.dispatch(self.api, update)
        return self.api.sent[-1]

    def credit(self):
        link = self.core.create_link(2, 'https://shopee.vn/product/1/2', 'a')
        row = self.wallet.buy(2, link['id'])
        self.wallet.review_purchase(1, row['id'], True)
        return link

    def draft(self, req='a', amount=10000):
        return self.wallet.draft(2, req, f'{amount} | DEMO BANK | TEST-1234 | KHACH A')['id']

    def test_conversion_report_is_visible_to_owner_without_crediting_wallet(self):
        self.send(2, '/start')
        self.send(3, '/start')
        link = self.core.create_link(2, 'https://shopee.vn/product/1/2', 'a')['id']
        self.core.import_mock_conversions([
            MockConversion('test-conversion', 1, link, 'paid', 40000),
            MockConversion('missing', 1, None, 'paid', 40000),
        ])

        mine = self.send(2, '/orders')['text']
        self.assertIn('fixture:test-conversion', mine)
        self.assertIn('32.000 đ', mine)
        self.assertNotIn('test-conversion', self.send(3, '/orders')['text'])
        self.assertIn('Có thể rút: 0 đ', self.send(2, '/balance')['text'])
        self.assertIn('Chỉ quản trị', self.send(2, 'reportbalance:0', True)['text'])
        self.assertIn('Tổng dòng chưa ghép của tệp báo cáo MOCK: 1', self.send(1, 'reportbalance:0', True)['text'])

    def test_admin_rate_persists_and_applies_to_new_links_only(self):
        self.send(2, '/start')
        link = self.core.create_link(2, 'https://shopee.vn/product/1/2', 'a')
        self.assertIn('Chỉ quản trị', self.send(2, 'rate:0', True)['text'])
        self.assertIn('80%', self.send(1, 'rate:0', True)['text'])
        self.assertIn('0% đến 100%', self.send(1, '100,01')['text'])
        self.assertEqual(self.core.share_bps, 8000)
        self.assertIn('75.25%', self.send(1, '75,25')['text'])
        self.seq -= 1
        self.send(1, '75,25')
        self.assertEqual(len(self.wallet.events('settings', 0)), 1)

        self.core.close()
        self.open()
        self.assertEqual(self.core.share_bps, 7525)
        self.assertIn('75.25%', self.send(2, '/link https://shopee.vn/product/1/3')['text'])
        new = self.core.history(2)[0]
        self.assertEqual(self.wallet.buy(2, new['id'])['credit'], 15050)
        self.assertEqual(self.wallet.buy(2, link['id'])['credit'], 16000)
        self.assertIn('Dán một link', self.send(2, '/link')['text'])
        self.assertIn('Ví của tôi', self.send(2, '/wallet')['text'])
        self.assertIn('Có thể rút 0 đ', self.send(2, '/withdraw')['text'])

    def test_entire_telegram_flow(self):
        start = self.send(2, '/start')
        opening = start['reply_markup']['keyboard'][0][0]
        self.assertEqual(opening['style'], 'primary')
        menu = self.send(2, opening['text'])['reply_markup']
        self.assertNotIn('Quản trị', str(menu))
        self.send(1, '/start')
        self.assertIn('Quản trị', str(self.send(1, 'Mở menu')['reply_markup']))
        create = menu['keyboard'][0][0]['text']
        link_prompt = self.send(2, create)
        self.assertTrue(link_prompt['reply_markup']['input_field_placeholder'].startswith('Ví dụ: https://shopee.vn/'))
        buy = self.send(2, 'https://shopee.vn/product/1/2')['reply_markup']['inline_keyboard'][0][0]
        self.send(2, buy['callback_data'], True)
        self.send(2, buy['callback_data'], True)
        self.assertEqual(self.wallet.balance(2), (0, 0, 0))
        self.ui.deliver_notices(self.api)
        self.assertEqual(self.api.sent[-1]['chat_id'], 1)
        approve = self.api.sent[-1]['reply_markup']['inline_keyboard'][0][0]['callback_data']
        self.assertIn('Chỉ quản trị', self.send(2, approve, True)['text'])
        self.send(1, approve, True)
        self.send(1, approve, True)
        self.assertEqual(self.wallet.balance(2), (16000, 0, 0))
        prompt = self.send(2, menu['keyboard'][2][1]['text'])
        for field, example in [('Ngân hàng', 'DEMO BANK'), ('Số tài khoản', '123456789'),
                               ('Tên chủ tài khoản', 'KHACH A'), ('Số tiền rút', '10000')]:
            self.assertIn(field, prompt['text'])
            markup = prompt['reply_markup']
            self.assertEqual(markup['input_field_placeholder'], f'Ví dụ: {example}')
            prompt = self.send(2, markup['keyboard'][0][0]['text'])
        preview = prompt
        self.assertIn('Số tiền rút: 10.000 đ', preview['text'])
        self.assertEqual(self.wallet.balance(2), (16000, 0, 0))
        confirm = preview['reply_markup']['inline_keyboard'][0][0]
        self.assertEqual(confirm['style'], 'success')
        self.send(2, confirm['callback_data'], True)
        self.send(2, confirm['callback_data'], True)
        self.assertEqual(self.wallet.balance(2), (6000, 10000, 0))
        self.core.close()
        self.open()
        self.ui.deliver_notices(self.api)
        self.assertEqual(self.api.sent[-1]['chat_id'], 1)
        take = self.api.sent[-1]['reply_markup']['inline_keyboard'][0][0]['callback_data']
        pay = self.send(1, take, True)['reply_markup']['inline_keyboard'][0][0]['callback_data']
        self.assertIn('Chỉ quản trị', self.send(2, pay, True)['text'])
        preview = self.send(1, pay, True)
        self.assertIn('Kiểm tra trước khi xác nhận', preview['text'])
        self.assertEqual(self.wallet.balance(2), (6000, 10000, 0))
        pay_ok = preview['reply_markup']['inline_keyboard'][0][0]['callback_data']
        self.send(1, pay_ok, True)
        self.send(1, pay_ok, True)
        self.ui.deliver_notices(self.api)
        self.assertEqual(self.wallet.balance(2), (6000, 0, 10000))
        self.assertEqual(self.api.sent[-1]['chat_id'], 2)
        self.assertIn('Đã thanh toán giả lập', self.api.sent[-1]['text'])
        self.assertIn('MOCK-', self.send(2, 'Lịch sử rút')['text'])

    def test_withdrawal_form_resumes_and_accepts_corrections(self):
        self.send(2, '/start')
        self.credit()
        self.send(2, 'Rút tiền')
        self.send(2, 'DEMO BANK')
        self.seq -= 1
        self.assertIn('Bước 2/4', self.send(2, 'DEMO BANK')['text'])
        self.core.close()
        self.open()
        self.assertIn('Bước 2/4', self.send(2, 'Rút tiền')['text'])
        error = self.send(2, '12345ABC')
        self.assertIn('4 đến 20 chữ số', error['text'])
        self.assertEqual(error['reply_markup']['input_field_placeholder'], 'Ví dụ: 123456789')
        self.send(2, '00123456789')
        self.send(2, 'KHACH A')
        self.assertIn('vượt quá số dư', self.send(2, '17000')['text'])
        preview = self.send(2, '10000')
        self.assertIn('Số tài khoản: ••••6789', preview['text'])
        self.assertEqual(self.wallet.withdrawal_form(2)['account'], '00123456789')
        self.seq -= 1
        self.assertEqual(self.send(2, '10000'), preview)
        self.assertIn('Đã thoát', self.send(2, 'Hủy nhập')['text'])
        self.assertIn('Bước 1/4', self.send(2, 'Rút tiền')['text'])
        self.assertEqual(self.wallet.balance(2), (16000, 0, 0))

    def test_menu_navigation_preserves_withdrawal_form(self):
        self.send(2, '/start')
        self.credit()
        self.send(2, 'Rút tiền')
        bank_prompt = self.send(2, 'DEMO BANK')['reply_markup']
        menu_text = bank_prompt['keyboard'][1][0]['text']
        self.assertEqual(menu_text, '🏠 Menu chính')
        self.assertIn('Tạo link hoàn phí', str(self.send(2, menu_text)['reply_markup']))
        self.assertFalse(self.wallet.withdrawal_form(2)['active'])
        self.assertIn('Chọn một nút', self.send(2, 'TEST-1234')['text'])
        self.assertIn('bước 2/4', self.send(2, 'Rút tiền')['text'])
        self.assertIn('Bước 2/4', self.send(2, 'Tiếp tục')['text'])
        self.send(2, 'TEST-1234')
        self.send(2, 'KHACH A')
        preview = self.send(2, '10000')['reply_markup']['inline_keyboard']
        home = preview[-1][0]
        self.assertEqual(home['text'], menu_text)
        self.send(2, home['callback_data'], True)
        self.assertFalse(self.wallet.withdrawal_form(2)['active'])
        self.assertIn('Bản nháp đang chờ xác nhận', self.send(2, 'Rút tiền')['text'])
        self.assertEqual(self.send(2, 'Tiếp tục')['reply_markup']['inline_keyboard'], preview)
        self.assertEqual(self.wallet.balance(2), (16000, 0, 0))

    def test_admin_queue_can_return_to_admin_and_main_menu(self):
        admin = self.send(1, 'Quản trị')['reply_markup']['inline_keyboard']
        queue = self.send(1, admin[0][0]['callback_data'], True)['reply_markup']['inline_keyboard']
        self.assertEqual(queue[-2][0]['callback_data'], 'admin:0')
        self.assertEqual(self.send(1, queue[-2][0]['callback_data'], True)['reply_markup']['inline_keyboard'], admin)
        self.assertIn('Tạo link hoàn phí', str(self.send(1, admin[-1][0]['callback_data'], True)['reply_markup']))

    def test_cancel_reject_and_ownership(self):
        link = self.credit()
        with self.assertRaises(InputError):
            self.wallet.buy(3, link['id'])
        row = self.wallet.buy(2, self.core.create_link(2, 'https://shopee.vn/xyz', 'b')['id'])
        self.wallet.review_purchase(1, row['id'], False, 'Đơn đã hoàn.')
        self.assertEqual(self.wallet.balance(2), (16000, 0, 0))
        n = self.draft()
        with self.assertRaises(InputError):
            self.wallet.confirm(3, n)
        self.wallet.confirm(2, n, cancel=True)
        n = self.draft('b')
        self.wallet.confirm(2, n)
        self.assertEqual(self.wallet.review_withdrawal(1, n, 'pay')['state'], 'pending')
        self.wallet.review_withdrawal(1, n, 'deny', 'Thông tin mẫu chưa đúng.')
        self.assertEqual(self.wallet.balance(2), (16000, 0, 0))
        with self.assertRaises(InputError):
            self.wallet.draft(2, 'bad', '10000 | BANK | 1234ABCD | KHACH A')

    def test_concurrent_requests_cannot_overdraw(self):
        self.credit()
        ids = [self.draft('first'), self.draft('second')]
        barrier = Barrier(2)
        def confirm(number):
            core = Service(self.path)
            try:
                wallet = MockWallet(core, {1})
                barrier.wait(timeout=5)
                wallet.confirm(2, number)
                return True
            except InputError:
                return False
            finally:
                core.close()
        with ThreadPoolExecutor(2) as pool:
            self.assertCountEqual(pool.map(confirm, ids), [True, False])
        self.assertEqual(self.wallet.balance(2), (6000, 10000, 0))

    def test_customer_can_start_without_admin_invite(self):
        self.assertIn('/start', self.send(3, '/id')['text'])
        self.assertFalse(self.wallet.is_customer(3))
        start = self.send(3, '/start join')
        self.assertTrue(self.wallet.is_customer(3))
        self.assertEqual(start['reply_markup']['keyboard'][0][0], {'text': '✨ Mở menu', 'style': 'primary'})
        self.assertIn('Tạo link đầu tiên', str(start['reply_markup']))
        self.assertIn('Đại Ca Kỳ', start['text'])
        self.assertIn('80% hoa hồng đủ điều kiện', start['text'])
        menu = str(self.send(3, 'Mở menu')['reply_markup'])
        self.assertIn('Ví của tôi', menu)
        self.assertNotIn('Quản trị', menu)
        self.assertIn('link sản phẩm Shopee', self.send(3, 'Tạo link hoàn phí')['text'])
        self.assertIn('Chưa có link', self.send(3, 'Link đã tạo')['text'])
        self.send(3, '/start')
        self.assertEqual(self.core.db.execute('SELECT COUNT(*) FROM mock_customers WHERE owner=3').fetchone()[0], 1)
        self.assertIn('0 đ', self.send(3, 'Ví của tôi')['text'])
        self.assertIn('Chỉ quản trị', self.send(3, 'approve:1', True)['text'])
        self.assertNotIn('Thêm khách', str(self.send(1, 'Quản trị')['reply_markup']))

    def test_notice_retry(self):
        self.credit()
        self.api.blocked.add(1)
        self.ui.deliver_notices(self.api)
        row = self.core.db.execute('SELECT * FROM mock_notices').fetchone()
        self.assertEqual((row['recipient'], row['attempts']), (1, 1))
        self.assertEqual(row['due'], -1)
        self.ui.deliver_notices(self.api)
        self.assertEqual(self.core.db.execute('SELECT attempts FROM mock_notices').fetchone()[0], 1)
        self.api.blocked.clear()
        with self.core.db:
            self.core.db.execute('UPDATE mock_notices SET due=0')
        self.ui.deliver_notices(self.api)
        self.assertEqual(self.core.db.execute('SELECT COUNT(*) FROM mock_notices').fetchone()[0], 0)

    def test_role_labels_follow_the_flow_when_one_account_plays_both_roles(self):
        self.assertTrue(self.send(1, '/start')['text'].splitlines()[0].endswith('(User)'))
        self.assertTrue(self.send(1, 'Quản trị')['text'].splitlines()[0].endswith('(Admin)'))
        link = self.core.create_link(1, 'https://shopee.vn/product/1/2', 'same-account')
        bought = self.send(1, f'purchase:{link["id"]}', True)
        self.assertTrue(bought['text'].splitlines()[0].endswith('(User)'))
        order = self.wallet.db.execute('SELECT id FROM mock_purchases').fetchone()['id']
        self.assertTrue(self.send(1, f'approve:{order}', True)['text'].splitlines()[0].endswith('(Admin)'))
        self.assertTrue(self.send(1, '/sync')['text'].splitlines()[0].endswith('(Admin)'))
        self.assertTrue(self.send(1, '/balance')['text'].splitlines()[0].endswith('(User)'))

        # Include a queued notice written by the older bot, without audience metadata.
        with self.wallet.db:
            self.wallet.db.execute('UPDATE mock_notices SET for_admin=NULL WHERE for_admin=1')
        start = len(self.api.sent)
        self.ui.deliver_notices(self.api)
        notices = self.api.sent[start:]
        self.assertEqual([notice['chat_id'] for notice in notices], [1, 1])
        self.assertEqual([notice['text'].splitlines()[0].split()[-1] for notice in notices],
                         ['(Admin)', '(User)'])

    def test_closed_admin_prompt_does_not_capture_customer_text_after_sync(self):
        self.send(1, 'find:0', True)
        self.send(1, '/sync')
        self.assertIsNone(self.ui.admin_input(1))
        message = self.send(1, 'https://shopee.vn/product/12/34')['text']
        self.assertIn('Mã AFF giả lập MOCK-', message)
        self.assertTrue(message.splitlines()[0].endswith('(User)'))
        link = self.core.history(1)[0]
        self.send(1, f'/demo {link["id"]} validated 20000')
        self.send(1, '/sync')
        self.assertIn('16.000 đ', self.send(1, 'reportbalance:0', True)['text'])
        self.assertEqual(self.wallet.balance(1), (0, 0, 0))

    def test_flat_withdrawal_resumes_and_supersedes_older_preview(self):
        self.send(2, '/start')
        self.credit()
        self.send(2, '10000 | DEMO BANK | 123456789 | KHACH A')
        first = self.wallet.withdrawal_form(2)['draft_id']
        self.send(2, 'Menu chính')
        self.send(2, '12.000 | DEMO BANK | 00123456789 | KHACH B')
        latest = self.wallet.withdrawal_form(2)['draft_id']
        self.assertNotEqual(latest, first)
        old = self.send(2, f'confirm:{first}', True)['text']
        self.assertIn('Bản nháp đã thay đổi', old)
        self.assertIn('12.000 đ', old)
        self.assertEqual(self.wallet.balance(2), (16000, 0, 0))
        self.send(2, 'Menu chính')
        self.assertIn('Bản nháp đang chờ xác nhận', self.send(2, 'Rút tiền')['text'])
        self.assertIn('12.000 đ', self.send(2, 'Tiếp tục')['text'])

    def test_aged_requests_use_submission_time_and_deficit_blocks_take(self):
        self.credit()
        number = self.draft()
        with self.core.db:
            self.core.db.execute("UPDATE mock_withdrawals SET created='2000-01-01 01:00:00'")
        self.wallet.confirm(2, number)
        with self.core.db:
            self.core.db.execute("UPDATE mock_events SET created='2026-12-04 02:00:00' WHERE kind='withdrawal'")
        health = self.send(1, 'health:0', True)['text']
        self.assertIn('04/12/2026 09:00:00', health)
        self.assertNotIn('01/01/2000', health)
        self.wallet.adjust_purchase(1, 1, 40, -10000, 'Đối chiếu hoa hồng.')
        self.assertIn('chênh lệch', self.send(1, f'take:{number}', True)['text'])
        self.assertEqual(self.wallet.withdrawal(number)['state'], 'pending')
        self.wallet.review_withdrawal(1, number, 'deny', 'Điều chỉnh hoa hồng.')
        self.assertEqual(self.wallet.balance(2), (6000, 0, 0))

    def test_replaced_admin_can_only_handover_to_reconciliation(self):
        self.credit()
        number = self.draft()
        self.wallet.confirm(2, number)
        self.wallet.review_withdrawal(1, number, 'take')
        other = MockWallet(self.core, {1, 3})
        self.assertEqual(other.review_withdrawal(3, number, 'claim')['reviewer'], 1)
        other = MockWallet(self.core, {3})
        self.ui = ShopUI(self.core, other, {3})
        self.assertIn('Tiếp nhận để tra soát', str(self.send(3, f'request:{number}', True)['reply_markup']))
        self.send(3, f'claim:{number}', True)
        self.assertEqual(other.withdrawal(number)['reviewer'], 3)
        self.assertIn('Chờ tra soát', self.send(3, f'paidok:{number}', True)['text'])
        self.assertEqual(other.balance(2), (6000, 10000, 0))
        self.ui.deliver_notices(self.api)
        self.assertTrue(all(message['chat_id'] != 1 for message in self.api.sent))

    def test_delayed_notice_preserves_recipient_order_without_stalling_other_chats(self):
        link = self.credit()
        number = self.draft()
        self.wallet.confirm(2, number)
        self.assertEqual(link['owner'], 2)
        original = self.api.call

        def call(method, payload):
            if method == 'sendMessage' and payload['chat_id'] == 1:
                raise TelegramError(503)
            return original(method, payload)

        with patch.object(self.api, 'call', side_effect=call):
            self.assertLessEqual(self.ui.deliver_notices(self.api), 5)
        self.assertEqual([message['chat_id'] for message in self.api.sent], [2])
        rows = self.core.db.execute('SELECT attempts FROM mock_notices ORDER BY id').fetchall()
        self.assertEqual([row['attempts'] for row in rows], [1, 0])
        with self.core.db:
            self.core.db.execute('UPDATE mock_notices SET due=0')
        self.ui.deliver_notices(self.api)
        self.assertEqual([message['chat_id'] for message in self.api.sent], [2, 1, 1])

    def test_link_history_does_not_buy_and_rejection_requires_reason(self):
        self.send(2, '/start')
        self.assertIn('0 đ', self.send(2, 'Rút tiền')['text'])
        self.assertIsNone(self.wallet.withdrawal_form(2))
        self.assertIn('HTTPS', self.send(2, 'http://shopee.vn/product/1/2')['text'])
        example = 'https://shopee.vn/product/1/2'
        self.assertIn('nhiều link', self.send(2, f'{example} {example}')['text'])
        self.assertIn('miền Shopee', self.send(2, 'https://example.org/product/1/2')['text'])
        self.assertIn('Chưa có đơn', self.send(2, example)['text'])
        history = self.send(2, 'Link đã tạo')['reply_markup']['inline_keyboard']
        details = self.send(2, history[0][0]['callback_data'], True)
        legacy = history[0][0]['callback_data'].replace('link:', 'buy:', 1)
        self.assertIn('Chưa có đơn', self.send(2, legacy, True)['text'])
        self.assertEqual(self.core.db.execute('SELECT COUNT(*) FROM mock_purchases').fetchone()[0], 0)
        self.send(2, details['reply_markup']['inline_keyboard'][0][0]['callback_data'], True)
        self.assertEqual(self.wallet.pending_credit(2), 16000)
        self.assertIn('16.000 đ', self.send(2, '/balance')['text'])
        self.assertIn('Chọn lý do', self.send(1, 'reject:1', True)['text'])
        self.assertIn('Nhập lý do', self.send(1, 'reason4:1', True)['text'])
        self.assertIn('3 đến 160', self.send(1, 'a')['text'])
        self.assertIn('Không ghi nhận', self.send(1, 'Không ghi nhận đơn mẫu')['text'])
        self.assertIn('Đã từ chối', self.send(1, 'approve:1', True)['text'])
        self.assertEqual(self.wallet.balance(2), (0, 0, 0))
        self.assertEqual(self.wallet.pending_credit(2), 0)
        self.assertIn('Không ghi nhận', self.send(2, 'myorder:1', True)['text'])
        self.send(3, '/start')
        self.assertIn('Không tìm thấy', self.send(3, 'myorder:1', True)['text'])

    def test_edit_replaces_draft_and_insufficient_balance_preserves_bank(self):
        self.send(2, '/start')
        self.credit()
        self.send(2, 'Rút tiền')
        self.send(2, 'DEMO BANK')
        self.send(2, '00123456789')
        self.send(2, '  Nguyễn   Văn   An  ')
        self.assertIn('10.000 đ', self.send(2, '10.000')['text'])
        original = self.wallet.withdrawal_form(2)['draft_id']
        self.assertIn('Bước 1/4', self.send(2, f'edit0:{original}', True)['text'])
        self.send(2, 'NGÂN HÀNG MẪU')
        changed = self.wallet.withdrawal_form(2)['draft_id']
        self.assertNotEqual(original, changed)
        self.assertIn('Bản nháp đã thay đổi', self.send(2, f'confirm:{original}', True)['text'])
        self.assertEqual(self.wallet.balance(2), (16000, 0, 0))
        self.wallet.confirm(2, self.draft('another'))
        correction = self.send(2, f'confirm:{changed}', True)
        self.assertIn('Số dư vừa thay đổi', correction['text'])
        self.assertIn('Bước 4/4', correction['text'])
        self.assertIn('6.000 đ', self.send(2, 'Rút toàn bộ')['text'])
        form = self.wallet.withdrawal_form(2)
        self.assertEqual((form['bank'], form['account'], form['holder'], form['amount']),
                         ('NGÂN HÀNG MẪU', '00123456789', 'Nguyễn Văn An', 6000))
        self.assertEqual(self.wallet.balance(2), (6000, 10000, 0))

    def test_customer_cancel_and_admin_take_are_atomic(self):
        self.credit()
        number = self.draft()
        self.wallet.confirm(2, number)
        barrier = Barrier(2)

        def act(cancel):
            core = Service(self.path)
            try:
                wallet = MockWallet(core, {1})
                barrier.wait(timeout=5)
                row = (wallet.confirm(2, number, cancel=True, pending_cancel=True) if cancel
                       else wallet.review_withdrawal(1, number, 'take'))
                return row['state']
            finally:
                core.close()

        with ThreadPoolExecutor(2) as pool:
            outcomes = list(pool.map(act, (True, False)))
        self.assertEqual(outcomes[0], outcomes[1])
        expected = (16000, 0, 0) if outcomes[0] == 'cancelled' else (6000, 10000, 0)
        self.assertEqual(self.wallet.balance(2), expected)

    def test_unconfirmed_transfer_keeps_hold_across_restart_and_failure_releases_once(self):
        self.send(2, '/start')
        self.credit()
        number = self.draft()
        self.send(2, f'confirm:{number}', True)
        self.send(1, f'take:{number}', True)
        self.send(1, f'pay:{number}', True)
        self.send(1, f'check:{number}', True)
        self.assertIn('Chờ tra soát', self.send(1, 'Kết quả chuyển chưa rõ')['text'])
        self.core.close()
        self.open()
        self.assertIn('Chờ tra soát', self.send(1, f'paidok:{number}', True)['text'])
        self.assertIn(f'R{number}', str(self.send(1, 'cases:0', True)['reply_markup']))
        self.send(2, f'revoke:{number}', True)
        self.send(1, f'deny:{number}', True)
        self.assertEqual(self.wallet.balance(2), (6000, 10000, 0))
        self.assertIn('tra soát', self.send(1, f'request:{number}', True)['text'].lower())
        self.send(1, f'fail:{number}', True)
        self.assertIn('thất bại', self.send(1, 'Đã đối chiếu tiền chưa đi')['text'])
        self.send(1, f'fail:{number}', True)
        self.assertEqual(self.wallet.balance(2), (16000, 0, 0))
        self.assertIsNone(self.wallet.withdrawal(number)['receipt'])

    def test_paid_dispute_return_and_order_adjustment(self):
        self.send(2, '/start')
        self.credit()
        number = self.draft()
        self.send(2, f'confirm:{number}', True)
        self.send(1, f'take:{number}', True)
        self.send(1, f'check:{number}', True)
        self.send(1, 'Chờ xác minh chuyển thử')
        self.send(1, f'verified:{number}', True)
        self.assertEqual(self.wallet.balance(2), (6000, 10000, 0))
        self.send(1, f'verifiedok:{number}', True)
        receipt = self.wallet.withdrawal(number)['receipt']
        self.assertTrue(receipt.startswith('MOCK-'))
        for _ in range(2):
            self.assertIn('Đang tra soát khoản đã chi', self.send(2, f'dispute:{number}', True)['text'])
        self.assertEqual(self.wallet.balance(2), (6000, 0, 10000))
        self.send(1, 'adjust:1', True)
        self.assertIn('cần đối soát', self.send(1, '-10000 | Rà soát hoa hồng')['text'])
        self.wallet.adjust_purchase(1, 1, self.seq, -10000, 'Gửi lặp cập nhật')
        self.assertEqual(self.wallet.balance(2), (-4000, 0, 10000))
        self.assertIn('Chênh lệch', self.send(2, '/balance')['text'])
        self.assertIn('4.000 đ', str(self.send(1, 'debts:0', True)['reply_markup']))
        self.send(1, f'returned:{number}', True)
        self.send(1, 'Đã xác minh tiền trả về')
        self.send(1, f'returned:{number}', True)
        self.assertEqual(self.wallet.balance(2), (6000, 0, 0))
        self.assertEqual(self.wallet.withdrawal(number)['receipt'], receipt)

    def test_paid_dispute_delivered_keeps_spent_amount(self):
        self.credit()
        number = self.draft()
        self.wallet.confirm(2, number)
        self.wallet.review_withdrawal(1, number, 'take')
        self.wallet.review_withdrawal(1, number, 'pay')
        self.wallet.dispute(2, number)
        self.wallet.review_withdrawal(1, number, 'delivered', 'Đã đối chiếu biên nhận.')
        self.wallet.review_withdrawal(1, number, 'returned', 'Nút cũ.')
        self.assertEqual(self.wallet.balance(2), (6000, 0, 10000))

    def test_transient_notice_and_polling_retries(self):
        self.credit()
        self.api.failure = TelegramError(429, 30)
        with self.assertRaises(TelegramError):
            self.ui.deliver_notices(self.api)
        rows = self.core.db.execute('SELECT attempts,due FROM mock_notices ORDER BY id').fetchall()
        self.assertEqual([row['attempts'] for row in rows], [1, 0])
        self.assertGreater(rows[0]['due'], 0)

        calls = []

        class PollAPI:
            def call(inner, method, payload=None):
                calls.append(method)
                if calls == ['getMe']:
                    raise TelegramError()
                if method == 'getUpdates':
                    if calls.count(method) == 1:
                        raise TelegramError(429, 8)
                    if calls.count(method) == 2:
                        return []
                    raise TelegramError(409)

        with patch('cashback.bot.time.sleep') as sleep:
            run_polling(self.core, PollAPI(), self.ui, {1}, discovery=True)
            self.assertEqual([call.args[0] for call in sleep.call_args_list], [3, 8])
        status = dict(self.core.db.execute('SELECT key,value FROM runtime'))
        self.assertIn('telegram_ok', status)
        self.assertIn('Telegram 409', status['telegram_error'])

    def test_poll_replays_update_after_sqlite_contention_without_double_credit(self):
        link = self.core.create_link(2, 'https://shopee.vn/product/1/2', 'wait')
        row = self.wallet.buy(2, link['id'])
        update = {'update_id': 50, 'callback_query': {
            'id': 'test', 'data': f'approve:{row["id"]}', 'from': {'id': 1},
            'message': {'chat': {'id': 1, 'type': 'private'}},
        }}
        offsets = []

        def call(method, payload=None):
            if method == 'getUpdates':
                offsets.append(payload['offset'])
                if len(offsets) <= 2:
                    return [update]
                raise TelegramError(409)

        save_cursor = self.core.save_cursor
        results = iter([sqlite3.OperationalError('database is locked'), None])

        def save_with_one_lock(offset):
            result = next(results)
            if result:
                raise result
            save_cursor(offset)

        with patch.object(self.api, 'call', side_effect=call), patch('cashback.bot.time.sleep'), patch.object(
            self.core, 'save_cursor', side_effect=save_with_one_lock,
        ) as save:
            run_polling(self.core, self.api, self.ui, {1}, discovery=False)
            self.assertEqual([call.args for call in save.call_args_list], [(51,), (51,)])
        self.assertEqual(offsets, [0, 0, 51])
        self.assertEqual(self.core.cursor(), 51)
        self.assertEqual(self.wallet.balance(2), (16000, 0, 0))
        self.assertEqual(len(self.wallet.events('order', row['id'])), 1)

    def test_poll_keeps_cursor_monotonic_for_duplicate_and_out_of_order_updates(self):
        self.core.save_cursor(50)
        offsets = []
        seen = []

        def call(method, payload=None):
            if method == 'getUpdates':
                offsets.append(payload['offset'])
                if len(offsets) == 1:
                    return [{'update_id': n} for n in (52, 50, 49, 52, 51)]
                raise TelegramError(409)

        with patch.object(self.api, 'call', side_effect=call), patch.object(
                self.ui, 'dispatch', side_effect=lambda api, update: seen.append(update['update_id'])):
            run_polling(self.core, self.api, self.ui, {1}, discovery=False)
        self.assertEqual(seen, [50, 51, 52])
        self.assertEqual(offsets, [50, 53])
        self.assertEqual(self.core.cursor(), 53)

    def test_legacy_database_migrates_preserving_holds_and_form(self):
        self.credit()
        number = self.draft('legacy')
        self.wallet.confirm(2, number)
        self.wallet.start_withdrawal_form(2)
        self.wallet.fill_withdrawal_form(2, 25, 'DEMO BANK')
        with self.core.db:
            self.core.db.execute('ALTER TABLE mock_withdrawal_forms DROP COLUMN edit_field')
            self.core.db.execute('ALTER TABLE mock_withdrawal_forms DROP COLUMN active')
            self.core.db.execute('ALTER TABLE mock_withdrawals DROP COLUMN case_status')
            self.core.db.execute('ALTER TABLE mock_notices DROP COLUMN last_error')
        self.core.close()
        self.open()
        self.assertEqual(self.wallet.balance(2), (6000, 10000, 0))
        self.assertEqual(self.wallet.withdrawal(number)['case_status'], '')
        self.assertEqual(self.wallet.withdrawal_form(2)['answers'], '["DEMO BANK"]')
        self.send(2, '/start')
        self.send(2, 'Rút tiền')
        self.assertIn('Bước 2/4', self.send(2, 'Tiếp tục')['text'])
