"""Internal product previews. No user URL is fetched by this process."""
import logging
import re
import unicodedata
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from urllib.parse import urlsplit

from .core import extract_link

PRODUCT = 'https://data.addlivetag.com/product-data/product-data.php'
VIETNAM = timezone(timedelta(hours=7))


def product_query(text):
    url = urlsplit(extract_link(text))
    if url.hostname in ('shopee.vn', 'www.shopee.vn'):
        match = re.fullmatch(r'/(?:universal-link/)?product/[1-9][0-9]{0,19}/([1-9][0-9]{0,19})/?', url.path)
        if not match:
            match = re.fullmatch(r'/[^/]+-i\.[1-9][0-9]{0,19}\.([1-9][0-9]{0,19})/?', url.path)
        if match:
            return {'item_id': match[1]}
    elif url.hostname in ('s.shopee.vn', 'vn.shp.ee', 'shp.ee', 'shope.ee'):
        if url.path.rstrip('/').lower() == '/an_redir':
            return None
        if re.fullmatch(r'/[A-Za-z0-9_-]{1,128}/?', url.path):
            return {'url': 'https://' + url.hostname + url.path}
    return None


def vnd(raw):
    if type(raw) not in (int, Decimal, str) or len(str(raw)) > 32:
        return None
    try:
        value = Decimal(raw)
    except InvalidOperation:
        return None
    if not value.is_finite() or not 0 <= value <= 10**12 or value != value.to_integral_value():
        return None
    return int(value)


@dataclass(frozen=True)
class Product:
    item_id: str
    name: str
    price: int | None
    image: str | None
    updated: datetime | None
    commission: int | None
    xtra_bps: int | None = None
    shopee_bps: int | None = None


def estimated_commission(price, commission):
    """Full product estimate in VND. Only an order can have a customer share."""
    if type(price) is int and type(commission) is int and 0 <= commission <= price and 0 < price <= 10**12:
        return commission
    return None


def parse_product(payload, query):
    if not isinstance(payload, dict) or payload.get('status') != 'success':
        logging.info('Tra cứu sản phẩm không thành công.')
        return None
    info = payload.get('productInfo')
    if not isinstance(info, dict):
        logging.info('Thiếu trường productInfo.')
        return None
    item_id = str(info.get('itemId'))
    if not re.fullmatch(r'[1-9][0-9]{0,19}', item_id) or query.get('item_id', item_id) != item_id:
        logging.info('Không khớp mã sản phẩm.')
        return None
    name = info.get('productName')
    if not isinstance(name, str):
        name = ''
    name = ' '.join(name.split())
    name = ''.join(c for c in name if not unicodedata.category(c).startswith('C'))[:160].strip()
    if re.search(r'https?://|www\.|t\.me/|@\w+', name, re.I):
        name = ''
    image = info.get('imageUrl')
    if not isinstance(image, str) or not re.fullmatch(
            r'https://(?:cf\.shopee\.vn|down-vn\.img\.susercontent\.com|down-vn\.img\.shopee\.vn)/file/[a-zA-Z0-9_-]{6,160}(?:\.(?:jpg|jpeg|png|webp))?', image):
        image = None
    try:
        updated = datetime.strptime(str(info.get('lastUpdate')), '%Y-%m-%d %H:%M:%S').replace(tzinfo=VIETNAM)
    except ValueError:
        updated = None
    price = vnd(info.get('price')) or None
    commission = vnd(info.get('commission'))
    if (payload.get('warning') or info.get('warning') or info.get('dataSource') not in ('api', 'db')):
        logging.info('Sản phẩm thiếu nguồn hoặc có cảnh báo. Ẩn giá và hoa hồng.')
        price = commission = None
    if not name and not image and not price:
        logging.info('Sản phẩm không có tên, ảnh hay giá sử dụng được.')
        return None
    commission = None if info.get('commissionVerified') is False else estimated_commission(price, commission)
    # Optional basis points only. Never infer a component from the remainder.
    xtra, base = info.get('xtra_bps'), info.get('shopee_bps')
    # A missing side can be zero only when the known rate covers the full amount.
    if xtra is None and base is not None:
        xtra = 0
    elif base is None and xtra is not None:
        base = 0
    if not (commission is not None and all(type(x) is int and 0 <= x <= 10000 for x in (xtra, base))
            and price * (xtra + base) == commission * 10000):
        xtra = base = None
    return Product(item_id, name or 'Sản phẩm Shopee', price, image, updated, commission, xtra, base)
