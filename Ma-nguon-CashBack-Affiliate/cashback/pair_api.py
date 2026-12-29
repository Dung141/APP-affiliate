"""Firebase-authenticated pairing and opt-in links over local USB HTTPS."""
import argparse
from contextlib import closing
from datetime import datetime, timedelta, timezone
import ipaddress
import json
import os
from pathlib import Path
import sqlite3

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.concurrency import run_in_threadpool

from .api_reader import ApiError
from .firebase_tokens import FirebaseTokens
from .pairing import PairError, PairStore, digest
from .core import InputError
from .trial_wallet import StaleTrial, TrialUnavailable
from .addlivetag import ProviderError
from .android_links import configured_links, link_config
from . import usb_push, accounts, leaderboard, order_support, recipient, live_payout, private_network


def create_pair_app(store, verifier, links=None, network=None):
    """network is set only for the port behind Tailscale Serve, which ends TLS before it gets here."""
    app = FastAPI(title='Hoàn phí · Liên kết tài khoản', docs_url=None, redoc_url=None,
                  openapi_url=None, redirect_slashes=False)
    app.add_middleware(TrustedHostMiddleware,
                       allowed_hosts=[network.host, '127.0.0.1'] if network else ['127.0.0.1', 'localhost'])

    @app.middleware('http')
    async def private(request: Request, call_next):
        is_link = links is not None and request.url.path == '/v1/links'
        support = links is not None and request.url.path in ('/v1/support/lookup', '/v1/support/tickets')
        allowed = set()
        if links is not None and request.method == 'GET':
            if is_link or request.url.path == '/v1/support/tickets':
                allowed = {'cursor'}
            elif request.url.path == '/v1/products':
                allowed = {'cursor', 'item_id'}
            elif request.url.path in ('/v1/orders', '/v1/wallet'):
                allowed = {'group', 'cursor'}
            elif request.url.path == '/v1/leaderboard':
                allowed = {'period'}
        params = request.query_params.multi_items()
        length = request.headers.get('content-length', '0')
        max_body = 1600000 if support and request.url.path == '/v1/support/tickets' else 16384
        if network and not network.admits(request):
            # Not 403 or 404. The app would drop its Telegram link or an order that still exists.
            response = JSONResponse({'error': 'network_refused'}, status_code=503)
        elif ((not network and request.url.scheme != 'https')
                or (request.scope['query_string'] and (not params or len(params) != len(request.query_params)
                    or not set(request.query_params).issubset(allowed)))
                or not (length == '0' or ((is_link or support or
                        (links is not None and request.url.path in ('/v1/recipient','/v1/test-wallet','/v1/withdrawals','/v1/push'))) and request.method == 'POST'
                        and len(length) <= 7 and length.isdigit() and int(length) <= max_body))
                or 'transfer-encoding' in request.headers):
            response = JSONResponse({'error': 'invalid_request'}, status_code=400)
        else:
            response = await call_next(request)
        response.headers['Cache-Control'] = 'no-store'
        response.headers['X-Content-Type-Options'] = 'nosniff'
        return response

    @app.exception_handler(ApiError)
    async def error(request, exc):
        return JSONResponse({'error': exc.code}, status_code=exc.status)

    def run(request, action):
        headers = request.headers.getlist('authorization')
        if len(headers) != 1:
            raise ApiError(401, 'unauthorized')
        subject = verifier.subject(headers[0])
        try:
            if request.url.path == '/v1/telegram' and store.live_path.is_file():
                with store.transaction() as (pairs, _):
                    bound = pairs.execute('SELECT owner FROM bindings WHERE subject=?', (subject,)).fetchone()
                if bound:
                    with closing(sqlite3.connect(store.live_path.as_uri()+'?mode=ro', uri=True)) as db:
                        if accounts.locked(db, bound[0]):
                            raise ApiError(423, 'account_locked')
            return action(subject)
        except PairError as exc:
            code = str(exc)
            if code in ('rate_limited', 'already_linked'):
                raise ApiError(429 if code == 'rate_limited' else 409, code) from None
            raise ApiError(503, 'pairing_unavailable') from None
        except (sqlite3.Error, ValueError):
            raise ApiError(503, 'pairing_unavailable') from None

    @app.get('/health')
    def health():
        return {'service': 'android-orders' if links else 'pairing', 'status': 'ok'}

    @app.get('/v1/telegram')
    def status(request: Request):
        return run(request, store.status)

    @app.post('/v1/telegram')
    def issue(request: Request):
        return run(request, store.issue)

    @app.delete('/v1/telegram')
    def cancel(request: Request):
        return run(request, store.cancel)

    if links is not None:
        def trial_request(subject, data=None):
            with links.account(subject) as (_, owner, scope):
                admin = links.trial.allowed(owner)
                args = {}
                join = isinstance(data,dict) and data.get('action') == 'join'
                customer = isinstance(data,dict) and data.get('action') in ('withdraw','cancel')
                if not admin and not join:
                    if not links.trial.viewer(scope) or (data is not None and not customer):
                        raise ApiError(403,'forbidden')
                    args = dict(viewer_scope=scope)
                if join:
                    if (admin or set(data) != {'mode','account_scope','action','code'}
                            or data['mode'] != 'TEST' or data['account_scope'] != scope
                            or not isinstance(data['code'],str) or len(data['code']) != 10):
                        raise ApiError(422,'invalid_trial')
                    args = dict(viewer_scope=scope,code=data['code'])
                elif data is not None:
                    if not isinstance(data,dict) or data.get('mode') != 'TEST' or not isinstance(data.get('revision'),str):
                        raise ApiError(422,'invalid_trial')
                    action = data.get('action')
                    if action not in ('add','reset','withdraw','cancel') or (admin and customer):
                        raise ApiError(422,'invalid_trial')
                    fields = {'action','revision'}
                    if action == 'cancel':
                        fields.add('number')
                    else:
                        fields.add('amount')
                    if action == 'withdraw':
                        fields.add('destination')
                    if set(data) != fields | {'mode','account_scope'}:
                        raise ApiError(422,'invalid_trial')
                    if data['account_scope'] != scope:
                        raise ApiError(409,'account_changed')
                    args.update({k:data[k] for k in fields})
                # Serialize with /unpair through the binding check and the isolated write.
                with store.transaction() as (db, _):
                    row = db.execute('SELECT receipt FROM bindings WHERE subject=? AND owner=?',
                                     (subject, owner)).fetchone()
                    if not row or digest(row[0]) != scope:
                        raise ApiError(403, 'pair_required')
                    if join:
                        store.limit(db, 'trial:'+scope, int(store.now()))
                    try:
                        return dict(links.trial.access(owner, **args), account_scope=scope)
                    except StaleTrial:
                        raise ApiError(409, 'trial_changed') from None
                    except TrialUnavailable:
                        raise ApiError(503, 'trial_unavailable') from None
                    except InputError:
                        if not join:
                            raise ApiError(422, 'invalid_trial') from None
                # Commit rate-limiting attempts even when the invitation is invalid.
                raise ApiError(422,'invalid_trial')

        @app.get('/v1/test-wallet')
        def trial_info(request: Request):
            return run(request, trial_request)

        @app.get('/v1/recipient')
        def recipient_info(request: Request):
            return run(request, lambda subject: recipient.access(links, subject))

        @app.get('/v1/withdrawals')
        def withdrawals(request: Request):
            return run(request, lambda subject: live_payout.customer(links, subject))

        @app.post('/v1/push')
        @app.post('/v1/withdrawals')
        @app.post('/v1/test-wallet')
        @app.post('/v1/recipient')
        async def save_private_form(request: Request):
            if request.headers.get('content-type', '').split(';')[0] != 'application/json':
                raise ApiError(422, 'invalid_request')
            try:
                data = await request.json()
            except (ValueError, RecursionError):
                raise ApiError(422, 'invalid_request') from None
            if not isinstance(data, dict):
                raise ApiError(422, 'invalid_request')
            if request.url.path == '/v1/push':
                return await usb_push.wait(request, run, links, data)
            if request.url.path == '/v1/withdrawals':
                return await run_in_threadpool(run, request, lambda subject: live_payout.customer(links,subject,data))
            if request.url.path == '/v1/test-wallet':
                return await run_in_threadpool(run, request, lambda subject: trial_request(subject,data))
            return await run_in_threadpool(run, request, lambda subject: recipient.access(links, subject, data))

        @app.get('/v1/support/tickets')
        def tickets(request: Request):
            return run(request, lambda subject: order_support.history(links, subject, request.query_params.get('cursor')))

        @app.post('/v1/support/lookup')
        @app.post('/v1/support/tickets')
        async def support_request(request: Request):
            if request.headers.get('content-type','').split(';')[0] != 'application/json':
                raise ApiError(422, 'invalid_request')
            try:
                data = await request.json()
            except (ValueError, RecursionError):
                raise ApiError(422, 'invalid_request') from None
            if not isinstance(data,dict):
                raise ApiError(422, 'invalid_request')
            action = order_support.lookup if request.url.path.endswith('/lookup') else order_support.create
            return await run_in_threadpool(run, request, lambda subject: action(links, subject, data))

        @app.get('/v1/balance')
        def balance(request: Request):
            return run(request, links.balance)

        @app.get('/v1/wallet')
        def wallet(request: Request):
            params = request.query_params
            return run(request, lambda subject: links.wallet(subject, params.get('group', 'all'),
                                                              params.get('cursor')))

        @app.get('/v1/orders')
        def orders(request: Request):
            params = request.query_params
            return run(request, lambda subject: links.orders(subject, params.get('group', 'all'),
                                                              params.get('cursor')))

        @app.get('/v1/leaderboard')
        def ranking(request: Request):
            period = request.query_params.get('period', 'current')
            return run(request, lambda subject: leaderboard.view(links, subject, period))

        @app.get('/v1/notifications/{event}')
        def notification(request: Request, event: str):
            return run(request, lambda subject: links.notification(subject, event))

        @app.get('/v1/products')
        def products(request: Request):
            params = request.query_params
            return run(request, lambda subject: links.products(subject, params.get('cursor'), params.get('item_id')))

        @app.get('/v1/links')
        def history(request: Request):
            return run(request, lambda subject: links.page(subject, request.query_params.get('cursor')))

        @app.post('/v1/links')
        async def create(request: Request):
            keys = request.headers.getlist('idempotency-key')
            if (len(keys) != 1 or request.headers.get('content-type', '').split(';')[0] != 'application/json'):
                raise ApiError(422, 'invalid_request')
            try:
                body = await request.json()
            except (ValueError, RecursionError):
                raise ApiError(422, 'invalid_request') from None
            if (not isinstance(body, dict) or set(body) != {'url'}
                    or not isinstance(body['url'], str) or not 1 <= len(body['url']) <= 4096):
                raise ApiError(422, 'invalid_request')
            return await run_in_threadpool(run, request, lambda subject: links.create(subject, keys[0], body['url']))

    return app


