from contextlib import closing
from pathlib import Path
import os
import shutil
import sqlite3
import tempfile
import unittest
import uuid
from unittest.mock import patch

from cashback.api_reader import ApiError
from cashback.firebase_tokens import FirebaseTokens
from cashback import pair_api
from cashback.admin_console import reader
from cashback.service_control import exclusive, when_database_ready


class ServiceTests(unittest.TestCase):
    @unittest.skipUnless(os.name == 'nt', 'Windows')
    def test_duplicate_blocked_until_exit(self):
        name = uuid.uuid4().hex
        with exclusive(name):
            with self.assertRaises(SystemExit):
                with exclusive(name):
                    self.fail()
        with exclusive(name):
            pass

    def test_dashboard_waits_for_recovery_after_power_cut(self):
        with tempfile.TemporaryDirectory() as folder:
            live, cut = Path(folder) / 'live.db', Path(folder) / 'cut.db'
            with closing(sqlite3.connect(live, isolation_level=None)) as db:
                db.execute('CREATE TABLE t(v)')
                db.execute("INSERT INTO t VALUES('saved')")
                db.execute('PRAGMA cache_size=1')
                db.execute('BEGIN')
                db.execute("UPDATE t SET v='lost'")
                db.executemany('INSERT INTO t VALUES(?)', [('x' * 3000,)] * 200)
                # The files as a power cut would leave them, halfway through a write.
                shutil.copy(live, cut)
                shutil.copy(f'{live}-journal', f'{cut}-journal')
                db.execute('ROLLBACK')

            def read():
                with reader(cut) as db:
                    return [tuple(r) for r in db.execute('SELECT v FROM t')]

            def bot_opens(_):
                with closing(sqlite3.connect(cut)) as db:
                    db.execute('SELECT count(*) FROM t').fetchone()

            with self.assertRaises(sqlite3.OperationalError):
                read()
            with patch('cashback.service_control.time.sleep', side_effect=bot_opens) as sleep, patch('builtins.print'):
                self.assertEqual(when_database_ready(read), [('saved',)])
            sleep.assert_called_once()

    def test_dashboard_stops_waiting(self):
        busy = sqlite3.OperationalError('locked')
        busy.sqlite_errorcode = sqlite3.SQLITE_BUSY
        missing = sqlite3.OperationalError('unable to open')
        missing.sqlite_errorcode = sqlite3.SQLITE_CANTOPEN
        with patch('cashback.service_control.time.sleep') as sleep, patch('builtins.print'):
            with self.assertRaises(sqlite3.OperationalError):
                when_database_ready(unittest.mock.Mock(side_effect=missing))
            sleep.assert_not_called()
            with patch('cashback.service_control.time.monotonic', side_effect=[0, 10, 100]):
                with self.assertRaises(sqlite3.OperationalError):
                    when_database_ready(unittest.mock.Mock(side_effect=busy))
            sleep.assert_called_once()

    def test_phone_api_exits_so_launcher_can_retry(self):
        config = '{"project_info":{"project_id":"demo"}}'
        with patch('sys.argv', ['pair_api', '--links']), patch.object(pair_api, 'local_tls', return_value=('c', 'k')), \
             patch.object(pair_api.Path, 'read_text', return_value=config), \
             patch.object(pair_api, 'link_config', return_value={}), patch.object(pair_api, 'configured_store'), \
             patch.object(pair_api, 'configured_links', side_effect=sqlite3.OperationalError('locked')), \
             patch('uvicorn.run') as serve:
            with self.assertRaises(SystemExit):
                pair_api.main()
            serve.assert_not_called()

    def test_missing_proxy_library(self):
        with patch('cashback.firebase_tokens.httpx.get', side_effect=ImportError('socksio')):
            with self.assertRaises(ApiError) as result:
                FirebaseTokens('test-project').key('fake')
            self.assertEqual(result.exception.status, 503)
