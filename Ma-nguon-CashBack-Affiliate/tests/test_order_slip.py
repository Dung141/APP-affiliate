import unittest
from importlib.util import find_spec
from unittest.mock import Mock, patch

from cashback.live import LiveUI
from cashback.live_store import LiveStore
from cashback.order_slip import read_page, keyboard
from cashback.telegram_api import Telegram, TelegramError


class SlipTests(unittest.TestCase):
    def setUp(self):
        self.store = LiveStore(':memory:', Mock(aff_id='123'), 8000, '1')
        self.addCleanup(self.store.close)
        self.db = self.store.db
        self.ui = LiveUI(self.store, {42})
        self.api = Mock()
        for owner, tag in [(3,'a'), (4,'b')]:
            self.store.register(owner)
            self.db.execute("INSERT INTO live_links VALUES(?,?,?, ?,8000,0)", (tag,owner,tag,tag))
        self.db.execute("INSERT INTO live_orders VALUES('other','b','pending','',10,8,0)")

    def add(self, i, state='pending', value=700):
        key = str(120000000+i)
        self.db.execute("INSERT INTO live_orders VALUES(?,'a',?,'',?,?,0)", (key,state,value,value))
        self.db.execute("INSERT INTO live_order_details(checkout,purchased) VALUES(?,?)",
                        (key,1767225600+i))

    def test_pages_and_isolation(self):
        for n in range(39):
            page = read_page(self.db,3)
            self.assertEqual(len(page.items),min(6,n))
            self.assertEqual(page.pages,max(1,(n+5)//6))
            self.assertEqual(sum(len(read_page(self.db,3,j).items) for j in range(page.pages)),n)
            self.assertEqual(read_page(self.db,3,999).number,page.pages-1)
            self.add(n)
        self.assertIn('0038',read_page(self.db,3).items[0].info)
        self.assertEqual(len(read_page(self.db,4).items),1)
        self.assertEqual(len(read_page(self.db,3,0,'cancel').items),0)

    def test_no_credit_inferred_from_delivery(self):
        self.add(0,'completed')
        self.add(1,'cancelled')
        self.add(2,value=None)
        self.db.execute("UPDATE live_order_details SET order_sn='ABCD12345678' WHERE checkout='120000000'")
        page = read_page(self.db,3)
        self.assertEqual(page.total('paid'),'0 đ')
        self.assertEqual(page.total('wait'),'700 đ · 1 đơn chưa rõ')
        self.assertEqual(page.items[1].value,0)
        self.assertEqual(page.items[0].amount,'Chờ số liệu')
        self.assertIn('07:00',page.text())
        self.assertIn('Checkout',page.text())
        self.assertIn('Đơn •••345678',page.text())
        self.assertNotIn('12000000',page.text())
        self.assertNotIn('ABCD',page.text())

    def click(self, data, owner=3, kind='private'):
        self.ui.dispatch(self.api, {'callback_query':{'id':'q', 'data':data,'from':{'id':owner},
            'message':{'message_id':1,'chat':{'type':kind,'id':owner}}}})

    def test_private_callbacks(self):
        for i in range(7):
            self.add(i)
        data = keyboard(3,read_page(self.db,3))['inline_keyboard'][0][0]['callback_data']
        for token,owner,kind in [(data,4,'private'),(data,3,'group'),('slip:3:0:bad:show',3,'private')]:
            self.click(token,owner,kind)
            self.assertTrue(self.api.call.call_args.args[1]['show_alert'])
        self.api.send_png.assert_not_called()
        self.click('slip:3:0:all:filter')
        self.assertEqual(self.api.call.call_args.args[0],'editMessageReplyMarkup')
        self.api.send_png.side_effect = TelegramError(400)
        self.click(data)
        self.assertIn('Trang 2/2',self.api.call.call_args.args[1]['text'])
        self.assertIn('0000',self.api.call.call_args.args[1]['text'])

    def command(self):
        self.ui.dispatch(self.api, {'update_id':1,'message':{'from':{'id':3},
                          'chat':{'type':'private','id':3},'text':'/orders'}})

    def test_optional_renderer(self):
        with patch.dict('sys.modules',{'cashback.slip_image':None}):
            self.command()
        self.assertIn('24–48',self.api.call.call_args.args[1]['text'])
        self.assertTrue(self.api.call.call_args.args[1]['protect_content'])

    @unittest.skipUnless(find_spec('PIL'), 'Optional Pillow')
    def test_photo_and_multipart(self):
        for i in range(6):
            self.add(i,value=999999999999999999)
        self.db.execute("INSERT INTO live_previews VALUES('a','1',?,NULL,NULL,NULL,NULL,0)", ('Ấm giữ nhiệt ' * 40,))
        self.command()
        owner,png,caption = self.api.send_png.call_args.args
        self.assertTrue(png.startswith(b'\x89PNG'))
        self.assertEqual(owner,3)
        tg = Telegram('mock')
        with patch.object(tg,'_send') as send:
            tg.send_png(owner,png,caption,**self.api.send_png.call_args.kwargs)
        body = send.call_args.args[0].data
        self.assertIn(b'inline_keyboard',body)
        self.assertIn(b'name="protect_content"\r\n\r\nfalse',body)
        self.assertIn(b'slip:3:0:all:filter',body)
        for key in (b'nav:details', b'nav:wallet', b'nav:link', b'link:menu'):
            self.assertIn(key, body)
        self.click('nav:orders', kind='group')
        self.api.send_png.assert_called_once()
        self.click('nav:orders')
        self.assertEqual(self.api.send_png.call_count, 2)
