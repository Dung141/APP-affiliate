import json
import sqlite3
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

from cashback import android_wallet, live_payout as pay, live_vietqr as qr, payout_cases as cases, settlement
from cashback.api_reader import ApiError
from cashback.core import InputError
import test_live_payout

ACCOUNT = '00123456789'


class CaseTests(unittest.TestCase):
    shared = test_live_payout.PayoutTests
    setUp, tg, button, save_bank = shared.setUp, shared.tg, staticmethod(shared.button), shared.save_bank
    request, admin, balance = shared.request, shared.admin, shared.balance
    del shared

    def paid(self, number=1, reference='REF001'):
        self.request()
        self.admin('process', number)
        with patch.object(qr, 'render', return_value='image'):
            self.admin('qr', number)
            self.admin('start', number)
        self.admin('paid', number, note=reference)

    def bind(self, owner=3, subject='user'):
        token, _ = self.pairs.claim(owner, self.pairs.issue(subject)['code'])
        self.pairs.decide(owner, token, True)
        return pay.customer(self.links, subject)['account_scope']

    def send(self, scope, subject='user', **change):
        body = dict(action='report', id=1, why='unseen', note='', version=0, account_scope=scope)
        return pay.customer(self.links, subject, dict(body, **change))

    def work(self, action, actor=42, **body):
        version = self.case()['version']
        return cases.admin(self.console, actor, dict(dict(number=1, version=version, action=action), **body))

    def case(self):
        return self.console.snapshot(42)['payouts'][-1]['case']

    def money(self):
        """Everything a report must leave alone."""
        db = self.store.db
        snap = self.console.snapshot(42)
        history = android_wallet.cash_history(db, 3, 'cash', None)
        # Whether a report exists is shown next to the money, and is not money.
        history['items'] = [{k: v for k, v in r.items() if k not in ('reported', 'can_report')} for r in history['items']]
        return json.dumps([[list(r) for r in db.execute(f'SELECT * FROM {t} ORDER BY 1')] for t in
                           ('live_payouts', 'live_payout_events', 'live_ledger', 'live_credits')]
                          + [snap['audit'], snap['users'], self.balance(),
                             history], default=str)

    def answer(self, text='Đã chuyển thành công.'):
        self.work('done', text=text, checked=True)

    def refund(self, number=1, version=0, actor=42, checked=True):
        return cases.admin(self.console, actor, dict(number=number, version=version, action='refund', checked=checked))

    def test_report_and_answer_never_touch_money(self):
        self.paid()
        scope, before = self.bind(), self.money()
        row = pay.customer(self.links, 'user')['withdrawals'][0]
        self.assertTrue(row['can_report'])
        self.assertNotIn('case', row)
        reported = lambda: next((r['reported'], r['can_report']) for r in android_wallet.cash_history(
            self.store.db, 3, 'cash', None)['items'] if r['kind'] == 'withdraw')
        self.assertEqual(reported(), (False, True))
        out = self.send(scope, note='  Chưa\n thấy ')
        self.assertEqual(reported(), (True, False))
        self.assertEqual(out['found']['case']['state'], 'new')
        self.assertFalse(out['found']['can_report'])
        self.assertEqual(self.case()['note'], 'Chưa thấy')
        self.work('memo', text='Đã gọi tổng đài')
        self.answer()
        row = pay.customer(self.links, 'user')['withdrawals'][0]
        self.assertEqual((row['case']['state'], row['case']['reply'], row['can_report']),
                         ('done', 'Đã chuyển thành công.', True))
        self.assertEqual([e['kind'] for e in row['case']['events']], ['sent', 'done'])
        for private in ('memo', 'tổng đài', 'actor', 'KH-', 'result'):
            self.assertNotIn(private, json.dumps(row, ensure_ascii=False))
        self.send(scope, version=row['case']['version'], why='account')
        self.answer('Hoàn Phí đã xem lại lần nữa.')
        self.assertEqual(self.money(), before)
        self.assertEqual(self.store.db.execute('PRAGMA foreign_key_check').fetchall(), [])

    def test_refund_returns_the_money_exactly_once(self):
        start = self.balance()
        self.paid()
        amount, scope = start-self.balance(), self.bind()
        self.assertGreater(amount, 0)
        self.send(scope)
        with self.assertRaises(InputError):
            self.refund(version=1, checked=False)
        with self.assertRaises(PermissionError):
            self.refund(version=1, actor=3)
        with self.assertRaises(InputError):  # The page was opened before the customer reported.
            self.refund(version=0)
        def attempt(_):
            for _ in range(5):
                try:
                    return self.refund(version=1)['changed']
                except InputError:
                    return False
                except sqlite3.OperationalError:
                    time.sleep(.05)
        with ThreadPoolExecutor(3) as pool:
            self.assertEqual(sorted(pool.map(attempt, range(3))), [False, False, True])
        self.assertEqual(self.balance(), start)
        snap = self.console.snapshot(42)
        self.assertTrue(snap['audit']['reconciled'])
        self.assertEqual((snap['audit']['paid'], snap['audit']['available']), (0, start))
        self.assertEqual((snap['payouts'][0]['case']['state'], snap['payouts'][0]['refund']['reference']), ('refund', 'REF001'))
        out = pay.customer(self.links, 'user')
        row = out['withdrawals'][0]
        self.assertEqual((row['state'], row['can_report'], row['case']['state']), ('paid', False, 'done'))
        self.assertTrue(row['refunded'])
        self.assertIn('đã được cộng lại vào ví', row['case']['reply'])
        self.assertEqual(row['case']['events'][-1]['refund'], True)
        self.assertNotIn('REF001', json.dumps(out))
        for version in (1, 2, row['case']['version']):
            with self.assertRaises(ApiError) as caught:
                self.send(scope, version=version)
            self.assertEqual(caught.exception.code, 'refunded')
        for action, body in (('done', dict(text='Đã chuyển rồi.', checked=True)), ('refund', dict(checked=True))):
            with self.subTest(action), self.assertRaises(InputError):
                self.work(action, **body)
        history = android_wallet.cash_history(self.store.db, 3, 'cash', None)['items']
        moves = [(r['kind'], r['delta_vnd'], r['state'], r.get('refunded')) for r in history if r['payout_id'] == 1]
        self.assertEqual(sorted(moves), [('refund', amount, 'declined', True), ('withdraw', -amount, 'paid', True)])
        self.assertEqual(sum(r['delta_vnd'] for r in history), start)
        self.assertEqual(self.store.db.execute('PRAGMA foreign_key_check').fetchall(), [])
        # The money can be withdrawn again.
        self.request()
        self.assertEqual(self.balance(), start-amount)

    def test_refund_without_a_report_and_the_code_of_another_payout(self):
        start = self.balance()
        self.paid()
        self.request()
        self.admin('process', 2)
        with patch.object(qr, 'render', return_value='image'):
            self.admin('qr', 2)
            self.admin('start', 2)
        with self.assertRaises(InputError):
            self.refund(2)
        with self.assertRaises(InputError):
            self.admin('paid', 2, note='REF001')
        self.refund()
        with self.assertRaises(InputError):
            self.admin('paid', 2, note='HOAN:L9')
        # The code was typed on the wrong payout, so the right one can still use it.
        self.admin('paid', 2, note='REF001')
        rows = {r['id']: r for r in self.console.snapshot(42)['payouts']}
        self.assertEqual((rows[2]['reference'], rows[1]['reference'], rows[1]['refund']['reference'], rows[1]['case']),
                         ('REF001', 'HOAN:L1', 'REF001', None))
        self.assertLess(self.balance(), start)
        scope = self.bind()
        with self.assertRaises(ApiError):
            self.send(scope)

    def test_refund_after_an_answer_and_of_an_older_returned_case(self):
        start = self.balance()
        self.paid()
        scope = self.bind()
        self.send(scope)
        self.answer()
        self.refund(version=self.case()['version'])
        self.assertEqual(self.balance(), start)
        self.assertEqual(self.case()['state'], 'refund')
        self.paid(2, 'REF002')
        self.send(scope, id=2)
        with pay.writer(self.path) as db:
            db.execute("UPDATE payout_cases SET state='check',returned='FT-BACK-1',version=version+1 WHERE payout=2")
        case = next(r['case'] for r in self.console.snapshot(42)['payouts'] if r['id'] == 2)
        self.assertEqual((case['state'], case['returned']), ('new', 'FT-BACK-1'))
        shown = pay.customer(self.links, 'user')['withdrawals'][0]['case']
        self.assertEqual((shown['state'], shown['returned']), ('new', False))
        with self.assertRaises(InputError):
            cases.admin(self.console, 42, dict(number=2, version=2, action='done', text='Đã chuyển rồi.', checked=True))
        self.refund(2, version=2)
        self.assertEqual(self.balance(), start)
        self.assertFalse(pay.customer(self.links, 'user')['withdrawals'][0]['can_report'])
        # The bank really sent REF002 before it came back, unlike the mistyped REF001.
        self.assertTrue(cases.reference_used(self.store.db, 'REF002'))
        self.assertFalse(cases.reference_used(self.store.db, 'REF001'))

    def test_only_the_administrator_who_recorded_the_transfer_returns_it(self):
        self.paid()
        with patch.object(self.console, 'authorize'), self.assertRaisesRegex(InputError, 'Chỉ người'):
            self.refund(actor=3)
        self.refund()

    def test_old_databases_get_the_new_guard(self):
        self.paid()
        db = self.store.db
        with pay.writer(self.path) as other:
            sql = other.execute("SELECT sql FROM sqlite_master WHERE name='payout_guard'").fetchone()[0]
            other.execute('DROP TRIGGER payout_guard')
            other.execute('DROP TABLE payout_results')
            start, end = sql.index('NOT (OLD.state'), sql.index(' AND (\n')
            other.execute(sql[:start]+'('+sql[end+len(' AND ('):])
        before = self.money()
        self.assertEqual(settlement.wallet(db, 3)['available_vnd'], self.balance())
        self.assertEqual(cases.results(db, 3), [])
        with pay.writer(self.path):
            pass
        self.assertIn('payout_results', db.execute("SELECT sql FROM sqlite_master WHERE name='payout_guard'").fetchone()[0])
        self.assertEqual(self.money(), before)
        with pay.writer(self.path) as other:
            for change in ("reference='HOAN:L1'", 'amount=1', "reference='X'"):
                with self.subTest(change), self.assertRaises(sqlite3.IntegrityError):
                    other.execute(f'UPDATE live_payouts SET {change} WHERE id=1')
        self.refund()
        with pay.writer(self.path) as other:
            for change in ("reference='HOAN:L1',amount=1", "reference='X'", "reference='HOAN:L1',state='declined'"):
                with self.subTest(change), self.assertRaises(sqlite3.IntegrityError):
                    other.execute(f'UPDATE live_payouts SET {change} WHERE id=1')
            for statement in ("INSERT INTO payout_results(payout,kind,happened,actor,reference) VALUES(1,'refund',1,42,'X')",
                              "INSERT INTO payout_results(payout,kind,happened,actor) VALUES(1,'done',1,42)",
                              'DELETE FROM payout_results', 'UPDATE payout_results SET happened=1'):
                with self.subTest(statement), self.assertRaises(sqlite3.IntegrityError):
                    other.execute(statement)

    def test_support_lists_reports_and_transfers_that_can_be_reported(self):
        from cashback import order_support
        self.paid()
        self.paid(2, 'REF002')
        self.request()
        scope = self.bind()
        found = order_support.history(self.links, 'user', None)['payouts']
        self.assertEqual(([r['id'] for r in found['choices']], found['reports']), ([2, 1], []))
        self.send(scope)
        self.send(scope, id=2)
        cases.admin(self.console, 42, dict(number=2, version=1, action='done', text='Đã chuyển rồi.', checked=True))
        found = order_support.history(self.links, 'user', None)['payouts']
        self.assertEqual([(r['id'], r['state'], r['reply']) for r in found['reports']],
                         [(1, 'new', ''), (2, 'done', 'Đã chuyển rồi.')])
        self.assertEqual([r['id'] for r in found['choices']], [2])
        self.refund(1, version=1)
        found = order_support.history(self.links, 'user', None)['payouts']
        self.assertEqual({r['id']: r['refunded'] for r in found['reports']}, {1: True, 2: False})
        self.assertNotIn('payouts', order_support.history(self.links, 'user', '5'))
        self.bind(4, 'other')
        self.assertEqual(order_support.history(self.links, 'other', None)['payouts'], dict(reports=[], choices=[]))

    def test_outcomes_reach_the_app_and_telegram(self):
        from cashback import payout_telegram, usb_push
        from cashback.telegram_api import TelegramError
        db = self.store.db
        self.paid()
        with db:
            db.execute('INSERT OR IGNORE INTO live_order_subscribers(owner) VALUES(3)')
            db.execute('DELETE FROM live_payout_notices')
        scope = self.bind()
        push = lambda: usb_push.snapshot(self.links, 'user', dict(scope=scope)).get('case_results')
        self.assertIsNone(push())
        self.send(scope)
        self.answer()
        self.assertEqual([(r['payout'], r['kind']) for r in push()], [(1, 'done')])
        self.api.reset_mock()
        # A newer outcome arrives while the first message is being sent.
        def busy(*_, **__):
            self.refund(version=self.case()['version'])
        self.api.call.side_effect = busy
        self.assertTrue(payout_telegram.deliver(db, self.api))
        self.assertIn('đã có trả lời', self.api.call.call_args.args[1]['text'])
        self.api.call.side_effect = None
        self.assertTrue(payout_telegram.deliver(db, self.api))
        sent = self.api.call.call_args.args[1]
        self.assertIn('đã được cộng lại vào ví', sent['text'])
        self.assertIn('Đã hoàn ví', self.tg(code=self.button(sent, 'Xem yêu cầu'))['text'])
        self.assertFalse(payout_telegram.deliver(db, self.api))
        self.assertEqual([r['kind'] for r in push()], ['refund'])
        self.assertEqual([r['kind'] for r in self.links.orders('user')['case_updates']], ['refund'])
        self.assertIn('Đã hoàn vào ví', self.tg('/rut')['text'])

    def test_an_answer_is_not_announced_after_a_new_report(self):
        from cashback import payout_telegram
        db = self.store.db
        self.paid()
        with db:
            db.execute('INSERT OR IGNORE INTO live_order_subscribers(owner) VALUES(3)')
        scope = self.bind()
        self.send(scope)
        self.answer()
        self.send(scope, version=self.case()['version'])
        self.api.reset_mock()
        self.assertEqual(cases.results(db, 3), [])
        self.assertTrue(payout_telegram.deliver(db, self.api))
        self.api.call.assert_not_called()
        self.assertFalse(payout_telegram.deliver(db, self.api))

    def test_a_corrected_transfer_is_not_announced_as_sent(self):
        from cashback import payout_telegram, usb_push
        db = self.store.db
        self.paid()
        with db:
            db.execute('INSERT OR IGNORE INTO live_order_subscribers(owner) VALUES(3)')
        scope = self.bind()
        push = lambda: usb_push.snapshot(self.links, 'user', dict(scope=scope, after=[0, 0, 0]))
        self.assertIn('paid', [e['kind'] for e in push()['events']])
        cursor = push()['cursor']
        # Refunded between the claim of the queued message and its text.
        attach, done = cases.attach, []
        def late(*args):
            if not done:
                done.append(1)
                with self.assertRaises(sqlite3.OperationalError):
                    self.refund()
            return attach(*args)
        with patch.object(cases, 'attach', late):
            payout_telegram.deliver(db, self.api)
        self.refund()
        self.assertNotIn('paid', [e['kind'] for e in push()['events']])
        self.assertEqual(push()['cursor'], cursor)

    def test_support_offers_an_old_transfer_behind_many_closed_ones(self):
        self.paid()
        for n in range(2, 5):
            self.paid(n, f'REF{n:03}')
            self.refund(n)
        row = self.store.db.execute('SELECT updated FROM live_payouts WHERE id=1').fetchone()[0]
        self.assertEqual([r['id'] for r in cases.support(self.store.db, 3, row+cases.WINDOW)['choices']], [1])
        self.assertEqual(cases.support(self.store.db, 3, row+cases.WINDOW+1)['choices'], [])

    def test_support_reads_databases_without_reports_and_keeps_the_latest(self):
        self.paid()
        self.paid(2, 'REF002')
        scope = self.bind()
        for n in (1, 2):
            self.send(scope, id=n)
        db = self.store.db
        self.refund(1, version=1)
        with patch.object(cases.time, 'time', return_value=time.time()+100):
            cases.admin(self.console, 42, dict(number=2, version=1, action='refund', checked=True))
        plan = ' '.join(r[3] for r in db.execute('EXPLAIN QUERY PLAN SELECT max(id) FROM payout_results WHERE payout=1'))
        self.assertIn('result_latest', plan)
        self.assertEqual([r['id'] for r in cases.support(db, 3)['reports']], [2, 1])
        with patch.object(cases, 'installed', return_value=False):
            found = cases.support(db, 3)
        self.assertEqual(([r['id'] for r in found['choices']], found['reports']), ([2, 1], []))

    def test_repeated_and_racing_reports_keep_one_case(self):
        self.paid()
        scope = self.bind()
        def attempt(_):
            try:
                self.send(scope)
            except sqlite3.OperationalError:
                self.send(scope)  # The app sends again when a busy database gave no answer.
        with ThreadPoolExecutor(2) as pool:
            list(pool.map(attempt, range(2)))
        self.tg(code='rut:unseen:1:0')
        self.assertEqual(len(self.case()['events']), 1)
        self.answer()
        # A late copy of the first request must not open the report again.
        with self.assertRaises(ApiError) as caught:
            self.send(scope)
        self.assertEqual((caught.exception.status, self.case()['state']), (409, 'done'))

    def test_only_the_owner_reports_and_only_a_transferred_payout(self):
        self.request()
        scope = self.bind()
        with self.assertRaises(ApiError) as caught:
            self.send(scope)
        self.assertEqual(caught.exception.code, 'not_paid')
        self.assertNotIn('can_report', pay.customer(self.links, 'user')['withdrawals'][0])
        self.admin('process')
        with patch.object(qr, 'render', return_value='image'):
            self.admin('qr')
            self.admin('start')
        self.admin('paid', note='REF001')
        other = self.bind(4, 'other')
        for change in (dict(), dict(action='find')):
            with self.assertRaises(ApiError) as caught:
                self.send(other, 'other', **change)
            self.assertEqual(caught.exception.status, 404)
        for change in (dict(id=0), dict(id=True), dict(id='1'), dict(why='x'), dict(why=None), dict(why=[]), dict(why={}), dict(note=None),
                       dict(note='x'*301), dict(note='https://a.b'), dict(version='0'), dict(version=1),
                       dict(account_scope='wrong')):
            with self.subTest(change), self.assertRaises(ApiError):
                self.send(scope, **change)
        for code in ('rut:unseen:1:0', 'rut:case:1', 'rut:ask:1'):
            self.assertIn('Không tìm thấy', self.tg(code=code, owner=4)['text'])
        self.assertIsNone(self.case())
        self.lock(3)
        with self.assertRaises(ApiError):
            self.send(scope)
        self.assertIn('khóa', self.tg(code='rut:unseen:1:0')['text'])
        self.assertIsNone(self.case())

    def lock(self, owner):
        patcher = patch('cashback.accounts.locked', side_effect=lambda db, who: who == owner)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_window_counts_from_the_recorded_transfer(self):
        self.paid()
        scope = self.bind()
        later = time.time()+cases.WINDOW+60
        self.send(scope)
        self.answer()
        rows = [dict(id=1, state='paid', updated=0), dict(id=2, state='paid', updated=0)]
        cases.attach(self.store.db, rows, now=later)
        self.assertEqual([r['can_report'] for r in rows], [True, False])
        with pay.writer(self.path) as db:
            cases.report(db, 3, 1, 'unseen', '', self.version(db), 'app', int(later))
        self.paid(2, 'REF002')
        with pay.writer(self.path) as db, self.assertRaises(ApiError) as caught:
            cases.report(db, 3, 2, 'unseen', '', 0, 'app', int(later))
        self.assertEqual(caught.exception.code, 'report_closed')

    @staticmethod
    def version(db):
        return db.execute('SELECT version FROM payout_cases').fetchone()[0]

    def test_old_payout_is_found_beyond_the_list(self):
        self.paid()
        scope = self.bind()
        with patch.object(cases, 'find', wraps=cases.find) as find:
            out = self.send(scope, action='find')
        self.assertTrue(find.called)
        self.assertEqual((out['found']['id'], out['found']['reference']), (1, 'REF001'))
        self.assertNotIn(ACCOUNT, json.dumps(out))
        with self.assertRaises(ApiError) as caught:
            self.send(scope, action='find', id=99)
        self.assertEqual(caught.exception.status, 404)

    def test_account_can_be_compared_but_not_read(self):
        self.paid()
        self.bind()
        match = lambda number, actor=42: cases.admin(self.console, actor, dict(number=1, action='match', account=number))
        self.assertEqual(match('001 2345 6789'), {'match': True})
        for wrong in ('123456789', '99923456789'):
            self.assertEqual(match(wrong), {'match': False})
        for bad in ('', '12', None, 'abc'):
            with self.assertRaises(InputError):
                match(bad)
        with self.assertRaises(PermissionError):
            match(ACCOUNT, 3)
        self.assertTrue(self.console.snapshot(42)['payouts'][0]['marked'])
        dump = '\n'.join(self.store.db.iterdump())
        self.assertNotIn(ACCOUNT, dump)
        key = self.path.parent/'usb'/(self.path.name+'.payout.key')
        secret = key.read_bytes()
        key.write_bytes(bytes(32))
        self.assertEqual(match(ACCOUNT), {'match': None})
        key.write_bytes(secret)
        self.assertEqual(match(ACCOUNT), {'match': True})
        self.store.db.execute('DELETE FROM payout_marks')
        self.store.db.commit()
        self.assertEqual(match(ACCOUNT), {'match': None})

    def test_missing_key_still_records_the_transfer(self):
        self.request()
        self.admin('process')
        with patch.object(qr, 'render', return_value='image'):
            self.admin('qr')
            self.admin('start')
        with patch.dict('sys.modules', {'cryptography.exceptions': None}):
            self.admin('paid', note='REF001')
        self.request()
        self.admin('process', 2)
        with patch.object(qr, 'render', return_value='image'):
            self.admin('qr', 2)
            self.admin('start', 2)
        with patch.object(pay, 'cipher', side_effect=OSError):
            self.admin('paid', 2, note='REF002')
        for row in self.console.snapshot(42)['payouts']:
            self.assertEqual((row['state'], row['marked']), ('paid', False))

    def test_admin_order_and_stale_pages(self):
        self.paid()
        scope = self.bind()
        self.send(scope)
        first = pay.queue_status(self.store.db)
        old = self.case()['version']
        answer = dict(text='Đã chuyển thành công.', checked=True)
        with self.assertRaises(PermissionError):
            self.work('done', actor=3, **answer)
        for action in ('check', 'bank', 'returned', 'x'):
            with self.subTest(action), self.assertRaises(InputError):
                self.work(action, **answer)
        for change in (dict(checked=False), dict(checked=1), dict(text=None), dict(text='ộ'*400), dict(text='abc'),
                       dict(text='http://a.vn xem')):
            with self.subTest(change), self.assertRaises(InputError):
                self.work('done', **dict(answer, **change))
        self.work('memo', text='Đang xem')
        with self.assertRaises(InputError):
            cases.admin(self.console, 42, dict(answer, number=1, version=old, action='done'))
        self.work('done', actor=43, **answer)
        self.assertGreater(pay.queue_status(self.store.db)['cases'], first['cases'])
        self.assertEqual(pay.queue_status(self.store.db)['version'], first['version'])
        with self.assertRaises(InputError):
            self.work('done', **answer)
        self.assertEqual([e['kind'] for e in self.case()['events']], ['sent', 'done'])
        with self.assertRaises(ValueError):
            cases.admin(self.console, 42, dict(number='1', version=1, action='done'))
        with self.assertRaises(InputError):
            self.refund(99)

    def test_full_list_stays_under_the_limit_of_the_app(self):
        event = dict(kind='again', happened=1798107000)
        case = dict(state='done', why='account', due=1798107000, reply='ộ'*(cases.REPLY_BYTES//3), returned=False,
                    version=99, events=[event]*cases.SHOWN_EVENTS)
        steps = [dict(state='transferring', happened=1798107000)]*6
        row = dict(id=99999, state='paid', amount=10**12, bank='N'*30, suffix='6789', created=1798107000,
                   updated=1798107000, reason=None, reference='R'*64, can_report=True, events=steps, case=case)
        self.assertLess(len(json.dumps([row]*31, ensure_ascii=False).encode()), 64000)

    def test_updates_only_say_that_a_report_exists(self):
        self.paid()
        scope = self.bind()
        self.send(scope)
        for result in (self.links.page('user'), self.links.orders('user')):
            rows = [r for r in result['payout_updates'] if r['id'] == 1]
            self.assertTrue(rows)
            for r in rows:
                self.assertEqual((r['case'], r['can_report']), ({'state': 'new'}, False))

    def test_long_history_keeps_the_latest_steps(self):
        self.paid()
        scope = self.bind()
        self.send(scope)
        for _ in range(cases.SHOWN_EVENTS):
            self.answer()
            self.send(scope, version=self.case()['version'])
        shown = pay.customer(self.links, 'user')['withdrawals'][0]['case']['events']
        self.assertEqual((len(shown), shown[-1]['kind']), (cases.SHOWN_EVENTS, 'again'))
        self.assertEqual(len(self.case()['events']), 1+2*cases.SHOWN_EVENTS)

    def test_database_refuses_shortcuts(self):
        self.paid()
        self.request()
        insert = "INSERT INTO payout_cases(payout,state,why,note,via,opened) VALUES(?,'new','unseen','','app',1)"
        with pay.writer(self.path) as db:
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute(insert, (2,))
            db.execute(insert, (1,))
            for statement in ("DELETE FROM payout_cases", "UPDATE payout_cases SET note='x'",
                              "UPDATE payout_cases SET state='done',version=version+1"):
                with self.subTest(statement), self.assertRaises(sqlite3.IntegrityError):
                    db.execute(statement)
        with pay.writer(self.path):
            pass  # Installing again changes nothing.
        self.assertEqual(self.store.db.execute('SELECT count(*) FROM payout_cases').fetchone()[0], 1)

    def test_transfer_that_was_never_sent_returns_the_hold_once(self):
        before = self.balance()
        self.request()
        self.admin('process')
        with self.assertRaises(InputError):
            self.admin('unsent', note='Tên không khớp')
        with patch.object(qr, 'render', return_value='image'):
            self.admin('qr')
            self.admin('start')
        for change in (dict(checked=False), dict(note='x'), dict(actor=43)):
            with self.subTest(change), self.assertRaises(InputError):
                self.admin('unsent', **dict(dict(note='Tên không khớp'), **change))
        self.assertLess(self.balance(), before)
        self.admin('unsent', note='Tên không khớp')
        self.assertEqual(self.balance(), before)
        row = self.console.snapshot(42)['payouts'][0]
        self.assertEqual([e['state'] for e in row['events']][-3:], ['transferring', 'uncertain', 'declined'])
        # The customer is not told about a review that never happened.
        self.bind()
        shown = pay.customer(self.links, 'user')['withdrawals'][0]
        self.assertEqual([e['state'] for e in shown['events']][-2:], ['transferring', 'declined'])
        for steps in (True, False):
            self.assertNotIn('uncertain', [r['transition'] for r in pay.inbox(self.store.db, 3, steps)])
        self.request()
        self.admin('process', 2)
        with patch.object(qr, 'render', return_value='image'):
            self.admin('qr', 2)
            self.admin('start', 2)
        self.admin('uncertain', 2)
        self.assertIn('uncertain', [r['transition'] for r in pay.inbox(self.store.db, 3)])
        self.admin('failed', 2, note='Ngân hàng báo thất bại')
        self.assertEqual(self.balance(), before)
        with self.assertRaises(InputError):
            self.admin('unsent', note='Tên không khớp')
        self.assertEqual(self.balance(), before)

    def test_telegram_report_answer_and_reopen(self):
        self.paid()
        home = self.tg('/rut')
        ask = self.tg(code=self.button(home, 'Chưa nhận được tiền · L1'))
        for text in ('L1', 'HOANPHI L1', 'REF001', '6789'):
            self.assertIn(text, ask['text'])
        self.assertNotIn(ACCOUNT, ask['text'])
        sent = self.tg(code=self.button(ask, cases.REASONS['unseen']))
        self.assertIn('Đã gửi', sent['text'])
        self.assertEqual((self.case()['via'], self.case()['why']), ('telegram', 'unseen'))
        self.assertIn('Đã gửi', self.tg('/rut l1')['text'])
        self.answer()
        view = self.tg(code=self.button(self.tg('/rut'), 'Xem yêu cầu L1'))
        self.assertIn('Đã chuyển thành công.', view['text'])
        again = self.tg(code=self.button(view, 'Vẫn chưa nhận được tiền'))
        self.tg(code=self.button(again, cases.REASONS['account']))
        self.assertEqual([e['kind'] for e in self.case()['events']], ['sent', 'done', 'again'])
        # The first button is still in the chat and must not count as another report.
        self.tg(code='rut:unseen:1:0')
        self.assertEqual(len(self.case()['events']), 3)
        for code in ('rut:case:0', 'rut:unseen:1', 'rut:unseen:1:x', 'rut:case:1 OR 1'):
            self.api.reset_mock()
            self.ui.dispatch(self.api, {'update_id': 1, 'callback_query': {'id': 'cb', 'data': code,
                'from': {'id': 3}, 'message': {'chat': {'type': 'private', 'id': 3}}}})
            self.assertFalse(self.api.call.called, code)

    def test_telegram_finds_a_payout_without_a_saved_bank(self):
        self.paid()
        self.tg('/nganhang xoa')
        self.assertIn('Lệnh rút L1', self.tg('/rut L1')['text'])
        self.assertIn('Không tìm thấy', self.tg('/rut L77')['text'])
        self.assertIn('Lệnh rút L1', self.tg(code=self.button(self.tg('/withdrawals'), 'L1 · Đã chuyển khoản'))['text'])


if __name__ == '__main__':
    unittest.main()
