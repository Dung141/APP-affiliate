import tempfile
import unittest
import sqlite3
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import Mock, patch
from cashback import live_payout as pay, live_vietqr as qr, settlement, recipient
from cashback.api_reader import ApiError
from cashback.admin_console import Console
from cashback.android_links import AndroidLinks
from cashback.live_store import LiveStore
from cashback.live import LiveUI
from cashback.core import InputError


class PayoutTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path=Path(tmp.name)/'live.sqlite3'
        provider=Mock(aff_id='123')
        store=self.store=LiveStore(self.path,provider,8000,'1')
        self.addCleanup(store.close)
        for owner in (3,4,42,43):
            store.register(owner)
        self.console=Console(self.path,{42,43},8000)
        self.pairs=self.console.pairs
        self.ui=LiveUI(store,{42,43},pairing=self.pairs)
        self.links=AndroidLinks(self.path,self.pairs,provider,8000)
        provider.create_link.return_value=('https://s.shopee.vn/abcdef','12')
        store.create_link(3,'https://shopee.vn/product/123/456','test')
        tag=store.db.execute('SELECT tag FROM live_links').fetchone()[0]
        self.order=dict(checkout_id='101',utm_content=tag,status_code='completed',commission_status='approved',
                        affiliate_net_commission='10000')
        provider.pages.return_value=[[self.order]]
        list(store.sync_pages())
        self.api=Mock()

    def tg(self,text=None,code=None,owner=3,message_id=None):
        msg={'from':{'id':owner},'chat':{'type':'private','id':owner},'text':text}
        if message_id:
            msg['message_id'] = message_id
        self.ui.dispatch(self.api,{'update_id':1,'message':msg} if text else {'callback_query':
                        {'from':msg['from'],'message':msg,'data':code,'id':'cb'}})
        return self.api.call.call_args.args[1]

    def test_bank_pages_and_manual_choice(self):
        def buttons(panel):
            return {b['text']:b['callback_data'] for row in panel['reply_markup']['inline_keyboard'] for b in row}
        first = buttons(self.tg('🏦 Ngân hàng'))
        self.assertIn('MB Bank', first)
        second = buttons(self.tg(code=first['Sau ›']))
        self.assertIn('LPBank', second)
        third = buttons(self.tg(code=second['Sau ›']))
        self.assertNotIn('Sau ›', third)
        self.assertEqual(second, buttons(self.tg(code=third['‹ Trước'])))
        self.assertEqual(set(pay.BANK_CODES), (set(first) | set(second) | set(third)) - {
            '‹ Trước', 'Sau ›', '⌨ Nhập tên', '✖ Hủy'})
        self.assertIn('Shinhan Bank', self.tg(code=third['Shinhan Bank'])['text'])
        self.tg('00123456789')
        review = buttons(self.tg('TEST NAME'))
        self.assertIn('Đã lưu', self.tg(code=review['✅ Xác nhận lưu'])['text'])
        self.assertIn('Shinhan Bank', self.tg('/rut')['text'])
        self.tg('🏦 Ngân hàng')
        self.assertIn('hết hiệu lực', self.tg(code=first['Sau ›'])['text'])
        self.assertIn('Chưa hỗ trợ', self.tg('Unknown')['text'])
        self.assertIn('Vietcombank', self.tg('vcb')['text'])

    def test_qr_directory_matches_android(self):
        import re
        source = Path(__file__).resolve().parents[1] / 'android/firebaseApp/src/main/java/vn/daicaky/hoanphi/RecipientText.java'
        options = source.read_text(encoding='utf8').split('OPTIONS = {')[1].split('};')[0]
        self.assertEqual(re.findall(r'"([^"]+)"', options), list(pay.BANK_CODES))
        expected = ('970422 970436 970407 970418 970415 970405 970432 970416 970423 970403 '
                    '970441 970437 970443 970426 970448 970440 970431 970449 970428 970409 '
                    '970424 970457 422589 546034 963388 970425 970412 970452 970419 970433').split()
        self.assertEqual(len(pay.BANK_CODES), len(expected))
        for name, code in zip(pay.BANK_CODES, expected):
            with self.subTest(bank=name):
                raw = qr.payload(name, '00123456789', 1000, 'HOANPHI L1')
                self.assertIn('0006' + code + '011100123456789', raw)
                self.assertEqual(pay.bin_for(name.replace(' ', '')), code)
        with self.assertRaises(InputError):
            qr.payload('Unknown', '00123456789', 1000, 'HOANPHI L1')

    def test_customer_buttons(self):
        def first(result):
            return result['reply_markup']['inline_keyboard'][0][0]['callback_data']
        choice = first(self.tg('🏦 Ngân hàng'))
        self.assertIn('số tài khoản', self.tg(code=choice)['text'])
        self.assertIn('không hợp lệ', self.tg('000000')['text'])
        self.tg('00123456789')
        review = self.tg('TEST NAME')
        self.assertIn('00123456789', review['text'])
        self.assertNotIn('00123456789', str(review['reply_markup']))
        self.assertTrue(review['protect_content'])
        save = first(review)
        self.assertNotIn('Đã lưu', self.tg(code=save,owner=4)['text'])
        self.assertIn('Đã lưu', self.tg(code=save)['text'])
        self.assertNotIn('Đã lưu', self.tg(code=save)['text'])
        self.assertIn('6789', self.tg('💸 Rút tiền')['text'])
        self.assertEqual(first(self.tg('💰 Ví của tôi')), 'nav:withdraw')
        self.assertIn('Chưa có phiếu', self.tg(code='nav:history')['text'])
        self.assertIn('đang bật', self.tg(code=first(self.tg('🔔 Thông báo')))['text'])
        self.assertIn('đang tắt', self.tg(code='nav:off')['text'])
        self.assertIn('Đơn của tôi', self.tg(code='nav:details')['text'])
        self.assertIn('Ví của tôi', self.tg(code='nav:wallet')['text'])
        self.assertIn('7 ngày', self.tg(code='nav:help')['text'])

    @staticmethod
    def button(panel, label):
        return next(b['callback_data'] for row in panel['reply_markup']['inline_keyboard']
                    for b in row if b['text']==label)

    def save_bank(self, command):
        review = self.tg(command)
        saved = self.tg(code=self.button(review, '✅ Xác nhận lưu'))
        self.assertIn('Đã lưu', saved['text'])

    def test_save_receipt_matches_withdrawal_after_expired_ack(self):
        from cashback.telegram_api import TelegramError
        review = self.tg('/nganhang MB 00123456789 Đặng Ngọc Anh')
        before = self.balance()
        self.api.call.side_effect = [TelegramError(400), True]
        saved = self.tg(code=self.button(review,'✅ Xác nhận lưu'),message_id=123)
        self.assertEqual(self.api.call.call_args.args[0],'editMessageText')
        self.assertEqual(saved['message_id'],123)
        self.assertIn('✅ Đã lưu tài khoản ngân hàng',saved['text'])
        self.assertIn('Chưa tạo lệnh rút',saved['text'])
        self.assertNotIn('Xác nhận lưu',str(saved['reply_markup']))
        self.api.call.side_effect = None
        wallet = self.tg(code=self.button(saved,'💸 Rút tiền'))
        confirm = self.tg('/rut 1000')
        for panel in (saved,wallet,confirm):
            for field in ('MB Bank','00123456789','DANG NGOC ANH'):
                self.assertIn(field,panel['text'])
                self.assertNotIn(field,str(panel['reply_markup']))
        self.assertEqual(before,self.balance())

    def test_receipt_fallback_when_telegram_rejects_edit_and_keyboard(self):
        from cashback.telegram_api import TelegramError
        review = self.tg('/nganhang VCB 0123456 Đỗ Hà')
        self.api.call.side_effect = [True, TelegramError(400), TelegramError(400), True]
        saved = self.tg(code=self.button(review,'✅ Xác nhận lưu'),message_id=124)
        self.assertEqual(self.api.call.call_args.args[0],'sendMessage')
        self.assertTrue(saved['protect_content'])
        self.assertNotIn('reply_markup',saved)
        self.assertIn('Đã lưu',saved['text'])
        self.assertIn('0123456',saved['text'])
        self.assertIn('/rut',saved['text'])
        self.assertEqual(self.store.db.execute('SELECT count(*) FROM live_payouts').fetchone()[0],0)

    def test_field_prompts_and_validation(self):
        def placeholder(panel, expected):
            markup = panel['reply_markup']
            self.assertIn(expected, markup['input_field_placeholder'])
            self.assertEqual(markup['keyboard'], [['⬅️ Quay lại','❌ Hủy bỏ']])
            self.assertTrue(panel['protect_content'])
        initial = self.tg('/nganhang')
        placeholder(self.tg(code=self.button(initial,'⌨ Nhập tên')), 'MB Bank')
        placeholder(self.tg('UnknownBank'),'MB Bank')
        placeholder(self.tg('  mB    bAnK '),'0123456789')
        for bad in ('000000','12345','1'*21,'001 234','00A123','１２３４５６'):
            placeholder(self.tg(bad),'0123456789')
        name = self.tg('001234')
        self.assertIn('IN HOA, KHÔNG DẤU', name['text'])
        placeholder(name,'NGUYEN VAN AN')
        placeholder(self.tg('⬅️ Quay lại'),'0123456789')
        placeholder(self.tg('0'*19+'1'),'NGUYEN VAN AN')
        for bad in ('Lê 3','A','A'*101,'Lê!','A-B',"O'Neil",'A💳B','   ','A\u200bB','王子'):
            placeholder(self.tg(bad),'NGUYEN VAN AN')
        review = self.tg('  Đặng   Thị\t Mỹ  Linh  ')
        self.assertIn('DANG THI MY LINH',review['text'])
        self.assertIn('0'*19+'1',review['text'])
        self.assertNotIn('DANG THI',str(review['reply_markup']))
        self.assertIn('Đã hủy',self.tg(code=self.button(review,'❌ Hủy bỏ'))['text'])
        self.assertNotIn(3,self.ui.bank_drafts)

    def test_edit_and_old_confirmation(self):
        self.save_bank('/nganhang MB Bank 000123 Nguyễn   Văn An')
        self.assertIn('NGUYEN VAN AN',self.tg('/rut')['text'])
        self.assertIn('Sửa tài khoản',self.tg('/nganhang')['text'])
        self.tg('VCB')
        self.assertIn('Bước 1/3',self.tg('⬅️ Quay lại')['text'])
        self.tg('VCB')
        self.tg('000234')
        self.tg('❌ Hủy bỏ')
        self.assertIn('000123',self.tg('/rut')['text'])
        review = self.tg('/nganhang BIDV 000456 lê văn x')
        old = self.button(review,'✅ Xác nhận lưu')
        panel = self.tg(code=self.button(review,'✏️ Sửa thông tin'))
        self.tg(code=self.button(panel,'👤 Tên chủ tài khoản'))
        corrected = self.tg('trẦn va\u0306n ĐỨC')
        self.assertIn('TRAN VAN DUC',corrected['text'])
        self.assertIn('000456',corrected['text'])
        self.assertIn('hết hiệu lực',self.tg(code=old)['text'])
        self.assertIn('000123',self.tg('/rut',owner=3)['text'])
        self.assertNotIn('Đã lưu',self.tg(code=self.button(corrected,'✅ Xác nhận lưu'))['text'])
        self.save_bank('/nganhang BIDV 000456 trẦn văn ĐỨC')
        self.assertIn('TRAN VAN DUC',self.tg('/rut')['text'])

    def test_withdraw_add_then_change_no_early_hold(self):
        before = self.balance()
        self.assertIn('Thêm tài khoản',self.tg('/rut 1000')['text'])
        self.tg('MB')
        self.tg('00123456')
        review = self.tg('Nguyễn  Văn An')
        panel = self.tg(code=self.button(review,'✅ Xác nhận lưu'))
        self.assertIn('NGUYEN VAN AN',panel['text'])
        self.assertIn('00123456',panel['text'])
        old = panel['reply_markup']['inline_keyboard'][0][0]['callback_data']
        self.tg(code=self.button(panel,'✏️ Sửa tài khoản nhận tiền'))
        self.tg('VCB')
        self.tg('00098765')
        updated = self.tg('đỗ  thanh hà')
        final = self.tg(code=self.button(updated,'✅ Xác nhận lưu'))
        self.assertIn('DO THANH HA',final['text'])
        self.assertIn('00098765',final['text'])
        self.assertIn('hết hạn',self.tg(code=old)['text'])
        self.assertEqual(before,self.balance())
        self.assertEqual(self.store.db.execute('SELECT count(*) FROM live_payouts').fetchone()[0],0)
        confirm = final['reply_markup']['inline_keyboard'][0][0]['callback_data']
        self.tg(code=confirm)
        self.tg(code=confirm)
        self.assertEqual(before-1000,self.balance())
        self.assertEqual(self.store.db.execute('SELECT suffix FROM live_payouts').fetchone()[0],'8765')

    def test_expired_draft_and_invalid_withdrawal(self):
        review = self.tg('/nganhang MB 012345 Hoàng Nam')
        self.ui.bank_drafts[3]['until'] = 0
        self.assertIn('hết hạn', self.tg(code=self.button(review,'✅ Xác nhận lưu'))['text'])
        self.assertIn('Thêm tài khoản', self.tg('/rut xoa')['text'])
        self.tg('MB')
        self.tg('012345')
        review = self.tg('Hoàng Nam')
        saved = self.tg(code=self.button(review,'✅ Xác nhận lưu'))
        self.assertIn('Số tiền chưa hợp lệ',saved['text'])
        self.assertIn('012345',self.tg('/rut')['text'])
        self.assertNotIn(3,self.ui.payout_drafts)

    def test_legacy_name_normalized_only_for_withdrawal(self):
        import os
        nonce = os.urandom(12)
        target = dict(bank='MB',number='000123',holder='Đào  Ngọc Hân')
        with pay.writer(self.path) as db:
            blob = nonce+pay.cipher(self.path,db).encrypt(nonce,json.dumps(target).encode(),b'tg-bank:3')
            db.execute('INSERT INTO live_tg_banks VALUES(3,?)',(blob,))
        panel = self.tg('/rut 1000')
        self.assertIn('DAO NGOC HAN',panel['text'])
        self.tg(code=panel['reply_markup']['inline_keyboard'][0][0]['callback_data'])
        self.assertEqual(self.store.db.execute('SELECT payload FROM live_tg_banks').fetchone()[0],blob)
        self.admin('process')
        with patch.object(qr,'render',return_value='image'):
            self.assertEqual(self.admin('qr')['holder'],'DAO NGOC HAN')

    def request(self):
        self.save_bank('/nganhang MB 00123456789 TEST NAME')
        panel=self.tg('/rut 1000')
        code=panel['reply_markup']['inline_keyboard'][0][0]['callback_data']
        self.tg(code=code)
        return code

    def balance(self):
        return settlement.wallet(self.store.db,3)['available_vnd']

    def admin(self,action,number=1,actor=42,note='',checked=True):
        return pay.admin(self.console,actor,number,action,note,checked)

    def test_hold_once_cancel_and_decline(self):
        code=self.request()
        self.assertEqual(self.balance(),6056)
        self.tg(code=code)
        self.tg(code='rut:cancel:1',owner=4)
        self.assertEqual(self.balance(),6056)
        self.tg(code='rut:cancel:1')
        self.assertEqual(self.balance(),7056)
        self.request()
        self.admin('process',2)
        self.tg(code='rut:cancel:2')
        self.assertEqual(self.balance(),6056)
        with self.assertRaises(InputError):
            self.admin('decline',2,43,'reason')
        self.admin('decline',2,note='Sai thông tin')
        self.assertEqual(self.balance(),7056)
        with self.assertRaises(InputError):
            self.admin('decline',2,note='retry')

    def test_cash_history_and_refunds(self):
        from cashback import android_wallet
        def read(group='cash', owner=3, cursor=None):
            return android_wallet.cash_history(self.store.db, owner, group, cursor)
        self.request()
        self.assertEqual([r['delta_vnd'] for r in read('out')['items']], [-1000])
        self.tg(code='rut:cancel:1')
        self.request()
        self.admin('decline',2,note='Sai thông tin')
        rows = read()['items']
        self.assertEqual(sorted(r['delta_vnd'] for r in rows), [-1000,-1000,1000,1000,7056])
        self.assertEqual(sum(r['delta_vnd'] for r in rows), self.balance())
        self.assertEqual(len(read('in')['items']), 3)
        self.assertEqual(read(owner=4)['items'], [])
        with patch.object(android_wallet, 'PAGE_SIZE', 2):
            first = read()
            second = read(cursor=first['next_cursor'])
            last = read(cursor=second['next_cursor'])
            self.assertEqual(first['items'] + second['items'] + last['items'], rows)
            self.assertIsNone(last['next_cursor'])

    def test_pay(self):
        self.request()
        with self.assertRaises(PermissionError):
            self.admin('process',actor=4)
        self.admin('process')
        with self.assertRaises(InputError):
            self.admin('paid',note='REF001')
        self.save_bank('/nganhang BIDV 000999888 EXAMPLE NAME')
        with patch.object(qr,'render',return_value='image') as render:
            self.assertEqual(self.admin('qr')['number'],'00123456789')
            self.assertIn('970422',render.call_args.args[0])
        with self.assertRaises(InputError):
            self.admin('paid',note='REF001',checked=False)
        with patch.object(qr,'render',return_value='image'):
            self.admin('start')
        self.admin('paid',note='REF001')
        from cashback import android_wallet
        history = android_wallet.cash_history(self.store.db,3,'cash',None)['items']
        self.assertEqual(sorted(r['delta_vnd'] for r in history), [-1000,7056])
        self.assertEqual(self.balance(),6056)
        snap=self.console.snapshot(42)
        self.assertEqual(snap['audit']['available'],6056)
        self.assertNotIn('00123456789',json.dumps(snap))
        with self.assertRaises(InputError):
            self.admin('decline',note='again')
        self.request()
        self.admin('process',2)
        with patch.object(qr,'render',return_value='image'):
            self.admin('qr',2)
        with patch.object(qr,'render',return_value='image'):
            self.admin('start',2)
        with self.assertRaises(InputError):
            self.admin('paid',2,note='ref001')
        self.assertEqual(self.balance(),5056)

    def test_android(self):
        token,_=self.pairs.claim(3,self.pairs.issue('user')['code'])
        self.pairs.decide(3,token,True)
        info=pay.customer(self.links,'user')
        scope=info['account_scope']
        row=recipient.access(self.links,'user',dict(account_scope=scope,revision='0',
            recipient=dict(number='00123456789',holder='TEST NAME',bank='MB Bank')))
        body=dict(action='withdraw',key='a'*32,account_scope=scope,revision=row['revision'],amount=1000)
        for change in [dict(amount=7057),dict(amount=-1),dict(revision='old'),dict(account_scope='wrong')]:
            with self.assertRaises(ApiError):
                pay.customer(self.links,'user',dict(body,**change))
        for _ in range(2):
            out=pay.customer(self.links,'user',body)
            self.assertEqual(out['funds']['available_vnd'],6056)
            self.assertNotIn('00123456789',str(out))
            # The app finds a request whose answer was lost by this name. WithdrawOnceTest has the same value.
            from cashback.pairing import digest
            self.assertEqual([r['request'] for r in out['withdrawals']],[digest(scope+':'+'a'*32)])
            self.assertEqual(digest('a'*64+':'+'b'*32),
                             'a146aaa4616bb2f620786d235d3271093e4dc00352f02dba315eccec7f05ef83')
        with self.assertRaises(ApiError):
            pay.customer(self.links,'user',dict(body,key='b'*32,amount=6057))
        self.assertEqual(self.links.wallet('user','all',None)['settlement']['available_vnd'],6056)
        pay.customer(self.links,'user',dict(action='cancel',account_scope=scope,id=1))
        self.assertEqual(self.balance(),7056)
        for result in [self.links.page('user'),self.links.orders('user')]:
            self.assertEqual([r['transition'] for r in result['payout_updates']],['cancelled','pending'])
            self.assertEqual([e['state'] for e in result['payout_updates'][0]['events']],['pending','cancelled'])
        shown=pay.customer(self.links,'user')['withdrawals'][0]
        self.assertEqual(shown['state'],'cancelled')
        self.assertEqual([e['state'] for e in shown['events']],['pending','cancelled'])
        self.assertEqual((shown['events'][0]['happened'],shown['events'][1]['happened']),
                         (shown['created'],shown['updated']))
        self.assertTrue(all(e.keys()=={'state','happened'} for e in shown['events']))

    def test_multiple_holds_and_declined_notice(self):
        from cashback import usb_push, payout_telegram
        token,_=self.pairs.claim(3,self.pairs.issue('user')['code'])
        self.pairs.decide(3,token,True)
        scope=pay.customer(self.links,'user')['account_scope']
        row=recipient.access(self.links,'user',dict(account_scope=scope,revision='0',
            recipient=dict(number='00123456789',holder='TEST NAME',bank='MB Bank')))
        def withdraw(key,amount):
            return pay.customer(self.links,'user',dict(action='withdraw',key=key*32,
                account_scope=scope,revision=row['revision'],amount=amount))['funds']
        withdraw('a',6056)
        self.admin('process')
        with self.store.db as db:
            db.execute('CREATE UNIQUE INDEX one_open_payout ON live_payouts(owner)')
            db.execute('INSERT OR IGNORE INTO live_order_subscribers VALUES(3)')
        self.assertEqual(withdraw('b',999)['available_vnd'],1)
        self.assertEqual(withdraw('b',999)['available_vnd'],1)
        self.assertEqual(withdraw('c',1)['reserved_vnd'],7056)
        with self.assertRaises(ApiError):
            withdraw('d',1)
        with self.assertRaises(ApiError):
            withdraw('e',0)
        cursor=usb_push.snapshot(self.links,'user',{'scope':scope})['cursor']
        self.admin('decline',2,note='Sai tên người nhận')
        self.assertEqual(self.balance(),999)
        notice=self.links.page('user')['payout_updates'][0]
        self.assertEqual((notice['transition'],notice['reason']),('declined','Sai tên người nhận'))
        events=usb_push.snapshot(self.links,'user',{'scope':scope,'after':cursor})['events']
        self.assertEqual(events,[dict(group='payout',kind='declined',id=notice['event'])])
        self.assertTrue(payout_telegram.deliver(self.store.db,self.api))
        self.assertIn('Sai tên người nhận',self.api.call.call_args.args[1]['text'])
        self.assertFalse(payout_telegram.deliver(self.store.db,self.api))

    def test_concurrent(self):
        def attempt(i):
            try:
                with pay.writer(self.path) as db:
                    pay.reserve(db,self.path,3,str(i),5000,dict(bank='MB',number='00123456789',holder='TEST NAME'),100)
                return True
            except ApiError:
                return False
        with ThreadPoolExecutor(2) as pool:
            self.assertEqual(sum(pool.map(attempt,range(2))),1)
        self.assertEqual(self.balance(),2056)

    def test_hold_restore_without_payout(self):
        from cashback import android_wallet
        self.order['status_code']='cancelled'
        list(self.store.sync_pages())
        rows=android_wallet.cash_history(self.store.db,3,'out',None)['items']
        self.assertEqual([(r['kind'],r['delta_vnd']) for r in rows],[('hold',-7056)])
        self.order['status_code']='completed'
        list(self.store.sync_pages())
        rows=android_wallet.cash_history(self.store.db,3,'cash',None)['items']
        self.assertEqual([r['kind'] for r in rows],['restore','hold','credit'])
        self.assertEqual(sum(r['delta_vnd'] for r in rows),self.balance())

    def test_reversal(self):
        self.request()
        self.admin('process')
        self.order['status_code']='cancelled'
        list(self.store.sync_pages())
        self.assertEqual(self.balance(),0)
        with self.assertRaises(InputError):
            self.admin('qr')
        self.admin('decline',note='reversed')
        self.assertEqual(self.balance(),0)

    def test_event_log_and_stale_admin(self):
        from cashback import payout_telegram
        with self.store.db:
            self.store.db.execute('INSERT INTO live_order_subscribers VALUES(3)')
        self.request()
        self.admin('process')
        with self.assertRaises(InputError):
            pay.admin(self.console,42,1,'decline','invalid',True,expected=('pending',False))
        self.admin('decline',note='Không khớp')
        self.assertEqual([r[0] for r in self.store.db.execute('SELECT state FROM live_payout_events ORDER BY id')],
                         ['pending','processing','declined'])
        self.assertTrue(payout_telegram.deliver(self.store.db,self.api))
        self.assertFalse(payout_telegram.deliver(self.store.db,self.api))
        self.assertIn('hoàn ví', self.api.call.call_args.args[1]['text'])

    def test_paid_receipt_and_deficit_after_reversal(self):
        self.request()
        self.admin('process')
        with patch.object(qr,'render',return_value='fixture'):
            self.admin('qr')
            self.admin('start')
        self.admin('uncertain')
        self.admin('paid',note='ref-1234')
        receipt=pay.inbox(self.store.db,3)[0]
        self.assertEqual((receipt['reference'],receipt['state']),('REF-1234','paid'))
        snap=self.console.snapshot(42)
        self.assertTrue(snap['audit']['reconciled'])
        self.assertEqual((snap['audit']['reserved'],snap['audit']['paid']),(0,1000))
        self.assertEqual([e['state'] for e in snap['payouts'][0]['events']],
                         ['pending','processing','transferring','uncertain','paid'])
        self.order['status_code']='cancelled'
        list(self.store.sync_pages())
        snap=self.console.snapshot(42)
        self.assertFalse(snap['audit']['reconciled'])
        self.assertEqual(snap['audit']['deficit'],1000)
        issues=[u for u in snap['users'] if u['deficit']]
        self.assertEqual([u['user'] for u in issues],[self.console.alias(3)])
        self.assertEqual(settlement.wallet(self.store.db,3)['deficit_vnd'],1000)

    def test_live_inbox_scoped_and_masked(self):
        self.request()
        self.admin('process')
        self.admin('decline',note='Không khớp')
        self.assertEqual(pay.inbox(self.store.db,4),[])
        rows=pay.inbox(self.store.db,3)
        self.assertEqual([r['transition'] for r in rows],['declined','processing','pending'])
        self.assertTrue(all(r['state']=='declined' and r['id']==1 for r in rows))
        self.assertFalse({'owner','destination','handler','request'} & rows[0].keys())
        self.assertNotIn('events',rows[0])
        for r in pay.inbox(self.store.db,3,steps=True):
            self.assertEqual([e['state'] for e in r['events']],['pending','processing','declined'])
            self.assertTrue(all(e.keys()=={'state','happened'} for e in r['events']))
        self.assertNotIn('00123456789', json.dumps(rows))

    def test_racing_admins_and_lock_before_transfer(self):
        from cashback import accounts
        self.request()
        def attempt(actor):
            try:
                self.admin('process',actor=actor)
                return actor
            except InputError:
                return None
        with ThreadPoolExecutor(2) as pool:
            winners=[x for x in pool.map(attempt,[42,43]) if x]
        self.assertEqual(len(winners),1)
        actor=winners[0]
        with patch.object(qr,'render',return_value='fixture'):
            self.admin('qr',actor=actor)
        accounts.change(self.console,42,self.console.alias(3),0,'locked',True,'Kiểm tra')
        with self.assertRaises(InputError):
            self.admin('start',actor=actor)
        self.assertEqual(self.balance(),6056)

    def test_start_retry_and_lost_response(self):
        self.request()
        self.admin('process')
        with patch.object(qr,'render',return_value='fixture'):
            self.admin('qr')
            with patch.object(qr,'render',side_effect=OSError):
                with self.assertRaises(InputError):
                    self.admin('start')
            def start(_):
                try:
                    return 'png' in pay.admin(self.console,42,1,'start',checked=True,
                                              expected=('processing',True))
                except InputError:
                    return False
            with ThreadPoolExecutor(2) as pool:
                self.assertEqual(sum(pool.map(start,range(2))),1)
        self.assertEqual(pay.queue_status(self.store.db),dict(version=3,pending=[],cases=0))
        self.assertEqual(self.balance(),6056)
        self.tg(code='rut:cancel:1')
        self.assertEqual(self.balance(),6056)
        with self.assertRaises(InputError):
            pay.admin(self.console,42,1,'decline','wrong state',True,expected=('processing',True))
        self.assertEqual(self.console.snapshot(42)['payouts'][0]['state'],'transferring')

    def test_transfer_restart_uncertain_and_verified_failure(self):
        self.request()
        self.admin('process')
        with self.assertRaises(InputError):
            self.admin('qr', actor=43)
        with patch.object(qr,'render',return_value='fixture'):
            self.assertNotIn('png',self.admin('qr'))
            with self.assertRaises(InputError):
                self.admin('start',checked=False)
            self.assertEqual(self.admin('start')['png'],'fixture')
        for state in ('transferring','uncertain'):
            reopened = Console(self.path,{42,43},8000).snapshot(42)
            self.assertEqual(reopened['payouts'][0]['state'],state)
            self.assertEqual(reopened['audit']['available'],6056)
            for action in ('qr','start','decline'):
                with self.assertRaises(InputError):
                    self.admin(action,note='refuse')
            with self.assertRaises(InputError):
                self.admin('failed',note='no debit',checked=False)
            if state=='transferring':
                with self.assertRaises(InputError):
                    self.admin('failed',note='no debit')
                self.admin('uncertain')
        self.admin('failed',note='Đã xác minh chưa trừ tiền')
        self.assertEqual(self.balance(),7056)
        with self.assertRaises(InputError):
            self.admin('failed',note='no debit')

    def test_legacy_backup_migration_and_rollback(self):
        legacy = pay.SCHEMA.replace(",'transferring','uncertain'","")
        with self.store.db as db:
            db.execute(legacy)
            db.execute("CREATE TABLE live_payout_events(id INTEGER PRIMARY KEY,payout INTEGER REFERENCES live_payouts(id), state TEXT,happened INTEGER,actor INTEGER,UNIQUE(payout,state))")
            db.execute("INSERT INTO live_payouts VALUES(1,3,'old',1000,'MB','6789',X'12','processing',1,2,42,2,NULL,NULL)")
            db.execute("INSERT INTO live_payout_events VALUES(1,1,'processing',2,42)")
        with patch.object(pay,'install_guards',side_effect=sqlite3.DatabaseError):
            with self.assertRaises(sqlite3.DatabaseError), pay.writer(self.path):
                pass
        self.assertEqual(db.execute("SELECT state FROM live_payouts").fetchone()[0],'processing')
        for _ in range(2):
            with pay.writer(self.path) as fresh:
                self.assertEqual(tuple(fresh.execute("SELECT id,state,destination FROM live_payouts").fetchone()),
                                 (1,'uncertain',bytes([18])))
                self.assertEqual(fresh.execute("SELECT count(*) FROM live_payout_events").fetchone()[0],2)
                self.assertFalse(fresh.execute('PRAGMA foreign_key_check').fetchall())
        from contextlib import closing
        with closing(sqlite3.connect(next(self.path.parent.glob('*.pre035-*.sqlite3')))) as backup:
            self.assertEqual(backup.execute("SELECT state FROM live_payouts").fetchone()[0],'processing')

    def test_payload(self):
        raw=qr.payload('MB','00123456789',1000,'HOANPHI L1')
        self.assertTrue(raw.startswith('00020101021238'))
        self.assertIn('540410005802VN',raw)
        self.assertIn('0208QRIBFTTA5303704',raw)
        self.assertIn('011100123456789',raw)
        crc=65535
        for b in raw[:-4].encode():
            crc ^= b<<8
            for _ in range(8):
                crc=((crc<<1)^(0x1021 if crc&0x8000 else 0))&65535
        self.assertEqual(raw[-4:],f'{crc:04X}')

