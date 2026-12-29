"""Read-only API tests use temporary SQLite fixtures and in-process ASGI requests."""
import hashlib
import importlib.util
import os
from pathlib import Path
import sqlite3
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from cashback.api_demo import SAMPLE, EMPTY, demo_reader
from cashback.api_reader import ApiError, ReadApi
from cashback.live_store import LiveStore

HAS_API = all(importlib.util.find_spec(name) for name in ('fastapi', 'httpx', 'uvicorn'))
if HAS_API:
    import httpx
    from cashback.api import create_app, configured_reader

TOKEN = 'test-only-local-permission-for-one-owner'


class ReaderTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / 'bot.sqlite3'
        store = LiveStore(self.path, SimpleNamespace(aff_id='test'), 8000, 'bot')
        self.addCleanup(store.close)
        self.store = store
        db = store.db
        with db:
            db.executemany('INSERT INTO live_users VALUES(?)', [(77,), (88,)])
            db.executemany('INSERT INTO live_links VALUES(?,?,?,?,?,?)', [
                ('a', 77, '1', 'https://example.invalid/one', 7525, 123),
                ('b', 88, '2', 'https://example.invalid/other', 9000, 456)])
            db.execute("INSERT INTO live_previews VALUES('a','123','Bút',10000,NULL,NULL,101,456)")
            db.execute("INSERT INTO live_rate_changes VALUES(1,77,7525,8200,'test',123)")
            db.executemany("INSERT INTO live_orders VALUES(?,?,?,'',?,?,?)", [
                ('first', 'a', 'paid', 101, 76, 0),
                ('second', 'a', 'completed', 101, 76, 0),
                ('zero', 'a', 'pending', 0, 0, 0),
                ('wait', 'a', 'unpaid', None, None, 0),
                ('cancel', 'a', 'cancelled', 0, 0, 0),
                ('conflict', 'a', 'pending', 10000, 7525, 1),
                ('foreign', 'b', 'paid', 10000, 9000, 0)])
        self.api = ReadApi(self.path, 'LIVE_READONLY', {TOKEN: 77})

    def read(self, route, **params):
        return self.api.get('/v1/' + route, params.items(), 'Bearer ' + TOKEN)

    def test_snapshot_and_owner_isolation(self):
        orders = self.read('orders')['items']
        self.assertEqual({o['checkout_id'] for o in orders}, {'first','second','zero','wait','cancel'})
        self.assertEqual(len(self.read('orders', group='processing')['items']), 3)
        self.assertEqual([r['checkout_id'] for r in self.read('orders', group='completed')['items']], ['second'])
        self.assertEqual(self.read('me')['new_link_share_bps'], 8200)
        links = self.read('links')['items']
        self.assertEqual(len(links), 1)
        self.assertEqual((links[0]['share_bps'], links[0]['estimated_commission_vnd']), (7525, 101))
        self.assertIsNone(links[0]['estimated_return_vnd'])
        self.assertNotIn('commission', links[0])
        self.assertNotIn('net', orders[0])
        self.assertNotIn('owner', orders[0])

    def test_balance_matches_bot_and_waiting_is_not_zero(self):
        result = self.read('balance')
        self.assertEqual(result['estimated_return_vnd'], self.store.totals(77)['share'])
        self.assertEqual((result['counted_orders'], result['waiting_orders']), (3, 1))
        self.assertEqual(result['estimated_return_vnd'], 152)
        with self.store.db:
            self.store.db.execute("UPDATE live_orders SET disputed=1 WHERE checkout!='wait'")
        result = self.read('balance')
        self.assertIsNone(result['estimated_return_vnd'])
        self.assertEqual(result['waiting_orders'], 1)

    def test_reads_never_modify_database_and_observe_later_bot_updates(self):
        before = hashlib.sha256(self.path.read_bytes()).digest()
        for route in ('links','orders','me','balance'):
            self.read(route)
        self.assertEqual(hashlib.sha256(self.path.read_bytes()).digest(), before)
        with self.store.db:
            self.store.db.execute("UPDATE live_orders SET status='cancelled',net=0,share=0 WHERE checkout='first'")
            self.store.db.execute('UPDATE live_settings SET last_sync=123456')
            self.store.db.execute("INSERT INTO live_health VALUES('sync','network',1,123457,NULL,'',0)")
        result = self.read('balance')
        self.assertEqual(result['estimated_return_vnd'], 76)
        self.assertEqual(result['last_sync_at'], 123456)
        self.assertTrue(result['sync_failed'])

    def test_pages_beyond_ten_and_interleaved_insert(self):
        with self.store.db:
            for i in range(15):
                self.store.db.execute('INSERT INTO live_links VALUES(?,77,?,?,8000,123)',
                                      (str(i), 'next-'+str(i), 'https://example.invalid/'+str(i)))
        first = self.read('links', limit='10')
        with self.store.db:
            self.store.db.execute("INSERT INTO live_links VALUES('added',77,'late','new',8000,140)")
        rest = self.read('links', limit='10', cursor=first['next_cursor'])
        self.assertIsNone(rest['next_cursor'])
        urls = [item['url'] for item in first['items'] + rest['items']]
        self.assertEqual(len(urls), 16)
        self.assertEqual(len(set(urls)), 16)
        self.assertNotIn('new', urls)
        self.assertNotIn('https://example.invalid/other', urls)

    def test_no_database_creation_or_mock_fallback(self):
        path = self.path.with_name('absent.sqlite3')
        api = ReadApi(path, 'LIVE_READONLY', {TOKEN: 77})
        with self.assertRaises(ApiError) as err:
            api.get('/health')
        self.assertEqual(err.exception.status, 503)
        self.assertFalse(path.exists())
        with self.assertRaises(ApiError):
            ReadApi(self.path, 'MOCK', {TOKEN: 77}).get('/health')
        with self.store.db:
            self.store.db.execute('CREATE TABLE api_demo_marker (id INTEGER)')
        with self.assertRaises(ApiError):
            self.read('links')

    def test_require_owner_and_private_credential(self):
        with self.assertRaises(ValueError):
            ReadApi(self.path, 'LIVE_READONLY', {'short': 77})
        api = ReadApi(self.path, 'LIVE_READONLY', {TOKEN: 999})
        with self.assertRaises(ApiError) as err:
            api.get('/v1/me', authorization='Bearer '+TOKEN)
        self.assertEqual(err.exception.status, 403)


