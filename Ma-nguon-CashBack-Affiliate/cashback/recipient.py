"""One masked payout destination per live binding. Never initiates a transfer."""
import json
import os
import re
import secrets
import unicodedata

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from .api_reader import ApiError
from .pairing import digest


def clean(raw, bank=False):
    if not isinstance(raw, str) or any(unicodedata.category(c).startswith('C') for c in raw):
        raise ApiError(422, 'invalid_recipient')
    value = ' '.join(unicodedata.normalize('NFC', raw).split())
    allowed = " -'." + ("&()0123456789" if bank else "")
    if (not 2 <= len(value) <= (80 if bank else 100) or sum(c.isalpha() for c in value) < 2
            or any(not c.isalpha() and c not in allowed for c in value)):
        raise ApiError(422, 'invalid_recipient')
    return value


def validate(data):
    if not isinstance(data, dict) or set(data) != {'bank', 'number', 'holder'}:
        raise ApiError(422, 'invalid_recipient')
    number = data['number']
    if not isinstance(number, str) or not re.fullmatch('[0-9]{6,20}', number) or not number.strip('0'):
        raise ApiError(422, 'invalid_recipient')
    return dict(bank=clean(data['bank'], True), number=number, holder=clean(data['holder']))


def cipher(path, db):
    # Creation is serialized by the same BEGIN IMMEDIATE as the first save.
    # Never replace a missing key when ciphertext is still present.
    key = path.parent / 'usb' / (path.name + '.recipient.key')
    try:
        if not key.exists() and not db.execute(
                'SELECT 1 FROM bank_recipients WHERE payload IS NOT NULL LIMIT 1').fetchone():
            key.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            with os.fdopen(os.open(key, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), 'wb') as out:
                out.write(AESGCM.generate_key(bit_length=256))
                out.flush()
                os.fsync(out.fileno())
        raw = key.read_bytes()
        if len(raw) == 32:
            return AESGCM(raw)
    except OSError:
        pass
    raise ApiError(503, 'recipient_unavailable')


def access(links, subject, data=None):
    change = data is not None
    if change:
        if not isinstance(data, dict) or set(data) != {'account_scope', 'revision', 'recipient'}:
            raise ApiError(422, 'invalid_request')
        value = None if data['recipient'] is None else validate(data['recipient'])
    with links.account(subject) as (_, owner, scope):
        with links.pairs.transaction() as (db, now):
            binding = db.execute('SELECT receipt FROM bindings WHERE subject=? AND owner=?',
                                 (subject, owner)).fetchone()
            if not binding or digest(binding[0]) != scope:
                raise ApiError(403, 'pair_required')
            if change and data['account_scope'] != scope:
                raise ApiError(409, 'recipient_changed')
            db.execute("""CREATE TABLE IF NOT EXISTS bank_recipients(
                           receipt TEXT PRIMARY KEY, revision TEXT NOT NULL,
                           payload BLOB, updated INTEGER NOT NULL)""")
            # Also applies when unlinking from an already running Telegram process.
            db.execute("""CREATE TRIGGER IF NOT EXISTS clear_recipient AFTER DELETE ON bindings
                           BEGIN DELETE FROM bank_recipients WHERE receipt=OLD.receipt; END""")
            row = db.execute('SELECT * FROM bank_recipients WHERE receipt=?', (binding[0],)).fetchone()
            revision = row['revision'] if row else '0'
            updated = row['updated'] if row else None
            if change and data['revision'] != revision:
                raise ApiError(409, 'recipient_changed')
            context = f'bank:v1:{links.pairs.scope}:{subject}:{owner}:{scope}:'.encode()
            current = decode(links, db, subject, owner, scope, row) if row and row['payload'] else None
            if change:
                if current is None and value is None:
                    raise ApiError(409, 'recipient_changed')
                revision = secrets.token_hex(16)
                updated = now
                blob = None
                if value is not None:
                    nonce = os.urandom(12)
                    blob = nonce + cipher(links.path, db).encrypt(
                        nonce, json.dumps(value).encode(), context + revision.encode())
                db.execute("""INSERT OR REPLACE INTO bank_recipients(receipt,revision,payload,updated)
                              VALUES(?,?,?,?)""", (binding[0], revision, blob, now))
                current = value
            masked = None
            if current:
                masked = dict(bank=current['bank'], suffix=current['number'][-4:],
                              initials=' '.join(part[0].upper() + '••' for part in current['holder'].split()))
            return dict(mode='LIVE', account_scope=scope, revision=revision, recipient=masked, updated_at=updated)


def decode(links, db, subject, owner, scope, row):
    blob = row['payload']
    context = f"bank:v1:{links.pairs.scope}:{subject}:{owner}:{scope}:{row['revision']}".encode()
    try:
        return validate(json.loads(cipher(links.path, db).decrypt(blob[:12], blob[12:], context)))
    except (InvalidTag, ValueError, TypeError):
        raise ApiError(503, 'recipient_unavailable') from None
