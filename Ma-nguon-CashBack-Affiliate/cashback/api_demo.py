"""Synthetic Android data in an isolated, short-lived database."""
from contextlib import contextmanager, closing
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

from .api_reader import ReadApi
from .live_store import LiveStore

# Public examples for the local demo only. Not usable with a live database.
SAMPLE = 'demo-android-example-account-00001'
EMPTY = 'demo-android-example-account-00002'


@contextmanager
def demo_reader():
    with TemporaryDirectory(prefix='cashback-demo-') as tmp:
        path = Path(tmp) / 'demo.sqlite3'
        # Only initialize the existing schema. This fixture has no provider methods.
        with closing(LiveStore(path, SimpleNamespace(aff_id='fixture'), 8000, 'fixture')) as store:
            db = store.db
            with db:
                db.execute('CREATE TABLE api_demo_marker (id INTEGER)')
                db.executemany('INSERT INTO live_users VALUES(?)', [(1,), (2,)])
                db.execute('UPDATE live_settings SET last_sync=1797072000')
                products = [
                    ('A100', 'Túi đeo vai', 7500, 129000, 4400, 'cancelled', 0),
                    ('A101', 'Đồng hồ thể thao', 7500, 395000, None, 'pending', None),
                    ('A102', 'Ly giữ nhiệt 500 ml', 8000, 159000, 7625, 'completed', 6100),
                    ('A103', 'Tai nghe Bluetooth Mini', 8000, 249000, 15625, 'paid', 12500),
                ]
                for index, (checkout, name, bps, price, commission, status, share) in enumerate(products):
                    when = 1796800000 + index * 86400
                    url = f'https://example.invalid/demo/{index}'
                    tag = f'fixture-{index}'
                    db.execute('INSERT INTO live_links VALUES(?,1,?,?,?,?)',
                               (tag, tag, url, bps, when))
                    db.execute('INSERT INTO live_previews VALUES(?,?,?,?,NULL,?,?,?)',
                               (tag, str(index), name, price, when, commission, when))
                    db.execute("INSERT INTO live_orders VALUES(?,?,?,'',?,?,0)",
                               (checkout, tag, status, 0 if status == 'cancelled' else commission, share))
        yield ReadApi(path, 'MOCK', {SAMPLE: 1, EMPTY: 2}, default_bps=8000)
