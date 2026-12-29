"""AddLiveTag public API. Only the provider keeps the affiliate session."""
import json
import logging
import re
import time
from collections import deque
from decimal import Decimal, InvalidOperation
from http.client import HTTPException
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener

from .core import extract_link
from .product import PRODUCT, parse_product, product_query

LINK = 'https://addlivetag.com/api/v1/shopee-link.php'
REPORT = 'https://addlivetag.com/api/v1/conversions.php'
USER_AGENT = 'PersonalCashbackBot/1.0 (AddLiveTag API client)'
MAX_BODY = 2 * 1024 * 1024
STATES = {'pending': 'Đang xử lý', 'paid': 'Khách đã trả tiền', 'unpaid': 'Chờ khách trả tiền',
          'completed': 'Hoàn thành', 'cancelled': 'Hủy / không hợp lệ'}


class ProviderError(Exception):
    """Only locally defined messages may reach operators."""
    def __init__(self, message='Phản hồi AddLiveTag không hợp lệ.', retry=0, *, issue='failure'):
        super().__init__(message)
        self.retry = retry
        self.issue = issue


class EndpointUnavailable(ProviderError):
    """This endpoint failed before we could verify account access."""


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def identifier(value):
    if type(value) not in (int, str) or not re.fullmatch(r'[1-9][0-9]{0,31}', str(value)):
        raise ProviderError()
    return str(value)


def commission(row):
    if row['status_code'] == 'cancelled':
        return 0
    raw = row.get('affiliate_net_commission')
    if raw is None:
        raw = row.get('estimated_total_commission')
    if raw is None:
        return None
    if type(raw) not in (str, int, Decimal) or len(str(raw)) > 40:
        raise ProviderError()
    try:
        value = Decimal(raw)
    except InvalidOperation:
        raise ProviderError() from None
    if not value.is_finite() or not 0 <= value <= 10**12 or value != value.to_integral_value():
        raise ProviderError('Hoa hồng cần đối soát đơn vị hoặc điều chỉnh.')
    return int(value)


def whole(value):
    """A provider amount or count as an integer, or None when it cannot be trusted."""
    if type(value) not in (str, int, Decimal) or len(str(value)) > 40:
        return None
    try:
        value = Decimal(value)
    except InvalidOperation:
        return None
    return int(value.to_integral_value()) if value.is_finite() and 0 <= value <= 10**12 else None


