"""Android link creation with temporary LIVE-shaped SQLite, no external services."""
import asyncio
import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock
from cashback.addlivetag import ProviderError
from cashback.live_store import LiveStore
from cashback.pairing import digest
from cashback.product import Product

HAS_API = all(importlib.util.find_spec(p) for p in ('fastapi', 'cryptography', 'httpx'))
if HAS_API:
    import httpx
    from cashback.pair_api import create_pair_app, configured_store
    from cashback.android_links import AndroidLinks
    from cashback.api_reader import ApiError

URL = 'https://shopee.vn/product/123/456'
SHORT = 'https://s.shopee.vn/test_123'
KEY = 'a' * 32


@unittest.skipUnless(HAS_API, 'Requires requirements-api.txt')
class AndroidLinkTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / 'test.sqlite3'
        self.provider = Mock(aff_id='111')
        self.provider.create_link.return_value = SHORT, '88'
        self.provider.product.return_value = Product('456', 'Áo', 250000, None, None, 10501)
        self.live = LiveStore(self.path, self.provider, 8025, '22')
        self.addCleanup(self.live.close)
        self.pairs = configured_store(self.path)
        for owner, name in ((120, 'alice'), (240, 'bob')):
            self.live.register(owner)
            code = self.pairs.issue(digest(name))['code']
            token, _ = self.pairs.claim(owner, code)
            self.pairs.decide(owner, token, True)
        self.verifier = Mock()
        self.verifier.subject.side_effect = lambda header: digest(header.split()[1])
        self.start()

    def start(self):
        self.service = AndroidLinks(self.path, self.pairs, self.provider, 8025)
        app = create_pair_app(self.pairs, self.verifier, self.service)
        self.client = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='https://127.0.0.1',
                                        headers={'Authorization': 'Bearer alice'}, trust_env=False)
        self.addAsyncCleanup(self.client.aclose)

    async def test_push_readonly_isolated_and_preview(self):
        scope = self.service.balance(digest("alice"))["account_scope"]
        def databases():
            return [p.read_bytes() for p in (self.path, self.pairs.path)]
        before = databases()
        response = await self.client.post('/v1/push', json=dict(scope=scope))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['events'], [])
        preview = await self.client.post('/v1/push', json=dict(scope=scope,preview=True))
        self.assertEqual([e['group'] for e in preview.json()['events']],
                         ['orders','status','money','payout','trial'])
        self.assertEqual(before, databases())
        other = await self.client.post('/v1/push', json=dict(scope=scope,preview=True),
                                       headers={'Authorization':'Bearer bob'})
        self.assertEqual(other.status_code, 403)
        for bad in ([1,2], [False,1,2], [-1,2,3], '0'):
            self.assertEqual((await self.client.post('/v1/push',json=dict(scope=scope,after=bad))).status_code,422)

    async def test_usb_push_waits_for_event_and_rechecks_session(self):
        from unittest.mock import patch
        scope = self.service.balance(digest('alice'))['account_scope']
        order = dict(event_id=12,kind='commission',settled=True,purchase='completed',amount=900)
        with patch('cashback.usb_push.order_inbox.recent',side_effect=[[],[order]]):
            response = await self.client.post('/v1/push',json=dict(scope=scope,after=[0,0,0]))
        self.assertEqual(response.status_code,200)
        self.assertEqual(response.json()['events'],[dict(group='money',kind='settled',id=12)])
        self.assertEqual(response.json()['cursor'],[12,0,0])
        self.assertEqual(self.verifier.subject.call_count,2)

    async def test_usb_push_denies_revoked_session_during_wait(self):
        scope = self.service.balance(digest('alice'))['account_scope']
        self.verifier.subject.side_effect = [digest('alice'),ApiError(401,'unauthorized')]
        response = await self.client.post('/v1/push',json=dict(scope=scope,after=[0,0,0]))
        self.assertEqual(response.status_code,401)

    async def test_push_cursor_never_replays_and_hides_amounts(self):
        from cashback.usb_push import changes
        orders = [dict(event_id=i,kind=k,purchase='pending',amount=777)
                  for i,k in enumerate(('existing','new','status','commission'),1)][::-1]
        payouts = [dict(event=8,transition='paid',amount=999)]
        trials = [dict(event=9,kind='process')]
        first = changes(orders,payouts,trials,None)
        self.assertEqual(first,dict(cursor=[4,8,9],events=[]))
        result = changes(orders,payouts,trials,[0,0,0])
        self.assertEqual([e['group'] for e in result['events']],['orders','status','money','payout','trial'])
        self.assertTrue(all(set(e)=={'group','kind','id'} for e in result['events']))
        self.assertEqual(changes(orders,payouts,trials,result['cursor']),first)
        self.assertEqual(changes([],[],[],result['cursor']),first)

    async def create(self, url=URL, key=KEY, user='alice', **extra):
        return await self.client.post('/v1/links', headers={'Authorization': 'Bearer ' + user,
                                      'Idempotency-Key': key}, json={'url': url, **extra})

    async def test_same_link_on_both_channels_and_private_history(self):
        result = await self.create('Xem áo ' + URL)
        self.assertEqual(result.status_code, 200, result.text)
        link = result.json()['items'][0]
        self.assertEqual(link['url'], SHORT)
        self.assertEqual(link['estimated_commission_vnd'], 10501)
        self.assertIsNone(link['estimated_return_vnd'])
        self.assertEqual(link['share_bps'], 8025)
        self.assertEqual(self.live.history(120), [SHORT])
        self.assertFalse(self.live.history(240))
        self.assertEqual(self.live.totals(120)['n'], 0)
        for field in ('owner', 'tag', 'commission', 'request', 'affiliate_id'):
            self.assertNotIn(field, link)
        self.assertEqual(result.headers['cache-control'], 'no-store')
        self.live.db.execute('INSERT INTO live_rate_changes VALUES(1,120,8025,0,?,123)', ('fake',))
        self.live.db.commit()
        page = (await self.client.get('/v1/links')).json()
        self.assertEqual(page['new_link_share_bps'], 0)
        self.assertEqual(page['items'][0], link)
        others = await self.client.get('/v1/links', headers={'Authorization': 'Bearer bob'})
        self.assertEqual(others.json()['items'], [])

    async def test_concurrent_clicks_replay_conflict_and_restart(self):
        first, second = await asyncio.gather(self.create(), self.create())
        self.assertEqual(first.status_code, 200)
        self.assertEqual(first.json(), second.json())
        self.start()
        self.assertEqual((await self.create()).json(), first.json())
        self.assertEqual((await self.create(URL+'2')).status_code, 409)
        self.provider.create_link.assert_called_once()
        self.provider.product.assert_called_once()
        self.assertEqual(self.live.history(120), [SHORT])

    async def test_invalid_input_is_never_sent(self):
        for url in ('http://shopee.vn/item', 'https://shopee.vn.evil.com/abc', URL+' '+URL,
                    'https://user@shopee.vn/p', 'https://shopee.vn:84/p', '', 'x'*4097):
            self.assertEqual((await self.create(url)).status_code, 422)
        self.assertEqual((await self.create(owner=120)).status_code, 422)
        self.assertEqual((await self.create(key='bad')).status_code, 422)
        self.assertEqual((await self.create(user='unpaired')).status_code, 403)
        self.assertEqual((await self.client.get('/v1/links?owner=120')).status_code, 400)
        self.provider.create_link.assert_not_called()

    async def test_wrong_account_and_preview_outage(self):
        self.live.db.execute("UPDATE live_settings SET account='555'")
        self.live.db.commit()
        result = await self.create()
        self.assertEqual(result.status_code, 502)
        self.assertNotIn(SHORT, result.text)
        self.assertFalse(self.live.history(120))
        self.provider.create_link.return_value = SHORT, '555'
        self.provider.product.side_effect = ProviderError()
        link = (await self.create()).json()['items'][0]
        self.assertEqual(link['url'], SHORT)
        self.assertIsNone(link['estimated_return_vnd'])
        self.assertIsNone(link['estimated_commission_vnd'])
        self.assertIsNone(link['price_vnd'])

    async def test_timeout_reuses_tracking_and_redacts_provider_message(self):
        self.provider.create_link.side_effect = [ProviderError('private', issue='network'), (SHORT, '88')]
        result = await self.create()
        self.assertEqual(result.status_code, 502)
        self.assertNotIn('private', result.text)
        self.assertEqual((await self.create()).status_code, 200)
        first, second = self.provider.create_link.call_args_list
        self.assertEqual(first, second)
        self.assertRegex(first.args[1], '^cb[0-9a-f]{24}$')

    async def test_revocation_even_during_creation(self):
        def revoke(*args):
            self.pairs.remove(120, self.pairs.request_removal(120), True)
            return SHORT, '88'
        self.provider.create_link.side_effect = revoke
        result = await self.create()
        self.assertEqual(result.status_code, 403)
        self.assertNotIn(SHORT, result.text)
        self.assertEqual((await self.client.get('/v1/links')).status_code, 403)
        self.assertEqual((await self.create()).status_code, 403)
        self.provider.create_link.assert_called_once()

    async def test_page_and_rate_limits(self):
        for i in range(12):
            self.live.db.execute('INSERT INTO live_links VALUES(?,120,?,?,8000,1)',
                                 (str(i),str(i), SHORT + str(i)))
        self.live.db.commit()
        first = (await self.client.get('/v1/links')).json()
        second = (await self.client.get('/v1/links?cursor='+first['next_cursor'])).json()
        self.assertEqual([len(p['items']) for p in (first, second)], [10, 2])
        self.assertIsNone(second['next_cursor'])
        self.provider.create_link.side_effect = ProviderError(issue='item')
        for i in 'abcde':
            self.assertEqual((await self.create(key=i*32)).status_code, 422)
        self.assertEqual((await self.create(key='f'*32)).status_code, 429)
        self.assertEqual(self.provider.create_link.call_count, 5)

    async def test_never_accept_demo_and_mismatched_affiliate(self):
        with self.assertRaises(ValueError):
            AndroidLinks(self.path, self.pairs, Mock(aff_id='222'), 8000)
        self.live.db.execute('CREATE TABLE api_demo_marker(id INTEGER)')
        self.live.db.commit()
        self.assertEqual((await self.create()).status_code, 503)
        self.provider.create_link.assert_not_called()

    def add_product(self, i, product, owner=120, rate=8000, created=None, price=100000):
        tag = 'fixture' + str(i)
        self.live.db.execute('INSERT INTO live_links VALUES(?,?,?,?,?,?)',
                             (tag, owner, tag, SHORT+str(i), rate, created or i))
        if product is not None:
            self.live.db.execute('INSERT INTO live_previews VALUES(?,?,?,?,?,?,?,?)',
                                 (tag, product, 'Áo', price, None, 1, 10501, i))

    async def test_product_groups_use_verified_id_and_keep_rates_per_link(self):
        with self.live.db:
            self.add_product(1, '123', rate=9000)
            self.add_product(2, '456')
            self.add_product(3, '123', rate=8025)
            self.add_product(4, '123', owner=240)
            self.add_product(5, '123', created=2, price=None)
        response = await self.client.get('/v1/products')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers['cache-control'], 'no-store')
        first, second = response.json()['items']
        self.assertEqual((first['item_id'], first['link_count'], first['url']), ('123', 3, SHORT+'3'))
        self.assertEqual(first['estimated_commission_vnd'], 10501)
        self.assertIsNone(first['estimated_return_vnd'])
        a, b = first['history']['items']
        self.assertEqual([a['url'], b['url']], [SHORT+'5', SHORT+'1'])
        self.assertIsNone(a['estimated_commission_vnd'])
        self.assertEqual((b['share_bps'], b['estimated_commission_vnd']), (9000, 10501))
        self.assertEqual(second['link_count'], 1)
        self.assertNotIn(SHORT+'4', response.text)
        for row in (first, a, b):
            self.assertFalse({'owner','tag','request','_commission','_row'} & row.keys())
        self.assertEqual(len((await self.client.get('/v1/links')).json()['items']), 4)
        self.provider.create_link.assert_not_called()
        self.provider.product.assert_not_called()

    async def test_unknown_ids_never_collapse_by_name(self):
        with self.live.db:
            for i, product in enumerate([None, None, '', '0', '7bad', '7bad', '12345678901234567890'], 1):
                self.add_product(i, product)
        cards = (await self.client.get('/v1/products')).json()['items']
        self.assertEqual(len(cards), 7)
        self.assertEqual(cards[0]['item_id'], '12345678901234567890')
        self.assertTrue(all(p['item_id'] is None for p in cards[1:]))
        self.assertTrue(all(p['link_count']==1 and not p['history']['items'] for p in cards))

    async def test_group_and_version_pages_even_when_timestamps_tie(self):
        with self.live.db:
            for i in range(1, 26):
                self.add_product(i, '123', created=50)
            for i in range(26, 38):
                self.add_product(i, str(i), created=50)
        first = (await self.client.get('/v1/products')).json()
        second = (await self.client.get('/v1/products', params={'cursor':first['next_cursor']})).json()
        self.assertEqual([len(p['items']) for p in (first, second)], [10, 3])
        self.assertIsNone(second['next_cursor'])
        cards = first['items']+second['items']
        self.assertEqual(len({r['item_id'] for r in cards}), 13)
        group = cards[-1]
        self.assertEqual(group['link_count'], 25)
        urls = [group['url']]
        history = group['history']
        for _ in range(4):
            urls.extend(r['url'] for r in history['items'])
            if not history['next_cursor']:
                break
            history = (await self.client.get('/v1/products', params={
                'item_id':'123', 'cursor':history['next_cursor']})).json()
            self.assertEqual(history['account_scope'], first['account_scope'])
        self.assertEqual(urls, [SHORT+str(i) for i in range(25,0,-1)])

    async def test_product_pages_enforce_account_and_validate_queries(self):
        with self.live.db:
            self.add_product(1, '123')
        for params in ('owner=120', 'item_id=123', 'cursor=1', 'cursor=0.2', 'cursor=1.2&item_id=bad',
                       'cursor=1.2&cursor=1.2', 'cursor=9999999999999999999.2'):
            self.assertIn((await self.client.get('/v1/products?'+params)).status_code, (400,422))
        for path in ('/v1/products', '/v1/products?item_id=123&cursor=3.2'):
            self.assertEqual((await self.client.get(path,headers={'Authorization':'Bearer bob'})).json()['items'], [])
            self.assertEqual((await self.client.get(path,headers={'Authorization':'Bearer unknown'})).status_code,403)
        self.pairs.remove(120, self.pairs.request_removal(120), True)
        self.assertEqual((await self.client.get('/v1/products')).status_code,403)

    def seed_orders(self):
        db = self.live.db
        with db:
            db.executemany('INSERT INTO live_links VALUES(?,?,?,?,?,1)', [
                ('a',120,'tg:1',SHORT,8000), ('b',240,'tg:2',SHORT+'B',5000)])
            db.executemany('INSERT INTO live_orders VALUES(?,?,?,?,?,?,?)', [
                ('101','a','completed','pending',2500,2000,0),
                ('102','a','pending','',None,None,0),
                ('103','a','paid','',101,80,0),
                ('104','a','cancelled','',1000,800,0),
                ('105','a','unpaid','',0,0,0),
                ('106','a','completed','',10000,8000,1),
                ('107','b','pending','',500,250,0)])
            db.execute('UPDATE live_settings SET last_sync=12345')

    async def test_leaderboard_route(self):
        route = '/v1/leaderboard'
        self.assertEqual((await self.client.get(route)).status_code, 503)
        self.service.admins = frozenset({999})
        result = await self.client.get(route)
        self.assertEqual((result.status_code, result.headers['cache-control']), (200, 'no-store'))
        data = result.json()
        self.assertEqual((data['mode'], data['period'], data['rows'], data['me']), ('LIVE', 'current', [], None))
        self.assertEqual(data['account_scope'], self.service.balance(digest('alice'))['account_scope'])
        self.assertEqual((await self.client.get(route + '?period=previous')).json()['period'], 'previous')
        self.assertEqual((await self.client.get(route + '?period=all')).status_code, 422)
        self.assertEqual((await self.client.get(route + '?owner=240')).status_code, 400)
        self.assertEqual((await self.client.post(route)).status_code, 405)
        self.assertEqual((await self.client.get(route, headers={'Authorization': 'Bearer other'})).status_code, 403)
        self.assertEqual(self.live.db.execute(
            "SELECT count(*) FROM sqlite_master WHERE name LIKE 'live_board%'").fetchone()[0], 0)

    async def test_trial_private_shared_balance_no_live_mutation(self):
        from cashback.live import LiveUI
        bot = LiveUI(self.live,{120},pairing=self.pairs)
        self.service.trial.admins = {120}
        route = '/v1/test-wallet'
        bob = {'Authorization':'Bearer bob'}
        self.assertNotIn('test_wallet_enabled',(await self.client.get('/v1/links',headers=bob)).json())
        self.assertTrue((await self.client.get('/v1/links')).json()['test_wallet_enabled'])
        self.assertEqual((await self.client.get(route,headers=bob)).status_code,403)
        self.assertFalse(bot.trial.path.exists())
        before = (await self.client.get('/v1/wallet')).json()
        state = (await self.client.get(route)).json()
        self.assertEqual((state['mode'],state['account'],state['balance_vnd']),('TEST','TEST-01',1000000))
        self.assertEqual(len(state['items']),1)
        self.assertNotIn('actor',state['items'][0])
        mutation = dict(mode='TEST',account_scope=state['account_scope'],action='add',
                        amount=500000,revision=state['revision'])
        self.assertEqual((await self.client.post(route,headers=bob,json=mutation)).status_code,403)
        result = await self.client.post(route,json=mutation)
        self.assertEqual(result.json()['balance_vnd'],1500000)
        self.assertEqual(result.headers['cache-control'],'no-store')
        self.assertEqual((await self.client.post(route,json=mutation)).status_code,409)
        self.assertIn('1.500.000',bot.reply(120,'/testwallet',5))
        self.assertNotIn('1.500.000',bot.reply(240,'/testwallet',6))
        self.assertNotIn('1.500.000',bot.reply(120,'/ledger',7))
        self.assertEqual((await self.client.get('/v1/wallet')).json(),before)
        self.assertEqual(self.live.db.execute('SELECT count(*) FROM live_credits').fetchone()[0],0)
        self.assertEqual(self.live.db.execute('SELECT count(*) FROM live_ledger').fetchone()[0],0)
        self.provider.create_link.assert_not_called()

    async def test_trial_withdraw_and_cancel_from_bound_guest_only(self):
        route = '/v1/test-wallet'
        bob = {'Authorization':'Bearer bob'}
        self.service.trial.admins = {120}
        scope = (await self.client.get('/v1/links',headers=bob)).json()['account_scope']
        join = dict(mode='TEST',account_scope=scope,action='join',code=self.service.trial.invite(120))
        state = (await self.client.post(route,headers=bob,json=join)).json()
        self.assertTrue(state['can_request'])
        before = (await self.client.get('/v1/wallet',headers=bob)).json()
        body = dict(mode='TEST',account_scope=scope,revision=state['revision'],
                    action='withdraw',amount=120000,destination='demo1')
        for bad in ({'amount':0},{'amount':True},{'amount':-1},{'amount':1000001},{'amount':1.5},
                    {'mode':'LIVE'},{'destination':'live'},{'number':'000001'},{'owner':240}):
            self.assertEqual((await self.client.post(route,headers=bob,json=dict(body,**bad))).status_code,422)
        self.assertEqual((await self.client.post(route,json=body)).status_code,422)
        pending = (await self.client.post(route,headers=bob,json=body)).json()
        self.assertEqual((pending['balance_vnd'],pending['held_vnd']),(880000,120000))
        self.assertEqual((await self.client.post(route,headers=bob,json=body)).status_code,409)
        cancel = dict(mode='TEST',account_scope=scope,revision=pending['revision'],action='cancel',number=1)
        self.assertEqual((await self.client.post(route,headers=bob,json=cancel)).json()['balance_vnd'],1000000)
        self.assertEqual((await self.client.get('/v1/wallet',headers=bob)).json(),before)
        self.assertIsNone((await self.client.get('/v1/recipient',headers=bob)).json()['recipient'])
        self.assertEqual(self.live.db.execute('SELECT count(*) FROM live_ledger').fetchone()[0],0)

    async def test_trial_only_latest_telegram_result_and_old_binding_blocked(self):
        from cashback import trial_ui
        wallet = self.service.trial
        wallet.admins = {120}
        scope = self.service.binding(digest('bob'))[1]
        state = wallet.access(240,viewer_scope=digest(scope),code=wallet.invite(120))
        api = Mock()
        for n in (1,2):
            state = wallet.access(240,viewer_scope=digest(scope),action='withdraw',amount=20000,
                                  destination='demo1',revision=state['revision'])
            state = wallet.access(120,action='process',number=n,revision=state['revision'])
            state = wallet.access(120,action='paid',number=n,revision=state['revision'],note=f'TEST-GD{n}')
            if n==1:
                self.assertTrue(trial_ui.deliver_customer(wallet,self.live,api))
                self.assertIn('TEST-GD1',api.call.call_args.args[1]['text'])
                self.assertFalse(trial_ui.deliver_customer(wallet,self.live,api))
            else:
                self.pairs.remove(240,self.pairs.request_removal(240),True)
                self.assertFalse(trial_ui.deliver_customer(wallet,self.live,api))
                api.call.assert_called_once()

    async def test_trial_delivery_inbox_retry_and_revocation(self):
        from cashback import trial_ui
        from cashback.telegram_api import TelegramError
        route = '/v1/test-wallet'
        bob = {'Authorization':'Bearer bob'}
        wallet = self.service.trial
        wallet.admins = {120}
        scope = (await self.client.get('/v1/links',headers=bob)).json()['account_scope']
        join = dict(mode='TEST',account_scope=scope,action='join',code=wallet.invite(120))
        state = (await self.client.post(route,headers=bob,json=join)).json()
        body = dict(mode='TEST',account_scope=scope,revision=state['revision'],
                    action='withdraw',amount=20000,destination='demo2')
        state = (await self.client.post(route,headers=bob,json=body)).json()
        state = wallet.access(120,action='process',revision=state['revision'],number=1)
        api = Mock()
        self.assertTrue(trial_ui.deliver_customer(wallet,self.live,api))
        self.assertEqual(api.call.call_args.args[1]['chat_id'],240)
        self.assertFalse(trial_ui.deliver_customer(wallet,self.live,api))
        reason = 'Cần kiểm tra lại'
        wallet.access(120,action='decline',revision=state['revision'],number=1,note=reason)
        for page in ('/v1/links','/v1/orders'):
            items = (await self.client.get(page,headers=bob)).json()['test_updates']
            self.assertEqual([r['kind'] for r in items],['decline','process'])
            self.assertEqual(set(items[0]),{'kind','happened','number','event'})
            self.assertFalse((await self.client.get(page)).json().get('test_updates'))
        receipt = (await self.client.get(route,headers=bob)).json()['withdrawals'][0]
        self.assertEqual(receipt['reason'],reason)
        self.assertEqual(receipt['events'][-1]['balance'],1000000)
        api.call.side_effect = TelegramError(500)
        self.assertTrue(trial_ui.deliver_customer(wallet,self.live,api))
        self.assertIn(reason,api.call.call_args.args[1]['text'])
        self.assertIsNone(wallet.customer_notice())
        wallet.invite(120,revoke=True)
        self.assertFalse(wallet.inbox(scope,240))
        self.assertFalse((await self.client.get('/v1/links',headers=bob)).json().get('test_updates'))
        self.assertEqual(self.live.db.execute('SELECT count(*) FROM live_ledger').fetchone()[0],0)

    async def test_trial_single_use_viewer_no_admin_power(self):
        from cashback.live import LiveUI
        from unittest.mock import patch
        route = '/v1/test-wallet'
        bob = {'Authorization':'Bearer bob'}
        self.service.trial.admins = {120}
        bot = LiveUI(self.live,{120},pairing=self.pairs)
        scope = (await self.client.get('/v1/links',headers=bob)).json()['account_scope']
        async def join(code):
            return await self.client.post(route,headers=bob,json=dict(mode='TEST',account_scope=scope,
                                              action='join',code=code))
        with patch('cashback.trial_wallet.time.time',return_value=100):
            expired = bot.trial.invite(120)
        self.assertEqual((await join(expired)).status_code,422)
        code = bot.trial.invite(120)
        view = (await join(code)).json()
        self.assertFalse(view['can_manage'])
        self.assertFalse((await self.client.get('/v1/links',headers=bob)).json()['test_wallet_admin'])
        self.assertTrue(self.service.trial.viewer(scope))
        self.assertTrue((await self.client.get('/v1/links',headers=bob)).json()['test_wallet_enabled'])
        self.assertEqual((await join(code)).status_code,422)
        self.assertEqual((await self.client.get(route,headers=bob)).json()['balance_vnd'],1000000)
        change = dict(action='add',amount=10,mode='TEST',account_scope=scope,revision=view['revision'])
        self.assertEqual((await self.client.post(route,headers=bob,json=change)).status_code,403)
        bot.trial.access(120,action='add',amount=100,revision=view['revision'])
        self.assertEqual((await self.client.get(route,headers=bob)).json()['balance_vnd'],1000100)
        bot.trial.invite(120,revoke=True)
        self.assertEqual((await self.client.get(route,headers=bob)).status_code,403)
        self.assertFalse(self.service.trial.viewer(scope))
        self.assertEqual((await join(bot.trial.invite(120))).status_code,200)
        self.pairs.remove(240,self.pairs.request_removal(240),True)
        code = self.pairs.issue(digest('bob'))['code']
        self.pairs.decide(240,self.pairs.claim(240,code)[0],True)
        self.assertEqual((await self.client.get(route,headers=bob)).status_code,403)

    async def test_trial_rejects_untrusted_mutations_and_stale_account(self):
        self.service.trial.admins = {120}
        path = '/v1/test-wallet'
        state = (await self.client.get(path)).json()
        body = dict(mode='TEST',account_scope=state['account_scope'],action='add',amount=500,
                    revision=state['revision'])
        for change in ({'mode':'LIVE'},{'owner':240},{'amount':True},{'amount':0},{'amount':-1},
                       {'amount':1.0},{'amount':'1'},{'amount':10**12},{'action':'reset'},
                       {'action':'withdraw'},{'action':'read'},{'revision':None}):
            self.assertEqual((await self.client.post(path,json=dict(body,**change))).status_code,422,change)
        self.assertEqual((await self.client.get(path+'?owner=120')).status_code,400)
        self.assertEqual((await self.client.delete(path)).status_code,405)
        self.pairs.remove(120,self.pairs.request_removal(120),True)
        self.assertEqual((await self.client.post(path,json=body)).status_code,403)
        code = self.pairs.issue(digest('alice'))['code']
        self.pairs.decide(120,self.pairs.claim(120,code)[0],True)
        self.assertEqual((await self.client.post(path,json=body)).status_code,409)
        self.assertEqual((await self.client.get(path)).json()['balance_vnd'],1000000)
        self.service.trial.admins.clear()
        self.assertEqual((await self.client.get(path)).status_code,403)

    async def recipient_body(self):
        state = (await self.client.get('/v1/recipient')).json()
        return dict(account_scope=state['account_scope'], revision=state['revision'],
                    recipient=dict(bank='MB Bank', number='001234567890', holder='  Nguyễn   Văn  An  '))

    async def test_recipient_private_encrypted_and_persistent(self):
        route = '/v1/recipient'
        body = await self.recipient_body()
        self.assertIsNone((await self.client.get(route)).json()['recipient'])
        result = await self.client.post(route, json=body)
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.headers['cache-control'],'no-store')
        self.assertEqual(result.json()['recipient'], dict(bank='MB Bank', suffix='7890', initials='N•• V•• A••'))
        self.assertNotIn('00123456',result.text)
        self.assertNotIn('Nguyễn',result.text)
        self.assertNotIn(b'00123456',self.pairs.path.read_bytes())
        self.assertNotIn(b'MB Bank',self.pairs.path.read_bytes())
        self.start()
        self.assertEqual((await self.client.get(route)).json(),result.json())
        bob = {'Authorization':'Bearer bob'}
        self.assertIsNone((await self.client.get(route, headers=bob)).json()['recipient'])
        self.assertEqual((await self.client.post(route,json=body,headers=bob)).status_code,409)
        self.assertEqual((await self.client.get(route,headers={'Authorization':'Bearer other'})).status_code,403)
        self.assertEqual((await self.client.get('/v1/wallet')).json()['settlement']['available_vnd'],0)
        self.provider.create_link.assert_not_called()

    async def test_recipient_update_delete_and_stale_edit(self):
        route = '/v1/recipient'
        first = await self.recipient_body()
        await self.client.post(route,json=first)
        second = await self.recipient_body()
        second['recipient']['number'] = '00001111'
        self.assertEqual((await self.client.post(route,json=second)).json()['recipient']['suffix'],'1111')
        self.assertEqual((await self.client.post(route,json=second)).status_code,409)
        remove = dict(await self.recipient_body(),recipient=None)
        self.assertIsNone((await self.client.post(route,json=remove)).json()['recipient'])
        self.assertEqual((await self.client.post(route,json=first)).status_code,409)
        self.assertIsNone((await self.client.get(route)).json()['recipient'])

    async def test_recipient_invalid_fields_and_payload(self):
        route = '/v1/recipient'
        first = await self.recipient_body()
        for field, value in [('number',123456),('number','12345'),('number','0'*10),
                             ('number','１２３４５６'),('number','1'*21),('number','123-456'),
                             ('bank',''),('bank','Test\\nabc'),('holder','An123'),('holder',None),
                             ('holder','A'*101),('otp','123456')]:
            bad = dict(first,recipient=dict(first['recipient'],**{field:value}))
            response = await self.client.post(route,json=bad)
            self.assertEqual(response.status_code,422,(field,value))
            self.assertNotIn('123456',response.text)
        for bad in (None,[],{},dict(first, owner=240)):
            self.assertEqual((await self.client.post(route,json=bad)).status_code,422)
        self.assertEqual((await self.client.post(route+'?owner=120',json=first)).status_code,400)
        self.assertEqual((await self.client.get(route+'?subject=x')).status_code,400)
        self.assertEqual((await self.client.delete(route)).status_code,405)
        self.assertIsNone((await self.client.get(route)).json()['recipient'])

    async def test_recipient_removed_with_binding(self):
        route = '/v1/recipient'
        first = await self.recipient_body()
        await self.client.post(route,json=first)
        self.pairs.remove(120,self.pairs.request_removal(120),True)
        self.assertEqual((await self.client.get(route)).status_code,403)
        with self.pairs.transaction() as (db,_):
            self.assertFalse(db.execute('SELECT 1 FROM bank_recipients').fetchone())
        code = self.pairs.issue(digest('alice'))['code']
        token,_ = self.pairs.claim(120,code)
        self.pairs.decide(120,token,True)
        self.assertIsNone((await self.client.get(route)).json()['recipient'])
        self.assertEqual((await self.client.post(route,json=first)).status_code,409)

    async def test_recipient_rejects_corrupt_data_or_missing_key(self):
        route = '/v1/recipient'
        await self.client.post(route,json=await self.recipient_body())
        key = next((self.path.parent/'usb').glob('*.recipient.key'))
        key.rename(key.with_suffix('.offline'))
        self.assertEqual((await self.client.get(route)).status_code,503)
        self.assertFalse(key.exists())
        key.with_suffix('.offline').rename(key)
        with self.pairs.transaction() as (db,_):
            db.execute("UPDATE bank_recipients SET payload=zeroblob(64)")
        self.assertEqual((await self.client.get(route)).status_code,503)

    async def test_withdrawal_endpoint(self):
        self.live.create_link(120, URL, 'tg:123')
        tag = self.live.db.execute('SELECT tag FROM live_links').fetchone()[0]
        self.provider.pages.return_value = [[dict(checkout_id='122', status_code='completed',
             commission_status='approved', utm_content=tag, affiliate_net_commission='10000')]]
        list(self.live.sync_pages())
        order = (await self.client.get('/v1/orders')).json()['items'][0]
        self.assertEqual([e['amount'] for e in order['estimate_history']], [7078])
        path = '/v1/withdrawals'
        scope=(await self.client.get(path)).json()['account_scope']
        saved=(await self.client.post('/v1/recipient',json=dict(account_scope=scope,revision='0',
              recipient=dict(bank='MB',number='00123456789',holder='TEST NAME')))).json()
        body=dict(action='withdraw',amount=1000,key='b'*32,account_scope=scope,revision=saved['revision'])
        rejected = await self.client.post(path, json=dict(body, amount=0))
        self.assertEqual(rejected.status_code, 422)
        before = (await self.client.get(path)).json()
        self.assertEqual(before['withdrawals'], [])
        self.assertEqual(before['funds']['available_vnd'], 7078)
        result=(await self.client.post(path,json=body)).json()
        self.assertEqual(result['funds']['available_vnd'],6078)
        cash = (await self.client.get('/v1/wallet?group=cash')).json()['items']
        self.assertEqual(sorted(r['delta_vnd'] for r in cash), [-1000,7078])
        self.assertEqual((await self.client.get('/v1/wallet?group=in')).json()['items'][0]['kind'], 'credit')
        self.assertEqual((await self.client.get('/v1/wallet?group=out')).json()['items'][0]['kind'], 'withdraw')
        self.assertEqual((await self.client.get(path,headers={'Authorization':'Bearer bob'})).json()['withdrawals'],[])
        self.assertEqual((await self.client.post(path,json=dict(action='cancel',id=1,account_scope=scope))).json()['funds']['available_vnd'],7078)

        small = await self.client.post(path,json=dict(body,key='c'*32,amount=999))
        self.assertEqual(small.status_code,200)
        self.assertEqual(small.json()['funds']['available_vnd'],6079)

    async def test_receipt_home_wallet_and_notifications_scoped(self):
        self.live.register(42)
        self.live.create_link(120, URL, 'tg:123')
        tag = self.live.db.execute('SELECT tag FROM live_links').fetchone()[0]
        self.provider.pages.return_value = [[dict(checkout_id='122', status_code='completed',
             commission_status='Đã duyệt', utm_content=tag, affiliate_net_commission='10000')]]
        list(self.live.sync_pages())
        home = (await self.client.get('/v1/links')).json()
        self.assertEqual(home['settlement']['available_vnd'],7078)
        self.assertEqual(home['breakdown']['approved_vnd'],7078)
        list(self.live.sync_pages())
        for path in ('/v1/links','/v1/orders','/v1/wallet'):
            result = (await self.client.get(path)).json()
            self.assertEqual(result['settlement']['available_vnd'],7078)
            self.assertEqual(result['balance']['estimated_return_vnd'],7078)
            self.assertNotIn('REF001', str(result))
            other = (await self.client.get(path,headers={'Authorization':'Bearer bob'})).json()
            self.assertEqual(other['settlement']['available_vnd'],0)
        event = result['items'][0]
        self.assertTrue(event['settled'])
        self.assertEqual(event['delta_vnd'],0)
        lookup = '/v1/support/lookup'
        found = (await self.client.post(lookup,json={'code':'122'})).json()['order']
        self.assertEqual(found['credit_status'],'available')
        self.assertIsNone((await self.client.post(lookup,json={'code':'122'},headers={'Authorization':'Bearer bob'})).json()['order'])
        route = '/v1/notifications/'+str(event['event_id'])
        self.assertEqual((await self.client.get(route)).json()['order']['credit_status'],'available')
        self.assertEqual((await self.client.get(route,headers={'Authorization':'Bearer bob'})).status_code,404)
        self.assertTrue((await self.client.get('/v1/links')).json()['notifications'][0]['settled'])
        with self.live.db as db:
            db.execute("UPDATE live_orders SET commission_status='pending' WHERE checkout='122'")
        self.assertEqual((await self.client.post(lookup,json={'code':'122'})).json()['order']['credit_status'],'review')

    async def test_same_estimate_then_same_order_amount_on_both_channels(self):
        from cashback.live import LiveUI
        bot = LiveUI(self.live, set())
        card = bot.reply(120, URL, 987, with_card=True)
        self.assertIn('Hoa hồng ước tính: 10.501 đ', card.caption)
        item = (await self.client.get('/v1/links')).json()['items'][0]
        self.assertEqual(item['estimated_commission_vnd'], 10501)
        self.assertIsNone(self.live.totals(120)['share'])
        with self.live.db:
            self.live.db.execute("INSERT INTO live_rate_changes VALUES(1,120,8025,0,'changed',123)")
        tag = self.live.db.execute('SELECT tag FROM live_links').fetchone()[0]
        self.provider.pages.return_value = [[dict(checkout_id='122', status_code='pending',
                                                  utm_content=tag, affiliate_net_commission='10000')]]
        list(self.live.sync_pages())
        page = (await self.client.get('/v1/orders')).json()
        row = page['items'][0]
        self.assertEqual((row['share_bps'], row['before_fee_vnd'], row['service_vnd'],
                          row['withholding_vnd'], row['estimated_return_vnd']), (8025, 8025, 161, 786, 7078))
        self.assertEqual(page['balance']['estimated_return_vnd'], 7078)
        self.assertIn('Hoàn dự kiến: 7.078 đ', bot.reply(120, '/orders', 988))
        self.assertIn('7.078 đ', bot.reply(120, '/balance', 989))
        self.assertIn('Hoa hồng ước tính: 10.501 đ', bot.history(120))

    async def test_checkout_fees_and_timing_are_scoped_and_stable(self):
        from cashback.order_fees import reconcile
        self.live.create_link(120, URL, 'tg:123')
        tag = self.live.db.execute("SELECT tag FROM live_links").fetchone()[0]
        order = dict(checkout_id='110', status_code='pending', purchase_time=1767225600,
                     gmv='12753', utm_content=tag, affiliate_net_commission='701', complete_time=0)
        self.provider.pages.return_value = [[order]]
        list(self.live.sync_pages())
        first = (await self.client.get('/v1/orders')).json()['items'][0]
        self.assertEqual(first['purchased_at'], 1767225600)
        self.assertIsNone(first['completed_at'])
        self.assertNotIn('xtra_vnd', first)
        self.assertEqual(first['order_value_vnd'], 12753)
        self.assertEqual(first['before_fee_vnd'], 563)
        self.assertEqual((first['service_vnd'],first['withholding_vnd'],first['estimated_return_vnd']), (11,55,497))
        with self.live.db:
            reconcile(self.live.db,'110',order_sn='TEST01',gmv=12753,purchased=1767225600,
                      recorded=1767275600,shopee=318,xtra=383,shopee_bps=250,xtra_bps=300)
        order.update(status_code='completed', complete_time=1767325600, gross_commission='318')
        list(self.live.sync_pages())
        updated = (await self.client.get('/v1/orders')).json()['items'][0]
        self.assertEqual(updated['recorded_at'],first['recorded_at'])
        self.assertEqual(updated['completed_at'],1767325600)
        self.assertEqual((updated['shopee_vnd'],updated['xtra_vnd']), (318,383))
        self.assertEqual(updated['gross_vnd'],701)
        other = await self.client.get('/v1/orders', headers={'Authorization':'Bearer bob'})
        self.assertEqual(other.json()['items'], [])
        order.update(affiliate_net_commission='1040')
        list(self.live.sync_pages())
        corrected = (await self.client.get('/v1/orders')).json()['items'][0]
        self.assertNotIn('xtra_vnd', corrected)
        self.assertIsNone(corrected['gross_vnd'])
        self.assertNotEqual(updated['estimated_return_vnd'],corrected['estimated_return_vnd'])
        order.update(gross_commission='1100')
        list(self.live.sync_pages())
        valid = (await self.client.get('/v1/orders')).json()['items'][0]
        self.assertEqual((valid['gross_vnd'],valid['commission_vnd']), (1100,1040))
        self.assertEqual(valid['estimated_return_vnd'],corrected['estimated_return_vnd'])

    async def test_support_lookup_full_identifier_and_private_miss(self):
        self.seed_orders()
        with self.live.db as db:
            db.execute("INSERT INTO live_order_details(checkout,order_sn) VALUES('101','TEST01')")
            for n in range(18):
                db.execute("INSERT INTO live_orders VALUES(?,'a','pending','',NULL,NULL,0)",(str(200+n),))
        path = '/v1/support/lookup'
        # Completed purchase, commission still pending: neither settling nor credited.
        rows = {r['checkout_id']: r for r in (await self.client.get('/v1/orders?group=completed')).json()['items']}
        self.assertNotIn('credit_status', rows['101'])
        with self.live.db as db:
            db.execute("UPDATE live_orders SET commission_status='Đã duyệt' WHERE checkout='101'")
        rows = {r['checkout_id']: r for r in (await self.client.get('/v1/orders?group=completed')).json()['items']}
        self.assertEqual(rows['101']['credit_status'], 'settling')
        with self.live.db as db:
            db.execute("UPDATE live_orders SET net=NULL,share=NULL WHERE checkout='101'")
        rows = {r['checkout_id']: r for r in (await self.client.get('/v1/orders?group=completed')).json()['items']}
        self.assertNotIn('credit_status', rows['101'])
        for code in ['test01','101']:
            res = await self.client.post(path,json={'code':code})
            self.assertEqual(res.status_code,200)
            self.assertEqual(res.json()['order']['checkout_id'],'101')
        for code in ['106','107','UNKNOWN','EST01','01']:
            res = await self.client.post(path,json={'code':code})
            self.assertIsNone(res.json()['order'])
            self.assertFalse(res.json()['ambiguous'])
        self.assertEqual((await self.client.post(path,json={'code':'101','owner':120})).status_code,422)
        for code in ['a/b', '%', '', 'x'*41, 125, None]:
            self.assertEqual((await self.client.post(path,json={'code':code})).status_code,422)
        self.assertEqual((await self.client.post(path,json={'code':'101'},headers={'Authorization':'Bearer bob'})).json()['order'],None)
        self.assertEqual((await self.client.post(path+'?owner=120',json={'code':'101'})).status_code,400)

    async def test_support_photo_private_retry_and_existing_ticket(self):
        import io, base64
        from PIL import Image
        from cashback.admin_console import Console
        from cashback.core import InputError
        console=Console(self.path,{240},8000)
        path='/v1/support/tickets'
        scope=(await self.client.get(path)).json()['account_scope']
        image=io.BytesIO()
        Image.effect_noise((600,900),64).save(image,'JPEG',quality=85,comment=b'private metadata')
        photo=base64.b64encode(image.getvalue()).decode()
        self.assertGreater(len(photo),16384)
        body=dict(code='ABC123',topic='missing',ordered_on='',note='',key='a'*32,account_scope=scope)
        for bad in ['not-an-image',base64.b64encode(b'not jpeg').decode(),'A'*1400001]:
            self.assertEqual((await self.client.post(path,json=dict(body,photo=bad))).status_code,413)
        self.assertEqual((await self.client.get(path)).json()['items'],[])
        result=(await self.client.post(path,json=dict(body,photo=photo))).json()
        self.assertTrue(result['ticket']['has_photo'])
        ref=result['ticket']['reference']
        self.assertTrue((await self.client.post(path,json=dict(body,photo=photo))).json()['existing'])
        self.assertNotIn('photo', (await self.client.get(path)).json()['items'][0])
        self.assertNotIn('photo',console.snapshot(240)['support'][0])
        with self.assertRaises(PermissionError):
            console.support_ticket(120,dict(reference=ref))
        detail=console.support_ticket(240,dict(reference=ref))
        with Image.open(io.BytesIO(base64.b64decode(detail['photo']))) as saved:
            self.assertEqual(saved.size,(600,900))
            self.assertNotIn('comment',saved.info)
        other=(await self.client.post(path,json=dict(body,code='ABC124',key='b'*32))).json()['ticket']['reference']
        before=console.support_ticket(240,dict(reference=other))
        add=dict(reference=other,account_scope=scope,photo=photo)
        bob={'Authorization':'Bearer bob'}
        bob_scope=(await self.client.get(path,headers=bob)).json()['account_scope']
        self.assertEqual((await self.client.post(path,headers=bob,json=dict(add,account_scope=bob_scope))).status_code,404)
        for _ in range(2):
            self.assertTrue((await self.client.post(path,json=add)).json()['attached'])
        with self.assertRaises(InputError):
            console.support_ticket(240,dict(reference=other,state='success',reply='',revision=before['revision']))
        self.assertTrue(console.support_ticket(240,dict(reference=other))['photo'])

    async def test_support_outcomes_and_private_push(self):
        from cashback.admin_console import Console
        from cashback.core import InputError
        from cashback.order_support import SUCCESS
        console = Console(self.path,{240},8000)
        path = '/v1/support/tickets'
        scope = (await self.client.get(path)).json()['account_scope']
        for state,key in [('success','a'),('failed','b')]:
            data=dict(code='ABC123',topic='missing',ordered_on='',note='',key=key*32,account_scope=scope)
            ref=(await self.client.post(path,json=data)).json()['ticket']['reference']
            detail=console.support_ticket(240,dict(reference=ref))
            body=dict(reference=ref,revision=detail['revision'],state=state,reply=' ')
            if state=='failed':
                with self.assertRaises(InputError):
                    console.support_ticket(240,body)
                body['reply']='Sai mã đơn'
            console.support_ticket(240,body)
            ticket=(await self.client.get(path)).json()['items'][0]
            self.assertEqual(ticket['outcome'],state)
            self.assertEqual(ticket['state'],'resolved')
            self.assertEqual(ticket['reply'], SUCCESS if state=='success' else 'Kiểm tra đơn hàng thất bại. Lý do: Sai mã đơn')
            self.assertEqual((await self.client.post(path,json=data)).json()['ticket'],ticket)
            with self.assertRaises(InputError):
                console.support_ticket(240,body)
        push=(await self.client.post('/v1/push',json=dict(scope=scope))).json()
        self.assertEqual(push['support_results'],[{'id':1,'state':'success'},{'id':2,'state':'failed'}])
        headers={'Authorization':'Bearer bob'}
        other=(await self.client.get(path,headers=headers)).json()['account_scope']
        self.assertNotIn('support_results',(await self.client.post('/v1/push',json=dict(scope=other),headers=headers)).json())

    async def test_ticket_retry_private_admin_and_status(self):
        from cashback.live import LiveUI
        bot = LiveUI(self.live,{240},pairing=self.pairs)
        self.seed_orders()
        original = self.live.totals(120)['share']
        path = '/v1/support/tickets'
        scope = (await self.client.get(path)).json()['account_scope']
        data = dict(code='abc123',topic='missing',ordered_on='2026-01-01',note='Mẫu áo xanh',
                    key='a'*32,account_scope=scope)
        response = await self.client.post(path,json=data)
        self.assertEqual(response.status_code,200)
        ticket = response.json()['ticket']
        ref = ticket['reference']
        self.assertEqual(ticket['state'],'open')
        self.assertNotIn('owner',ticket)
        for key in ['a'*32,'b'*32]:
            repeated = (await self.client.post(path,json=dict(data,key=key))).json()
            self.assertTrue(repeated['existing'])
            self.assertEqual(repeated['ticket'],ticket)
        self.assertEqual((await self.client.post(path,json=dict(data,topic='status'))).status_code,409)
        other = await self.client.get(path,headers={'Authorization':'Bearer bob'})
        self.assertEqual(other.json()['items'],[])
        self.assertEqual((await self.client.get(path+'?owner=240')).status_code,400)
        self.assertNotIn(ref,bot.reply(120,'/tickets',1))
        self.assertNotIn('ABC123',bot.reply(120,'/ticket '+ref,2))
        self.assertIn(ref,bot.reply(240,'/tickets',3))
        self.assertIn('ABC123',bot.reply(240,'/ticket '+ref,4))
        api = Mock()
        bot.dispatch(api,{'message':{'chat':{'type':'group','id':240},'from':{'id':240},'text':'/ticket '+ref}})
        api.call.assert_not_called()
        for state in ['review','resolved']:
            bot.reply(240,f'/ticket {ref} {state} Đã kiểm tra',5)
            history = (await self.client.get(path)).json()['items']
            self.assertEqual(len(history),1)
            self.assertEqual((history[0]['state'],history[0]['reply']),(state,'Đã kiểm tra'))
        bot.reply(240,f'/ticket {ref} review X',6)
        self.assertEqual((await self.client.get(path)).json()['items'][0]['state'],'resolved')
        self.assertEqual((await self.client.post(path,json=data)).json()['ticket']['reference'],ref)
        self.assertEqual(self.live.totals(120)['share'],original)
        self.pairs.remove(120,self.pairs.request_removal(120),True)
        self.assertEqual((await self.client.get(path)).status_code,403)
        self.assertEqual((await self.client.post(path,json=data)).status_code,403)

    async def test_ticket_history_paging_and_rebinding(self):
        path = '/v1/support/tickets'
        original = (await self.client.get(path)).json()
        self.assertEqual(original['items'],[])
        data = dict(code='123',topic='amount',ordered_on='',note='Sai tiền',
                    key='a'*32,account_scope=original['account_scope'])
        from unittest.mock import patch
        with patch.object(self.pairs, 'now') as clock:
            for i in range(11):
                clock.return_value = 1800000000+61*i
                res = await self.client.post(path,json=dict(data,key=f'{i:032x}',code=str(i+1000)))
                self.assertEqual(res.status_code,200)
        page = (await self.client.get(path)).json()
        self.assertEqual(len(page['items']),10)
        more = (await self.client.get(path+'?cursor='+page['next_cursor'])).json()
        self.assertIsNone(more['next_cursor'])
        self.assertEqual([item['code'] for item in page['items']+more['items']],
                         [str(x) for x in range(1010,999,-1)])
        self.pairs.remove(120,self.pairs.request_removal(120),True)
        self.pairs.remove(240,self.pairs.request_removal(240),True)
        code = self.pairs.issue(digest('alice'))['code']
        token, _ = self.pairs.claim(240,code)
        self.pairs.decide(240,token,True)
        self.assertEqual((await self.client.post(path,json=data)).status_code,403)
        result = (await self.client.get(path)).json()
        self.assertNotEqual(result['account_scope'],original['account_scope'])
        self.assertEqual(result['items'],[])

    async def test_ticket_validation_scope_and_rate_limit(self):
        path = '/v1/support/tickets'
        scope = (await self.client.get(path)).json()['account_scope']
        data = dict(code='X1234',topic='status',ordered_on='',note='',key='a'*32,account_scope=scope)
        for invalid in [dict(owner=240),dict(topic='bad'),dict(code='x?'),dict(note='x'*301),
                        dict(note='https://example.test'),dict(ordered_on='2050-01-01'),dict(key='1')]:
            self.assertEqual((await self.client.post(path,json=dict(data,**invalid))).status_code,422)
        self.assertEqual((await self.client.post(path,json=dict(data,account_scope='other'))).status_code,403)
        for i in range(6):
            response = await self.client.post(path,json=dict(data,key=str(i)*32,code='X1234'+str(i)))
            self.assertEqual(response.status_code,200 if i<5 else 429)
        self.assertEqual(len((await self.client.get(path)).json()['items']),5)

    async def test_wallet_estimate_is_not_a_payout_and_is_scoped(self):
        self.seed_orders()
        db = self.live.db
        with db:
            db.execute("UPDATE live_orders SET commission_status='Đã duyệt' WHERE checkout='103'")
            db.execute("UPDATE live_orders SET commission_status='approved' WHERE checkout='104'")
        response = await self.client.get('/v1/wallet')
        self.assertEqual(response.status_code,200)
        self.assertEqual(response.headers['cache-control'],'no-store')
        page = response.json()
        self.assertEqual(page['balance']['estimated_return_vnd'],2080)
        self.assertEqual(page['balance']['waiting_orders'],1)
        self.assertEqual(page['breakdown'],dict(approved_vnd=80, approved_orders=1,
                        pending_vnd=2000,pending_orders=2,cancelled_orders=1))
        self.assertNotIn('withdrawable_vnd',page)
        self.assertEqual({e['suffix'] for e in page['items']},{'101','102','103','104','105'})
        other = (await self.client.get('/v1/wallet', headers={'Authorization':'Bearer bob'})).json()
        self.assertNotEqual(other['account_scope'],page['account_scope'])
        self.assertEqual(other['balance']['estimated_return_vnd'],250)
        self.assertEqual({e['suffix'] for e in other['items']},{'107'})
        for query in ['owner=120','group=x','group=all&group=increase','cursor=0','cursor=invalid']:
            self.assertIn((await self.client.get('/v1/wallet?'+query)).status_code,(400,422))
        self.assertEqual((await self.client.post('/v1/wallet')).status_code,405)
        self.pairs.remove(120,self.pairs.request_removal(120),True)
        self.assertEqual((await self.client.get('/v1/wallet')).status_code,403)

    async def test_wallet_changes_follow_checkout_not_page_or_filter(self):
        self.live.create_link(120, URL, 'tg:123')
        tag = self.live.db.execute('SELECT tag FROM live_links').fetchone()[0]
        order = dict(checkout_id='11223344',status_code='pending',utm_content=tag,
                     affiliate_net_commission='701')
        self.provider.pages.return_value = [[order]]
        list(self.live.sync_pages())
        order.update(affiliate_net_commission='1040')
        list(self.live.sync_pages())
        amount = self.live.orders(120)[0]['share']
        order.update(status_code='completed')
        list(self.live.sync_pages())
        order.update(status_code='cancelled')
        list(self.live.sync_pages())
        list(self.live.sync_pages())
        result = (await self.client.get('/v1/wallet')).json()
        self.assertEqual([e['delta_vnd'] for e in result['items']],[-amount,0,amount-497,497])
        order = (await self.client.get('/v1/orders')).json()['items'][0]
        self.assertEqual([e['amount'] for e in order['estimate_history']], [0,amount,497])
        self.assertEqual(order['estimate_history'][0]['previous'],amount)
        self.assertEqual((await self.client.get('/v1/wallet?group=cash')).json()['items'],[])
        detail = (await self.client.get('/v1/notifications/'+str(result['items'][0]['event_id']))).json()
        self.assertEqual(detail['order']['estimate_history'],order['estimate_history'])
        self.assertIsNone(result['balance']['estimated_return_vnd'])
        self.assertEqual(result['breakdown']['cancelled_orders'],1)
        self.assertEqual(result['breakdown']['approved_orders'],0)
        inc = (await self.client.get('/v1/wallet?group=increase')).json()
        dec = (await self.client.get('/v1/wallet?group=decrease')).json()
        self.assertEqual([e['delta_vnd'] for e in inc['items']],[amount-497,497])
        self.assertEqual([e['delta_vnd'] for e in dec['items']],[-amount])
        event = inc['items'][0]['event_id']
        detail = (await self.client.get('/v1/notifications/'+str(event))).json()['order']
        self.assertEqual(detail['purchase_status'],'cancelled')
        self.provider.pages.return_value = [[]]
        list(self.live.sync_pages())
        self.assertEqual((await self.client.get('/v1/wallet')).json()['items'],[])

    async def test_wallet_existing_and_missing_are_not_credits(self):
        from cashback import order_inbox
        self.seed_orders()
        db = self.live.db
        with db:
            db.execute('DELETE FROM live_order_events')
            order_inbox.baseline(db)
            for n in range(1,26):
                db.execute("UPDATE live_orders SET net=?,share=? WHERE checkout='102'",(n*2,n))
        page = (await self.client.get('/v1/wallet?group=increase')).json()
        self.assertEqual(len(page['items']),20)
        more = (await self.client.get('/v1/wallet?group=increase&cursor='+page['next_cursor'])).json()
        rows = page['items'] + more['items']
        self.assertEqual([e['amount'] for e in rows],list(range(25,0,-1)))
        self.assertTrue(all(e['delta_vnd']==1 for e in rows))
        self.assertEqual(page['balance'],more['balance'])
        self.assertIsNone(more['next_cursor'])
        older = (await self.client.get('/v1/wallet?cursor='+str(rows[-1]['event_id']))).json()['items']
        self.assertEqual(len(older),5)
        self.assertTrue(all(e['delta_vnd'] is None for e in older))

    async def test_notifications_follow_sync_and_open_current_order(self):
        self.live.create_link(120, URL, 'tg:123')
        tag = self.live.db.execute('SELECT tag FROM live_links').fetchone()[0]
        order = dict(checkout_id='12345678', status_code='pending', utm_content=tag,
                     affiliate_net_commission='701')
        self.provider.pages.return_value = [[order]]
        list(self.live.sync_pages())
        list(self.live.sync_pages())
        feed = (await self.client.get('/v1/links')).json()['notifications']
        self.assertEqual(len(feed), 1)
        first = feed[0]
        self.assertEqual((first['kind'],first['suffix'],first['amount']), ('new','345678',497))
        self.assertGreater(first['happened'], 0)
        self.assertNotIn('checkout', first)
        route = '/v1/notifications/' + str(first['event_id'])
        for change in [dict(affiliate_net_commission='900'),dict(commission_status='pending'),
                       dict(status_code='completed'),dict(status_code='cancelled')]:
            order.update(change)
            list(self.live.sync_pages())
        page = (await self.client.get('/v1/orders')).json()
        events = page['notifications']
        self.assertEqual([e['kind'] for e in events], ['status','status','commission','amount','new'])
        self.assertEqual(events[0]['amount'], 0)
        self.assertEqual(events[-1], first)
        detail = await self.client.get(route)
        self.assertEqual(detail.json()['order'], page['items'][0])
        self.assertEqual(detail.json()['account_scope'], page['account_scope'])
        self.assertEqual(detail.headers['cache-control'], 'no-store')
        self.assertEqual((await self.client.get(route, headers={'Authorization':'Bearer bob'})).status_code,404)
        self.assertEqual((await self.client.get(route, headers={'Authorization':'Bearer unknown'})).status_code,403)
        self.assertEqual((await self.client.get(route+'?owner=120')).status_code,400)
        self.assertEqual((await self.client.get('/v1/notifications/0')).status_code,422)
        self.assertEqual((await self.client.post(route)).status_code,405)
        self.provider.pages.return_value = [[]]
        list(self.live.sync_pages())
        self.assertEqual((await self.client.get('/v1/links')).json()['notifications'], [])
        self.assertEqual((await self.client.get(route)).status_code,404)

    async def test_inbox_baseline_is_undated_private_and_idempotent(self):
        from cashback import order_inbox
        self.seed_orders()
        db = self.live.db
        with db:
            db.execute("DELETE FROM live_order_events")
            order_inbox.baseline(db)
            order_inbox.baseline(db)
        feed = (await self.client.get('/v1/links')).json()['notifications']
        self.assertEqual({e['suffix'] for e in feed}, {'101','102','103','104','105'})
        self.assertEqual(len(feed), 5)
        self.assertTrue(all(e['kind']=='existing' and e['happened'] is None for e in feed))
        self.assertIsNone(next(e['amount'] for e in feed if e['suffix']=='102'))
        with db:
            db.execute("UPDATE live_orders SET commission_status='APPROVED' WHERE checkout='101'")
        self.assertEqual(order_inbox.recent(db,120)[0]['kind'], 'approved')
        feed = order_inbox.recent(db,120)
        with self.assertRaises(RuntimeError), db:
            db.execute("UPDATE live_orders SET status='paid' WHERE checkout='102'")
            raise RuntimeError()
        self.assertEqual(order_inbox.recent(db,120),feed)
        with db:
            for n in range(60):
                db.execute("UPDATE live_orders SET share=? WHERE checkout='103'", (n,))
        events = order_inbox.recent(db,120)
        self.assertEqual([e['amount'] for e in events],list(range(59,9,-1)))
        self.assertEqual(len(order_inbox.recent(db,240)),1)

    async def test_orders_and_totals_match_telegram_without_provider_calls(self):
        self.seed_orders()
        page = (await self.client.get('/v1/orders')).json()
        self.assertEqual([i['checkout_id'] for i in page['items']],
                         [r['checkout'] for r in self.live.orders(120)])
        self.assertEqual(page['balance'], dict(estimated_return_vnd=2080, counted_orders=3,
                         waiting_orders=1, last_sync_at=12345, sync_failed=False))
        self.assertEqual(page['balance']['estimated_return_vnd'], self.live.totals(120)['share'])
        self.assertEqual((await self.client.get('/v1/links')).json()['balance'], page['balance'])
        self.assertEqual((await self.client.get('/v1/balance')).json(),
                         dict(page['balance'], mode='LIVE', account_scope=page['account_scope']))
        for row in page['items']:
            self.assertFalse({'tag', 'owner', 'net', 'commission'} & row.keys())
        other = (await self.client.get('/v1/orders', headers={'Authorization':'Bearer bob'})).json()
        self.assertNotEqual(page['account_scope'], other['account_scope'])
        self.assertEqual([r['checkout_id'] for r in other['items']], ['107'])
        self.assertEqual(other['balance']['estimated_return_vnd'], 250)
        self.provider.pages.assert_not_called()
        self.provider.create_link.assert_not_called()

    async def test_orders_carry_the_picture_of_their_own_link(self):
        self.seed_orders()
        picture = 'https://down-vn.img.susercontent.com/file/abcdef123456'
        for expected in (None, picture):
            if expected:
                with self.live.db:
                    self.live.db.execute('INSERT INTO live_previews VALUES(?,?,?,?,?,?,?,?)',
                                         ('a', '123', 'Áo', 100000, expected, 1, 10501, 1))
            mine = (await self.client.get('/v1/orders')).json()['items']
            self.assertTrue(mine)
            self.assertEqual({row['image_url'] for row in mine}, {expected})
        other = (await self.client.get('/v1/orders', headers={'Authorization':'Bearer bob'})).json()
        self.assertEqual([row['image_url'] for row in other['items']], [None])

    async def test_switch_account_with_old_pagination_then_return(self):
        self.seed_orders()
        with self.live.db:
            for i in range(12):
                tag = f'alice-{i}'
                self.live.db.execute('INSERT INTO live_links VALUES(?,120,?,?,8000,1)',
                                     (tag, f'tg:extra{i}', SHORT + str(i)))
                self.live.db.execute("INSERT INTO live_orders VALUES(?,?,'pending','',10,8,0)",
                                     (str(200+i), tag))
        for route in ('/v1/links', '/v1/orders'):
            first = (await self.client.get(route)).json()
            self.assertIsNotNone(first['next_cursor'])
            next_page = route + '?cursor=' + first['next_cursor']
            blocked = await self.client.get(next_page, headers={'Authorization': 'Bearer unpaired'})
            self.assertEqual(blocked.status_code, 403)
            self.assertNotIn(SHORT, blocked.text)
            switched = await self.client.get(next_page, headers={'Authorization': 'Bearer bob'})
            self.assertEqual(switched.status_code, 200)
            self.assertEqual(switched.headers['cache-control'], 'no-store')
            page = switched.json()
            self.assertNotEqual(page['account_scope'], first['account_scope'])
            self.assertEqual([r['url'] for r in page['items']], [SHORT + 'B'])
            self.assertEqual(page['balance']['estimated_return_vnd'], 250)
            self.assertEqual((await self.client.get(route)).json(), first)
        self.provider.create_link.assert_not_called()
        self.provider.pages.assert_not_called()

    async def test_filter_never_changes_total_or_converts_missing_into_zero(self):
        self.seed_orders()
        for group, amounts in [('processing',[0,80,None]), ('completed',[2000]), ('cancelled',[0])]:
            page = (await self.client.get('/v1/orders?group='+group)).json()
            self.assertEqual([row['estimated_return_vnd'] for row in page['items']], amounts)
            self.assertEqual(page['balance']['estimated_return_vnd'], 2080)
            self.assertEqual(page['group'], group)

    async def test_empty_unsynced_failure_and_corrections(self):
        empty = (await self.client.get('/v1/orders')).json()
        self.assertIsNone(empty['balance']['last_sync_at'])
        self.assertIsNone(empty['balance']['estimated_return_vnd'])
        self.assertEqual(empty['items'], [])
        self.seed_orders()
        with self.live.db:
            self.live.db.execute("INSERT INTO live_health VALUES('sync','network',1,12346,NULL,'',0)")
            self.live.db.execute("UPDATE live_orders SET status='cancelled' WHERE checkout='101'")
        for _ in range(2):
            balance = (await self.client.get('/v1/balance')).json()
            self.assertTrue(balance['sync_failed'])
            self.assertEqual(balance['last_sync_at'], 12345)
            self.assertEqual(balance['estimated_return_vnd'], 80)

    async def test_paginate_orders_and_reject_invalid_queries(self):
        self.seed_orders()
        with self.live.db:
            self.live.db.executemany("INSERT INTO live_orders VALUES(?,'a','pending','',20,16,0)",
                                     [(str(i),) for i in range(200,213)])
        first = (await self.client.get('/v1/orders?group=processing')).json()
        second = (await self.client.get('/v1/orders?group=processing&cursor='+first['next_cursor'])).json()
        self.assertEqual(len(first['items']),10)
        self.assertEqual(len({o['checkout_id'] for o in first['items']+second['items']}),16)
        self.assertIsNone(second['next_cursor'])
        for query in ('group=bad','group=all&group=all','owner=240','cursor=0','cursor=abc'):
            self.assertIn((await self.client.get('/v1/orders?'+query)).status_code, (400,422))
        self.assertEqual((await self.client.get('/v1/balance?owner=240')).status_code,400)

    async def test_order_routes_revoked_and_read_only(self):
        self.seed_orders()
        self.pairs.remove(120, self.pairs.request_removal(120), True)
        for route in ('/v1/orders','/v1/balance'):
            self.assertEqual((await self.client.get(route)).status_code,403)
            self.assertEqual((await self.client.post(route)).status_code,405)
            self.assertEqual((await self.client.get(route,headers={'Authorization':'Bearer unknown'})).status_code,403)
        self.assertEqual((await self.client.post('/v1/sync')).status_code,404)

    async def test_admin_policy_enforced_on_paired_session(self):
        from cashback import accounts
        from cashback.admin_console import Console
        web = Console(self.path, {240}, 8025)
        user = web.alias(120)
        accounts.change(web,240,user,0,'rate',0,'Kiểm thử')
        accounts.change(web,240,user,1,'note','Nội bộ riêng','Lưu ghi chú')
        page = (await self.client.get('/v1/links')).json()
        self.assertEqual(page['new_link_share_bps'],0)
        self.assertNotIn('Nội bộ riêng',str(page))
        self.assertEqual((await self.create()).status_code,200)
        self.assertEqual(self.live.recent_links(120)[0]['bps'],0)
        accounts.change(web,240,user,2,'locked',True,'Khóa thử')
        for path in ('/v1/telegram','/v1/links','/v1/orders','/v1/balance','/v1/recipient','/v1/test-wallet'):
            response = await self.client.get(path)
            self.assertEqual(response.status_code,423,path)
        self.assertEqual((await self.create(key='c'*32)).status_code,423)
        self.assertEqual((await self.client.get('/v1/links',headers={'Authorization':'Bearer bob'})).status_code,200)
        self.assertEqual(self.provider.create_link.call_count,1)
        accounts.change(web,240,user,3,'locked',False,'Mở thử')
        self.assertEqual((await self.client.get('/v1/telegram')).json()['state'],'linked')
        self.assertEqual((await self.client.get('/v1/links')).status_code,200)
