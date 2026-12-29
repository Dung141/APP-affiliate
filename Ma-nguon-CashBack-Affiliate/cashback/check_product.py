"""Read-only Product Data check. Only writes safe, enumerated diagnostic fields."""
import json
import os
import sys
from decimal import Decimal
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request

from .addlivetag import AddLiveTag, MAX_BODY, USER_AGENT
from .bot import load_env
from .product import PRODUCT, parse_product, vnd


def inspect_payload(payload, query):
    if not isinstance(payload, dict):
        return {'error': 'not_object'}
    info = payload.get('productInfo')
    warning = str(payload.get('warning', '')).lower()
    result = {
        'success': payload.get('status') == 'success',
        'warning': bool(payload.get('warning')),
        'cached_warning': 'cached' in warning,
        'unavailable': 'not found' in warning,
        'has_info': isinstance(info, dict),
        'parsed': parse_product(payload, query) is not None,
    }
    if isinstance(info, dict):
        image = info.get('imageUrl')
        result.update(
            name=bool(info.get('productName')), price=vnd(info.get('price')) is not None,
            commission=vnd(info.get('commission')) is not None, image=bool(image),
            id_match=str(info.get('itemId')) == query.get('item_id'),
            has_item_id=bool(info.get('itemId')), link=bool(info.get('productLink')),
            source=next((s for s in ['db','api','fallback','cache'] if info.get('dataSource') == s),
                        'other' if info.get('dataSource') else 'missing'),
            warning_info=bool(info.get('warning')),
            name_has_url=any(s in str(info.get('productName')).lower() for s in ('https://','http://','www.','t.me/')),
        )
    return result


def main():
    load_env()
    key = os.getenv('ADDLIVETAG_API_KEY') or os.getenv('ADDLIVETAG_KEY')
    if not key:
        sys.exit('Missing AddLiveTag key.')
    provider = AddLiveTag(key, os.getenv('ADDLIVETAG_AFF_ID', '17396480480'))
    checks = {}
    for label, item in [('sample', '25738660977'), ('reference', '1589295236')]:
        query = {'item_id': item}
        req = Request(PRODUCT + '?' + urlencode(query),
                      headers={'X-API-Key': key, 'Accept': 'application/json', 'User-Agent': USER_AGENT})
        try:
            with provider.http.open(req, timeout=12) as response:
                raw = response.read(MAX_BODY + 1)
                if len(raw) > MAX_BODY:
                    raise ValueError()
                checks[label] = inspect_payload(json.loads(raw, parse_float=Decimal), query)
        except HTTPError as exc:
            checks[label] = {'http_status': exc.code}
            exc.close()
            if exc.code in (401, 403, 429):
                break
        except (OSError, ValueError, RecursionError) as exc:
            checks[label] = {'error': type(exc).__name__}
    Path('data').mkdir(exist_ok=True)
    Path('data/product-check.json').write_text(json.dumps(checks, indent=2), encoding='utf8')
    print('Product check completed. No token, personal data or product details recorded.')


if __name__ == '__main__':
    main()
