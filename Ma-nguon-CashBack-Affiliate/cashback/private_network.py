"""Let the owner's phone reach the Android API over their own Tailscale network, without a cable.

    python -X utf8 -m cashback.private_network [setup | on | off | check]

Off until setup has been run. The API listens on a second loopback port and Tailscale Serve
forwards to it. Serve names the signed-in owner of the calling device in a header and strips
any copy the caller sent. Public Funnel traffic carries no such header, so it is refused even
if somebody turns Funnel on. The web admin on 8765 is never forwarded.
"""
import http.client
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import threading
from dataclasses import dataclass

CONFIG = Path('data/usb/private-network.json')
PORT = 8444
TARGET = f'http://127.0.0.1:{PORT}'
LOGIN_HEADER = 'tailscale-user-login'
HOST = re.compile(r'[a-z0-9](?:[a-z0-9-]{0,62})(?:\.[a-z0-9](?:[a-z0-9-]{0,62}))*\.ts\.net')
LOGIN = re.compile(r'[^\s@,]{1,128}@[^\s@,]{1,128}')


@dataclass(frozen=True)
class Network:
    host: str
    logins: frozenset

    def allows(self, headers):
        names = headers.getlist(LOGIN_HEADER)
        return len(names) == 1 and names[0].casefold() in self.logins

    def admits(self, request):
        """The laptop may ask whether its own API is there without naming anybody."""
        if request.url.hostname == '127.0.0.1':
            return request.url.path == '/health'
        return self.allows(request.headers)


def load(path=CONFIG):
    """None when it was never set up. A damaged file is an error, never an open door."""
    path = Path(path)
    if not path.is_file():
        return None
    data = json.loads(path.read_text(encoding='utf-8-sig'))
    if not isinstance(data, dict) or set(data) != {'host', 'logins'}:
        raise ValueError('Invalid private network file')
    host, logins = data['host'], data['logins']
    if (not isinstance(host, str) or not HOST.fullmatch(host) or not isinstance(logins, list) or not logins
            or any(not isinstance(name, str) or not LOGIN.fullmatch(name) for name in logins)):
        raise ValueError('Invalid private network file')
    return Network(host, frozenset(name.casefold() for name in logins))


def serve(app):
    """Run the forwarded port beside the USB one, in the same process. Its failure never stops USB."""
    import uvicorn
    server = uvicorn.Server(uvicorn.Config(app, host='127.0.0.1', port=PORT, proxy_headers=False,
                                           access_log=False, server_header=False, limit_concurrency=40))

    def run():
        try:
            server.run()
        except (Exception, SystemExit):
            pass
        if not server.should_exit:
            if answering():
                print('Đường không cáp đang do một cửa sổ khác phục vụ.', flush=True)
                return
            print(f'Không mở được cổng {PORT}. Đường không cáp tạm ngừng, USB vẫn dùng được.', flush=True)
            # Another program holds the port. It must not receive what the phone sends.
            try:
                close()
            except (RuntimeError, OSError, ValueError, KeyError, AttributeError):
                print('Chưa tắt được trong Tailscale. Chạy khong-can-cap.cmd off.', flush=True)

    thread = threading.Thread(target=run, name='private-network', daemon=True)
    thread.start()

    def stop():
        server.should_exit = True
        thread.join(5)
    return stop


def tailscale():
    for path in (Path('C:/Program Files/Tailscale/tailscale.exe'), shutil.which('tailscale')):
        if path and Path(path).is_file():
            return str(path)
    raise RuntimeError('Chưa cài Tailscale trên máy tính.')


def call(*args, timeout=20):
    try:
        result = subprocess.run([tailscale(), *args], capture_output=True, text=True, encoding='utf8',
                                errors='replace', stdin=subprocess.DEVNULL, timeout=timeout)
    except subprocess.TimeoutExpired as exc:
        # serve waits here while HTTPS still has to be allowed, and has printed the page to open.
        text = ' '.join(part.decode('utf8', 'replace') if isinstance(part, bytes) else part or ''
                        for part in (exc.stdout, exc.stderr))
        link = re.search(r'https://login\.tailscale\.com/\S+', text)
        raise RuntimeError('Cần cho phép HTTPS trong Tailscale. Mở trang này rồi chạy lại: ' + link[0]
                           if link else 'Tailscale không trả lời. Mở ứng dụng Tailscale rồi thử lại.') from None
    if result.returncode:
        text = result.stdout + result.stderr
        link = re.search(r'https://login\.tailscale\.com/\S+', text)
        raise RuntimeError('Cần cho phép HTTPS trong Tailscale. Mở trang này rồi chạy lại: ' + link[0]
                           if link else 'Tailscale báo lỗi. Mở ứng dụng Tailscale và kiểm tra đã đăng nhập.')
    return result.stdout


