"""The cable-free path: closed until set up, and only for the owner's own devices."""
import asyncio
import importlib.util
import json
from pathlib import Path
import socket
import subprocess
from tempfile import TemporaryDirectory
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from cashback import private_network as net

HOST = 'laptop.tail1234.ts.net'
OWNER = 'owner@example.com'
READY = {'TCP': {'443': {'HTTPS': True}},
         'Web': {HOST + ':443': {'Handlers': {'/': {'Proxy': net.TARGET}}}}}


class ConfigTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / 'private-network.json'

    def test_missing_is_off_and_damaged_is_refused(self):
        self.assertIsNone(net.load(self.path))
        good = dict(host=HOST, logins=[OWNER])
        self.path.write_text(json.dumps(good))
        self.assertEqual(net.load(self.path), net.Network(HOST, frozenset({OWNER})))
        for bad in ([], {}, dict(good, logins=[]), dict(good, logins=['*']), dict(good, logins=OWNER),
                    dict(good, host='example.com'), dict(good, host='*.ts.net'), dict(good, host=HOST + '/x'),
                    dict(good, extra=1)):
            self.path.write_text(json.dumps(bad))
            with self.subTest(bad), self.assertRaises(ValueError):
                net.load(self.path)

    def test_setup_stores_this_computer_and_its_owner(self):
        data = {'BackendState': 'Running', 'Self': {'DNSName': 'Laptop.tail1234.ts.net.', 'UserID': 7},
                'User': {'7': {'LoginName': OWNER}, '8': {'LoginName': 'guest@example.com'}}}
        with patch.object(net, 'call', return_value=json.dumps(data)):
            net.setup(self.path)
        self.assertEqual(net.load(self.path), net.Network(HOST, frozenset({OWNER})))

    def test_check_reports_ready_off_and_public(self):
        self.path.write_text(json.dumps(dict(host=HOST, logins=[OWNER])))
        def site(name, path):
            return {'Web': {name + ':443': {'Handlers': {path: {'Proxy': net.TARGET}}}}}
        for name, served, alive, ready, words in (
                (HOST, READY, True, True, 'sẵn sàng'), (HOST, READY, False, False, 'chưa chạy'),
                (HOST, {}, True, False, 'đang tắt'), (HOST, site(HOST, '/foo'), True, False, 'đang tắt'),
                (HOST, site('old.tail1234.ts.net', '/'), True, False, 'đang tắt'),
                ('new.tail1234.ts.net', READY, True, False, 'đổi tên'),
                (HOST, dict(READY, AllowFunnel={HOST + ':443': True}), True, False, 'Funnel')):
            running = json.dumps({'BackendState': 'Running', 'Self': {'DNSName': name + '.'}})
            with self.subTest(words), patch.object(net, 'answering', return_value=alive), \
                 patch.object(net, 'call', side_effect=[running, json.dumps(served)]):
                result = net.check(self.path)
                self.assertEqual(result[0], ready)
                self.assertIn(words, result[1])
        with patch.object(net, 'call', return_value='{"BackendState":"Stopped"}'):
            self.assertFalse(net.check(self.path)[0])

    def test_on_never_replaces_another_shared_service(self):
        for served in ({'Web': {HOST + ':443': {'Handlers': {'/': {'Proxy': 'http://127.0.0.1:3000'}}}}},
                       {'TCP': {'443': {'TCPForward': '127.0.0.1:22'}}},
                       dict(READY, AllowFunnel={HOST + ':443': True})):
            with self.subTest(served), patch.object(net, 'current_name', return_value=HOST), \
                 patch.object(net, 'load', return_value=net.Network(HOST, frozenset({OWNER}))), \
                 patch.object(net, 'call', return_value=json.dumps(served)) as call, self.assertRaises(SystemExit):
                net.main(['on'])
            self.assertEqual([c.args for c in call.call_args_list], [('serve', 'status', '--json')])

    def test_on_needs_our_own_api_behind_the_port(self):
        with patch.object(net, 'load', return_value=net.Network(HOST, frozenset({OWNER}))), \
             patch.object(net, 'current_name', return_value=HOST) as name, \
             patch.object(net, 'answering', return_value=False), patch.object(net, 'call', return_value='{}') as call:
            with self.assertRaisesRegex(SystemExit, 'chưa chạy'):
                net.main(['on'])
            name.return_value = 'new.tail1234.ts.net'
            with self.assertRaisesRegex(SystemExit, 'đổi tên'):
                net.main(['on'])
        self.assertEqual([c.args for c in call.call_args_list], [('serve', 'status', '--json')])

    def test_off_needs_no_saved_file_and_leaves_other_services_alone(self):
        def off(before, after):
            """What was switched off, for these rules before and after switching off."""
            done = []

            def call(*args, **_):
                if args == ('serve', 'status', '--json'):
                    return json.dumps(after if done else before)
                done.append(args)
                return ''
            with patch.object(net, 'current_name', return_value=HOST), patch.object(net, 'call', side_effect=call), \
                 patch.object(net, 'load', side_effect=AssertionError('the file may be gone')):
                net.close()
            return done
        other = {'Web': {HOST + ':443': {'Handlers': {'/': {'Proxy': 'http://127.0.0.1:3000'}}}}}
        self.assertEqual(off(other, other), [])
        self.assertEqual(off(READY, {}), [('serve', '--https=443', '--set-path=/', 'off')])
        # Still there, or left under a former name of the laptop: never reported as closed.
        renamed = {'Web': {'old.tail1234.ts.net:443': READY['Web'][HOST + ':443']}}
        for stuck in (READY, renamed):
            with self.subTest(stuck), self.assertRaises(RuntimeError):
                off(stuck, stuck)

    def test_link_to_allow_https_reaches_the_owner(self):
        page = 'https://login.tailscale.com/f/serve?node=abc'
        with patch.object(net, 'tailscale', return_value='tailscale'), \
             patch.object(net.subprocess, 'run', side_effect=subprocess.TimeoutExpired('x', 1, None, page.encode())), \
             self.assertRaisesRegex(RuntimeError, 'serve\\?node=abc'):
            net.call('serve')


