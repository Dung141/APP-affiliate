import unittest
from unittest.mock import Mock

from cashback.live import LiveUI
from cashback.live_store import LiveStore
from cashback.product import Product
from cashback.telegram_api import TelegramError

SHORT = 'https://s.shopee.vn/AbCd123'
LINK = 'https://shopee.vn/product/123/456'
CUSTOMER = [['🔗 Tạo link Shopee', '🕘 Link đã tạo'], ['📦 Đơn của tôi', '💰 Ví của tôi'],
            ['🔔 Thông báo', '📖 Hướng dẫn'], ['🏠 Menu']]
ADMIN = ['📊 Thống kê', '🔄 Đồng bộ đơn']
RATE = ['⚙️ Tỷ lệ hoàn', '🖥 Trạng thái hệ thống']


class MenuTests(unittest.TestCase):
    def setUp(self):
        self.provider = Mock(aff_id='123')
        self.provider.create_link.return_value = SHORT, '12'
        self.provider.product.return_value = Product('456', 'Áo len', 150000, None, None, 3000)
        self.store = LiveStore(':memory:', self.provider, 8000, '1')
        self.addCleanup(self.store.close)
        self.ui = LiveUI(self.store, {42})
        self.api = Mock()
        self.uid = 0

    def send(self, owner, text):
        self.uid += 1
        self.ui.dispatch(self.api, {'update_id': self.uid, 'message': {
            'from': {'id': owner}, 'chat': {'id': owner, 'type': 'private'}, 'text': text}})
        return self.api.call.call_args.args[1]

    def test_customer_actions_before_and_after_registration(self):
        self.assertEqual(self.send(3, '/menu')['reply_markup'], {'remove_keyboard': True})
        self.assertEqual(self.send(3, '/start')['reply_markup']['keyboard'], CUSTOMER)
        self.api.send_png.side_effect = TelegramError(400)
        for button, expected in zip(sum(CUSTOMER, []),
                                    ['Sao chép liên kết', 'Chưa có link', 'Chưa có đơn', 'Chưa có đơn']):
            response = self.send(3, button)
            self.assertIn(expected, response['text'])
            if button in ('📦 Đơn của tôi', '💰 Ví của tôi'):
                self.assertIn('inline_keyboard', response['reply_markup'])
            else:
                self.assertEqual(response['reply_markup']['keyboard'], CUSTOMER)
        self.provider.create_link.assert_not_called()

    def test_admin_sync_only_after_binding_and_not_duplicated(self):
        self.assertEqual(self.send(42, '/start')['reply_markup']['keyboard'], CUSTOMER + [[ADMIN[0]], RATE, ['🧾 Đối soát', '📒 Sổ giao dịch']])
        self.send(42, LINK)
        self.assertEqual(self.send(42, '/menu')['reply_markup']['keyboard'], CUSTOMER + [ADMIN, RATE, ['🧾 Đối soát', '📒 Sổ giao dịch']])
        self.assertIn('Thống kê toàn bot', self.send(42, ADMIN[0])['text'])
        self.ui.next_sync = 999999999
        self.assertIn('Đã lên lịch', self.send(42, ADMIN[1])['text'])
        self.assertEqual(self.ui.next_sync, 0)
        self.provider.pages.return_value = iter([[]])
        self.ui.deliver_notices(self.api)
        self.assertIn('Đang đồng bộ', self.send(42, ADMIN[1])['text'])
        self.ui.next_sync = 0
        self.ui.deliver_notices(self.api)
        self.assertIsNotNone(self.store.settings()['last_sync'])
        self.provider.pages.assert_called_once()

    def test_forged_commands_and_old_buttons(self):
        self.send(3, '/start')
        self.ui.next_sync = 888
        for key in ADMIN + RATE + ['/stats', '/sync@bot', '/rate 80', '/status@bot']:
            result = self.send(3, key)
            self.assertIn('quản trị viên', result['text'])
            self.assertEqual(result['reply_markup']['keyboard'], CUSTOMER)
        for key in ['/demo', '/withdraw', '/wallet', 'Đơn mẫu', 'Mua thử', 'Rút tiền']:
            self.assertEqual(self.send(3, key)['reply_markup']['keyboard'], CUSTOMER)
        self.assertEqual(self.ui.next_sync, 888)
        self.provider.create_link.assert_not_called()
        self.assertEqual(self.store.totals()['n'], 0)

    def test_link_actions_and_private_history(self):
        self.send(42, '/start')
        self.send(3, '/start')
        actions = self.send(3, LINK)['reply_markup']['inline_keyboard'][0]
        self.assertEqual([a['text'] for a in actions], ['🛍 Mở Shopee', '📋 Sao chép link'])
        self.assertEqual(actions[0]['url'], SHORT)
        self.assertEqual(actions[1]['copy_text']['text'], SHORT)
        history = self.send(3, CUSTOMER[0][1])['text']
        self.assertIn('Áo len', history)
        self.assertIn('mở lại link dưới đúng sản phẩm', history)
        self.assertIn(SHORT, history)
        self.assertNotIn(SHORT, self.send(42, CUSTOMER[0][1])['text'])

    def click_menu(self, owner, data, kind='private', chat_id=None):
        self.uid += 1
        self.ui.dispatch(self.api, {'update_id': self.uid, 'callback_query': {
            'id': 'cb', 'data': data, 'from': {'id': owner},
            'message': {'chat': {'id': owner if chat_id is None else chat_id, 'type': kind}}}})

    def test_link_menu_restores_start_without_recreating_link(self):
        self.send(3, '/start')
        result = self.send(3, LINK)
        button = result['reply_markup']['inline_keyboard'][-1][-1]
        self.assertEqual(button['text'], '🏠 Menu')
        for owner in (3, 42):
            expected = self.send(owner, '/start')
            self.api.reset_mock()
            self.click_menu(owner, button['callback_data'])
            self.assertEqual([c.args[0] for c in self.api.call.call_args_list],
                             ['answerCallbackQuery', 'sendMessage'])
            self.assertEqual(self.api.call.call_args.args[1], expected)
        self.provider.create_link.assert_called_once()

    def test_link_menu_private_chat_and_registration(self):
        self.send(42, '/start')
        for kind, chat_id in [('group', 42), ('private', 3)]:
            self.api.reset_mock()
            self.click_menu(42, 'link:menu', kind, chat_id)
            self.api.call.assert_called_once()
            self.assertEqual(self.api.call.call_args.args[0], 'answerCallbackQuery')
        self.click_menu(3, 'link:menu')
        self.assertFalse(self.store.registered(3))
        self.assertIn('/start', self.api.call.call_args.args[1]['text'])

    def test_photo_and_fallback_have_the_same_verified_link(self):
        self.send(3, '/start')
        self.provider.product.return_value = Product('456','Áo',20000,'https://cf.shopee.vn/file/123456',None,2000)
        self.api.call.side_effect = [TelegramError(400), TelegramError(400), True]
        result = self.send(3, LINK)
        calls = self.api.call.call_args_list[-3:]
        self.assertEqual(calls[0].args[1]['reply_markup'], calls[1].args[1]['reply_markup'])
        self.assertEqual(calls[0].args[1]['reply_markup']['inline_keyboard'][0][0]['url'], SHORT)
        self.assertIn(SHORT, result['text'])
        self.assertEqual(calls[0].args[1]['caption'], result['text'])
        self.assertIn('thêm lại sản phẩm vào giỏ hàng hoặc mua ngay.', result['text'])
        self.assertEqual(result['reply_markup']['keyboard'], CUSTOMER)
        self.provider.create_link.assert_called_once()

    def test_customer_sees_only_confirmed_rate(self):
        self.send(42, '/start')
        greeting = self.send(3, '/start')['text']
        self.assertIn('Khi có đơn, phần của bạn là 80% hoa hồng', greeting)
        for fragment in ('có thể', 'lên đến', '(User)', '100%', '(Admin)'):
            self.assertNotIn(fragment, greeting)
        draft = self.ui.rates.begin(42, 9025)
        self.assertEqual(self.send(3, '/menu')['text'], greeting)
        self.ui.rates.cancel(42, draft.token)
        self.assertIn('80% hoa hồng', self.send(3, '/help')['text'])
        self.ui.rates.confirm(42, self.ui.rates.begin(42, 9025).token)
        for cmd in ('/start', '/menu', '/help', '/link', CUSTOMER[0][0]):
            text = self.send(3, cmd)['text']
            self.assertIn('90,25% hoa hồng', text)
            self.assertNotIn('80%', text)
            self.assertNotIn('(User)', text)

    def test_zero_and_full_rates(self):
        self.send(42, '/start')
        self.ui.rates.confirm(42, self.ui.rates.begin(42, 0).token)
        zero = self.send(3, '/start')['text']
        self.assertIn('0%', zero)
        self.assertIn('chưa áp dụng hoàn tiền', zero)
        self.assertNotIn('Bạn nhận', zero)
        self.ui.rates.confirm(42, self.ui.rates.begin(42, 10000).token)
        self.assertIn('Khi có đơn, phần của bạn là 100% hoa hồng', self.send(3, '/menu')['text'])

    def test_history_shows_rates_at_creation(self):
        self.send(42, '/start')
        self.send(3, '/start')
        card = self.send(3, LINK)['text']
        self.assertNotIn('(User)', card)
        self.assertIn('Hoa hồng ước tính: 3.000 đ', card)
        self.ui.rates.confirm(42, self.ui.rates.begin(42, 9000).token)
        second = SHORT + '2'
        self.provider.create_link.return_value = second, '12'
        self.assertIn('Hoa hồng ước tính: 3.000 đ', self.send(3, LINK)['text'])
        history = self.send(3, '/history')['text']
        self.assertEqual(history.count('Hoa hồng ước tính: 3.000 đ'), 2)
        self.assertIn('Tỷ lệ khi có đơn: 80% · ' + SHORT, history)
        self.assertIn('Tỷ lệ khi có đơn: 90% · ' + second, history)
        self.assertNotIn(SHORT, self.send(42, '/history')['text'])

    def test_customer_reports_show_missing_and_cancelled_separately(self):
        self.send(3, '/start')
        for cmd in ('/balance', '/orders_detail'):
            text = self.send(3, cmd)['text']
            self.assertIn('24–48 giờ', text)
            self.assertNotIn('đồng bộ', text)
            self.assertNotIn('(User)', text)
        self.send(3, LINK)
        tag = self.store.db.execute('SELECT tag FROM live_links').fetchone()[0]
        self.provider.pages.return_value = [[
            dict(checkout_id=str(i), utm_content=tag+'----', status_code=status,
                 affiliate_net_commission=net)
            for i, (status, net) in enumerate([('paid', 1000), ('pending', None), ('cancelled', 500)], 1)
        ]]
        list(self.store.sync_pages())
        balance = self.send(3, '/balance')['text']
        self.assertIn('Tổng dự kiến từ 1 đơn: 706 đ', balance)
        self.assertIn('Còn 1 đơn đang chờ', balance)
        orders = self.send(3, '/orders_detail')['text']
        self.assertIn('Đơn này không được tính tiền hoàn.', orders)
        self.assertIn('Đang chờ thông tin hoa hồng', orders)
        self.assertIn('Hoàn dự kiến: 706 đ', orders)
        self.assertIn('Tỷ lệ 80% · Trước phí 800 đ', orders)

    def test_long_breakdowns_preserve_all_ten_orders(self):
        self.send(3,'/start')
        self.provider.create_link.return_value = 'https://s.shopee.vn/' + 'x'*120, '12'
        self.send(3,LINK)
        tag = self.store.db.execute('SELECT tag FROM live_links').fetchone()[0]
        self.provider.pages.return_value = [[
            dict(checkout_id=str(i),utm_content=tag,status_code='paid',purchase_time=1767225600,
                 commission_status='a'*80,affiliate_net_commission='100000000000')
            for i in range(1,11)]]
        list(self.store.sync_pages())
        self.api.reset_mock()
        self.send(3,'/orders_detail')
        messages = [call.args[1]['text'] for call in self.api.call.call_args_list]
        self.assertGreater(len(messages),1)
        self.assertTrue(all(len(text.encode('utf-16-le')) <= 8192 for text in messages))
        self.assertEqual(sum(text.count('Hoàn dự kiến:') for text in messages),10)
        self.assertEqual(sum(text.count('Ghi nhận ') for text in messages),10)
