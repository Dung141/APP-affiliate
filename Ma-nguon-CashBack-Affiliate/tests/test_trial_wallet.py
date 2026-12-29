import sqlite3
import tempfile
import unittest
from contextlib import closing
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import Mock, patch
from io import BytesIO

from cashback import trial_qr
from cashback.telegram_api import Telegram, TelegramError

from cashback.core import InputError
from cashback.live import LiveUI
from cashback.live_store import LiveStore
from cashback.pairing import PairStore
from cashback.trial_wallet import TrialWallet, TrialUnavailable, StaleTrial


class TrialTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)/'source.sqlite3'
        self.pairs = PairStore(self.path, 'bot','aff')
        self.admins = {42}
        self.wallet = TrialWallet(self.pairs,self.admins)

    def test_reopening_reset_and_conflicting_updates(self):
        with ThreadPoolExecutor(max_workers=4) as pool:
            states = list(pool.map(self.wallet.access,[42]*4))
        self.assertTrue(all(s == states[0] for s in states))
        revision = states[0]['revision']
        def add(_):
            try:
                self.wallet.access(42,action='add',amount=500000,revision=revision)
                return True
            except StaleTrial:
                return False
        with ThreadPoolExecutor(max_workers=4) as pool:
            self.assertEqual(sum(pool.map(add,range(4))),1)
        reopened = TrialWallet(self.pairs,self.admins)
        state = reopened.access(42)
        self.assertEqual(state['balance_vnd'],1500000)
        result = reopened.access(42,action='reset',revision=state['revision'])
        self.assertEqual(result['balance_vnd'],1000000)
        self.assertEqual([r['delta_vnd'] for r in result['items']],[-500000,500000,1000000])
        self.assertFalse(self.path.exists())
        self.assertFalse(self.pairs.path.exists())
        self.admins.clear()
        with self.assertRaises(InputError):
            reopened.access(42)

    def guest(self, **args):
        return self.wallet.access(3,viewer_scope='first',**args)

    def enroll(self):
        return self.guest(code=self.wallet.invite(42))

    def test_pinned_guest_cancel_and_full_balance(self):
        state = self.enroll()
        self.assertTrue(state['can_request'])
        self.assertFalse(self.wallet.access(42)['can_request'])
        args = dict(action='withdraw',amount=1000000,destination='demo1',revision=state['revision'])
        held = self.guest(**args)
        self.assertEqual((held['balance_vnd'],held['held_vnd']),(0,1000000))
        self.assertEqual(held['withdrawals'][0]['number'],'TEST-0001')
        with self.assertRaises(StaleTrial):
            self.guest(**args)
        with self.assertRaises(InputError):
            self.wallet.access(42,action='reset',revision=held['revision'])
        with self.assertRaises(InputError):
            self.guest(**dict(args,revision=held['revision']))
        release = dict(action='cancel',number=1,revision=held['revision'])
        released = self.guest(**release)
        self.assertEqual((released['balance_vnd'],released['held_vnd']),(1000000,0))
        self.assertEqual(released['withdrawals'][0]['state'],'cancelled')
        with self.assertRaises(InputError):
            self.guest(**dict(release,revision=released['revision']))
        self.assertIsNone(self.wallet.pending_notice())

    def test_admin_process_failure_and_simulated_payout(self):
        state = self.enroll()
        for i in range(1,3):
            state = self.guest(action='withdraw',amount=100000,destination='demo2',revision=state['revision'])
            self.assertEqual(self.wallet.pending_notice(),(i,42))
            self.wallet.notice_result(i,42,True)
        with self.assertRaises(InputError):
            self.wallet.access(42,action='paid',number=1,revision=state['revision'])
        processing = self.wallet.access(42,action='process',number=1,revision=state['revision'])
        with self.assertRaises(InputError):
            self.guest(action='cancel',number=1,revision=processing['revision'])
        self.admins.add(43)
        with self.assertRaises(InputError):
            self.wallet.access(43,action='paid',number=1,revision=processing['revision'])
        paid = self.wallet.access(42,action='paid',number=1,revision=processing['revision'])
        self.assertEqual((paid['balance_vnd'],paid['held_vnd'],paid['paid_vnd']),(800000,100000,100000))
        with self.assertRaises(InputError):
            self.wallet.access(42,action='paid',number=1,revision=paid['revision'])
        result = self.wallet.access(42,action='decline',number=2,revision=paid['revision'])
        self.assertEqual((result['balance_vnd'],result['held_vnd'],result['paid_vnd']),(900000,0,100000))
        self.assertEqual(self.guest()['withdrawals'][0]['state'],'declined')

    def test_later_viewer_cannot_spend_or_see_first_guests_details(self):
        initial = self.enroll()
        self.guest(action='withdraw',amount=10,destination='demo1',revision=initial['revision'])
        other = self.wallet.access(4,viewer_scope='other',code=self.wallet.invite(42))
        self.assertFalse(other['can_request'])
        self.assertEqual(other['withdrawals'],[])
        with self.assertRaises(InputError):
            self.wallet.access(4,viewer_scope='other',action='withdraw',revision=other['revision'],
                               amount=20,destination='demo1')
        with self.assertRaises(InputError):
            self.guest()
        self.assertTrue(self.enroll()['can_request'])

    def test_trial_admin_notice_private_and_no_duplicate_charge(self):
        store = LiveStore(':memory:',Mock(aff_id='aff'),8000,'bot')
        self.addCleanup(store.close)
        store.register(42)
        ui = LiveUI(store,self.admins,pairing=self.pairs)
        state = self.enroll()
        self.guest(action='withdraw',amount=5000,destination='demo1',revision=state['revision'])
        api = Mock()
        ui.deliver_notices(api)
        args = api.call.call_args.args[1]
        self.assertEqual(args['chat_id'],42)
        self.assertIn('MÔ PHỎNG',args['text'])
        self.assertIn('TEST-0001',args['text'])
        self.assertIsNone(self.wallet.pending_notice())
        for i in range(3):
            callback = args['reply_markup']['inline_keyboard'][0][0]['callback_data']
            self.assertLessEqual(len(callback.encode()),64)
            ui.admin_callback(api,{'id':str(i),'from':{'id':42},'message':{'message_id':23,
                'chat':{'type':'private','id':42}},'data':callback})
            args = api.call.call_args.args[1]
        self.assertEqual(self.guest()['paid_vnd'],5000)
        self.assertEqual(self.guest()['balance_vnd'],995000)
        self.assertEqual(store.db.execute('SELECT count(*) FROM live_ledger').fetchone()[0],0)

    def test_never_opens_wrong_database_or_scope(self):
        with closing(sqlite3.connect(self.wallet.path)) as db, db:
            db.execute('CREATE TABLE live_settings(fake)')
        db.close()
        with self.assertRaises(TrialUnavailable):
            self.wallet.access(42)
        other = PairStore(self.path.with_name('other.db'),'one','aff')
        TrialWallet(other,self.admins).access(42)
        other.scope = 'wrong'
        with self.assertRaises(TrialUnavailable):
            TrialWallet(other,self.admins).access(42)

    def test_admin_only_preview_cancel_commit_and_replay(self):
        store = LiveStore(':memory:',Mock(aff_id='aff'),8000,'bot')
        self.addCleanup(store.close)
        for uid in (3,42):
            store.register(uid)
        ui = LiveUI(store,self.admins,pairing=self.pairs)
        self.assertNotIn('Ví TEST',str(ui.menu(3)))
        self.assertIn('Ví TEST',str(ui.menu(42)))
        api = Mock()
        def click(data,actor=42,kind='private'):
            api.reset_mock()
            ui.admin_callback(api,{'id':'cb','from':{'id':actor},'message':{'message_id':9,
                    'chat':{'type':kind,'id':actor}},'data':data})
            return api.call.call_args.args[1].get('reply_markup',{}).get('inline_keyboard',[])
        for text in ('/testwallet add abc','/testwallet add 0','/testwallet reset 1'):
            self.assertIn('/testwallet',ui.reply(42,text,1))
        self.assertFalse(self.wallet.path.exists())
        panel = ui.reply(42,'🧪 Ví TEST',2,with_card=True)
        ask = panel.markup['inline_keyboard'][0][0]['callback_data']
        buttons = click(ask)[0]
        self.assertLessEqual(len(buttons[0]['callback_data']),64)
        click(buttons[1]['callback_data'])
        self.assertEqual(self.wallet.access(42)['balance_vnd'],1000000)
        confirm = click(ask)[0][0]['callback_data']
        for owner, chat in ((3,'private'),(42,'group')):
            self.assertFalse(click(confirm,owner,chat))
            self.assertEqual(self.wallet.access(42)['balance_vnd'],1000000)
        click(confirm)
        click(confirm)
        self.assertEqual(self.wallet.access(42)['balance_vnd'],1100000)
        reset = ui.reply(42,'/testwallet reset',4,with_card=True)
        click(reset.markup['inline_keyboard'][0][0]['callback_data'])
        self.assertEqual(self.wallet.access(42)['balance_vnd'],1000000)
        self.assertFalse(click('trial:invite',actor=3))
        self.assertFalse(click('trial:invite',kind='group'))
        click('trial:invite')
        code = api.call.call_args.args[1]['text'].splitlines()[2]
        self.assertEqual(len(code),10)
        self.assertFalse(self.wallet.access(3,viewer_scope='test',code=code)['can_manage'])
        with self.assertRaises(InputError):
            self.wallet.access(3,viewer_scope='test',code=code)
        with self.assertRaises(InputError):
            self.wallet.access(3,viewer_scope='test',action='reset')
        self.assertTrue(self.wallet.viewer('test'))
        revoke = click('trial:revoke')[0][0]['callback_data']
        click(revoke)
        self.assertFalse(self.wallet.viewer('test'))
        self.assertNotIn('1.000.000',ui.reply(42,'/balance',5))
        self.assertEqual(store.db.execute('SELECT count(*) FROM live_ledger').fetchone()[0],0)

    def draft(self):
        state = self.enroll()
        return self.guest(action='withdraw', amount=10000, destination='demo2', revision=state['revision'])

    def trial_bot(self):
        store = LiveStore(':memory:',Mock(aff_id='aff'),8000,'bot')
        self.addCleanup(store.close)
        for actor in self.admins:
            store.register(actor)
        return LiveUI(store,self.admins,pairing=self.pairs)

    def test_decision_after_qr_is_a_new_message_and_back_drops_preview(self):
        ui,api = self.trial_bot(),Mock()
        state = self.draft()
        self.wallet.access(42,action='process',number=1,revision=state['revision'])
        buttons = ui.reply(42,'/testwallet T1',1,with_card=True).markup['inline_keyboard'][0]
        def click(button):
            api.reset_mock()
            ui.dispatch(api, {'update_id':2,'callback_query':{'id':'cb','from':{'id':42},
                'message':{'message_id':10,'chat':{'type':'private','id':42}},
                'data':button['callback_data']}})
            return api.call.call_args.args[1]
        for button, title in zip(buttons, ('Xác nhận chi thử','Xác nhận từ chối')):
            result = click(button)
            self.assertEqual([c.args[0] for c in api.call.call_args_list],['answerCallbackQuery','sendMessage'])
            self.assertIn(title+' · T1',result['text'])
            self.assertIn('10.000 đ',result['text'])
            self.assertNotIn('message_id',result)
            self.assertEqual(result['chat_id'],42)
            confirm,back = result['reply_markup']['inline_keyboard']
            self.assertEqual(confirm[0]['text'],title)
            click(back[0])
            self.assertTrue(click(confirm[0])['show_alert'])
            self.assertEqual(self.guest()['held_vnd'],10000)

    def test_stale_decline_prompts_reopen_and_never_refunds(self):
        ui,api = self.trial_bot(),Mock()
        state = self.draft()
        button = ui.reply(42,'/testwallet T1',1,with_card=True).markup['inline_keyboard'][0][1]
        self.wallet.access(42,action='process',number=1,revision=state['revision'])
        ui.admin_callback(api,{'id':'old','from':{'id':42},'message':{'message_id':10,
            'chat':{'type':'private','id':42}},'data':button['callback_data']})
        api.call.assert_called_once()
        alert = api.call.call_args.args[1]
        self.assertTrue(alert['show_alert'])
        self.assertIn('/testwallet T1',alert['text'])
        self.assertEqual(self.guest()['held_vnd'],10000)

    def test_reconciliation_tracks_multiple_holds_and_reset(self):
        state = self.draft()
        state = self.guest(action='withdraw',amount=12000,destination='demo1',revision=state['revision'])
        info = self.wallet.access(42,review_id=1)
        self.assertEqual(info['held_vnd'],22000)
        self.assertEqual(info['review']['after_vnd'],990000)
        self.assertEqual(info['balance_vnd'],978000)
        self.assertNotIn('review',state)
        with self.assertRaises(InputError):
            self.guest(review_id=1)
        for action, number in [('process',1),('paid',1),('decline',2),('reset',None)]:
            state = self.wallet.access(42,action=action,number=number,revision=state['revision'],review_id=1)
        self.assertEqual(state['funded_vnd'],1010000)
        self.assertEqual([e['kind'] for e in state['review']['events']],['hold','process','paid'])
        self.assertFalse(state['review']['can_handle'])
        ui = self.trial_bot()
        receipt = ui.reply(42,'/testwallet T1',1,with_card=True)
        self.assertIn('Đã chi thử',receipt.text)
        self.assertIn('Đang giữ riêng T1 · 0',receipt.text)
        self.assertNotIn(':qr',str(receipt.markup))
        self.assertNotIn('TEST-0002',ui.reply(3,'/testwallet T1',2))
        self.assertIn('Đã từ chối',ui.reply(42,'/testwallet t2',3))

    def test_mismatched_snapshot_blocks_process(self):
        state = self.draft()
        with closing(sqlite3.connect(self.wallet.path)) as db, db:
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute("UPDATE trial_requests SET number='TEST-0001'")
            db.execute('DROP TRIGGER trial_fixed_request')
            db.execute("UPDATE trial_requests SET number='TEST-0001'")
        with self.assertRaisesRegex(TrialUnavailable,'nơi nhận'):
            self.wallet.access(42,action='process',number=1,revision=state['revision'])
        with closing(sqlite3.connect(self.wallet.path)) as db, db:
            self.assertEqual(db.execute('SELECT state FROM trial_requests').fetchone()[0],'pending')

    def test_bad_intermediate_balance_blocks_paid_even_when_total_matches(self):
        state = self.draft()
        state = self.wallet.access(42,action='process',number=1,revision=state['revision'])
        with closing(sqlite3.connect(self.wallet.path)) as db, db:
            db.execute('DROP TRIGGER trial_no_UPDATE')
            db.execute("UPDATE trial_entries SET balance=10 WHERE kind='hold'")
        with self.assertRaisesRegex(TrialUnavailable,'từng bước'):
            self.wallet.access(42,action='paid',number=1,revision=state['revision'])

    def test_mismatched_admin_blocks_review(self):
        state = self.draft()
        self.wallet.access(42,action='process',number=1,revision=state['revision'])
        with closing(sqlite3.connect(self.wallet.path)) as db, db:
            db.execute('UPDATE trial_requests SET handler=43')
        with self.assertRaisesRegex(TrialUnavailable,'Người xử lý'):
            self.wallet.access(42,review_id=1)

    @patch('cashback.trial_qr.render',return_value=b'png')
    def test_private_auto_qr_manual_retry_and_stale_buttons(self,render):
        self.admins.add(43)
        ui, api = self.trial_bot(), Mock()
        state = self.draft()
        def click(revision,action,who=42,kind='private'):
            ui.admin_callback(api,{'id':'cb','from':{'id':who},'message':{'message_id':12,
                'chat':{'type':kind,'id':who}},'data':f'trial:req:1:{revision}:{action}'})
        click(state['revision'],'qr')
        api.send_png.assert_not_called()
        api.send_png.side_effect=TelegramError(400)
        click(state['revision'],'process')
        api.send_png.assert_called_once()
        self.assertIn('Xem lại QR TEST',api.call.call_args.args[1]['text'])
        self.assertEqual(api.send_png.call_args.args[:2],(42,b'png'))
        self.assertIn('TEST HOANPHI T1',api.send_png.call_args.args[2])
        api.send_png.side_effect=None
        rev = self.guest()['revision']
        click(state['revision'],'process')
        click(state['revision'],'qr')
        click(rev,'qr',43)
        click(rev,'qr',3)
        click(rev,'qr',kind='group')
        self.assertEqual(api.send_png.call_count,1)
        click(rev,'qr')
        self.assertEqual(api.send_png.call_count,2)
        self.assertEqual(self.guest()['revision'],rev)
        click(rev,'decline')
        self.assertEqual(self.guest()['held_vnd'],10000)  # obsolete confirmation button
        click(rev,'askdecline')
        confirm = api.call.call_args.args[1]['reply_markup']['inline_keyboard'][0][0]['callback_data']
        ui.admin_callback(api,{'id':'done','from':{'id':42},'message':{'message_id':12,
            'chat':{'type':'private','id':42}},'data':confirm})
        click(self.guest()['revision'],'qr')
        self.assertEqual(render.call_count,2)
        self.assertEqual(self.guest()['balance_vnd'],1000000)

    def test_text_qr_only_for_demo_and_handler(self):
        state = self.draft()
        with self.assertRaises(InputError):
            trial_qr.payload(self.wallet.access(42,review_id=1)['review'])
        info = self.wallet.access(42,action='process',number=1,revision=state['revision'],review_id=1)
        row = info['review']
        text = trial_qr.payload(row)
        for s in ['KHONG CHUYEN TIEN','T1','MB Bank','TEST-0002','NGUYEN VAN TEST','10000 VND','TEST HOANPHI T1']:
            self.assertIn(s,text)
        for change in [dict(state='paid'),dict(can_handle=False),dict(number='123456789')]:
            with self.assertRaises(InputError):
                trial_qr.payload(dict(row,**change))
        with patch.dict('sys.modules',{'reportlab.graphics.barcode':None}):
            with self.assertRaisesRegex(InputError,'requirements-qr'):
                trial_qr.render(row)

    @patch('cashback.telegram_api.urllib.request.urlopen')
    def test_telegram_protected_multipart(self,open_url):
        open_url.return_value.__enter__.return_value=BytesIO(b'{"ok":true,"result":{}}')
        Telegram('fake').send_png(42,b'\x89PNG\r\n','Mô phỏng')
        request = open_url.call_args.args[0]
        self.assertTrue(request.full_url.endswith('/sendPhoto'))
        self.assertIn('multipart/form-data',request.get_header('Content-type'))
        self.assertIn(b'name="protect_content"\r\n\r\ntrue',request.data)
        self.assertIn(b'name="chat_id"\r\n\r\n42',request.data)
        self.assertIn('Mô phỏng'.encode(),request.data)
        self.assertIn(b'image/png\r\n\r\n\x89PNG',request.data)

    def test_cancelled_during_notification_does_not_prompt_admin(self):
        ui,api = self.trial_bot(),Mock()
        state = self.draft()
        self.guest(action='cancel',number=1,revision=state['revision'])
        with patch.object(ui.trial,'pending_notice',return_value=(1,42)):
            ui.deliver_notices(api)
        api.call.assert_not_called()
        api.send_png.assert_not_called()

    def test_review_outside_recent_page_and_duplicate_decision(self):
        state = self.enroll()
        for i in range(1,52):
            state = self.guest(action='withdraw',amount=1,destination='demo1',revision=state['revision'])
            state = self.guest(action='cancel',number=i,revision=state['revision'])
        self.assertEqual(len(state['withdrawals']),50)
        self.assertNotIn(1,[r['id'] for r in state['withdrawals']])
        receipt = self.trial_bot().reply(42,'/testwallet T1',1,with_card=True)
        self.assertIn('Khách đã hủy',receipt.text)
        self.assertNotIn(':process',str(receipt.markup))
        with self.assertRaises(InputError):
            self.wallet.access(42,action='decline',number=1,revision=state['revision'])

    def test_admin_custom_receipt_confirm_once_and_no_duplicate_reference(self):
        ui = self.trial_bot()
        state = self.draft()
        self.wallet.access(42,action='process',number=1,revision=state['revision'])
        preview = ui.reply(42,'/testwallet T1 chi TEST-GD001',1,with_card=True)
        self.assertIn('TEST-GD001',preview.text)
        self.assertEqual(self.guest()['paid_vnd'],0)
        key = preview.markup['inline_keyboard'][0][0]['callback_data']
        cb = {'id':'one','from':{'id':42},'message':{'message_id':12,
              'chat':{'type':'private','id':42}},'data':key}
        api = Mock()
        ui.admin_callback(api,cb)
        self.assertIn('TEST-GD001',api.call.call_args.args[1]['text'])
        ui.admin_callback(api,cb)
        self.assertIn('hết hạn',api.call.call_args.args[1]['text'])
        state = self.guest()
        self.assertEqual(state['withdrawals'][0]['reference'],'TEST-GD001')
        self.assertEqual([e['kind'] for e in state['withdrawals'][0]['events']],['hold','process','paid'])
        state = self.guest(action='withdraw',amount=15000,destination='demo1',revision=state['revision'])
        state = self.wallet.access(42,action='process',number=2,revision=state['revision'])
        for code in ('test-gd001','ABC','TEST-','TEST-123 /start'):
            with self.assertRaises(InputError):
                self.wallet.access(42,action='paid',number=2,revision=state['revision'],note=code)
        self.assertEqual(self.guest()['held_vnd'],15000)
        self.assertEqual(self.guest()['paid_vnd'],10000)

    def test_custom_reason_private_preview_stale_and_rollback(self):
        ui = self.trial_bot()
        state = self.draft()
        reason = 'Tài khoản mẫu chưa phù hợp'
        for invalid in ('','    ','x','http://test','Tên 123456789'):
            with self.assertRaises(InputError):
                self.wallet.access(42,action='decline',number=1,revision=state['revision'],note=invalid)
        def preview():
            result = ui.reply(42,'/testwallet T1 tu-choi '+reason,100,with_card=True)
            self.assertIn(reason,result.text)
            return result.markup['inline_keyboard'][0][0]['callback_data']
        def click(key):
            ui.admin_callback(Mock(),{'id':'go','data':key,'message':{'message_id':5,
                'chat':{'id':42,'type':'private'}},'from':{'id':42}})
        key = preview()
        self.wallet.access(42,action='add',amount=2,revision=state['revision'])
        click(key)
        self.assertEqual(self.guest()['held_vnd'],10000)
        key = preview()
        click(key)
        result = self.guest()
        self.assertEqual(result['withdrawals'][0]['reason'],reason)
        self.assertEqual(result['withdrawals'][0]['events'][-1]['balance'],1000002)
        self.assertEqual((result['held_vnd'],result['balance_vnd']),(0,1000002))

    def test_019_migration_preserves_legacy_receipt_and_suppresses_old_notices(self):
        state = self.draft()
        for action in ('process','paid'):
            state = self.wallet.access(42,action=action,number=1,revision=state['revision'])
        with closing(sqlite3.connect(self.wallet.path)) as db, db:
            db.execute('DROP TRIGGER trial_close_once')
            db.execute('DROP INDEX trial_once')
            db.execute('ALTER TABLE trial_requests DROP COLUMN reference')
            db.execute('ALTER TABLE trial_requests DROP COLUMN reason')
            db.execute('DROP TABLE trial_updates')
        restored = self.guest()
        self.assertEqual(restored['revision'],state['revision'])
        self.assertIsNone(restored['withdrawals'][0]['reference'])
        self.assertEqual(restored['paid_vnd'],10000)
        self.assertEqual(len(restored['withdrawals'][0]['events']),3)
        self.assertEqual(self.wallet.inbox('first',3),[])
        self.assertIn('Yêu cầu cũ chưa lưu mã',self.trial_bot().reply(42,'/testwallet T1',3))