class AddLiveTag:
    def __init__(self, key, aff_id):
        if not key or not key.isascii() or not key.isprintable() or ' ' in key:
            raise ProviderError('Thiếu hoặc sai định dạng ADDLIVETAG_API_KEY.')
        self.key = key
        self.aff_id = identifier(aff_id)
        self.http = build_opener(NoRedirect())
        self.calls = {LINK: deque(), REPORT: deque(), PRODUCT: deque()}
        self.cooldown = {}

    def _request(self, endpoint, fields):
        service = {LINK: 'tạo link', REPORT: 'báo cáo', PRODUCT: 'sản phẩm'}[endpoint]
        now = time.monotonic()
        calls = self.calls[endpoint]
        while calls and calls[0] <= now - 60:
            calls.popleft()
        if len(calls) >= (60 if endpoint == REPORT else 30):
            self.cooldown[endpoint] = calls[0] + 60
        if self.cooldown.get(endpoint, 0) > now:
            raise ProviderError('Đang giới hạn lượt gọi. Vui lòng thử lại sau.',
                                int(self.cooldown[endpoint] - now) + 1, issue='limit')
        calls.append(now)
        headers = {'X-API-Key': self.key, 'Accept': 'application/json', 'User-Agent': USER_AGENT}
        if endpoint == LINK:
            headers['Content-Type'] = 'application/json'
            req = Request(LINK, data=json.dumps(fields).encode(), headers=headers)
        else:
            req = Request(endpoint + '?' + urlencode(fields), headers=headers)
        try:
            with self.http.open(req, timeout={LINK: 35, REPORT: 20, PRODUCT: 6}[endpoint]) as response:
                body = response.read(MAX_BODY + 1)
                if len(body) > MAX_BODY:
                    raise ProviderError()
                result = json.loads(body, parse_float=Decimal)
        except HTTPError as exc:
            # Only a documented error code verifies expiry. Never log the body.
            issue = {401: 'key', 403: 'denied', 429: 'limit'}.get(exc.code, 'failure')
            try:
                if endpoint == LINK and exc.code in (404, 422):
                    issue = 'session'
                    data = json.loads(exc.read(8192))
                    if exc.code == 422 and isinstance(data, dict) and data.get('error') == 'cookie_expired':
                        issue = 'expired'
            except (ValueError, OSError, HTTPException, RecursionError):
                pass
            finally:
                exc.close()
            if exc.code == 429:
                delay = (exc.headers or {}).get('Retry-After', '')
                retry = int(delay) if re.fullmatch(r'[0-9]{1,8}', delay) else 60
                self.cooldown[endpoint] = time.monotonic() + max(1, retry)
                raise ProviderError('AddLiveTag giới hạn lượt gọi.', retry, issue=issue) from None
            message = {401: 'Kiểm tra API Key AddLiveTag.', 403: 'Yêu cầu bị từ chối. Chưa xác định được quyền tài khoản.',
                       404: 'Kiểm tra tài khoản Affiliate và phiên trên AddLiveTag.',
                       422: 'Kiểm tra hạn phiên Affiliate trên AddLiveTag.'}
            reason = message.get(exc.code, 'AddLiveTag từ chối yêu cầu.')
            error = EndpointUnavailable if exc.code == 403 or 500 <= exc.code < 600 else ProviderError
            raise error(f'API {service} (HTTP {exc.code}). {reason}', issue=issue) from None
        except (OSError, HTTPException) as exc:
            reason = getattr(exc, 'reason', exc)
            detail = 'Hết thời gian chờ.' if isinstance(reason, TimeoutError) else 'Lỗi kết nối.'
            raise EndpointUnavailable(f'API {service} AddLiveTag. {detail} Kiểm tra mạng và thử lại.', issue='network') from None
        except (ValueError, RecursionError):
            raise ProviderError(f'API {service} AddLiveTag trả về dữ liệu không phải JSON hợp lệ.') from None
        if endpoint == PRODUCT:
            return parse_product(result, fields)
        if not isinstance(result, dict) or result.get('ok') is not True or not isinstance(result.get('data'), list):
            raise ProviderError()
        return result

    def product(self, text):
        query = product_query(text)
        if not query:
            logging.info('Không nhận diện được mã sản phẩm hoặc link ngắn.')
            return None
        return self._request(PRODUCT, query)

    def create_link(self, url, tracking):
        if extract_link(url) != url or not re.fullmatch(r'[a-zA-Z0-9]{1,50}', tracking):
            raise ProviderError()
        result = self._request(LINK, {'url': url, 'aff_id': self.aff_id, 'sub1': tracking})
        account = result.get('account')
        if not isinstance(account, dict) or identifier(account.get('aff_id')) != self.aff_id:
            raise ProviderError('Sai Affiliate ID. Đã chặn gửi link.', issue='account')
        rows = result['data']
        if len(rows) == 1 and isinstance(rows[0], dict) and rows[0].get('ok') is False:
            code = rows[0].get('error')
            if code in ('unsupported_url', 'dead_link') or (isinstance(code, str) and code.startswith('fail_code:')):
                raise ProviderError('Sản phẩm hoặc link không được hỗ trợ.', issue='item')
        if len(rows) != 1 or not isinstance(rows[0], dict) or rows[0].get('ok') is not True:
            raise ProviderError('Không tạo được link. Hãy kiểm tra sản phẩm hoặc phiên Affiliate.')
        short = rows[0].get('short_link')
        if (rows[0].get('input') != url or not isinstance(short, str)
                or not re.fullmatch(r'https://s\.shopee\.vn/[a-zA-Z0-9_-]{1,128}', short)):
            raise ProviderError()
        return short, identifier(account.get('id'))

    def report_pause(self):
        """Seconds until the report endpoint may be called again."""
        return max(0, self.cooldown.get(REPORT, 0) - time.monotonic())

    def check_key(self):
        self._request(REPORT, {'source': 'shopee', 'type': 'orders', 'page_size': 1,
                               'sub_id': 'cbHealthCheckOnly'})

    def pages(self, account, start):
        yield from self._report_pages(account, start, 'orders')

    def item_pages(self, account, start):
        yield from self._report_pages(account, start, 'items')

    def summary(self, account, start, end):
        """Clicks and commission after and before the MCN fee, for display only."""
        result = self._request(REPORT, {'source': 'shopee', 'type': 'orders', 'account_id': account,
                                        'from': start, 'to': end, 'page': 1, 'page_size': 1})
        meta, total = result.get('meta'), result.get('summary')
        if (not isinstance(meta, dict) or not isinstance(total, dict)
                or (meta.get('type'), meta.get('page')) != ('orders', 1)):
            raise ProviderError()
        count, size = meta.get('total'), meta.get('page_size')
        if (type(count) is not int or count < 0 or type(size) is not int or not 1 <= size <= 200
                or len(result['data']) != min(size, count)):
            raise ProviderError()
        for row in result['data']:
            if not isinstance(row, dict) or identifier(row.get('aff_id')) != account:
                raise ProviderError('Sai tài khoản trong báo cáo AddLiveTag.')
        return tuple(whole(total.get(k)) for k in
                     ('clicks', 'estimated_total_commission', 'estimated_total_commission_with_mcn'))

    def _report_pages(self, account, start, kind):
        page, end, total = 1, int(time.time()), None
        while True:
            result = self._request(REPORT, {'source': 'shopee', 'type': kind, 'account_id': account,
                                            'from': start, 'to': end, 'page': page, 'page_size': 200})
            meta, rows = result.get('meta'), result['data']
            if not isinstance(meta, dict) or meta.get('type') != kind or meta.get('page') != page:
                raise ProviderError()
            count, size = meta.get('total'), meta.get('page_size')
            if (type(count) is not int or count < 0 or type(size) is not int or not 1 <= size <= 200
                    or len(rows) != min(size, count - (page - 1) * size)
                    or (total is not None and total != (count, size))):
                raise ProviderError('Báo cáo thay đổi khi phân trang. Cần đồng bộ lại.')
            total = count, size
            for row in rows:
                # Items may omit aff_id. Always filter by account and check the tracking tag downstream.
                if not isinstance(row, dict) or ((kind == 'orders' or 'aff_id' in row)
                                                 and identifier(row.get('aff_id')) != account):
                    raise ProviderError('Sai tài khoản trong báo cáo AddLiveTag.')
            yield rows
            if page * size >= count:
                return
            page += 1
