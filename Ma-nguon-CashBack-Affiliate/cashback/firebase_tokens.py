"""Verify Firebase client ID tokens against Google's published signing certificates."""
import base64
import binascii
import json
import re
import threading
import time

from cryptography import x509
from cryptography.exceptions import InvalidSignature, UnsupportedAlgorithm
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding, rsa
import httpx

from .api_reader import ApiError
from .pairing import digest

CERTS = 'https://www.googleapis.com/robot/v1/metadata/x509/securetoken@system.gserviceaccount.com'


def _unique(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError()
    return result


def _decode(segment):
    if not re.fullmatch(r'[A-Za-z0-9_-]+', segment):
        raise ValueError()
    return base64.urlsafe_b64decode(segment + '=' * (-len(segment) % 4))


def _object(segment):
    data = json.loads(_decode(segment).decode('utf-8'), object_pairs_hook=_unique)
    if not isinstance(data, dict):
        raise ValueError()
    return data


class FirebaseTokens:
    def __init__(self, project):
        if not re.fullmatch(r'[a-z][a-z0-9-]{4,28}[a-z0-9]', project):
            raise ValueError('Invalid Firebase project')
        self.project = project
        self.lock = threading.Lock()
        self.keys = {}
        self.expires = 0

    def key(self, kid):
        with self.lock:
            if self.expires <= time.monotonic():
                try:
                    response = httpx.get(CERTS, timeout=6, follow_redirects=False).raise_for_status()
                    keys = {k: x509.load_pem_x509_certificate(v.encode('ascii')).public_key()
                            for k, v in response.json().items()}
                    if not keys or not all(isinstance(k, rsa.RSAPublicKey) for k in keys.values()):
                        raise ValueError()
                    cache = re.search(r'\bmax-age=(\d+)', response.headers.get('cache-control', ''))
                    ttl = int(cache[1]) if cache else 0
                    age = max(0, int(response.headers.get('age', '0')))
                    self.expires = time.monotonic() + max(0, min(86400, ttl - age))
                    self.keys = keys
                except (httpx.HTTPError, ImportError, ValueError, TypeError, AttributeError, UnsupportedAlgorithm):
                    raise ApiError(503, 'verification_unavailable') from None
            return self.keys[kid]

    def subject(self, authorization):
        try:
            if len(authorization) > 8192 or not authorization.startswith('Bearer '):
                raise ValueError()
            header, payload, signature = authorization[7:].split('.')
            meta = _object(header)
            kid = meta['kid']
            if (meta.get('alg') != 'RS256' or not isinstance(kid, str)
                    or not re.fullmatch(r'[a-zA-Z0-9_-]{1,128}', kid)
                    or set(meta) - {'alg', 'kid', 'typ'}):
                raise ValueError()
            signed = (header + '.' + payload).encode('ascii')
            self.key(kid).verify(_decode(signature), signed, padding.PKCS1v15(), hashes.SHA256())
            claims = _object(payload)
            uid = claims['sub']
            now = int(time.time())
            if (claims['aud'] != self.project
                    or claims['iss'] != 'https://securetoken.google.com/' + self.project
                    or not isinstance(uid, str) or not 1 <= len(uid) <= 128 or not uid.strip()
                    or any(type(claims[k]) is not int for k in ('auth_time', 'iat', 'exp'))
                    or not 0 < claims['auth_time'] <= claims['iat'] <= now < claims['exp']
                    or claims['exp'] - claims['iat'] > 3600
                    or claims['firebase']['sign_in_provider'] not in ('google.com', 'password')
                    or 'tenant' in claims['firebase']):
                raise ValueError()
            return digest(self.project + ':' + uid)
        except (ValueError, TypeError, KeyError, binascii.Error, InvalidSignature, RecursionError):
            raise ApiError(401, 'unauthorized') from None
