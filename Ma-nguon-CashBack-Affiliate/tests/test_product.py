import json
import tempfile
import unittest
from decimal import Decimal
from io import BytesIO
from pathlib import Path
from unittest.mock import Mock
from urllib.error import HTTPError

from cashback.addlivetag import AddLiveTag, ProviderError
from cashback.core import InputError
from cashback.live_store import LiveStore
from cashback.live import LiveUI
from cashback.telegram_api import TelegramError
from cashback.product import PRODUCT, parse_product, product_query, vnd

URL = 'https://shopee.vn/product/123/456'
IMAGE = 'https://cf.shopee.vn/file/vn-123456-abcDEF'
INFO = dict(itemId='456', productName='Nước tẩy trang 400 ml', dataSource='db',
            price=175000, imageUrl=IMAGE, commission=8750, lastUpdate='2026-12-12 07:15:00')


def product(**overrides):
    return parse_product(dict(status='success', productInfo={**INFO, **overrides}), {'item_id': '456'})


class ProductTests(unittest.TestCase):
    def setUp(self):
        self.provider = AddLiveTag('test-key', '123')
        self.http = self.provider.http = Mock()

    def test_item_formats_no_tracking_forwarded(self):
        for url in (URL, 'https://shopee.vn/Item-i.123.456/', 'https://shopee.vn/universal-link/product/123/456'):
            self.assertEqual(product_query('Mua ' + url + '?fbclid=private#x'), {'item_id': '456'})
        self.assertEqual(product_query('https://s.shopee.vn/abc?utm=1'), {'url': 'https://s.shopee.vn/abc'})
        self.assertIsNone(product_query('https://shopee.vn/shop/123'))
        self.assertIsNone(product_query('https://s.shopee.vn/an_redir?origin_link=abc'))
        with self.assertRaises(InputError):
            product_query('https://shopee.vn.example.com/product/123/456')

    def test_server_only_key_and_fixed_endpoint(self):
        self.http.open.return_value = BytesIO(json.dumps(dict(status='success', productInfo=INFO)).encode())
        result = self.provider.product(URL + '?fbclid=private')
        self.assertEqual(result, product())
        req = self.http.open.call_args.args[0]
        self.assertEqual(req.full_url, PRODUCT + '?item_id=456')
        self.assertEqual(req.get_header('X-api-key'), 'test-key')
        self.assertEqual(self.http.open.call_args.kwargs['timeout'], 6)

    def test_incomplete_wrong_item_stale_and_unsafe(self):
        for data in (None, {}, [], dict(status='success', productInfo={})):
            self.assertIsNone(parse_product(data, {}))
        for fields in (dict(itemId=999), dict(productName=' ', price=0, imageUrl=None)):
            self.assertIsNone(product(**fields))
        self.assertEqual(product(productName='https://evil.test').name, 'Sản phẩm Shopee')
        for fields in (dict(dataSource='fallback'), dict(dataSource='other'), dict(warning='outdated')):
            item = product(**fields)
            self.assertIsNone(item.price)
            self.assertIsNone(item.commission)
            self.assertEqual(item.image, IMAGE)
        warned = parse_product(dict(status='success', productInfo=INFO, warning='stale'), {})
        self.assertIsNone(warned.commission)
        self.assertEqual(product().image, IMAGE)
        for invalid in ('http://cf.shopee.vn/file/123456', IMAGE + '?key=x',
                        'https://cf.shopee.vn.attacker.invalid/file/123456', 'https://127.0.0.1/file/123456'):
            self.assertIsNone(product(imageUrl=invalid).image)
        self.assertEqual(product(productName='A\n B\u202e').name, 'A B')

    def test_money_and_datetime(self):
        self.assertEqual(vnd(Decimal('1200.00')), 1200)
        for value in (None, -1, 'NaN', 'Infinity', 0.01, '1.4', True, {}, '1e200'):
            self.assertIsNone(vnd(value))
        self.assertIsNone(product(price=0).price)
        self.assertIsNone(product(commission=999999).commission)
        self.assertIsNone(product(commissionVerified=False).commission)
        self.assertEqual(product().updated.utcoffset().total_seconds(), 7*3600)

    def test_rate_limit_does_not_block_report(self):
        self.http.open.side_effect = [HTTPError(PRODUCT, 429, '', {'Retry-After': '120'}, None),
                                      BytesIO(b'{"ok":true,"data":[]}')]
        for _ in range(2):
            with self.assertRaises(ProviderError):
                self.provider.product(URL)
        self.provider.check_key()
        self.assertEqual(self.http.open.call_count, 2)

    def test_diagnostics_keep_only_flags(self):
        from cashback.check_product import inspect_payload
        flags = inspect_payload(dict(status='success', productInfo=INFO, warning='private-marker'), {'item_id': '456'})
        self.assertTrue(flags['id_match'])
        self.assertTrue(flags['warning'])
        for forbidden in ('private-marker', INFO['productName'], IMAGE):
            self.assertNotIn(forbidden, str(flags))


class EstimateTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / 'test.db'
        self.provider = Mock(aff_id='123')
        self.provider.create_link.return_value = ('https://s.shopee.vn/abc123', '1530')
        self.provider.product.return_value = product(commission=8751)
        self.store = LiveStore(self.path, self.provider, 8000, '42')
        self.addCleanup(self.store.close)
        self.store.register(1)
        self.store.create_link(1, URL, 'tg:5')

    def test_quote_shows_full_commission_and_never_credits_wallet(self):
        self.store.share = 5000
        value = self.store.preview(1, 'tg:5', URL)
        self.assertEqual(value[1], 8751)
        self.assertIsNone(self.store.totals(1)['share'])
        self.assertFalse(self.store.orders(1))
        self.store.close()
        reopened = LiveStore(self.path, self.provider, 100, '42')
        self.addCleanup(reopened.close)
        with self.assertRaises(InputError):
            reopened.preview(2, 'tg:5', URL)
        self.assertEqual(reopened.preview(1, 'tg:5', URL), value)
        self.provider.product.assert_called_once()

    def test_unavailable_price_or_commission_is_not_zero(self):
        for fields in (dict(price=0), dict(commission=None), dict(commission=-2), dict(commission='1.1')):
            self.assertIsNone(product(**fields).commission)
        self.assertEqual(product(commission=0).commission, 0)

    def test_failed_preview_leaves_link_available(self):
        self.provider.product.return_value = None
        self.assertIsNone(self.store.preview(1, 'tg:5', URL))
        self.assertEqual(self.store.history(1), ['https://s.shopee.vn/abc123'])
        self.assertEqual(self.store.db.execute('SELECT count(*) FROM live_previews').fetchone()[0], 0)


