import io
import json
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from threading import Barrier

from cashback.cli import main
from cashback.core import InputError, Service
from cashback.mock_reports import ImportResult, MockConversion


class MockReportTests(unittest.TestCase):
    def setUp(self):
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.db_path = Path(workspace.name) / 'mock.sqlite3'
        self.report_path = self.db_path.with_name('report.json')
        self.service = Service(self.db_path, 8000)
        self.addCleanup(self.service.close)
        self.link = self.service.create_link(1, 'https://shopee.vn/product/1/2', 'a')['id']
        self.other = self.service.create_link(2, 'https://shopee.vn/product/1/3', 'b')['id']

    def test_file_import_updates_reporting_for_the_right_owner(self):
        rows = [
            dict(key='order-a-item-1', revision=1, tracking=self.link, status='paid', commission_vnd=40000),
            dict(key='order-a-item-2', revision=1, tracking=self.link, status='validated', commission_vnd=1000),
            dict(key='order-b', revision=1, tracking=self.other, status='pending', commission_vnd=1000),
            dict(key='missing', revision=1, tracking=None, status='paid', commission_vnd=50000),
            dict(key='unknown', revision=1, tracking='unknown-tracking', status='paid', commission_vnd=60000),
        ]
        self.report_path.write_text(json.dumps({'mode': 'MOCK', 'version': 1, 'reports': rows}), encoding='utf-8')
        args = ['--db', str(self.db_path), '--import-report', str(self.report_path)]
        with redirect_stdout(io.StringIO()) as output:
            main(args)
            main(args)
        self.assertIn('Đã ghép: 3 · Chưa ghép mới/cập nhật: 2', output.getvalue())
        self.assertIn('Trùng: 5', output.getvalue())
        self.assertEqual(self.service.unmatched_mock_conversions(), 2)
        self.assertEqual(self.service.balance(1), {'pending': 0, 'validated': 800, 'paid': 32000, 'cancelled': 0})
        self.assertEqual([row['order_key'] for row in self.service.orders(2)], ['fixture:order-b'])
        self.assertEqual(self.service.balance(2)['paid'], 0)

    def test_newer_cancellation_and_matching_are_persistent(self):
        earlier = MockConversion('a', 1, self.link, 'paid', 40000)
        corrected = MockConversion('a', 2, self.link, 'cancelled', 40000)
        missing = MockConversion('b', 1, None, 'validated', 10000)
        matched = MockConversion('b', 2, self.link, 'validated', 10000)
        self.assertEqual(self.service.import_mock_conversions([earlier, missing]), ImportResult(matched=1, unmatched=1))
        self.assertEqual(self.service.import_mock_conversions([corrected, matched]), ImportResult(matched=2))

        reopened = Service(self.db_path, 10000)
        self.addCleanup(reopened.close)
        self.assertEqual(reopened.import_mock_conversions([earlier, missing]), ImportResult(stale=2))
        self.assertEqual(reopened.unmatched_mock_conversions(), 0)
        self.assertEqual(reopened.balance(1), {'pending': 0, 'validated': 8000, 'paid': 0, 'cancelled': 0})

    def test_conflicting_rows_roll_back_batch_without_reassigning_orders(self):
        prior = MockConversion('existing', 1, self.link, 'paid', 10000)
        self.service.import_mock_conversions([prior])
        extra = MockConversion('extra', 1, self.link, 'paid', 10000)
        for conflicting in (MockConversion('existing', 1, self.link, 'paid', 20000),
                            MockConversion('existing', 2, self.other, 'paid', 10000),
                            MockConversion('existing', 2, None, 'paid', 10000)):
            with self.subTest(conflicting=conflicting), self.assertRaises(InputError):
                self.service.import_mock_conversions([extra, conflicting])
        self.assertEqual(self.service.balance(1)['paid'], 8000)
        self.assertEqual(self.service.orders(2), [])
        self.assertEqual(self.service.import_mock_conversions([extra]), ImportResult(matched=1))

    def test_legacy_demo_and_file_keys_do_not_overlap(self):
        self.service.stage_demo(1, self.link, 'pending', 20000, 'same')
        self.service.import_mock_conversions([MockConversion('same', 1, self.link, 'paid', 10000)])
        self.assertEqual(self.service.sync(1), (1, 1))
        self.assertEqual(self.service.sync(1), (1, 0))
        self.assertEqual({row['order_key'] for row in self.service.orders(1)}, {'same', 'fixture:same'})

    def test_concurrent_replay_records_a_single_order(self):
        row = MockConversion('repeat', 1, self.link, 'paid', 10000)
        barrier = Barrier(2, timeout=5)

        def import_report():
            worker = Service(self.db_path)
            try:
                barrier.wait()
                return worker.import_mock_conversions([row])
            finally:
                worker.close()

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda _: import_report(), range(2)))
        self.assertCountEqual(results, [ImportResult(matched=1), ImportResult(unchanged=1)])
        self.assertEqual(self.service.balance(1)['paid'], 8000)

    def test_invalid_file_is_rejected_before_import(self):
        row = dict(key='a', revision=1, tracking=self.link, status='paid', commission_vnd=10000)
        valid = dict(mode='MOCK', version=1, reports=[row])
        cases = [dict(valid, mode='LIVE'), dict(valid, version=True), dict(valid, reports=[row, row]),
                 dict(valid, reports=[row, dict(row, key='b', commission_vnd=10.25)]),
                 dict(valid, reports=[dict(row, tracking='', owner=2)]), b'not-json']
        for report in cases:
            with self.subTest(report=report):
                content = report if isinstance(report, bytes) else json.dumps(report).encode('utf-8')
                self.report_path.write_bytes(content)
                with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as error:
                    main(['--db', str(self.db_path), '--import-report', str(self.report_path)])
                self.assertEqual(error.exception.code, 2)
        self.assertEqual(self.service.orders(1), [])
        self.assertEqual(self.service.unmatched_mock_conversions(), 0)

    def test_unknown_tracking_can_be_reconciled_when_the_link_is_present(self):
        # A restored link can be present by the time the same file is replayed.
        row = MockConversion('a', 1, self.link, 'pending', 10000)
        link = self.service.history(1)[0]
        with self.service.db:
            self.service.db.execute('DELETE FROM links WHERE id=?', (self.link,))
        self.assertEqual(self.service.import_mock_conversions([row]), ImportResult(unmatched=1))
        with self.service.db:
            self.service.db.execute('INSERT INTO links VALUES(?,?,?,?,?,?,?)', tuple(link))
        self.assertEqual(self.service.import_mock_conversions([row]), ImportResult(matched=1))
        self.assertEqual(self.service.unmatched_mock_conversions(), 0)
        self.assertEqual(self.service.balance(1)['pending'], 8000)

