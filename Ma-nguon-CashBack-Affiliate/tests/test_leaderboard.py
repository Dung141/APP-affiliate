import json
import sqlite3
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from unittest.mock import Mock, patch

from cashback import accounts, android_wallet, leaderboard as board, live_payout as pay, order_fees, order_inbox, settlement, \
    wallet_ledger
from cashback.admin_console import Console
from cashback.android_links import AndroidLinks, configured_links
from cashback.api_reader import ApiError
from cashback.core import InputError
from cashback.live import LiveUI
from cashback.live_store import LiveStore
from cashback.product import VIETNAM


def at(month, day, hour=12):
    return int(datetime(2026 if month > 2 else 2027, month, day, hour, tzinfo=VIETNAM).timestamp())


class LeaderboardTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / 'live.sqlite3'
        self.provider = Mock(aff_id='123')
        self.store = LiveStore(self.path, self.provider, 8000, '1')
        self.addCleanup(self.store.close)
        self.tags, self.orders = {}, {}
        for owner in (3, 4, 5, 6, 42):
            self.store.register(owner)
        for number, owner in enumerate((3, 4, 5, 6, 42)):
            self.provider.create_link.return_value = (f'https://s.shopee.vn/link{number}', '12')
            self.store.create_link(owner, 'https://shopee.vn/product/123/456', f'r{number}')
            self.tags[owner] = self.store.db.execute('SELECT tag FROM live_links WHERE owner=?', (owner,)).fetchone()[0]
        self.console = Console(self.path, {42}, 8000)
        self.pairs = self.console.pairs
        self.links = AndroidLinks(self.path, self.pairs, self.provider, 8000, admins={42})

    def order(self, checkout, owner, net, when, **change):
        """The provider always returns the whole report, so earlier orders stay in it."""
        self.orders[checkout] = dict(dict(checkout_id=str(checkout), utm_content=self.tags[owner], status_code='completed',
                                          commission_status='approved', affiliate_net_commission=str(net)), **change)
        self.sync(when)

    def sync(self, when):
        self.provider.pages.return_value = [list(self.orders.values())]
        with patch('time.time', return_value=when):
            list(self.store.sync_pages())

    def cancelled(self, checkout, owner, when):
        self.order(checkout, owner, 10000, when, status_code='cancelled')
        # SQLite stamps the event with the real clock.
        with self.store.db:
            self.store.db.execute('UPDATE live_order_events SET happened=? WHERE checkout=?', (when, str(checkout)))

    def december(self):
        self.order(101, 3, 10000, at(12, 4))
        self.order(102, 3, 10000, at(12, 4))
        self.order(103, 4, 15000, at(12, 11))
        self.order(104, 5, 5000, at(12, 12))
        self.order(105, 6, 1000, at(12, 31, 23))
        self.order(106, 42, 90000, at(12, 20))

    def rows(self, month='2026-12'):
        return [(r['owner'], r['place'], r['amount'], r['orders'], r['prize'])
                for r in board.standings(self.store.db, month, {42})]

    def month(self, now, month='2026-12'):
        return next(m for m in board.snapshot(self.store.db, self.console, now=now) if m['month'] == month)


    def test_a_cut_product_name_says_so(self):
        db = self.store.db
        for name, shown in (('a' * 60, 'a' * 60), ('a' * 61, 'a' * 59 + '…'), ('a' * 58 + ' bc', 'a' * 58 + '…'), (None, None)):
            self.assertEqual(db.execute(f"SELECT {order_fees.short_name('?1')}", (name,)).fetchone()[0], shown)

    def test_lists_carry_the_shopee_order_code_of_the_owner_only(self):
        self.bind(3, 'an')
        self.bind(4, 'binh')
        self.order(700101, 3, 10000, at(12, 4))
        self.order(700102, 3, 10000, at(12, 5))
        self.order(700103, 4, 10000, at(12, 5))
        db = self.store.db
        with db:
            db.execute("UPDATE live_order_details SET order_sn='251204abx7k2qp' WHERE checkout='700101'")
            db.execute("UPDATE live_order_details SET order_sn='251205ZZZZZ9' WHERE checkout='700103'")
        items = {i['suffix']: i for i in board.view(self.links, 'an', now=at(12, 24))['mine']['items']}
        self.assertEqual({k: i['order_ref'] for k, i in items.items()}, {'700101': 'X7K2QP', '700102': None})
        self.assertTrue(all('checkout' not in i for i in items.values()))
        opened = self.links.notification('an', str(items['700101']['order_event']))['order']
        self.assertEqual((opened['checkout_id'], opened['order_sn']), ('700101', '251204abx7k2qp'))
        with self.assertRaises(ApiError):
            self.links.notification('binh', str(items['700101']['order_event']))
        cash = {r['suffix']: r for r in android_wallet.cash_history(db, 3, 'cash', None)['items']}
        self.assertEqual({k: r['order_ref'] for k, r in cash.items()}, {'700101': 'X7K2QP', '700102': None})
        self.assertTrue(all('checkout' not in r for r in cash.values()))
        self.assertEqual({r['order_ref'] for r in order_inbox.recent(db, 3)}, {'X7K2QP', None})
        self.assertEqual({r['order_ref'] for r in order_inbox.recent(db, 4)}, {'ZZZZZ9'})
        with db:
            db.execute("UPDATE live_orders SET disputed=1 WHERE checkout='700101'")
        held = next(r for r in android_wallet.cash_history(db, 3, 'cash', None)['items'] if r['suffix'] == '700101')
        self.assertEqual((held['order_event'], held['order_ref']), (None, None))

    def test_an_older_database_without_order_codes_still_answers(self):
        self.order(700101, 3, 10000, at(12, 4))
        self.assertEqual(order_fees.references(self.store.db, []), {})
        self.assertEqual(order_fees.references(sqlite3.connect(':memory:'), ['700101']), {})

    def approve(self, now=None, month='2026-12', actor=42, seen=None):
        now = now or at(1, 5)
        return board.approve(self.console, actor, month, seen or self.month(now, month)['revision'], now=now)

    def wallet(self, owner):
        return settlement.wallet(self.store.db, owner)

    def bind(self, owner, subject):
        token, _ = self.pairs.claim(owner, self.pairs.issue(subject)['code'])
        self.pairs.decide(owner, token, True)

    def test_month_arithmetic_uses_vietnam_time(self):
        self.assertEqual(board.shift('2026-12', 1), '2027-01')
        self.assertEqual(board.shift('2027-01', -1), '2026-12')
        self.assertEqual(board.shift('2026-12', -12), '2025-12')
        self.assertEqual(board.month_of(board.starts('2027-01') - 1), '2026-12')
        self.assertEqual(board.month_of(board.starts('2027-01')), '2027-01')
        self.assertEqual(board.pays_from('2026-12'), at(1, 5, 0))

    def test_ranks_by_credited_money_and_leaves_out_admins(self):
        self.december()
        self.assertEqual(self.rows(), [(3, 1, 14112, 2, 1411), (4, 2, 10584, 1, 741), (5, 3, 3528, 1, 176),
                                       (6, 4, 706, 1, 0)])
        self.assertEqual(self.rows('2027-01'), [])

    def test_waiting_cancelled_and_held_orders_do_not_count(self):
        self.december()
        self.order(107, 6, 50000, at(12, 21), commission_status='pending')
        self.order(108, 6, 50000, at(12, 21), status_code='cancelled')
        self.assertEqual(self.rows()[-1], (6, 4, 706, 1, 0))
        self.order(101, 3, 10000, at(12, 22), status_code='cancelled')
        self.assertEqual(self.rows()[:2], [(4, 1, 10584, 1, 1058), (3, 2, 7056, 1, 494)])
        self.assertEqual(self.month(at(12, 23))['held'], 1)
        # A restored order returns to the month of its first credit, once.
        self.order(101, 3, 10000, at(1, 2))
        self.assertEqual(self.rows()[0], (3, 1, 14112, 2, 1411))
        self.assertEqual(self.rows('2027-01'), [])

    def test_equal_money_shares_the_place(self):
        for checkout, owner in ((101, 3), (102, 4), (103, 5)):
            self.order(checkout, owner, 10000 if owner != 5 else 5000, at(12, 4))
        self.assertEqual([r[1] for r in self.rows()], [1, 1, 3])
        self.assertEqual([r[4] for r in self.rows()], [706, 706, 176])

    def test_prize_never_exceeds_what_the_shop_keeps(self):
        with self.store.db:
            self.store.db.execute('UPDATE live_links SET bps=10000 WHERE owner=3')
            self.store.db.execute('UPDATE live_links SET bps=9000 WHERE owner=4')
        self.order(101, 3, 100000, at(12, 4))
        self.order(102, 4, 100000, at(12, 4))
        # 100%: only the 2% service fee is kept. 90%: 10% margin and the fee cover the prize.
        self.assertEqual(self.rows(), [(3, 1, 88200, 1, 2000), (4, 2, 79380, 1, 5557)])

    def test_locked_account_is_not_ranked(self):
        self.december()
        user = self.console.alias(3)
        accounts.change(self.console, 42, user, 0, 'locked', True, 'check')
        self.assertEqual([r[0] for r in self.rows()], [4, 5, 6])

    def test_approval_credits_each_prize_once(self):
        self.december()
        before = {owner: self.wallet(owner)['available_vnd'] for owner in (3, 4, 5, 6, 42)}
        ledger = self.store.db.execute('SELECT count(*) FROM live_ledger').fetchone()[0]
        self.sync(at(1, 5))
        self.approve()
        after = {owner: self.wallet(owner)['available_vnd'] for owner in before}
        self.assertEqual({o: after[o] - before[o] for o in before}, {3: 1411, 4: 741, 5: 176, 6: 0, 42: 0})
        self.assertEqual((self.wallet(3)['credited_vnd'], self.wallet(3)['bonus_vnd']), (14112, 1411))
        self.assertNotIn('bonus_vnd', self.wallet(6))
        for _ in range(2):
            with self.assertRaisesRegex(InputError, 'đã chốt'):
                self.approve()
        self.assertEqual(after, {owner: self.wallet(owner)['available_vnd'] for owner in before})
        self.assertEqual(self.store.db.execute('SELECT count(*) FROM live_ledger').fetchone()[0], ledger)
        self.assertTrue(wallet_ledger.audit(self.store.db, settlement.entries(self.store.db)).balanced)
        audit = self.console.snapshot(42)['audit']
        self.assertTrue(audit['reconciled'])
        self.assertEqual(audit['bonus'], 2328)

    def test_two_approvals_at_once(self):
        self.december()
        self.sync(at(1, 5))
        seen = self.month(at(1, 5))['revision']

        def attempt(_):
            try:
                return self.approve(seen=seen)
            except (InputError, sqlite3.OperationalError):
                return None
        with ThreadPoolExecutor(4) as pool:
            done = [r for r in pool.map(attempt, range(4)) if r]
        self.assertEqual(len(done), 1)
        self.assertEqual(settlement.prizes(self.store.db), 2328)

    def test_approval_waits_for_the_fifth_a_sync_and_an_unchanged_list(self):
        self.december()
        with self.assertRaisesRegex(InputError, 'ngày 5'):
            self.approve(at(1, 4, 23))
        self.assertFalse(self.month(at(1, 5))['ready'])
        with self.assertRaisesRegex(InputError, 'đồng bộ'):
            self.approve()
        self.sync(at(1, 5))
        self.assertTrue(self.month(at(1, 5))['ready'])
        seen = self.month(at(1, 5))['revision']
        self.order(103, 4, 15000, at(1, 5), status_code='cancelled')
        with self.assertRaisesRegex(InputError, 'đã thay đổi'):
            self.approve(seen=seen)
        with self.assertRaises(PermissionError):
            self.approve(actor=3)
        for bad in ('2026-13', '2026-1', '', None, "2026-12' OR 1"):
            with self.assertRaises(InputError):
                board.approve(self.console, 42, bad, 'x', now=at(1, 5))
        with self.assertRaisesRegex(InputError, 'chưa có ai'):
            board.approve(self.console, 42, '2026-11', 'x', now=at(1, 5))
        self.assertEqual(settlement.prizes(self.store.db), 0)

    def test_failed_sync_blocks_approval(self):
        self.december()
        self.sync(at(1, 5))
        with self.store.db:
            self.store.db.execute("INSERT OR REPLACE INTO live_health VALUES('sync','network',1,1,NULL,'',0)")
        self.assertFalse(self.month(at(1, 5))['ready'])
        with self.assertRaisesRegex(InputError, 'bị lỗi'):
            self.approve()
        with self.store.db:
            self.store.db.execute("UPDATE live_health SET failures=0 WHERE channel='sync'")
        self.approve()

    def test_unknown_administrators_make_the_board_unavailable(self):
        self.december()
        self.bind(3, 'an')
        base = dict(ADDLIVETAG_API_KEY='x', ADDLIVETAG_AFF_ID='123')
        for ids in (dict(ALLOWED_USER_IDS='bad', ADMIN_USER_IDS='42'), {}, dict(ALLOWED_USER_IDS='42,3')):
            links = configured_links(self.path, self.pairs, dict(base, **ids))
            with self.assertRaises(ApiError) as caught:
                board.view(links, 'an', now=at(12, 24))
            self.assertEqual(caught.exception.status, 503)
            self.assertEqual(links.balance('an')['mode'], 'LIVE')
        links = configured_links(self.path, self.pairs, dict(base, ADMIN_USER_IDS='42'))
        self.assertEqual(len(board.view(links, 'an', now=at(12, 24))['rows']), 4)

    def test_manual_receipt_deductions_reduce_the_prize(self):
        self.december()
        db = self.store.db
        first = db.execute("SELECT batch FROM live_credits WHERE checkout='103'").fetchone()[0]

        def receipt(deductions):
            db.execute('PRAGMA foreign_keys=OFF')
            for trigger in [r[0] for r in db.execute(
                    "SELECT name FROM sqlite_master WHERE type='trigger' AND tbl_name='live_settlements'")]:
                db.execute(f'DROP TRIGGER {trigger}')
            with db:
                db.execute('UPDATE live_settlements SET received=?,deductions=?,actor=42 WHERE batch=?',
                           (15000 - deductions, deductions, first))
        # Owner 4 has 15.000 commission: the shop keeps 3.000 + 240 and the prize is 741.
        for deductions, prize in ((1000, 741), (3000, 240), (5000, 0)):
            receipt(deductions)
            self.assertEqual(self.rows()[1], (4, 2, 10584, 1, prize))

    def test_cancelled_orders_belong_to_the_month_they_were_cancelled(self):
        self.december()
        self.bind(3, 'an')
        self.cancelled(108, 3, at(12, 21))
        self.assertEqual(board.view(self.links, 'an', now=at(12, 24))['mine']['waiting']['cancelled'], 1)
        self.assertEqual(board.view(self.links, 'an', now=at(1, 2))['mine']['waiting']['cancelled'], 0)

    def test_nicknames_are_assigned_after_the_wallet_database_is_released(self):
        self.december()
        self.bind(3, 'an')
        real, original = board.names, self.links.account
        open_now = []

        @contextmanager
        def account(subject):
            with original(subject) as value:
                open_now.append(1)
                try:
                    yield value
                finally:
                    open_now.pop()

        def names(pairs, owners):
            self.assertFalse(open_now)
            return real(pairs, owners)
        with patch.object(self.links, 'account', account), patch.object(board, 'names', names):
            self.assertEqual(len(board.view(self.links, 'an', now=at(12, 24))['rows']), 4)

    def test_nicknames_grow_when_every_short_one_is_taken(self):
        with patch.object(board, 'ANIMALS', ('Mèo',)), patch.object(board, 'COLOURS', ('Cam',)):
            given = board.names(self.pairs, range(1000, 1200))
        self.assertEqual(len(set(given.values())), 200)
        self.assertEqual(board.names(self.pairs, [1000]), {1000: given[1000]})

    def test_old_history_cursor_still_works_after_a_prize(self):
        self.december()
        ids = [r['movement_id'] for r in android_wallet.cash_history(self.store.db, 3, 'cash', None)['items']]
        self.sync(at(1, 5))
        self.approve()
        after = [r['movement_id'] for r in android_wallet.cash_history(self.store.db, 3, 'cash', None)['items']]
        self.assertEqual(after[1:], ids)
        rest = android_wallet.cash_history(self.store.db, 3, 'cash', str(after[0]))['items']
        self.assertEqual([r['movement_id'] for r in rest], ids)

    def test_closed_month_is_frozen(self):
        self.december()
        self.sync(at(1, 5))
        self.approve()
        frozen = self.rows()
        self.order(101, 3, 10000, at(1, 8), status_code='cancelled')
        self.assertEqual(self.rows(), frozen)
        for sql in ('UPDATE live_board_rows SET prize=1', 'DELETE FROM live_board_rows',
                    'DELETE FROM live_board_months', 'UPDATE live_board_months SET closed=1'):
            with self.assertRaises(sqlite3.DatabaseError), self.store.db:
                self.store.db.execute(sql)
        month = self.month(at(1, 9))
        self.assertEqual((month['closed'], month['ready'], len(month['rows'])), (at(1, 5), False, 4))

    def test_prize_in_history_and_withdrawal(self):
        self.december()
        self.sync(at(1, 5))
        self.approve()
        rows = android_wallet.cash_history(self.store.db, 3, 'cash', None)['items']
        self.assertEqual([(r['kind'], r['delta_vnd'], r['prize_month'], r['place']) for r in rows],
                         [('prize', 1411, '2026-12', 1), ('credit', 7056, None, None), ('credit', 7056, None, None)])
        self.assertEqual(sum(r['delta_vnd'] for r in rows), self.wallet(3)['available_vnd'])
        self.assertEqual(len({r['movement_id'] for r in rows}), 3)
        self.assertEqual(rows[0]['kind'], android_wallet.cash_history(self.store.db, 3, 'in', None)['items'][0]['kind'])
        self.assertEqual(android_wallet.cash_history(self.store.db, 3, 'out', None)['items'], [])
        self.assertEqual([r['kind'] for r in android_wallet.cash_history(self.store.db, 6, 'cash', None)['items']], ['credit'])
        with pay.writer(self.path) as db:
            target = dict(bank='MB', number='00123456789', holder='TEST NAME')
            pay.reserve(db, self.path, 3, 'a'*64, 15523, target, at(1, 6))
            with self.assertRaises(ApiError):
                pay.reserve(db, self.path, 3, 'b'*64, 1, target, at(1, 6))
        funds = self.wallet(3)
        self.assertEqual((funds['available_vnd'], funds['reserved_vnd'], funds['deficit_vnd']), (0, 15523, 0))
        self.assertTrue(self.console.snapshot(42)['audit']['reconciled'])

    def test_telegram_wallet_and_ledger_show_the_prize(self):
        self.december()
        ui = LiveUI(self.store, {42}, pairing=self.pairs)
        self.assertNotIn('Thưởng xếp hạng', ui.reply(3, '/balance', 1))
        self.sync(at(1, 5))
        self.approve()
        text = ui.reply(3, '/balance', 2)
        self.assertIn('Thưởng xếp hạng đã cộng · 1.411', text)
        self.assertIn('Đã duyệt, chờ đối soát · 0', text)
        self.assertIn('15.523', text)
        self.assertIn('2.328', ui.reply(42, '/ledger', 3))

    def test_app_view_shows_everyone_by_nickname_only(self):
        self.december()
        for owner, subject in ((3, 'an'), (6, 'be'), (42, 'admin')):
            self.bind(owner, subject)
        first = board.view(self.links, 'an', now=at(12, 24))
        self.assertEqual([(r['place'], r['amount_vnd'], r['prize_vnd'], r['prize_bps'], r['me']) for r in first['rows']],
                         [(1, 14112, 1411, 1000, True), (2, 10584, 741, 700, False), (3, 3528, 176, 500, False),
                          (4, 706, 0, 0, False)])
        self.assertEqual((first['me']['place'], first['gap_vnd'], first['excluded'], first['closed_at']), (1, None, False, None))
        self.assertEqual((first['mine']['credited_vnd'], first['mine']['orders'], first['mine']['previous_vnd']), (14112, 2, 0))
        other = board.view(self.links, 'be', now=at(12, 24))
        self.assertEqual([r['name'] for r in other['rows']], [r['name'] for r in first['rows']])
        self.assertEqual(len({r['name'] for r in first['rows']}), 4)
        self.assertEqual(other['gap_vnd'], 3528 - 706)
        # No order, account or Telegram number of another customer.
        public = json.dumps(other['rows'])
        for private in ('owner', 'tag', 'checkout', 'KH-', 'bps":"'):
            self.assertNotIn(private, public)
        self.assertEqual(set(other['rows'][0]), {'place', 'name', 'amount_vnd', 'orders', 'prize_vnd', 'prize_bps', 'me'})
        admin = board.view(self.links, 'admin', now=at(12, 24))
        self.assertTrue(admin['excluded'])
        self.assertIsNone(admin['me'])
        self.assertEqual((len(admin['rows']), admin['mine']['orders']), (4, 1))
        with self.assertRaises(ApiError):
            board.view(self.links, 'an', 'all')
        with self.assertRaises(ApiError):
            board.view(self.links, 'stranger')

    def test_app_view_of_waiting_and_previous_month(self):
        self.december()
        self.bind(3, 'an')
        self.order(107, 3, 10000, at(1, 3), commission_status='pending')
        self.cancelled(108, 3, at(1, 3))
        now = board.view(self.links, 'an', now=at(1, 6))
        self.assertEqual((now['month'], now['rows'], now['me'], now['mine']['previous_vnd']), ('2027-01', [], None, 14112))
        self.assertEqual(now['mine']['waiting'], dict(amount_vnd=7056, orders=1, cancelled=1))
        last = board.view(self.links, 'an', 'previous', now=at(1, 6))
        self.assertEqual((last['month'], last['me']['place'], last['closed_at']), ('2026-12', 1, None))
        self.assertIsNone(last['mine']['waiting'])
        self.sync(at(1, 5))
        self.approve()
        self.assertEqual(board.view(self.links, 'an', 'previous', now=at(1, 6))['closed_at'], at(1, 5))

    def test_only_ten_rows_but_own_place_is_kept(self):
        for owner in range(100, 111):
            self.store.register(owner)
            self.provider.create_link.return_value = (f'https://s.shopee.vn/more{owner}', '12')
            self.store.create_link(owner, 'https://shopee.vn/product/123/456', f'm{owner}')
            self.tags[owner] = self.store.db.execute('SELECT tag FROM live_links WHERE owner=?', (owner,)).fetchone()[0]
            self.orders[owner] = dict(checkout_id=str(owner), utm_content=self.tags[owner], status_code='completed',
                                      commission_status='approved', affiliate_net_commission=str(owner*100))
        self.sync(at(12, 4))
        self.bind(100, 'last')
        view = board.view(self.links, 'last', now=at(12, 24))
        self.assertEqual((len(view['rows']), view['participants'], view['me']['place']), (10, 11, 11))
        self.assertFalse(any(r['me'] for r in view['rows']))


if __name__ == '__main__':
    unittest.main()
