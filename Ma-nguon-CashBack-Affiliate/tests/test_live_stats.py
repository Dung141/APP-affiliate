import tempfile
import threading
import time
import unittest
from collections import deque
from pathlib import Path
from unittest.mock import Mock, patch
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlsplit

from cashback import live_stats
from cashback.addlivetag import REPORT, AddLiveTag, ProviderError, whole
from cashback.admin_console import Console, reader
from cashback.live import LiveUI
from cashback.live_store import LiveStore
from tests.test_addlivetag import AFF, URL, body, item, link, page

NOW = 1798504000  # 29/12/2026, 07:26 giờ Việt Nam
TODAY = live_stats.day_of(NOW)


def bought(day, hour=12):
    return day * 86400 - 25200 + hour * 3600


def order(tag, key, day, net='1000', status='completed', gmv='20000', qty=1, **more):
    return dict(item(tag, key, status, net), purchase_time=bought(day), gmv=gmv, item_qty=qty, order_count=1, **more)


def total(clicks=5, net=1000, gross=1010, account=31):
    return body(meta=dict(type='orders', page=1, page_size=1, total=1), data=[dict(aff_id=account)],
                summary=dict(clicks=clicks, estimated_total_commission=net,
                             estimated_total_commission_with_mcn=str(gross)))


class StatsTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.now = NOW
        clock = patch('time.time', side_effect=lambda: self.now)
        clock.start()
        self.addCleanup(clock.stop)
        self.path = Path(tmp.name) / 'test.sqlite3'
        self.provider = AddLiveTag('private-value', AFF)
        self.http = self.provider.http = Mock()
        self.store = LiveStore(self.path, self.provider, 8000, '77')
        self.addCleanup(self.store.close)
        self.ui = LiveUI(self.store, {42}, previews=False)
        self.store.register(1)
        self.http.open.return_value = link()
        self.store.create_link(1, URL, 'one')
        self.tag = self.store.db.execute('SELECT tag FROM live_links').fetchone()[0]
        self.began(TODAY - 2)

    def began(self, day):
        with self.store.db:
            self.store.db.execute('UPDATE live_links SET created=?', (bought(day, 9),))

    def sync(self, *rows):
        self.http.open.side_effect = [page(*rows)]
        list(self.store.sync_pages())

    def read(self):
        with reader(self.path) as db:
            return live_stats.snapshot(db)

    def day(self, day):
        return next(d for d in self.read()['days'] if d['day'] == day)

    def fetch(self, *replies, wait=3600):
        self.now += wait
        self.http.open.reset_mock()
        self.http.open.side_effect = replies
        self.provider.calls = {k: deque() for k in self.provider.calls}
        self.refresh = live_stats.Refresh(self.store)
        for tick in range(500):
            if self.refresh.step(self.now + tick) is None:
                break
            if self.refresh.worker:
                self.refresh.worker.join(5)
        else:
            self.fail('refresh did not finish')
        return [parse_qs(urlsplit(c.args[0].full_url).query) for c in self.http.open.call_args_list]

    def test_day_totals_include_unmatched_and_cancelled_orders(self):
        self.assertIsNone(self.read())
        self.sync(order(self.tag, '1', TODAY - 1), order('khac', '2', TODAY - 1, net='500', qty=2),
                  order(self.tag, '3', TODAY - 1, net='900', status='cancelled', gmv='7000'))
        row = self.day(TODAY - 1)
        self.assertEqual((row['orders'], row['cancelled'], row['qty'], row['qty_cancelled']), (3, 1, 4, 1))
        self.assertEqual((row['gmv'], row['gmv_cancelled'], row['net'], row['incomplete']), (47000, 7000, 1500, 0))
        self.assertEqual(row['share'], self.store.totals()['share'])
        self.assertIsNone(row['clicks'])
        self.assertIsNone(row['fee'])
        self.assertEqual(self.read()['first'], TODAY - 2)

    def test_vietnam_midnight_and_full_replacement(self):
        late, early = order(self.tag, '1', TODAY - 1), order(self.tag, '2', TODAY - 1)
        late['purchase_time'], early['purchase_time'] = bought(TODAY - 1, 0) - 1, bought(TODAY - 1, 0)
        self.sync(late, early)
        self.assertEqual([d['day'] for d in self.read()['days']], [TODAY - 2, TODAY - 1])
        self.sync(early)
        self.assertEqual([d['day'] for d in self.read()['days']], [TODAY - 1])

    def test_unusable_display_fields_never_stop_the_money_sync(self):
        odd = order('khac', '2', TODAY, net='1.5', gmv='-4', qty='x')
        undated = dict(order(self.tag, '3', TODAY), purchase_time=0)
        future = dict(order('khac', '4', TODAY), purchase_time=10**12)
        self.sync(order(self.tag, '1', TODAY), odd, undated, future)
        row = self.day(TODAY)
        self.assertEqual((row['orders'], row['net'], row['gmv'], row['incomplete']), (2, 1000, 20000, 1))
        self.assertEqual(self.read()['undated'], 2)
        self.assertEqual(self.store.totals()['n'], 2)

    def test_failed_report_keeps_previous_totals(self):
        self.sync(order(self.tag, '1', TODAY))
        with self.assertRaises(ProviderError):
            self.sync(order(self.tag, '1', TODAY), order(self.tag, '2', TODAY, net='1.5'))
        self.assertEqual(self.day(TODAY)['orders'], 1)

    def zeros(self, count):
        return [total(1, 0, 0) for _ in range(count)]

    def test_clicks_and_fee_come_from_one_request_per_day(self):
        self.sync(order(self.tag, '1', TODAY - 1))
        self.assertIsNone(self.day(TODAY - 1)['fee'])
        asked = self.fetch(total(2, 0, 0), total(5, 1000, 1010), total(1, 0, 0))
        self.assertEqual([(q['from'][0], q['to'][0]) for q in asked],
                         [(str(max(bought(d, 0), bought(TODAY - 2, 9))), str(bought(d, 24) - 1))
                          for d in (TODAY, TODAY - 1, TODAY - 2)])
        self.assertTrue(all(q['account_id'] == ['31'] and q['page_size'] == ['1'] for q in asked))
        row = self.day(TODAY - 1)
        self.assertEqual((row['clicks'], row['fee']), (5, 10))
        self.assertEqual((self.day(TODAY)['clicks'], self.day(TODAY)['fee'], self.day(TODAY)['orders']), (2, 0, 0))

    def test_unfetched_day_with_only_a_cancelled_order_has_no_known_fee(self):
        self.sync(order(self.tag, '1', TODAY, status='cancelled'))
        self.assertEqual((self.day(TODAY)['net'], self.day(TODAY)['fee']), (0, None))

    def test_any_changed_commission_is_fetched_again_first(self):
        self.began(TODAY - 20)
        old = TODAY - 15
        self.sync(order(self.tag, '1', old))
        self.assertEqual(len(self.fetch(*(total(1, 1000, 1010) if TODAY - i == old else total(1, 0, 0)
                                          for i in range(21)))), 21)
        self.assertEqual(self.day(old)['fee'], 10)
        self.assertEqual(self.fetch(wait=60), [])
        self.assertEqual(len(self.fetch(*self.zeros(7))), 7)
        self.sync(order(self.tag, '1', old, net='999'))
        self.assertIsNone(self.day(old)['fee'])
        asked = self.fetch(total(1, 999, 1008), wait=60)
        self.assertEqual([q['from'] for q in asked], [[str(bought(old, 0))]])
        self.assertEqual(self.day(old)['fee'], 9)

    def test_missing_values_are_asked_again_later(self):
        self.began(TODAY - 12)
        self.sync()
        partial = [total(None if i == 9 else 1, 0, 'x' if i == 10 else 0) for i in range(13)]
        self.fetch(*partial)
        self.assertIsNone(self.day(TODAY - 9)['clicks'])
        self.assertIsNone(self.day(TODAY - 10)['fee'])
        self.assertEqual(self.fetch(wait=60), [])
        self.assertEqual(len(self.fetch(*self.zeros(9))), 9)
        self.assertEqual((self.day(TODAY - 9)['clicks'], self.day(TODAY - 10)['fee']), (1, 0))

    def test_hourly_limit_holds_across_syncs(self):
        self.began(TODAY - 49)
        self.sync()
        self.assertEqual(len(self.fetch(*self.zeros(30))), 30)
        self.assertEqual(self.fetch(wait=-110), [])
        self.assertEqual(self.fetch(wait=600), [])
        self.assertEqual(len(self.fetch(*self.zeros(27))), 27)
        self.assertEqual(len(self.read()['days']), 50)

    def test_provider_failure_or_wrong_account_only_stops_the_extras(self):
        self.sync(order(self.tag, '1', TODAY))
        empty = body(meta=dict(type='orders', page=1, page_size=1, total=2), data=[], summary=dict(clicks=3))
        for reply in (TimeoutError('private-value'), total(account=99), body(data=[]), empty):
            with self.assertLogs(level='WARNING') as logs:
                self.fetch(reply)
            self.assertNotIn('private-value', str(logs.output))
        self.assertIsNone(self.day(TODAY)['clicks'])
        self.assertEqual(self.store.totals()['n'], 1)

    def test_sync_by_an_older_bot_hides_outdated_totals(self):
        self.sync(order(self.tag, '1', TODAY))
        self.assertIsNotNone(self.read())
        with self.store.db:
            self.store.db.execute('UPDATE live_settings SET last_sync=last_sync+3600')
        self.assertIsNone(self.read())
        self.assertEqual(live_stats.version(self.store.db), '')

    def test_version_changes_with_a_sync_and_with_each_fetched_day(self):
        self.sync(order(self.tag, '1', TODAY))
        first = live_stats.version(self.store.db)
        self.fetch(total(), *self.zeros(2))
        second = live_stats.version(self.store.db)
        self.fetch(*self.zeros(3))
        third = live_stats.version(self.store.db)
        self.sync(order(self.tag, '1', TODAY))
        self.assertEqual(len({first, second, third, live_stats.version(self.store.db)}), 4)

    def loop(self, clock, *replies, until, notices=True):
        """Polling iterations three seconds apart. Returns how many were needed."""
        self.http.open.side_effect = replies
        for count in range(1, 60):
            with patch('cashback.live.live_notices.deliver_one', return_value=notices):
                self.ui.deliver_notices(Mock())
            clock[0] += 3
            if self.ui.stats and self.ui.stats.worker:
                self.ui.stats.worker.join(5)
            if until():
                return count
        self.fail('not reached')

    def test_customer_messages_and_syncs_come_first(self):
        self.began(TODAY)
        items = body(meta=dict(type='items', page=1, page_size=200, total=0), data=[])
        clock = [500]
        with patch('cashback.live.time.monotonic', side_effect=lambda: clock[0]):
            self.loop(clock, page(order(self.tag, '1', TODAY)), items, until=lambda: self.ui.stats)
            self.http.open.reset_mock()
            with patch('cashback.live.live_notices.deliver_one', return_value=True):
                self.ui.deliver_notices(Mock())
            self.http.open.assert_not_called()
            self.loop(clock, total(4, 1000, 1010), until=lambda: self.ui.stats is None, notices=False)
            self.assertIsNone(self.ui.error)
        self.assertEqual(self.day(TODAY)['clicks'], 4)

    def test_slow_summary_blocks_neither_polling_nor_order(self):
        self.began(TODAY)
        clock, gate = [500], threading.Event()
        self.addCleanup(gate.set)
        items = lambda: body(meta=dict(type='items', page=1, page_size=200, total=0), data=[])
        with patch('cashback.live.time.monotonic', side_effect=lambda: clock[0]):
            self.loop(clock, page(order(self.tag, '1', TODAY)), items(), until=lambda: self.ui.stats)
            self.http.open.side_effect = lambda *a, **k: (gate.wait(10), total())[1]
            with patch('cashback.live.live_notices.deliver_one', return_value=False):
                self.assertEqual([self.ui.deliver_notices(Mock()) for _ in range(3)], [1, 1, 1])
                worker = self.ui.stats.worker
                self.assertTrue(worker.is_alive())
                # A requested sync waits for the running request, then replaces the refresh, even when it fails.
                self.ui.next_sync = 0
                self.ui.deliver_notices(Mock())
                self.assertIsNone(self.ui.job)
                gate.set()
                worker.join(5)
                self.http.open.side_effect = [page(order(self.tag, '1', TODAY, aff_id=99))]
                with self.assertLogs(level='WARNING'):
                    self.ui.deliver_notices(Mock())
                self.assertIsNone(self.ui.stats)
                self.assertIsNotNone(self.ui.error)
        self.assertIsNone(self.day(TODAY)['clicks'])

    def test_hanging_summary_is_abandoned(self):
        self.began(TODAY)
        clock, gate = [500], threading.Event()
        self.addCleanup(gate.set)
        items = body(meta=dict(type='items', page=1, page_size=200, total=0), data=[])
        with patch('cashback.live.time.monotonic', side_effect=lambda: clock[0]):
            self.loop(clock, page(order(self.tag, '1', TODAY)), items, until=lambda: self.ui.stats)
            self.http.open.side_effect = lambda *a, **k: (gate.wait(10), total())[1]
            with patch('cashback.live.live_notices.deliver_one', return_value=False):
                self.ui.deliver_notices(Mock())
                worker = self.ui.stats.worker
                self.ui.next_sync = 0
                self.ui.deliver_notices(Mock())
                self.assertIsNone(self.ui.job)
                clock[0] += live_stats.PATIENCE
                self.http.open.side_effect = [page(order(self.tag, '1', TODAY))]
                self.ui.deliver_notices(Mock())
                self.assertIsNotNone(self.ui.job)
                # Its late reply may still start a cooldown, which must not hold back saving the report.
                gate.set()
                worker.join(5)
                self.provider.cooldown[REPORT] = clock[0] + 9000
                saved = self.store.settings()['last_sync']
                self.now += 60
                self.ui.next_sync = 0
                self.ui.sync_step()
                self.assertGreater(self.store.settings()['last_sync'], saved)
        self.assertIsNone(self.day(TODAY)['clicks'])

    def test_late_reply_is_dropped_but_its_pause_counts(self):
        self.began(TODAY)
        self.sync(order(self.tag, '1', TODAY))
        clock = [500]
        with patch('time.monotonic', side_effect=lambda: clock[0]):
            for reply in (total(), HTTPError('x', 429, '', {'Retry-After': '30'}, None)):
                self.ui.stats = live_stats.Refresh(self.store)
                self.http.open.side_effect = [reply]
                self.ui.stats.step(clock[0])
                self.ui.stats.worker.join(5)
                clock[0] += live_stats.PATIENCE
                self.provider.cooldown = {k: v + live_stats.PATIENCE for k, v in self.provider.cooldown.items()}
                with self.assertLogs(level='WARNING'):
                    self.assertIsNone(self.ui.stats.step(clock[0]))
                self.assertIsNone(self.day(TODAY)['clicks'])
            self.ui.next_sync = 0
            self.http.open.reset_mock()
            self.assertGreater(self.ui.sync_step(), 1)
            self.http.open.assert_not_called()
            self.assertIsNone(self.ui.error)

    def test_requested_sync_waits_for_a_short_provider_pause(self):
        self.began(TODAY)
        for handled in (True, False):
            clock = [500]
            items = body(meta=dict(type='items', page=1, page_size=200, total=0), data=[])
            self.ui = LiveUI(self.store, {42}, previews=False)
            self.provider.cooldown = {}
            with patch('time.monotonic', side_effect=lambda: clock[0]):
                self.loop(clock, page(order(self.tag, '1', TODAY)), items, until=lambda: self.ui.stats)
                self.http.open.side_effect = [HTTPError('x', 429, '', {'Retry-After': '30'}, None)]
                self.ui.stats.step(clock[0])
                self.ui.stats.worker.join(5)
                if handled:
                    with self.assertLogs(level='WARNING'):
                        self.ui.stats_step()
                self.ui.next_sync = 0
                self.http.open.reset_mock()
                self.ui.sync_step()
                self.http.open.assert_not_called()
                self.assertIsNone(self.ui.job)
                self.assertIsNone(self.ui.error)
                clock[0] += 31
                self.http.open.side_effect = [page(order(self.tag, '1', TODAY))]
                self.ui.sync_step()
                self.assertIsNotNone(self.ui.job)
                self.assertIsNone(self.ui.error)
            self.now += 3600

    def test_provider_pause_also_moves_the_next_sync(self):
        self.began(TODAY)
        clock = [500]
        items = body(meta=dict(type='items', page=1, page_size=200, total=0), data=[])
        with patch('time.monotonic', side_effect=lambda: clock[0]):
            self.loop(clock, page(order(self.tag, '1', TODAY)), items, until=lambda: self.ui.stats)
            with self.assertLogs(level='WARNING'):
                self.loop(clock, HTTPError('x', 429, '', {'Retry-After': '9000'}, None),
                          until=lambda: self.ui.stats is None, notices=False)
            clock[0] += 3700
            self.http.open.reset_mock()
            self.ui.sync_step()
            self.http.open.assert_not_called()
        self.assertIsNone(self.store.db.execute("SELECT issue FROM live_health WHERE channel='sync' AND issue!=''").fetchone())

    def test_admin_snapshot_has_totals_without_identifiers(self):
        self.store.register(42)
        self.sync(order(self.tag, '987654', TODAY))
        stats = Console(self.path, {42}, 8000).snapshot(42)['stats']
        self.assertEqual(stats['days'][0]['orders'], 1)
        self.assertEqual(set(stats['days'][0]), {*live_stats.FIELDS, 'day', 'clicks', 'fee'})
        self.assertNotIn('987654', str(stats))

    def test_database_from_an_older_bot_is_reported_as_not_ready(self):
        with self.store.db:
            for name in ('days', 'extras', 'state'):
                self.store.db.execute('DROP TABLE live_report_' + name)
        self.assertIsNone(self.read())

    def test_whole(self):
        for value, expected in [('176000', 176000), (0, 0), ('7.6', 8), (None, None), (True, None), ('-1', None),
                                ('NaN', None), ('x', None), (10**13, None), ([], None)]:
            self.assertEqual(whole(value), expected)


if __name__ == '__main__':
    unittest.main()
