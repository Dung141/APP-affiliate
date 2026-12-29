"""Loopback only. No remote API calls, proxy headers or request logging."""
import base64
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import sqlite3
import webbrowser

from . import accounts
from .admin_auth import HOST, LIFETIME, PORT, ORIGIN, Sessions
from .admin_console import Console, reader
from .android_links import configured_admins, link_config
from .core import InputError
from .service_control import when_database_ready
from .trial_qr import render

ROOT = Path(__file__).with_name('admin_web')
ASSETS = {'/': ('index.html', 'text/html'), '/admin.js': ('admin.js', 'text/javascript'),
          '/admin.css': ('admin.css', 'text/css')}


class Handler(BaseHTTPRequestHandler):
    timeout = 8

    def log_message(self, *args):
        pass

    def send_data(self, status, data, mime='application/json'):
        if not isinstance(data, bytes):
            data = json.dumps(data).encode()
        self.send_response(status)
        self.send_header('Content-Type', mime + '; charset=utf-8')
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Referrer-Policy', 'no-referrer')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Content-Security-Policy', "default-src 'self'; img-src 'self' data:; "
                         "frame-ancestors 'none'; object-src 'none'; base-uri 'none'; form-action 'none'")
        self.end_headers()
        self.wfile.write(data)

    def local(self):
        return self.headers.get_all('Host') == [self.server.origin.removeprefix('http://')]

    def do_GET(self):
        if not self.local() or self.path not in ASSETS:
            return self.send_data(404, {})
        name, mime = ASSETS[self.path]
        self.send_data(200, (ROOT / name).read_bytes(), mime)

    def do_POST(self):
        if (not self.local() or self.headers.get_all('Origin') != [self.server.origin]
                or self.headers.get('Content-Type') != 'application/json'
                or 'Transfer-Encoding' in self.headers):
            return self.send_data(403, {})
        try:
            length = int(self.headers.get('Content-Length', '0'))
            if not 2 <= length <= 4096:
                raise ValueError
            body = json.loads(self.rfile.read(length).decode())
            if not isinstance(body, dict):
                raise ValueError
            data = self.dispatch(body)
        except PermissionError:
            return self.send_data(401, {'error': 'Phiên hoặc mã hết hạn. Lấy mã mới bằng /admin.'})
        except InputError as exc:
            return self.send_data(409, {'error': str(exc)})
        except (ValueError, TypeError, RecursionError):
            return self.send_data(400, {'error': 'Dữ liệu không hợp lệ. Kiểm tra lại rồi thử tiếp.'})
        except (OSError, sqlite3.Error, KeyError):
            return self.send_data(503, {'error': 'Không đọc được dữ liệu. Kiểm tra bot và tải lại.'})
        self.send_data(200, data)

    def dispatch(self, body):
        sessions, console = self.server.sessions, self.server.console
        if self.path == '/login':
            return dict(token=sessions.login(body.get('code')), seconds=LIFETIME)
        actor = sessions.check(self.headers.get('X-Session', ''), self.path == '/logout')
        if self.path == '/logout':
            return {}
        if self.path == '/payout-status':
            from . import live_stats
            from .live_payout import queue_status
            with reader(console.path) as db:
                console.authorize(db, actor)
                status = queue_status(db)
                status['statsVersion'] = live_stats.version(db)
            version = console.support_version(console.support_queue())
            if version:
                status['supportVersion'] = version
            return status
        if self.path == '/payout-case':
            from .payout_cases import admin
            return admin(console, actor, body)
        if self.path == '/ranking':
            from .leaderboard import approve
            if set(body) != {'month', 'revision', 'checked'} or body['checked'] is not True:
                raise ValueError
            return approve(console, actor, body['month'], body['revision'])
        if self.path == '/support':
            return console.support_ticket(actor, body)
        if self.path == '/snapshot':
            return console.snapshot(actor)
        if self.path == '/profile':
            return console.profile(actor, body.get('user'))
        if self.path == '/account':
            if set(body) != {'user','revision','action','value','reason'}:
                raise ValueError
            accounts.change(console, actor, body['user'], body['revision'], body['action'], body['value'], body['reason'])
            return {'changed': True}
        number, revision = body.get('number'), body.get('revision')
        if type(number) is not int or not isinstance(revision, str):
            raise ValueError
        if self.path == '/payout':
            from .live_payout import admin
            return admin(console,actor,number,body.get('action'),body.get('note'),body.get('checked'),
                         expected=(revision,body.get('shown')))
        if self.path == '/trial':
            console.change(actor, number, revision, body.get('action'), body.get('note'))
            return {'changed': True}
        if self.path == '/qr':
            with reader(console.path) as db:
                console.authorize(db, actor)
            png = render(console.trial(actor, number, revision))
            return dict(png=base64.b64encode(png).decode('ascii'))
        raise ValueError


def create_server(console, port=PORT):
    server = ThreadingHTTPServer((HOST, port), Handler)
    server.origin = f'http://{HOST}:{server.server_port}'
    server.console = console
    server.sessions = Sessions(console.pairs, console.admins)
    return server


def main():
    try:
        options = link_config()
        path = Path(options.get('LIVE_DB_PATH', 'data/addlivetag-live.sqlite3'))
        admins = configured_admins(options)
        console = when_database_ready(lambda: Console(
            path, admins, int(options.get('CASHBACK_BPS', '10000')), options.get('ADDLIVETAG_AFF_ID')))
        server = create_server(console)
    except (OSError, sqlite3.Error, ValueError, KeyError):
        raise SystemExit('Kiểm tra run-live.cmd, ADMIN_USER_IDS, LIVE_DB_PATH và cổng 8765.') from None
    with server:
        print(f'CashBack Affiliate 0.35 · {ORIGIN} · Nhắn /admin cho bot để lấy mã. Ctrl+C để tắt.', flush=True)
        try:
            webbrowser.open(ORIGIN)
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == '__main__':
    main()