@unittest.skipUnless(HAS_API, 'Optional FastAPI environment needed. Run setup-api.cmd.')
class ApiTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        context = demo_reader()
        self.addCleanup(context.__exit__, None, None, None)
        app = create_app(context.__enter__())
        self.client = httpx.AsyncClient(transport=httpx.ASGITransport(app=app),
                                        base_url='http://127.0.0.1', trust_env=False)
        self.addAsyncCleanup(self.client.aclose)

    async def get(self, path, token=SAMPLE):
        return await self.client.get(path, headers={'Authorization': 'Bearer ' + token})

    async def test_public_health_and_private_routes(self):
        health = await self.client.get('/health')
        self.assertEqual(health.json(), {'mode':'MOCK','read_only':True,'status':'ok'})
        for route in ('links','balance','orders','me'):
            path = '/v1/' + route
            for response in (await self.client.get(path), await self.get(path, 'wrong')):
                self.assertEqual(response.status_code, 401)
                self.assertEqual(response.headers['www-authenticate'], 'Bearer')
                self.assertEqual(response.headers['cache-control'], 'no-store')
        self.assertEqual((await self.client.get('/health', headers={'host':'wrong.example'})).status_code, 400)

    async def test_demo_account_switch_and_estimate(self):
        result = (await self.get('/v1/balance')).json()
        self.assertEqual((result['estimated_return_vnd'],result['counted_orders'],result['waiting_orders']),
                         (18600,2,1))
        self.assertIsNone((await self.get('/v1/balance', EMPTY)).json()['estimated_return_vnd'])
        for path in ('/v1/links','/v1/orders'):
            self.assertEqual((await self.get(path, EMPTY)).json()['items'], [])
        self.assertEqual((await self.get('/v1/me')).json()['new_link_share_bps'],8000)

    async def test_filters_and_pagination(self):
        first = (await self.get('/v1/orders?limit=2')).json()
        second = (await self.get('/v1/orders?limit=2&cursor='+first['next_cursor'])).json()
        self.assertEqual([v['checkout_id'] for v in first['items']+second['items']],
                         ['A103','A102','A101','A100'])
        self.assertIsNone(second['next_cursor'])
        self.assertEqual(first['items'][0]['purchase_label'], 'Khách đã trả tiền')
        self.assertIsNone(second['items'][0]['estimated_return_vnd'])
        self.assertEqual(second['items'][1]['estimated_return_vnd'], 0)
        self.assertEqual(len((await self.get('/v1/orders?group=cancelled')).json()['items']), 1)

    async def test_invalid_inputs_and_duplicate_authorization(self):
        for query in ('owner=1','limit=0','limit=51','cursor=-1','cursor=9999999999999999999999',
                      'group=wrong','limit=1&limit=2','token=test'):
            self.assertEqual((await self.get('/v1/orders?'+query)).status_code,422,query)
        headers = [('authorization','Bearer '+key) for key in (EMPTY,SAMPLE)]
        self.assertEqual((await self.client.get('/v1/me',headers=headers)).status_code,401)

    async def test_no_write_routes_or_debug_page_in_live(self):
        for path in ('/v1/links','/v1/sync','/v1/withdrawals'):
            self.assertIn((await self.client.post(path)).status_code,(404,405))
        app=create_app(ReadApi('absent.sqlite3','LIVE_READONLY',{TOKEN:77}))
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://localhost') as c:
            for path in ('/','/docs','/openapi.json'):
                self.assertEqual((await c.get(path)).status_code,404)
            self.assertEqual((await c.get('/health')).status_code,503)

    async def test_live_config_must_be_explicit(self):
        for env in ({},{'CASHBACK_API_TOKEN':SAMPLE,'CASHBACK_API_OWNER':'1'}):
            with patch.dict(os.environ, env, clear=True), self.assertRaises(SystemExit):
                with configured_reader(True):
                    self.fail('Live mode must reject demo credentials')