@unittest.skipUnless(all(importlib.util.find_spec(p) for p in ('fastapi', 'httpx', 'cryptography')), 'needs FastAPI')
class GateTests(unittest.IsolatedAsyncioTestCase):
    def app(self, network, links=None):
        from cashback.pair_api import create_pair_app
        self.verifier = Mock()
        self.verifier.subject.return_value = 'subject'
        store = Mock(live_path=SimpleNamespace(is_file=lambda: False))
        store.status.return_value = {'state': 'unlinked'}
        return create_pair_app(store, self.verifier, links, network)

    async def ask(self, app, base, headers):
        import httpx
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=base) as client:
            return await client.get('/v1/telegram', headers=[('Authorization', 'Bearer x'), *headers])

    async def test_only_the_owner_passes_and_nothing_is_verified_before(self):
        app = self.app(net.Network(HOST, frozenset({OWNER})))
        base = 'http://' + HOST
        name = 'Tailscale-User-Login'
        for headers in ([], [(name, 'guest@example.com')], [(name, '')], [(name, OWNER), (name, 'guest@example.com')]):
            with self.subTest(headers):
                response = await self.ask(app, base, headers)
                # 403 would make the app drop its Telegram link, 404 an order that still exists.
                self.assertEqual(response.status_code, 503)
                self.assertEqual(response.headers['cache-control'], 'no-store')
        self.verifier.subject.assert_not_called()
        self.assertEqual((await self.ask(app, base, [(name, 'Owner@Example.com')])).json(), {'state': 'unlinked'})
        for other in ('http://localhost', 'http://other.tail1234.ts.net'):
            self.assertEqual((await self.ask(app, other, [(name, OWNER)])).status_code, 400)
        # The laptop itself may only ask for /health.
        self.assertEqual((await self.ask(app, 'http://127.0.0.1', [(name, OWNER)])).status_code, 503)

    async def test_usb_port_keeps_its_rules(self):
        app = self.app(None)
        header = [('Tailscale-User-Login', OWNER)]
        self.assertEqual((await self.ask(app, 'https://127.0.0.1', [])).status_code, 200)
        self.assertEqual((await self.ask(app, 'http://127.0.0.1', header)).status_code, 400)
        self.assertEqual((await self.ask(app, 'https://' + HOST, header)).status_code, 400)

    async def test_port_opens_beside_usb_and_closes_again(self):
        import httpx
        with socket.socket() as probe:
            probe.bind(('127.0.0.1', 0))
            port = probe.getsockname()[1]
        with patch.object(net, 'PORT', port), patch.object(net, 'close') as close:
            stop = net.serve(self.app(net.Network(HOST, frozenset({OWNER})), Mock()))
            try:
                async with httpx.AsyncClient(transport=httpx.AsyncHTTPTransport(retries=5)) as client:
                    response = await client.get(f'http://127.0.0.1:{port}/health', headers={
                        'Host': HOST, 'Tailscale-User-Login': OWNER})
                self.assertEqual(response.json()['status'], 'ok')
                self.assertTrue(await asyncio.to_thread(net.answering))
            finally:
                stop()
            with self.assertRaises(httpx.ConnectError):
                httpx.get(f'http://127.0.0.1:{port}/health', trust_env=False)
            close.assert_not_called()

    def test_a_taken_port_stops_the_forwarding_unless_we_hold_it(self):
        for ours in (False, True):
            with self.subTest(ours=ours), socket.socket() as taken, patch('builtins.print') as said, \
                 patch.object(net, 'close') as close, patch.object(net, 'answering', return_value=ours):
                taken.bind(('127.0.0.1', 0))
                taken.listen()
                with patch.object(net, 'PORT', taken.getsockname()[1]):
                    net.serve(self.app(net.Network(HOST, frozenset({OWNER}))))
                    for thread in threading.enumerate():
                        if thread.name == 'private-network':
                            thread.join(10)
                said.assert_called_once()
                self.assertEqual(close.call_count, 0 if ours else 1)


if __name__ == '__main__':
    unittest.main()
