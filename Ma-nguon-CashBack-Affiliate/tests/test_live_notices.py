"""Private order updates. Only local fixtures and a fake Telegram transport."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from cashback import live_notices
from cashback.addlivetag import ProviderError
from cashback.live import LiveUI
from cashback.live_store import LiveStore
from cashback.telegram_api import TelegramError


class OrderNoticeTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / 'test.db'
        self.provider = Mock(aff_id='11')
        self.api = Mock()
        self.open()
        for owner in (41, 42):
            self.store.register(owner)
        with self.store.db:
            self.store.db.execute("UPDATE live_settings SET account='22'")
            self.store.db.executemany("INSERT INTO live_links VALUES(?,?,?,?,?,1)", [
                ('a', 41, 'tg:1', 'https://s.shopee.vn/exampleA', 8025),
                ('b', 42, 'tg:2', 'https://s.shopee.vn/exampleB', 5000)])
        self.addCleanup(lambda: self.store.close())

    def open(self):
        self.store = LiveStore(self.path, self.provider, 10000, '33')
        self.ui = LiveUI(self.store, set())
        self.ui.next_sync = 10**12

    def command(self, owner=41, text='/notify on'):
        return self.ui.reply(owner, text, 1)

    def order(self, state='pending', net=10000, key='123456789', tag='a', label=''):
        return dict(checkout_id=key, utm_content=tag+'----', status_code=state,
                    affiliate_net_commission=net, commission_status=label)

    def sync(self, *rows):
        self.provider.pages.return_value = [list(rows)]
        list(self.store.sync_pages())

    def count(self):
        return self.store.db.execute('SELECT count(*) FROM live_order_notices').fetchone()[0]

    def deliver(self):
        self.api.reset_mock()
        self.assertEqual(self.ui.deliver_notices(self.api), 1)
        self.api.call.assert_called_once()
        self.assertEqual(self.api.call.call_args.args[0], 'sendMessage')
        return self.api.call.call_args.args[1]

    def test_default_off_no_backfill_or_spoofed_preference(self):
        self.assertIn('đang tắt', self.command(41, '/notify'))
        self.assertIn('/start', self.command(99))
        self.assertIn('Dùng /notify', self.command(41, '/notify on 42'))
        for mode, chat_id in [('group', 41), ('private', 42)]:
            self.ui.dispatch(self.api, dict(update_id=1, message={
                'from': {'id': 41}, 'chat': {'id': chat_id, 'type': mode}, 'text': '/notify on'}))
        self.api.call.assert_not_called()
        self.sync(self.order())
        self.assertEqual(self.count(), 0)
        self.command()
        self.command()
        self.sync(self.order())
        self.assertEqual(self.count(), 0)

    def test_only_owner_gets_verified_estimate_and_no_duplicate(self):
        self.command()
        rows = [self.order('paid'), self.order(key='2', tag='b'), self.order(key='3', tag='missing')]
        self.sync(*rows)
        self.assertEqual(self.count(), 1)
        payload = self.deliver()
        self.assertEqual(payload['chat_id'], 41)
        self.assertIn('7.078 đ', payload['text'])
        self.assertIn('Khách đã trả tiền', payload['text'])
        self.assertIn('#…456789', payload['text'])
        self.assertIn('#…456789', self.command(41, '/orders'))
        for secret in ('123456789', 'https://', '10.000 đ', 'đã nhận tiền'):
            self.assertNotIn(secret, payload['text'])
        self.sync(*rows)
        self.assertEqual(self.count(), 0)

    def test_missing_zero_changes_commission_and_cancel(self):
        self.command()
        self.sync(self.order(net=None))
        self.assertIn('chờ số liệu', self.deliver()['text'])
        self.sync(self.order(net=0))
        self.assertIn('0 đ', self.deliver()['text'])
        self.sync(self.order(net=0, label='updated'))
        self.assertIn('hoa hồng đã thay đổi', self.deliver()['text'])
        self.sync(self.order('completed', net=20000))
        self.assertIn('14.156 đ', self.deliver()['text'])
        self.sync(self.order('cancelled'))
        self.assertIn('không được tính', self.deliver()['text'])
        self.sync(self.order('cancelled'))
        self.assertEqual(self.count(), 0)

    def test_prior_state_restored_before_delivery(self):
        self.command()
        self.sync(self.order())
        self.sync(self.order('completed'))
        self.assertEqual(self.count(), 1)
        self.assertIn('Hoàn thành', self.deliver()['text'])
        self.sync(self.order('cancelled'))
        self.sync(self.order('completed'))
        self.assertEqual(self.count(), 0)

    def test_missing_or_conflicting_rows_cancel_delivery(self):
        self.command()
        self.command(42)
        self.sync(self.order(), self.order(key='2', tag='b'))
        self.assertEqual(self.count(), 2)
        self.sync(self.order(tag='b'))
        self.assertEqual(self.count(), 0)
        self.ui.deliver_notices(self.api)
        self.api.call.assert_not_called()

    def test_opt_out_removes_only_own_pending_notifications(self):
        self.command()
        self.command(42)
        self.sync(self.order(), self.order(key='2', tag='b'))
        self.assertIn('đang tắt', self.command(41, '/notify off'))
        self.assertEqual(self.count(), 1)
        sent = self.deliver()
        self.assertEqual(sent['chat_id'], 42)
        self.assertIn('4.410 đ', sent['text'])
        self.assertEqual(self.store.totals(41)['share'], 7078)

    def test_no_delivery_during_paging_or_on_invalid_snapshot(self):
        self.command()
        self.ui.next_sync = 0
        self.provider.pages.return_value = [[self.order()], [self.order()]]
        self.ui.deliver_notices(self.api)
        self.assertEqual(self.count(), 0)
        with self.assertRaises(ProviderError):
            list(self.ui.job)
        self.assertEqual(self.count(), 0)
        self.assertFalse(self.store.orders(41))
        self.api.call.assert_not_called()

    def test_atomic_rollback(self):
        self.command()
        with patch('cashback.live_store.record', side_effect=RuntimeError):
            with self.assertRaises(RuntimeError):
                self.sync(self.order())
        self.assertEqual(self.count(), 0)
        self.assertFalse(self.store.orders(41))
        self.assertIsNone(self.store.settings()['last_sync'])

    def test_poller_only_delivers_after_last_page_and_never_on_replay(self):
        self.command()
        self.provider.pages.return_value = [[self.order()], [self.order(key='2', tag='b')]]
        # While an order has no code, a cycle also reads the item report after committing the orders.
        def codes(first, second):
            return [[dict(checkout_id='123456789', utm='a----', order_sn=first)],
                    [dict(checkout_id='2', utm='b----', order_sn=second)]]
        cycles = [(codes(None, None), 5, 1),       # Two order pages, commit, two item pages.
                  (codes('CODE01', 'CODE02'), 5, 0),  # Replay that also fills in the codes.
                  (None, 2, 0)]                    # Replay with every code known: no item report.
        for items, waits, sent in cycles:
            self.api.reset_mock()
            self.provider.item_pages.reset_mock()
            self.provider.item_pages.return_value = items
            for _ in range(waits):
                self.ui.next_sync = 0
                self.ui.deliver_notices(self.api)
                self.api.call.assert_not_called()
                self.assertIsNotNone(self.ui.job)
            self.ui.next_sync = 0
            self.ui.deliver_notices(self.api)
            self.assertIsNone(self.ui.job)
            self.assertEqual(self.api.call.call_count, sent)
            self.assertEqual(self.provider.item_pages.call_count, 1 if items else 0)
            self.assertEqual(self.count(), 0)

    def test_network_error_does_not_block_other_recipient_or_leak_data(self):
        self.command()
        self.command(42)
        self.sync(self.order(), self.order(key='2', tag='b'))
        self.api.call.side_effect = TelegramError()
        with self.assertLogs(level='WARNING') as log:
            self.ui.deliver_notices(self.api)
        self.assertNotIn('123456789', str(log.output))
        self.assertEqual(self.count(), 2)
        self.api.call.side_effect = None
        self.assertEqual(self.deliver()['chat_id'], 42)
        self.assertEqual(self.count(), 1)
        self.command(41, '/notify off')
        self.assertEqual(self.count(), 0)

    def test_retry_persists_and_sends_latest_after_restart(self):
        self.command()
        self.sync(self.order())
        self.api.call.side_effect = TelegramError(429, 120)
        with self.assertLogs(level='WARNING'), patch('cashback.live_notices.time.time', return_value=100):
            with self.assertRaises(TelegramError):
                self.ui.deliver_notices(self.api)
        self.store.close()
        self.open()
        self.sync(self.order('cancelled'))
        self.api.call.side_effect = None
        with patch('cashback.live_notices.time.time', return_value=219):
            self.assertFalse(live_notices.deliver_one(self.store.db, self.api))
        with patch('cashback.live_notices.time.time', return_value=220):
            self.assertIn('không được tính', self.deliver()['text'])
        self.assertEqual(self.count(), 0)
        self.store.close()
        self.open()
        self.sync(self.order('cancelled'))
        self.assertEqual(self.count(), 0)

    def test_blocked_chat_unsubscribes_without_harming_other_users(self):
        self.command()
        self.command(42)
        self.sync(self.order(), self.order(key='2'), self.order(key='3', tag='b'))
        self.api.call.side_effect = TelegramError(403)
        with self.assertLogs(level='WARNING'):
            self.ui.deliver_notices(self.api)
        self.assertEqual(self.count(), 1)
        self.assertIn('đang tắt', self.command(41, '/notify'))
        self.api.call.side_effect = None
        self.assertEqual(self.deliver()['chat_id'], 42)
