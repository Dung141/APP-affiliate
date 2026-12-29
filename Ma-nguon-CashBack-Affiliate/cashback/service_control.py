"""Guard against duplicate Telegram polling in the same Windows session."""
from contextlib import contextmanager
import ctypes
from ctypes import wintypes
import hashlib
import os
from pathlib import Path
import sqlite3
import time

ROOT = Path(__file__).resolve().parents[1]
PREFIX = 'Local\\HoanPhi-' + hashlib.sha256(os.path.normcase(str(ROOT)).encode()).hexdigest()[:20]

if os.name == 'nt':
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.CreateEventW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.BOOL, wintypes.LPCWSTR]
    kernel.CreateEventW.restype = wintypes.HANDLE
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]


def when_database_ready(build, seconds=90):
    """Retry while another service holds the database or must still recover it.

    After a power cut SQLite leaves a journal that a read-only connection cannot
    replay. The bot opens the database for writing and clears it.
    """
    deadline = time.monotonic() + seconds
    waiting = False
    while True:
        try:
            return build()
        except sqlite3.OperationalError as exc:
            if (getattr(exc, 'sqlite_errorcode', 0) & 0xff not in
                    (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED, sqlite3.SQLITE_READONLY)
                    or time.monotonic() >= deadline):
                raise
        if not waiting:
            print('Đang chờ dữ liệu sẵn sàng. Hãy mở run-live.cmd nếu chưa mở.', flush=True)
            waiting = True
        time.sleep(2)


@contextmanager
def exclusive(name):
    if os.name != 'nt':
        yield
        return
    handle = kernel.CreateEventW(None, True, False, PREFIX + '-' + name)
    if not handle:
        raise ctypes.WinError(ctypes.get_last_error())
    existed = ctypes.get_last_error() == 183
    try:
        if existed:
            raise SystemExit('Dịch vụ đã chạy. Không mở thêm phiên thứ hai.')
        yield
    finally:
        kernel.CloseHandle(handle)
