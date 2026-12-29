"""The local JSON format for synthetic conversion reports."""

import json
import re
from dataclasses import dataclass
from pathlib import Path


STATUSES = {'pending', 'validated', 'paid', 'cancelled'}
MAX_FILE_BYTES = 1024 * 1024
ROW_FIELDS = {'key', 'revision', 'tracking', 'status', 'commission_vnd'}


class MockReportError(ValueError):
    pass


@dataclass(frozen=True)
class MockConversion:
    key: str
    revision: int
    tracking: str | None
    status: str
    commission_vnd: int


@dataclass
class ImportResult:
    matched: int = 0
    unmatched: int = 0
    unchanged: int = 0
    stale: int = 0


def read_mock_report(path: Path) -> list[MockConversion]:
    try:
        with path.open('rb') as source:
            raw = source.read(MAX_FILE_BYTES + 1)
    except OSError as exc:
        raise MockReportError('Không mở được tệp báo cáo MOCK.') from exc
    if len(raw) > MAX_FILE_BYTES:
        raise MockReportError('Tệp báo cáo MOCK phải nhỏ hơn hoặc bằng 1 MiB.')
    try:
        report = json.loads(raw.decode('utf-8-sig'))
    except (ValueError, RecursionError) as exc:
        raise MockReportError('Tệp báo cáo phải là JSON UTF-8 hợp lệ.') from exc
    if (not isinstance(report, dict) or set(report) != {'mode', 'version', 'reports'}
            or report['mode'] != 'MOCK' or type(report['version']) is not int
            or report['version'] != 1 or not isinstance(report['reports'], list)):
        raise MockReportError('Chỉ nhận định dạng báo cáo nội bộ mode MOCK, version 1.')

    rows = []
    seen_keys = set()
    for index, item in enumerate(report['reports'], 1):
        if not isinstance(item, dict) or set(item) != ROW_FIELDS:
            raise MockReportError(f'Dòng {index}: các trường báo cáo không hợp lệ.')
        key, version, tracking, status, amount = (item[field] for field in (
            'key', 'revision', 'tracking', 'status', 'commission_vnd'))
        if not isinstance(key, str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,64}', key):
            raise MockReportError(f'Dòng {index}: khóa dòng không hợp lệ.')
        if key in seen_keys:
            raise MockReportError(f'Dòng {index}: khóa dòng bị lặp trong tệp.')
        if type(version) is not int or not 1 <= version <= 2**63 - 1:
            raise MockReportError(f'Dòng {index}: revision phải là số nguyên dương trong phạm vi SQLite.')
        if tracking is not None and (not isinstance(tracking, str)
                                     or not re.fullmatch(r'[A-Za-z0-9_-]{1,80}', tracking)):
            raise MockReportError(f'Dòng {index}: tracking phải là mã theo dõi hoặc null.')
        if not isinstance(status, str) or status not in STATUSES:
            raise MockReportError(f'Dòng {index}: trạng thái MOCK không hợp lệ.')
        if type(amount) is not int or not 0 <= amount <= 10**12:
            raise MockReportError(f'Dòng {index}: hoa hồng phải là số nguyên VND từ 0 đến 1.000.000.000.000.')
        seen_keys.add(key)
        rows.append(MockConversion(key, version, tracking, status, amount))
    return rows
