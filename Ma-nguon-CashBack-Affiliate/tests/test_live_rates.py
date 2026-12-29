import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from cashback.core import InputError
from cashback.live_rates import RateControl, parse_percent, percent
from cashback.live_store import LiveStore
from cashback.product import Product
from cashback.telegram_api import Telegram, TelegramError

URL = 'https://shopee.vn/product/123/456'


class RatesFixture(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / 'test.db'
        self.provider = Mock(aff_id='123')
        self.provider.create_link.side_effect = lambda url, tag: ('https://s.shopee.vn/' + tag, '123')
        self.provider.product.return_value = Product('456', 'Áo len', 169000, None, None, 32110)
        self.store = LiveStore(self.path, self.provider, 10000, '1')
        self.addCleanup(self.store.close)
        for owner in [1, 2, 3]:
            self.store.register(owner)
        self.admins = {1, 2}
        self.rates = RateControl(self.store, self.admins)


class RateStorageTests(RatesFixture):
    def test_exact_parsing(self):
        for val, expected in [('80',8000),('80,25%',8025),('100.00',10000),('0%',0),('0.01',1)]:
            self.assertEqual(parse_percent(val), expected)
            self.assertEqual(parse_percent(percent(expected)), expected)
        for invalid in ('-1','100.01','0.001','1e2','999999','NaN','', '0,2.5','%','80 % x'):
            with self.assertRaises(InputError):
                parse_percent(invalid)

    def test_confirmed_rate_persists_and_only_new_links_change(self):
        old = self.store.create_link(3, URL, 'before')
        draft = self.rates.begin(1, 8000)
        self.assertEqual(self.store.current_rate(), (0, 10000))
        self.rates.confirm(1, draft.token)
        self.store.close()
        reopened = LiveStore(self.path, self.provider, 1234, '1')
        self.addCleanup(reopened.close)
        self.assertEqual(reopened.current_rate(), (1, 8000))
        self.assertEqual(old, reopened.create_link(3, URL, 'before'))
        reopened.create_link(3, URL, 'after')
        self.assertEqual(reopened.preview(3, 'before', URL)[1], 32110)
        self.assertEqual(reopened.preview(3, 'after', URL)[1], 32110)
        self.assertEqual([r['bps'] for r in reopened.recent_links(3)], [8000, 10000])
        self.assertEqual(self.provider.create_link.call_count, 2)
        self.assertEqual(tuple(reopened.db.execute(
            'SELECT actor,previous_bps,new_bps FROM live_rate_changes').fetchone()), (1,10000,8000))

    def test_expired_unauthorized_and_cancelled(self):
        for actor in (3, True, None):
            with self.assertRaises(InputError):
                self.rates.begin(actor, 7500)
        for val in (True, 1.5, -3, 10001):
            with self.assertRaises(InputError):
                self.rates.begin(1, val)
        draft = self.rates.begin(1, 7500)
        with self.assertRaises(InputError):
            self.rates.confirm(2, draft.token)
        with patch('cashback.live_rates.time.monotonic', return_value=draft.deadline):
            with self.assertRaises(InputError):
                self.rates.confirm(1, draft.token)
        self.rates.cancel(1, draft.token)
        with self.assertRaises(InputError):
            self.rates.confirm(1, draft.token)
        self.assertEqual(self.store.current_rate(), (0, 10000))

    def test_repeat_competing_and_revoked_confirmations(self):
        first = self.rates.begin(1, 8000)
        second = self.rates.begin(2, 7500)
        self.rates.confirm(1, first.token)
        for actor, token in [(1, first.token), (2, second.token)]:
            with self.assertRaises(InputError):
                self.rates.confirm(actor, token)
        old = self.rates.begin(1, 7000)
        self.admins.remove(1)
        with self.assertRaises(InputError):
            self.rates.confirm(1, old.token)
        self.assertEqual(self.store.current_rate(), (1, 8000))


class RateMenuTests(RatesFixture):
    def setUp(self):
        super().setUp()
        from cashback.live import LiveUI
        self.ui = LiveUI(self.store, self.admins)
        self.api = Mock()

    def send(self, text, actor=1):
        self.ui.dispatch(self.api, {'update_id': 55, 'message': {
            'text': text, 'chat': {'id':actor,'type':'private'}, 'from':{'id':actor}}})
        return self.api.call.call_args.args[1]

    def tap(self, data, actor=1, kind='private', chat_id=None):
        self.ui.dispatch(self.api, {'update_id':56, 'callback_query':{
            'id':'test', 'from':{'id':actor}, 'data':data,
            'message':{'message_id':77, 'chat':{'type':kind, 'id':actor if chat_id is None else chat_id}}}})
        return self.api.call.call_args.args

    def test_custom_and_cancel(self):
        self.send('⚙️ Tỷ lệ hoàn')
        self.assertIn('0 đến 100%', self.send('200')['text'])
        result = self.send('82,25')
        self.assertIn('82,25%', result['text'])
        self.assertIn('8.225 đ', result['text'])
        buttons = result['reply_markup']['inline_keyboard'][0]
        method, cancelled = self.tap(buttons[1]['callback_data'])
        self.assertEqual(method, 'editMessageText')
        self.assertIn('Đã hủy', cancelled['text'])
        self.assertEqual(cancelled['reply_markup'], {'inline_keyboard': []})
        self.assertEqual(self.tap(buttons[0]['callback_data'])[0], 'answerCallbackQuery')
        self.assertEqual(self.store.current_rate(), (0,10000))
        panel = self.send('/rate 82.25%')
        self.tap(panel['reply_markup']['inline_keyboard'][0][0]['callback_data'])
        self.assertEqual(self.store.current_rate(), (1,8225))

    def test_preset_and_confirm_privacy(self):
        panel = self.send('⚙️ Tỷ lệ hoàn')
        self.assertIn('100%', panel['text'])
        buttons = panel['reply_markup']['inline_keyboard'][0]
        self.assertEqual([b['text'] for b in buttons], ['70%', '80%', '90%', '100%'])
        cb = buttons[1]['callback_data']
        method, response = self.tap(cb)
        self.assertEqual(method, 'editMessageText')
        self.assertIn('100% → 80%', response['text'])
        confirm = response['reply_markup']['inline_keyboard'][0][0]['callback_data']
        self.assertLessEqual(len(confirm.encode()), 64)
        for args in [dict(actor=3),dict(actor=2),dict(kind='group'),dict(chat_id=2)]:
            self.assertEqual(self.tap(confirm, **args)[0], 'answerCallbackQuery')
            self.assertEqual(self.store.current_rate(), (0,10000))
        self.assertEqual(self.tap(cb)[0], 'answerCallbackQuery')
        method, done = self.tap(confirm)
        self.assertEqual(method, 'editMessageText')
        self.assertEqual(done['message_id'], 77)
        self.assertEqual(done['reply_markup'], {'inline_keyboard': []})
        self.assertIn('Đã lưu', done['text'])
        self.assertIn('100% → 80%', done['text'])
        self.assertEqual(self.tap(confirm)[1], done)
        self.assertEqual(self.store.current_rate(), (1,8000))
        self.assertNotIn('80%', self.send('/rate',3)['text'])

    def test_navigation_invalidates_draft_and_plain_numbers_do_not_change_rate(self):
        panel = self.send('/rate 70')
        confirm = panel['reply_markup']['inline_keyboard'][0][0]['callback_data']
        self.send('/menu')
        self.assertEqual(self.tap(confirm)[0], 'answerCallbackQuery')
        self.send('70')
        self.assertEqual(self.store.current_rate(), (0,10000))

    def test_same_value_does_not_create_fake_changes(self):
        panel = self.send('/rate 100')
        self.tap(panel['reply_markup']['inline_keyboard'][0][0]['callback_data'])
        self.assertEqual(self.store.current_rate(), (0,10000))



    def test_order_totals_use_old_and_new_rates_without_leaks(self):
        self.store.create_link(3, URL, 'old')
        draft = self.rates.begin(1, 8000)
        self.rates.confirm(1, draft.token)
        self.store.create_link(3, URL, 'new')
        tags = dict(self.store.db.execute("SELECT request, tag FROM live_links"))
        def row(key, which, net, status='pending'):
            return dict(checkout_id=str(key), utm_content=tags[which]+'----',
                        affiliate_net_commission=net, status_code=status)
        rows = [row(1,'old',32110), row(2,'new',32111), row(3,'new',999,'cancelled'),row(4,'new',None)]
        self.provider.pages.return_value = [rows]
        for _ in range(2):
            list(self.store.sync_pages())
        totals = self.store.totals()
        self.assertEqual((totals['net'], totals['share'], totals['retained']), (64221, 50978, 6422))
        self.assertEqual(totals['missing'], 1)
        admin = self.send('📊 Thống kê')['text']
        for text in ('80%', '64.221 đ','50.978 đ','6.422 đ','Chưa tính 1'):
            self.assertIn(text, admin)
        customer = self.send('/balance', 3)['text']
        self.assertIn('50.978 đ', customer)
        for text in ('80%','64.221 đ','6.422 đ','giữ lại'):
            self.assertNotIn(text, customer)
        rows[1]['status_code'] = 'cancelled'
        list(self.store.sync_pages())
        self.assertEqual(self.store.totals()['retained'], 0)
        self.assertEqual(self.store.totals()['share'], 28321)

    def test_unknown_money_never_becomes_zero(self):
        self.store.create_link(3, URL, 'a')
        tag = self.store.db.execute('SELECT tag FROM live_links').fetchone()[0]
        self.provider.pages.return_value = [[dict(checkout_id='1', utm_content=tag, status_code='pending')]]
        list(self.store.sync_pages())
        report = self.send('/stats')['text']
        self.assertIn('Chưa tính 1', report)
        self.assertNotIn('0 đ', report)
        self.assertIsNone(self.store.totals()['retained'])


    def test_lost_ack_still_edits(self):
        confirm = self.send('/rate 90')['reply_markup']['inline_keyboard'][0][0]['callback_data']
        self.api.call.reset_mock()
        self.api.call.side_effect = [TelegramError(), True]
        with self.assertLogs(level='WARNING'):
            method, result = self.tap(confirm)
        ack = self.api.call.call_args_list[0].args
        self.assertEqual(ack[0], 'answerCallbackQuery')
        self.assertIn('Đã lưu tỷ lệ hoàn 90%', ack[1]['text'])
        self.assertEqual(method, 'editMessageText')
        self.assertEqual(result['reply_markup'], {'inline_keyboard': []})
        self.assertIn('100% → 90%', result['text'])
        self.assertEqual(self.store.current_rate(), (1, 9000))

    def test_retry_saved_confirmation_and_restart(self):
        from cashback.live import LiveUI
        buttons = self.send('/rate 90')['reply_markup']['inline_keyboard'][0]
        confirm, cancel = [button['callback_data'] for button in buttons]
        self.api.call.side_effect = [True, TelegramError()]
        with self.assertRaises(TelegramError):
            self.tap(confirm)
        self.api.call.side_effect = None
        self.assertEqual(self.store.current_rate(), (1, 9000))
        method, saved = self.tap(confirm)
        self.assertEqual(method, 'editMessageText')
        self.ui = LiveUI(self.store, self.admins)
        self.assertEqual(self.tap(confirm), (method, saved))
        self.assertEqual(self.tap(cancel), (method, saved))
        self.assertEqual(self.tap(confirm, actor=2)[0], 'answerCallbackQuery')
        self.assertEqual(self.store.current_rate(), (1, 9000))
        self.rates.confirm(2, self.rates.begin(2, 8000).token)
        result = self.tap(confirm)[1]
        self.assertIn('100% → 90%', result['text'])
        self.assertIn('Tỷ lệ hiện tại cho link mới: 80%', result['text'])
        self.assertEqual(self.store.current_rate(), (2, 8000))

    def test_already_edited_never_sends_another_message(self):
        confirm = self.send('/rate 90')['reply_markup']['inline_keyboard'][0][0]['callback_data']
        self.api.call.reset_mock()
        error = Telegram.error({'description': 'Bad Request: message is not modified', 'error_code': 400})
        self.api.call.side_effect = [True, error]
        self.assertEqual(self.tap(confirm)[0], 'editMessageText')
        self.assertEqual(self.api.call.call_count, 2)

    def test_uneditable_confirmation_sends_result(self):
        confirm = self.send('/rate 90')['reply_markup']['inline_keyboard'][0][0]['callback_data']
        self.api.call.reset_mock()
        self.api.call.side_effect = [True, TelegramError(400), True, True]
        method, result = self.tap(confirm)
        self.assertEqual(method, 'sendMessage')
        self.assertIn('Đã lưu tỷ lệ hoàn 90%', result['text'])
        cleanup = self.api.call.call_args_list[2].args
        self.assertEqual(cleanup[0], 'editMessageReplyMarkup')
        self.assertEqual(cleanup[1]['reply_markup'], {'inline_keyboard': []})

    def test_retry_preset_then_rate_limit_during_confirm(self):
        preset = self.send('/rate')['reply_markup']['inline_keyboard'][0][2]['callback_data']
        self.api.call.side_effect = [True, TelegramError()]
        with self.assertRaises(TelegramError):
            self.tap(preset)
        self.api.call.side_effect = None
        method, panel = self.tap(preset)
        self.assertEqual(method, 'editMessageText')
        confirm = panel['reply_markup']['inline_keyboard'][0][0]['callback_data']
        self.api.call.side_effect = [TelegramError(429, 5)]
        with self.assertRaises(TelegramError):
            self.tap(confirm)
        self.api.call.side_effect = None
        self.assertIn('Đã lưu tỷ lệ hoàn 90%', self.tap(confirm)[1]['text'])
        self.assertEqual(self.store.current_rate(), (1, 9000))