class TelegramProductTests(unittest.TestCase):
    def setUp(self):
        self.provider = AddLiveTag('test-key', '123')
        self.http = self.provider.http = Mock()
        self.store = LiveStore(':memory:', self.provider, 8000, '42')
        self.addCleanup(self.store.close)
        self.ui = LiveUI(self.store, {42})
        self.api = Mock()
        self.store.register(23)
        self.short = 'https://s.shopee.vn/abcdef'
        self.link = dict(ok=True, account=dict(aff_id='123', id=1530),
                         data=[dict(input=URL, ok=True, short_link=self.short)])
        self.response = dict(status='success', productInfo=INFO.copy())

    def dispatch(self, *responses):
        if responses:
            self.http.open.side_effect = [
                BytesIO(json.dumps(v).encode()) if isinstance(v, dict) else v for v in responses]
        self.ui.dispatch(self.api, {'update_id': 15, 'message': {'from': {'id': 23},
                         'chat': {'type': 'private', 'id': 23}, 'text': '/link ' + URL}})

    def assert_purchase_guide(self, text):
        self.assertEqual(text.count(self.short), 1)
        self.assertIn('🔗 Link mua hàng\n' + self.short, text)
        start = text.index(self.short)
        for step in ('Lưu ý để được hoàn tiền', 'Xóa sản phẩm đã có sẵn trong giỏ hàng',
                     'Mở link bot gửi và thêm lại sản phẩm vào giỏ hàng hoặc mua ngay.',
                     'Shopee Video hoặc Livestream trong 7 ngày', 'Không bấm link tiếp thị',
                     'Nên đặt hàng ngay', 'Mốc 7 ngày là khuyến nghị'):
            start = text.index(step, start) + len(step)
        for extra in ('Cập nhật', 'Tra cứu', 'MCN', 'trừ phí', '/orders', '24–48', 'Live hay Video'):
            self.assertNotIn(extra, text)

    def test_photo_with_caption_and_retry(self):
        self.dispatch(self.link, self.response)
        method, data = self.api.call.call_args.args
        self.assertEqual(method, 'sendPhoto')
        self.assertEqual(data['photo'], IMAGE)
        self.assertEqual(data['chat_id'], 23)
        self.assertEqual(data['reply_markup']['inline_keyboard'][-1][-1]['text'], '🏠 Menu')
        self.assertEqual(data['caption'].split('🔗')[0],
                         f"🛍 {INFO['productName']}\n\n💰 Giá tham khảo: 175.000 đ\n"
                         "📊 Tỷ lệ hoa hồng: 5%\n💸 Hoa hồng ước tính: 8.750 đ\nXem tiền hoàn của bạn trong Đơn của tôi.\n\n")
        self.assertNotIn('7.000 đ', data['caption'])
        self.assert_purchase_guide(data['caption'])
        self.assertLess(len(data['caption'].encode('utf-16-le')) // 2, 1024)
        self.assertNotIn('test-key', repr(data))
        self.dispatch()
        self.assertEqual(self.http.open.call_count, 2)
        self.assertEqual(self.api.call.call_args.args[1], data)
        self.assertEqual(self.store.totals(23)['n'], 0)

    def test_verified_split_and_bold_amount(self):
        self.response['productInfo'].update(price=100000, commission=9000, xtra_bps=500, shopee_bps=400)
        self.dispatch(self.link, self.response)
        data = self.api.call.call_args.args[1]
        self.assertIn('5% Xtra + 4% Sản phẩm = 9%', data['caption'])
        entity, = data['caption_entities']
        raw = data['caption'].encode('utf-16-le')
        start = entity['offset'] * 2
        self.assertEqual(raw[start:start+2*entity['length']].decode('utf-16-le'), '9.000 đ')
        self.dispatch()
        self.assertEqual(self.api.call.call_args.args[1], data)

    def test_only_xtra(self):
        self.response['productInfo'].update(xtra_bps=500)
        self.dispatch(self.link, self.response)
        self.assertIn('5% Xtra + 0% Sản phẩm = 5%', self.api.call.call_args.args[1]['caption'])

    def test_only_product(self):
        self.response['productInfo'].update(xtra_bps=None, shopee_bps=400, commission=7000)
        self.dispatch(self.link, self.response)
        self.assertIn('0% Xtra + 4% Sản phẩm = 4%', self.api.call.call_args.args[1]['caption'])

    def test_partial_rate_does_not_cover_total(self):
        self.response['productInfo'].update(xtra_bps=300)
        self.dispatch(self.link, self.response)
        caption = self.api.call.call_args.args[1]['caption']
        self.assertIn('Tỷ lệ hoa hồng: 5%', caption)
        self.assertNotIn('Xtra', caption)

    def test_mismatched_split_hidden(self):
        self.response['productInfo'].update(price=100000, commission=9000, xtra_bps=500, shopee_bps=300)
        self.dispatch(self.link, self.response)
        caption = self.api.call.call_args.args[1]['caption']
        self.assertIn('Tỷ lệ hoa hồng: 9%', caption)
        self.assertNotIn('Xtra', caption)

    def test_long_photo_title_preserves_guide_link_and_amounts(self):
        self.short = 'https://s.shopee.vn/' + 'x' * 128
        self.link['data'][0]['short_link'] = self.short
        self.response['productInfo'].update(productName='🎒' * 160, price=10**12, commission=10**12)
        self.dispatch(self.link, self.response)
        method, data = self.api.call.call_args.args
        self.assertEqual(method, 'sendPhoto')
        self.assertLessEqual(len(data['caption'].encode('utf-16-le')) // 2, 1024)
        self.assertIn('🎒' * 160, data['caption'])
        self.assertIn('Hoa hồng ước tính: 1.000.000.000.000 đ', data['caption'])
        self.assert_purchase_guide(data['caption'])

    def test_guide_without_product_previews(self):
        self.ui.previews = False
        self.dispatch(self.link)
        self.http.open.assert_called_once()
        self.api.call.assert_called_once()
        method, data = self.api.call.call_args.args
        self.assertEqual(method, 'sendMessage')
        self.assertNotIn('Hoa hồng ước tính', data['text'])
        self.assert_purchase_guide(data['text'])

    def test_rejected_image_keeps_text_and_same_link(self):
        self.api.call.side_effect = [TelegramError(400), True]
        self.dispatch(self.link, self.response)
        self.assertEqual([c.args[0] for c in self.api.call.call_args_list], ['sendPhoto', 'sendMessage'])
        self.assertIn(self.short, self.api.call.call_args.args[1]['text'])
        self.assertIn('Hoa hồng ước tính: 8.750 đ', self.api.call.call_args.args[1]['text'])
        self.assert_purchase_guide(self.api.call.call_args.args[1]['text'])

    def test_cached_warning_preserves_photo_but_hides_unconfirmed_values(self):
        self.response['warning'] = 'Using cached data - API fetch failed'
        self.dispatch(self.link, self.response)
        method, data = self.api.call.call_args.args
        self.assertEqual(method, 'sendPhoto')
        self.assertEqual(data['photo'], IMAGE)
        self.assertIn(self.short, data['caption'])
        self.assertIn('Giá tham khảo: chưa có số liệu', data['caption'])
        self.assertNotIn('175.000 đ', data['caption'])
        self.assertNotIn('Hoa hồng ước tính: 8.750 đ', data['caption'])
        self.assertIsNone(self.store.totals(23)['share'])

    def test_zero_share_still_shows_full_commission_and_warns(self):
        self.store.share = 0
        self.dispatch(self.link, self.response)
        caption = self.api.call.call_args.args[1]['caption']
        self.assertIn('Hoa hồng ước tính: 8.750 đ', caption)
        self.assertIn('0% nên bạn sẽ không nhận tiền hoàn', caption)
        self.assertIsNone(self.store.totals(23)['share'])

    def test_no_image_no_fake_amount(self):
        self.response['productInfo'].update(imageUrl=None, commission=None)
        self.dispatch(self.link, self.response)
        method, data = self.api.call.call_args.args
        self.assertEqual(method, 'sendMessage')
        self.assertIn('chưa có số liệu', data['text'])
        self.assert_purchase_guide(data['text'])

    def test_product_outage_preserves_link(self):
        with self.assertLogs(level='WARNING') as log:
            self.dispatch(self.link, TimeoutError('test-key'))
        self.assert_purchase_guide(self.api.call.call_args.args[1]['text'])
        self.assertNotIn('test-key', str(log.output))
        self.assertEqual(self.store.history(23), [self.short])

    def test_wrong_affiliate_stops_before_preview(self):
        self.link['account']['aff_id'] = '456'
        with self.assertLogs(level='WARNING'):
            self.dispatch(self.link)
        self.http.open.assert_called_once()
        self.assertNotIn(self.short, repr(self.api.call.call_args))
        self.assertEqual(self.store.history(23), [])

    def test_telegram_throttling_propagates_without_extra_message(self):
        self.api.call.side_effect = TelegramError(429, 10)
        with self.assertRaises(TelegramError):
            self.dispatch(self.link, self.response)
        self.api.call.assert_called_once()
