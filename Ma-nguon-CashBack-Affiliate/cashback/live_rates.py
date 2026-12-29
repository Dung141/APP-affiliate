"""Admin-only rate changes. Only confirmed changes survive a restart."""
import re
import secrets
import time
from dataclasses import dataclass

from .core import InputError


def parse_percent(text):
    match = re.fullmatch(r'([0-9]{1,3})(?:[.,]([0-9]{1,2}))?\s*%?', text.strip())
    if match:
        bps = int(match[1]) * 100 + int((match[2] or '').ljust(2, '0'))
        if bps <= 10000:
            return bps
    raise InputError('Nhập từ 0 đến 100%, tối đa 2 chữ số thập phân. Ví dụ: 80 hoặc 80,25.')


def percent(bps):
    whole, fraction = divmod(bps, 100)
    return (f'{whole},{fraction:02d}'.rstrip('0').rstrip(',') + '%')


@dataclass(frozen=True)
class RateDraft:
    token: str
    deadline: float
    revision: int
    previous: int
    proposed: int | None


class RateControl:
    def __init__(self, store, admins):
        self.store = store
        self.admins = admins
        self.pending = {}

    def authorize(self, actor):
        if type(actor) is not int or actor not in self.admins or not self.store.registered(actor):
            raise InputError('Lệnh dành cho quản trị viên đã bấm /start.')

    def begin(self, actor, proposed=None):
        self.authorize(actor)
        if proposed is not None and (type(proposed) is not int or not 0 <= proposed <= 10000):
            raise InputError('Tỷ lệ không hợp lệ.')
        revision, previous = self.store.current_rate()
        draft = RateDraft(secrets.token_hex(10), time.monotonic() + 600, revision, previous, proposed)
        self.pending[actor] = draft
        return draft

    def active(self, actor, token):
        self.authorize(actor)
        draft = self.pending.get(actor)
        if not draft or draft.token != token or time.monotonic() >= draft.deadline:
            raise InputError('Nút đã hết hiệu lực. Mở lại Tỷ lệ hoàn.')
        return draft

    def cancel(self, actor, token):
        self.active(actor, token)
        self.pending.pop(actor)

    def receipt(self, actor, token):
        """Recover a committed change after a lost Telegram response or restart."""
        self.authorize(actor)
        return self.store.db.execute(
            'SELECT previous_bps,new_bps,changed_at FROM live_rate_changes WHERE confirmation=? AND actor=?',
            (token, actor)).fetchone()

    def confirm(self, actor, token):
        draft = self.active(actor, token)
        if draft.proposed is None:
            raise InputError('Chưa chọn tỷ lệ.')
        db = self.store.db
        with db:
            db.execute('BEGIN IMMEDIATE')
            if (draft.revision, draft.previous) != self.store.current_rate():
                self.pending.pop(actor)
                raise InputError('Tỷ lệ đã được cập nhật. Mở lại Tỷ lệ hoàn để xem mức mới.')
            if draft.previous != draft.proposed:
                db.execute('''INSERT INTO live_rate_changes
                              (actor,previous_bps,new_bps,confirmation,changed_at) VALUES(?,?,?,?,?)''',
                           (actor, draft.previous, draft.proposed, token, int(time.time())))
        self.pending.pop(actor)
        return draft
