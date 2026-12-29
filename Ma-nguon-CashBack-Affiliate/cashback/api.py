"""Local Android API, stage 1. No sign-in, provider or payment operations."""
import argparse
from contextlib import contextmanager
import os
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, Depends, Query, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.security import HTTPBearer
from pydantic import BaseModel
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .api_demo import EMPTY, SAMPLE, demo_reader
from .api_reader import ApiError, ReadApi


class Snapshot(BaseModel):
    mode: Literal['MOCK', 'LIVE_READONLY']
    last_sync_at: int | None
    sync_failed: bool


class Account(Snapshot):
    read_only: bool
    new_link_share_bps: int | None


class Balance(Snapshot):
    estimated_return_vnd: int | None
    counted_orders: int
    waiting_orders: int


class Link(BaseModel):
    url: str
    share_bps: int
    created_at: int
    product_name: str | None
    price_vnd: int | None
    image_url: str | None
    preview_at: int | None
    product_updated_at: int | None
    estimated_commission_vnd: int | None
    estimated_return_vnd: int | None


class Order(BaseModel):
    checkout_id: str
    purchase_status: str
    purchase_label: str
    commission_status: str | None
    estimated_return_vnd: int | None
    share_bps: int
    url: str
    product_name: str | None
    image_url: str | None


class LinkPage(Snapshot):
    items: list[Link]
    next_cursor: str | None


class OrderPage(Snapshot):
    items: list[Order]
    next_cursor: str | None


def create_app(reader: ReadApi) -> FastAPI:
    demo = reader.mode == 'MOCK'
    app = FastAPI(title='Hoàn phí · API chỉ đọc', version='0.1',
                  docs_url='/docs' if demo else None, redoc_url=None,
                  openapi_url='/openapi.json' if demo else None)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=['localhost', '127.0.0.1'])
    auth = Depends(HTTPBearer(auto_error=False))

    @app.middleware('http')
    async def private_response(request: Request, call_next):
        response = await call_next(request)
        response.headers['Cache-Control'] = 'no-store'
        response.headers['X-Content-Type-Options'] = 'nosniff'
        response.headers['X-Frame-Options'] = 'DENY'
        return response

    @app.exception_handler(ApiError)
    async def handle_error(request: Request, exc: ApiError):
        headers = {'WWW-Authenticate': 'Bearer'} if exc.status == 401 else {}
        return JSONResponse({'error': exc.code}, status_code=exc.status, headers=headers)

    def read(request: Request):
        headers = request.headers.getlist('authorization')
        if len(headers) > 1:
            raise ApiError(401, 'unauthorized')
        return reader.get(request.url.path, request.query_params.multi_items(),
                          headers[0] if headers else '')

    @app.get('/health')
    def health(request: Request):
        return read(request)

    @app.get('/v1/me', response_model=Account, dependencies=[auth])
    def me(request: Request):
        return read(request)

    @app.get('/v1/balance', response_model=Balance, dependencies=[auth])
    def balance(request: Request):
        return read(request)

    @app.get('/v1/links', response_model=LinkPage, dependencies=[auth])
    def links(request: Request, limit: int = Query(20, ge=1, le=50), cursor: str | None = None):
        return read(request)

    @app.get('/v1/orders', response_model=OrderPage, dependencies=[auth])
    def orders(request: Request, limit: int = Query(20, ge=1, le=50), cursor: str | None = None,
               group: Literal['all', 'processing', 'completed', 'cancelled'] = 'all'):
        return read(request)

    if demo:
        @app.get('/', response_class=HTMLResponse, include_in_schema=False)
        def demo_page():
            page = Path(__file__).with_name('api_demo.html').read_text(encoding='utf-8')
            return page.replace('__SAMPLE__', SAMPLE).replace('__EMPTY__', EMPTY)
    return app


@contextmanager
def configured_reader(live_readonly=False):
    if not live_readonly:
        with demo_reader() as reader:
            yield reader
        return
    # No .env loading, no implicit owner, no credentials in command line arguments.
    try:
        token = os.environ['CASHBACK_API_TOKEN']
        if token in (SAMPLE, EMPTY) or token in (os.getenv('TELEGRAM_BOT_TOKEN'), os.getenv('ADDLIVETAG_API_KEY')):
            raise ValueError()
        owner = int(os.environ['CASHBACK_API_OWNER'])
        rate = int(os.environ['CASHBACK_BPS']) if 'CASHBACK_BPS' in os.environ else None
        reader = ReadApi(os.getenv('LIVE_DB_PATH', 'data/addlivetag-live.sqlite3'),
                         'LIVE_READONLY', {token: owner}, rate)
        reader.get('/v1/me', authorization='Bearer ' + token)
    except (ApiError, ValueError, KeyError, OSError):
        raise SystemExit('Không mở được API chỉ đọc. Kiểm tra cấu hình tài khoản, khóa API riêng và database.') from None
    yield reader


def main():
    import uvicorn
    parser = argparse.ArgumentParser(description='Android API · localhost')
    parser.add_argument('--live-readonly', action='store_true')
    parser.add_argument('--port', type=int, default=8000)
    args = parser.parse_args()
    with configured_reader(args.live_readonly) as reader:
        print(f'{reader.mode} | http://127.0.0.1:{args.port}/' + ('health' if args.live_readonly else ''), flush=True)
        uvicorn.run(create_app(reader), host='127.0.0.1', port=args.port, access_log=False,
                    proxy_headers=False)


if __name__ == '__main__':
    main()
