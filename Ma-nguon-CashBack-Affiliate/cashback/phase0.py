"""Run the Phase 0 reconciliation checks with synthetic reports."""

import json
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from .core import Service, money
from .mock_reports import ImportResult, read_mock_report


def main() -> None:
    with TemporaryDirectory(prefix='cashback-phase0-') as workspace:
        root = Path(workspace)
        with closing(Service(root / 'phase0.sqlite3', share_bps=8000)) as service:
            link = service.create_link(1, 'https://shopee.vn/product/123/456', 'phase0')
            matched = {
                'key': 'phase0-item', 'revision': 1, 'tracking': link['id'],
                'status': 'paid', 'commission_vnd': 40000,
            }
            unmatched = {
                'key': 'phase0-no-tracking', 'revision': 1, 'tracking': None,
                'status': 'paid', 'commission_vnd': 1000,
            }
            report = root / 'report.mock.json'
            report.write_text(json.dumps({
                'mode': 'MOCK', 'version': 1, 'reports': [matched, unmatched],
            }), encoding='utf-8')
            rows = read_mock_report(report)
            first = service.import_mock_conversions(rows)
            cashback_paid = service.balance(1)['paid']
            if (first != ImportResult(matched=1, unmatched=1) or cashback_paid != 32000
                    or service.unmatched_mock_conversions() != 1 or service.orders(2)):
                raise SystemExit('Phase 0 MOCK thất bại khi ghép tracking hoặc tính tiền hoàn.')

            if (service.import_mock_conversions(rows) != ImportResult(unchanged=2)
                    or service.balance(1)['paid'] != cashback_paid):
                raise SystemExit('Phase 0 MOCK thất bại khi nhập lặp.')

            matched.update(revision=2, status='cancelled')
            report.write_text(json.dumps({
                'mode': 'MOCK', 'version': 1, 'reports': [matched],
            }), encoding='utf-8')
            correction = service.import_mock_conversions(read_mock_report(report))
            if (correction != ImportResult(matched=1) or service.balance(1)['paid'] != 0
                    or service.orders(1)[0]['status'] != 'cancelled'):
                raise SystemExit('Phase 0 MOCK thất bại khi xử lý đơn hủy.')

    print(f'Phase 0 MOCK đạt. Ghép 1 dòng, giữ 1 dòng chưa ghép. Hoàn theo báo cáo {money(cashback_paid)}.')
    print('Nhập lặp giữ nguyên số tiền. Đơn hủy cập nhật tiền hoàn về 0 đ.')


if __name__ == '__main__':
    main()
