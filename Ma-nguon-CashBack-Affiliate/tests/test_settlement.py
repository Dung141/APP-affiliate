import sqlite3
import tempfile
from pathlib import Path
import unittest
from unittest.mock import Mock, patch

from cashback import live_notices, order_inbox, settlement, wallet_ledger
from cashback.core import InputError
from cashback.live import LiveUI
from cashback.live_store import LiveStore
from cashback.telegram_api import TelegramError

COMMAND = '/settle KY01 GD001 27000 3000\n101 10000\n102 20000'


class SettlementTests(unittest.TestCase):
    def setUp(self):
        provider = Mock(aff_id='123')
        provider.create_link.side_effect = lambda url, tag: ('https://s.shopee.vn/'+tag, '12')
        self.store = LiveStore(':memory:', provider, 8000, '1')
        self.addCleanup(self.store.close)
        self.db = self.store.db
        self.ui = LiveUI(self.store, {42,43})
        self.service = self.ui.settlements
        self.rows = []
        for owner in (42,43,3,4):
            self.store.register(owner)
        for i, owner in enumerate((3,4),1):
            self.store.create_link(owner, 'https://shopee.vn/product/123/456', 'test'+str(i))
            tag = self.db.execute('SELECT tag FROM live_links WHERE owner=?', (owner,)).fetchone()[0]
            self.rows.append(dict(checkout_id=str(100+i), utm_content=tag, status_code='completed',
                                  commission_status='approved', affiliate_net_commission=str(i*10000),
                                  complete_time=1767225600))
        provider.pages.return_value = [self.rows]
        # Existing manual receipts predate automatic credit.
        with patch('cashback.settlement.credit_approved'):
            list(self.store.sync_pages())

    def funds(self, owner=3):
        return settlement.wallet(self.db, owner)['available_vnd']

    def confirm(self):
        token = self.service.preview(42, COMMAND).token
        self.assertEqual(self.service.finish(42, token, True), 'KY01')
        return token

    def test_auto_credit_existing_and_reversal(self):
        for row in self.rows:
            row['commission_status'] = 'Chờ trả hoa hồng'
        for _ in range(2):
            list(self.store.sync_pages())
        self.assertEqual((self.funds(), self.funds(4)), (7056, 14112))
        self.assertEqual(self.db.execute('SELECT count(received) FROM live_settlements').fetchone()[0], 0)
        self.assertEqual(self.journal('101'), [('credit', 7056, 'approved', None)])
        with self.assertRaises(InputError):
            self.confirm()
        self.rows[0]['commission_status'] = 'Không hợp lệ'
        list(self.store.sync_pages())
        self.assertEqual(self.funds(), 0)
        self.rows[0]['commission_status'] = 'Đã trả hoa hồng'
        list(self.store.sync_pages())
        self.assertEqual(self.funds(), 7056)
        self.assertEqual([e[0] for e in self.journal('101')], ['credit', 'hold', 'restore'])
        self.assertTrue(self.audit().balanced)

    def test_estimates_do_not_create_credits(self):
        for row in self.rows:
            row['estimated_total_commission'] = row.pop('affiliate_net_commission')
        list(self.store.sync_pages())
        self.assertEqual((self.funds(), self.funds(4)), (0, 0))

    def test_auto_skip_unconfirmed_and_rollback(self):
        self.rows[0]['commission_status'] = 'Chưa chốt'
        self.rows[1]['status_code'] = 'pending'
        list(self.store.sync_pages())
        self.assertEqual((self.funds(), self.funds(4)), (0, 0))
        self.rows[0]['commission_status'] = 'Hợp lệ'
        self.rows[1]['status_code'] = 'completed'
        self.db.executescript("""CREATE TRIGGER fail_auto BEFORE INSERT ON live_credits
                             WHEN NEW.checkout='102' BEGIN SELECT RAISE(ABORT,'fail'); END;""")
        with self.assertRaises(sqlite3.IntegrityError):
            list(self.store.sync_pages())
        self.assertEqual(self.journal('101'), [])
        self.assertFalse(self.db.execute('SELECT 1 FROM live_settlements').fetchone())

    def test_private_admin_button(self):
        api = Mock()
        self.ui.dispatch(api, {'update_id':1,'message':{'from':{'id':42},
                          'chat':{'type':'private','id':42},'text':COMMAND}})
        response = api.call.call_args.args[1]
        self.assertIn('21.168', response['text'])
        self.assertNotIn('GD001', response['text'])
        data = response['reply_markup']['inline_keyboard'][0][0]['callback_data']
        for actor, kind in [(42,'group'),(3,'private'),(43,'private'),(42,'private')]:
            self.assertEqual(self.funds(),0)
            self.ui.dispatch(api, {'update_id':2,'callback_query':{'id':'abc','from':{'id':actor},
                    'message':{'message_id':77,'chat':{'type':kind,'id':actor}},'data':data}})
        self.assertEqual(self.funds(),7056)
        self.assertIn('KY01', self.ui.reply(42,'/settle history',3))
        self.assertNotIn('KY01', self.ui.reply(3,'/settle history',4))
        self.assertIn('7.056', self.ui.reply(42,'/settle view ky01',5))
        self.assertIn('Khả dụng trong Ví · 7.056', self.ui.reply(3,'/balance',6))
        self.assertNotIn('14.112', self.ui.reply(3,'/orders',7))

    def test_cancel_expiry_and_actor(self):
        with self.assertRaises(InputError):
            self.service.preview(3, COMMAND)
        token = self.service.preview(42, COMMAND).token
        self.assertIsNone(self.service.finish(42, token, False))
        with self.assertRaises(InputError):
            self.service.finish(42, token, True)
        new = self.service.preview(42, COMMAND).token
        with patch('cashback.settlement.time.monotonic',return_value=10**16), self.assertRaises(InputError):
            self.service.finish(42, new, True)
        self.assertEqual(self.funds(),0)

    def test_replay_and_overlapping_admins(self):
        second = self.service.preview(43, COMMAND.replace('KY01 GD001','K2 ABC')).token
        token = self.confirm()
        with self.assertRaises(InputError):
            self.service.finish(43, second, True)
        fresh = settlement.Settlements(self.store, {42})
        self.assertEqual(fresh.finish(42,token,True), 'KY01')
        for key in ('ky01 NEW','NEW gd001','NEW NEW'):
            with self.assertRaises(InputError):
                fresh.preview(42, COMMAND.replace('KY01 GD001',key))
        self.assertEqual((self.funds(),self.funds(4),self.funds(42)),(7056,14112,0))
        self.assertEqual(self.db.execute("SELECT count(*) FROM live_order_events WHERE kind='settled'").fetchone()[0],2)
        self.assertTrue(order_inbox.recent(self.db,3)[0]['settled'])

    def test_reject_invalid_reports(self):
        for fragment, bad in [('101','102'),('102','999'),('27000','27.000'),('3000\n','3001\n'),
                              ('27000 3000','10000 20000'),('10000\n102 20000','20000\n102 10000')]:
            with self.subTest(bad=bad), self.assertRaises(InputError):
                self.service.preview(42,COMMAND.replace(fragment,bad))
        for field, bad in [('commission_status',''),('commission_status','pending'),('status','paid'),
                           ('status','cancelled'),('disputed',1),('share',500)]:
            with self.subTest(bad=bad), self.assertRaises(InputError), self.db:
                self.db.execute("UPDATE live_orders SET "+field+"=? WHERE checkout='102'", (bad,))
                self.service.preview(42, COMMAND)
        self.assertEqual(self.funds(),0)

    def test_running_or_failed_sync_blocks_confirmation(self):
        token = self.service.preview(42,COMMAND).token
        api = Mock()
        self.ui.job = iter([])
        self.ui.admin_callback(api, {'id':'x','from':{'id':42}, 'message':{'message_id':88,
                'chat':{'type':'private','id':42}},'data':f'settle:{token}:confirm'})
        self.assertEqual(self.funds(),0)
        self.ui.job = None
        with self.db:
            self.db.execute("UPDATE live_health SET failures=1 WHERE channel='sync'")
        with self.assertRaises(InputError):
            self.service.finish(42, token, True)
        self.assertEqual(self.funds(),0)

    @patch('cashback.settlement.credit_approved', lambda *args: 0)
    def test_revalidate_and_rollback(self):
        token = self.service.preview(42,COMMAND).token
        self.rows[1]['affiliate_net_commission']='11000'
        list(self.store.sync_pages())
        with self.assertRaises(InputError):
            self.service.finish(42,token,True)
        self.rows[1]['affiliate_net_commission']='20000'
        list(self.store.sync_pages())
        self.db.executescript("""CREATE TRIGGER fail BEFORE INSERT ON live_credits
                             WHEN NEW.checkout='102' BEGIN SELECT RAISE(ABORT,'fail'); END;""")
        with self.assertRaises(sqlite3.IntegrityError):
            self.confirm()
        self.assertEqual(self.funds(),0)
        self.assertFalse(self.db.execute('SELECT 1 FROM live_settlements').fetchone())
        self.assertFalse(self.db.execute("SELECT 1 FROM live_order_events WHERE kind='settled'").fetchone())

    def test_slip_credits_and_correction(self):
        from cashback.order_slip import read_page
        self.confirm()
        self.assertEqual(read_page(self.db,3).total('paid'),'7.056 đ')
        self.rows[0]['affiliate_net_commission']='12000'
        list(self.store.sync_pages())
        page=read_page(self.db,3)
        self.assertEqual(page.count('hold'),1)
        self.assertEqual(page.total('paid'),'0 đ')
        self.assertEqual(page.total('wait'),'0 đ')

    def test_correction_hold_and_restoration(self):
        self.confirm()
        for field, bad in [('status_code','cancelled'),('affiliate_net_commission','12000'),
                           ('commission_status','unknown'),('utm_content','unknown')]:
            original = self.rows[0][field]
            self.rows[0][field] = bad
            list(self.store.sync_pages())
            self.assertEqual(settlement.wallet(self.db,3),dict(available_orders=0,available_vnd=0,review_orders=1))
            self.assertIn('KY01 · 101', self.ui.reply(42, '/settle review', 9))
            self.assertEqual(self.funds(4),14112)
            self.rows[0][field] = original
            list(self.store.sync_pages())
            self.assertEqual(self.funds(),7056)

    def journal(self, checkout='101'):
        return [tuple(r) for r in self.db.execute(
            'SELECT kind,amount,reason,actor FROM live_ledger WHERE checkout=? ORDER BY id', (checkout,))]

    def audit(self, owner=None):
        return wallet_ledger.audit(self.db, settlement.entries(self.db,owner),owner)

    def test_journal_records_each_change_only_once(self):
        self.assertEqual(self.journal(),[])
        self.confirm()
        self.assertEqual(self.journal(),[('credit',7056,'confirmed',42)])
        for field, change, expected in [('status_code','cancelled','cancelled'),
                ('affiliate_net_commission','9000','amount'),('commission_status','pending','approval'),
                ('utm_content','lost','dispute')]:
            original = self.rows[0][field]
            old = len(self.journal())
            self.rows[0][field] = change
            for _ in range(2):
                list(self.store.sync_pages())
            self.assertEqual(len(self.journal()),old+1)
            self.assertEqual(self.journal()[-1],('hold',7056,expected,None))
            report = self.audit()
            self.assertTrue(report.balanced)
            self.assertEqual((report.credited,report.held,report.available,report.wallet),(21168,7056,14112,14112))
            self.assertIn('Chưa đủ điều kiện',self.ui.reply(42,'/ledger check 3 1',11))
            self.rows[0][field] = original
            for _ in range(2):
                list(self.store.sync_pages())
            self.assertEqual(self.journal()[-1],('restore',7056,'matched',None))
            self.assertEqual(len(self.journal()),old+2)
            self.assertTrue(self.audit().balanced)
        self.assertEqual(self.audit(3).available,7056)
        self.assertEqual(self.audit(4).available,14112)
        self.assertEqual(len(self.journal('102')),1)

    def test_admin_journal_private_scoped_and_read_only(self):
        self.confirm()
        api = Mock()
        self.ui.dispatch(api,{'update_id':1,'message':{'from':{'id':42},
                         'chat':{'id':42,'type':'group'},'text':'/ledger history'}})
        api.call.assert_not_called()
        self.assertNotIn('KY01',self.ui.reply(3,'/ledger history',2))
        self.assertNotIn('7.056',self.ui.reply(3,'/ledger user 3',3))
        self.assertIn('21.168',self.ui.reply(42,'📒 Sổ giao dịch',4))
        self.assertIn('27.000',self.ui.reply(42,'/ledger',4))
        for text in ('/ledger history','/ledger batch ky01','/ledger order 101','/ledger user 3'):
            view = self.ui.reply(42,text,5)
            self.assertIn('KY01',view)
            self.assertNotIn('GD001',view)
            self.assertIn('Admin 42',view)
            if text.endswith(('101',' 3')):
                self.assertNotIn('14.112',view)
        self.assertIn('Dự kiến còn 56 đ',self.ui.reply(42,'/ledger check 3 7000',6))
        self.assertIn('Vượt số dư 1 đ',self.ui.reply(42,'/ledger check 3 7057',7))
        self.ui.job = iter([])
        self.assertIn('Chưa đủ điều kiện',self.ui.reply(42,'/ledger check 3 7000',8))
        self.ui.job = None
        with self.db:
            self.db.execute("UPDATE live_health SET failures=1 WHERE channel='sync'")
        self.assertIn('Chưa đủ điều kiện',self.ui.reply(42,'/ledger check 3 7000',9))
        self.assertEqual((self.funds(),len(self.journal())),(7056,1))
        for text in ('/ledger user 0','/ledger order -1','/ledger check 3 1.000','/ledger check 3 0',
                     '/ledger user 9999999999999999999','/ledger history 0','/ledger batch x!'):
            self.assertNotIn('KY01',self.ui.reply(42,text,10))

    def test_journal_navigation_rechecks_admin_and_held_orders(self):
        self.confirm()
        api = Mock()
        self.ui.dispatch(api,{'update_id':90,'message':{'from':{'id':42},
                         'chat':{'id':42,'type':'private'},'text':'📒 Sổ giao dịch'}})

        def take(label):
            payload = api.call.call_args.args[1]
            return next(button['callback_data'] for row in payload['reply_markup']['inline_keyboard']
                        for button in row if button['text'] == label)

        def press(data, uid=42, kind='private'):
            api.reset_mock()
            self.ui.dispatch(api, {'update_id':91,'callback_query':{'id':'button','from':{'id':uid},
                    'message':{'message_id':77,'chat':{'type':kind,'id':uid}},'data':data}})
            return api.call.call_args.args

        held = take('Đang giữ')
        self.assertIn('KY01',press(take('Lịch sử'))[1]['text'])
        customer = take('Ví khách 3')
        for uid, kind in [(3,'private'),(42,'group')]:
            self.assertEqual(press(customer,uid,kind)[0],'answerCallbackQuery')
            self.assertEqual(api.call.call_count,1)
        self.assertNotIn('KY01',press('ledger:user:3:1:confirm')[1].get('text',''))
        self.assertIn('7.056',press(customer)[1]['text'])
        self.assertNotIn('14.112',press(customer)[1]['text'])
        self.rows[0]['status_code'] = 'cancelled'
        list(self.store.sync_pages())
        self.assertIn('Đơn bị hủy',press(held)[1]['text'])
        self.assertIn('21.168',press(take('Tổng quan'))[1]['text'])
        self.rows[0]['status_code'] = 'completed'
        list(self.store.sync_pages())
        self.assertIn('Chưa có giao dịch',press(held)[1]['text'])

    def test_ledger_immutable_and_guarded(self):
        self.confirm()
        for sql in ("UPDATE live_ledger SET amount=1", "DELETE FROM live_ledger",
                    "INSERT OR REPLACE INTO live_ledger SELECT * FROM live_ledger",
                    """INSERT INTO live_ledger(checkout,batch,owner,kind,amount,reason,happened)
                       VALUES('101','KY01',4,'hold',7056,'amount',1)""",
                    """INSERT INTO live_ledger(checkout,batch,owner,kind,amount,reason,happened)
                       VALUES('101','KY01',3,'restore',7056,'matched',1)"""):
            with self.assertRaises(sqlite3.IntegrityError), self.db:
                self.db.execute(sql)
        self.assertTrue(self.audit().balanced)

    def test_ledger_detects_equal_total_wrong_orders_and_prevents_new_credit(self):
        self.confirm()
        self.db.executescript("""DROP TRIGGER ledger_no_update;
            UPDATE live_ledger SET amount=amount+CASE owner WHEN 3 THEN 1 ELSE -1 END;""")
        audit = self.audit()
        self.assertEqual(audit.wallet,audit.available)
        self.assertFalse(audit.balanced)
        self.assertEqual(audit.issues,{'101','102'})
        self.assertIn('Lệch dữ liệu',self.ui.reply(42,'/ledger',8))
        self.assertNotIn('Đủ số dư.',self.ui.reply(42,'/ledger check 3 100',9))
        self.rows.append(dict(self.rows[0],checkout_id='103'))
        with self.assertRaisesRegex(InputError, 'Sổ ví'):
            list(self.store.sync_pages())
        self.assertFalse(self.db.execute("SELECT 1 FROM live_orders WHERE checkout='103'").fetchone())
        self.assertEqual(self.journal('103'),[])

    def test_atomic_journal_failure(self):
        self.db.executescript("""CREATE TRIGGER fail_journal BEFORE INSERT ON live_ledger
                    WHEN NEW.checkout='102' BEGIN SELECT RAISE(ABORT,'fail'); END;""")
        with self.assertRaises(sqlite3.IntegrityError):
            self.confirm()
        self.assertFalse(self.db.execute('SELECT 1 FROM live_settlements').fetchone())
        self.assertEqual(self.journal(),[])
        self.db.execute('DROP TRIGGER fail_journal')
        self.confirm()
        self.db.executescript("""CREATE TRIGGER fail_hold BEFORE INSERT ON live_ledger
                    WHEN NEW.kind='hold' BEGIN SELECT RAISE(ABORT,'fail hold'); END;""")
        self.rows[0]['status_code'] = 'cancelled'
        with self.assertRaises(sqlite3.IntegrityError):
            list(self.store.sync_pages())
        self.assertTrue(self.audit().balanced)
        self.assertEqual(self.funds(),7056)

    def test_old_receipts_migrate_once_and_respect_existing_disputes(self):
        self.confirm()
        self.rows[0]['status_code'] = 'cancelled'
        list(self.store.sync_pages())
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/'legacy.sqlite3'
            copy = sqlite3.connect(path)
            self.db.backup(copy)
            copy.executescript("""DROP TRIGGER ledger_on_credit; DROP TABLE live_ledger;
                                DELETE FROM runtime WHERE key='journal_v1';""")
            copy.close()
            for _ in range(2):
                store = LiveStore(path, self.store.provider,8000,'1')
                try:
                    db = store.db
                    self.assertEqual([r[0] for r in db.execute('SELECT reason FROM live_ledger ORDER BY id')],
                                     ['opening','opening','cancelled'])
                    self.assertEqual(db.execute("SELECT count(*) FROM live_order_events WHERE kind='settled'").fetchone()[0],2)
                    self.assertEqual(settlement.wallet(db,3)['available_vnd'],0)
                    self.assertEqual(settlement.wallet(db,4)['available_vnd'],14112)
                    self.assertTrue(wallet_ledger.audit(db,settlement.entries(db)).balanced)
                finally:
                    store.close()

    def test_notice_opt_in_retry(self):
        live_notices.preference(self.db,3,'/notify on')
        self.confirm()
        api = Mock()
        api.call.side_effect = [TelegramError(500),None]
        self.assertTrue(live_notices.deliver_one(self.db,api))
        self.assertFalse(live_notices.deliver_one(self.db,api))
        self.db.execute('UPDATE live_settlement_notices SET due=0')
        self.assertTrue(live_notices.deliver_one(self.db,api))
        self.assertFalse(live_notices.deliver_one(self.db,api))
        args = api.call.call_args.args[1]
        self.assertEqual(args['chat_id'],3)
        self.assertIn('7.056',args['text'])
        self.assertNotIn('14.112',args['text'])