def local_tls(folder):
    # Only the public certificate goes into the debug APK. Never install a CA on the device.
    folder.mkdir(parents=True, exist_ok=True)
    cert = folder / 'usb-cert.pem'
    key = folder / 'usb-key.pem'
    if cert.is_file() and key.is_file():
        return cert, key
    if cert.exists() or key.exists():
        raise ValueError('Incomplete TLS files')
    private = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, 'Cashback USB')])
    now = datetime.now(timezone.utc)
    signed = (x509.CertificateBuilder().subject_name(name).issuer_name(name)
              .public_key(private.public_key()).serial_number(x509.random_serial_number())
              .not_valid_before(now - timedelta(minutes=10))
              .not_valid_after(now + timedelta(days=365))
              .add_extension(x509.SubjectAlternativeName([x509.IPAddress(ipaddress.ip_address('127.0.0.1'))]),
                             critical=False)
              .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
              .sign(private, hashes.SHA256()))
    with key.open('xb') as handle:
        handle.write(private.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                           serialization.NoEncryption()))
    with cert.open('xb') as handle:
        handle.write(signed.public_bytes(serialization.Encoding.PEM))
    return cert, key


def configured_store(path):
    with closing(sqlite3.connect(path.resolve().as_uri() + '?mode=ro', uri=True)) as db:
        tables = {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if not {'live_settings', 'live_users'} <= tables or {'mock_reports', 'api_demo_marker'} & tables:
            raise ValueError('Wrong database')
        bot, aff = db.execute('SELECT bot,aff FROM live_settings WHERE singleton=1').fetchone()
        if not bot.isdigit() or not aff.isdigit():
            raise ValueError('Invalid bot scope')
    return PairStore(path, bot, aff)


def main():
    import uvicorn
    parser = argparse.ArgumentParser()
    parser.add_argument('--prepare', action='store_true')
    parser.add_argument('--links', action='store_true')
    args = parser.parse_args()
    try:
        cert, key = local_tls(Path('data/usb'))
        if args.prepare:
            print('USB TLS ready. Build firebaseApp debug.')
            return
        config = Path('android/firebaseApp/google-services.json')
        project = json.loads(config.read_text(encoding='utf-8-sig'))['project_info']['project_id']
        verifier = FirebaseTokens(project)
        options = link_config() if args.links else os.environ
        path = Path(options.get('LIVE_DB_PATH', 'data/addlivetag-live.sqlite3'))
        store = configured_store(path)
    except (KeyError, ValueError, TypeError, OSError, sqlite3.Error):
        raise SystemExit('Kiểm tra google-services.json, LIVE_DB_PATH và chứng chỉ USB trong data/usb.') from None
    links = None
    if args.links:
        try:
            links = configured_links(path, store, options)
        except sqlite3.Error:
            # Exit so the USB launcher starts a new process; staying would hold 8443 without orders.
            raise SystemExit('Dữ liệu LIVE chưa sẵn sàng. Cửa sổ kết nối POCO sẽ tự thử lại.') from None
        except (ValueError, ProviderError, ApiError):
            print('Chỉ liên kết tài khoản. Kiểm tra API Key, Affiliate ID và cấu hình LIVE.')
        else:
            print('API Android USB | Rút tiền LIVE và ví TEST riêng.', flush=True)
    stop = None
    try:
        network = private_network.load()
    except (OSError, ValueError):
        network = None
        print('Cấu hình đường không cáp bị hỏng nên đã tắt. USB vẫn dùng được.', flush=True)
    if network:
        # One process, so both paths share the same lock on the link provider.
        stop = private_network.serve(create_pair_app(store, verifier, links, network))
    try:
        uvicorn.run(create_pair_app(store, verifier, links), host='127.0.0.1', port=8443, proxy_headers=False,
                    access_log=False, ssl_certfile=str(cert), ssl_keyfile=str(key))
    finally:
        if stop:
            stop()


if __name__ == '__main__':
    main()
