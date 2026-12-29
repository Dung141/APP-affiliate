import argparse
import uuid
from pathlib import Path

from .core import InputError, Service, handle
from .mock_reports import MockReportError, read_mock_report


def main(argv=None):
    parser = argparse.ArgumentParser(description='CLI cho Personal Cashback Bot ở chế độ MOCK.')
    parser.add_argument('--db', type=Path, default=Path('data/cli-mock.sqlite3'), help='Đường dẫn database MOCK.')
    parser.add_argument('--import-report', type=Path, help='Nhập một tệp báo cáo JSON MOCK rồi thoát.')
    args = parser.parse_args(argv)

    if args.import_report is not None:
        try:
            rows = read_mock_report(args.import_report)
        except MockReportError as exc:
            parser.exit(2, f'{exc}\n')
        if not args.db.is_file():
            parser.exit(2, 'Chưa tìm thấy database MOCK. Tạo link thử trong database này trước khi nhập.\n')
        svc = Service(args.db)
        try:
            result = svc.import_mock_conversions(rows)
            print(f'MOCK · Đã ghép: {result.matched} · Chưa ghép mới/cập nhật: {result.unmatched} · '
                  f'Trùng: {result.unchanged} · Bản cũ: {result.stale} · '
                  f'Tổng chưa ghép: {svc.unmatched_mock_conversions()}')
        except InputError as exc:
            parser.exit(2, f'{exc}\n')
        finally:
            svc.close()
        return

    svc = Service(args.db)
    print('CLI MOCK. Gõ /help, exit để thoát.')
    try:
        while True:
            text=input('> ')
            if text.strip()=='exit': break
            print(handle(svc,1,text,'cli:'+uuid.uuid4().hex))
    except (EOFError,KeyboardInterrupt):
        pass
    finally:
        svc.close()


if __name__ == '__main__':
    main()