def status():
    data = json.loads(call('status', '--json'))
    if data.get('BackendState') != 'Running':
        raise RuntimeError('Tailscale trên máy tính đang tắt hoặc chưa đăng nhập.')
    return data


def setup(path=CONFIG):
    data = status()
    me = data['Self']
    host = me['DNSName'].rstrip('.').lower()
    login = data['User'][str(me['UserID'])]['LoginName']
    if not HOST.fullmatch(host) or not LOGIN.fullmatch(login):
        raise RuntimeError('Không đọc được tên máy hoặc tài khoản Tailscale.')
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(dict(host=host, logins=[login])), encoding='utf8')
    return host


def published(host):
    """(this name forwarded to our port, opened to the whole internet, anything else that is forwarded)"""
    data = json.loads(call('serve', 'status', '--json') or '{}') or {}
    targets = [(entry.lower(), path, handler.get('Proxy')) for entry, site in (data.get('Web') or {}).items()
               for path, handler in (site.get('Handlers') or {}).items()]
    mine = (f'{host}:443', '/', TARGET)
    ours = mine in targets
    others = [target or 'khác' for target in targets if target != mine]
    others += [port['TCPForward'] for port in (data.get('TCP') or {}).values() if port.get('TCPForward')]
    return ours, any((data.get('AllowFunnel') or {}).values()), others


def answering():
    """Our API, not another program, holds the port. The question names no account."""
    conn = http.client.HTTPConnection('127.0.0.1', PORT, timeout=3)
    try:
        conn.request('GET', '/health', headers={'Host': '127.0.0.1'})
        response = conn.getresponse()
        return response.status == 200 and json.loads(response.read(2048)) == {
            'service': 'android-orders', 'status': 'ok'}
    except (OSError, ValueError, http.client.HTTPException):
        return False
    finally:
        conn.close()


def current_name():
    return status()['Self']['DNSName'].rstrip('.').lower()


def forwarded():
    """Any rule to our port, also one made under a former name of this computer."""
    data = json.loads(call('serve', 'status', '--json') or '{}') or {}
    return any(handler.get('Proxy') == TARGET for site in (data.get('Web') or {}).values()
               for handler in (site.get('Handlers') or {}).values())


def close():
    """Needs no saved file. Other shared services are left alone. An error means it may still be open."""
    if not forwarded():
        return
    if published(current_name())[0]:
        call('serve', '--https=443', '--set-path=/', 'off')
    if forwarded():
        raise RuntimeError('Chưa tắt được đường không cáp. Kiểm tra mục Serve trong Tailscale.')


def check(path=CONFIG):
    """One plain sentence about the cable-free path, and whether it is ready."""
    try:
        network = load(path)
        if network is None:
            return False, 'chưa cài đặt'
        if current_name() != network.host:
            return False, 'máy tính đã đổi tên trong Tailscale. Chạy setup và build lại app.'
        ours, public, _ = published(network.host)
    except (RuntimeError, OSError, ValueError, KeyError, AttributeError) as exc:
        return False, str(exc) if isinstance(exc, RuntimeError) else 'không đọc được cấu hình'
    if public:
        return False, 'CẢNH BÁO: Funnel đang mở ra internet công cộng. Hãy tắt Funnel.'
    if not ours:
        return False, 'đang tắt'
    return (True, 'sẵn sàng') if answering() else (False, 'API trên máy tính chưa chạy')


def main(argv=None):
    action = (sys.argv[1:] if argv is None else argv) or ['check']
    if len(action) != 1 or action[0] not in ('setup', 'on', 'off', 'check'):
        raise SystemExit('Dùng: setup, on, off hoặc check.')
    try:
        if action[0] == 'setup':
            setup()
            print('Đã lưu cấu hình. Build lại app để app biết đường mới, rồi khởi động lại API.')
        elif action[0] == 'on':
            network = load()
            if network is None:
                raise RuntimeError('Chạy setup trước.')
            if current_name() != network.host:
                raise RuntimeError('Máy tính đã đổi tên trong Tailscale. Chạy setup và build lại app.')
            _, public, others = published(network.host)
            if public or others:
                raise RuntimeError('Tailscale đang chia sẻ dịch vụ khác. Kiểm tra trước, chương trình không ghi đè.')
            if not answering():
                raise RuntimeError('API trên máy tính chưa chạy. Mở run-pair.cmd --manual rồi thử lại.')
            call('serve', '--bg', '--https=443', TARGET, timeout=40)
        elif action[0] == 'off':
            close()
            print('Đường không cáp: đã tắt')
            return
    except (RuntimeError, OSError, ValueError, KeyError) as exc:
        raise SystemExit(str(exc) if isinstance(exc, RuntimeError) else 'Không đọc được cấu hình đường không cáp.') from None
    ready, text = check()
    print('Đường không cáp:', text)
    if action[0] in ('on', 'check') and not ready:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
