import json
import secrets
import urllib.request
from http.client import HTTPException
from urllib.error import HTTPError, URLError


class TelegramError(Exception):
    def __init__(self, code=0, retry_after=0, *, not_modified=False):
        super().__init__(f'Telegram API error {code}')
        self.code, self.retry_after = code, retry_after
        self.not_modified = not_modified


class Telegram:
    def __init__(self, token):
        self.base = 'https://api.telegram.org/bot'+token+'/'
    def call(self, method, data=None, timeout=40):
        req=urllib.request.Request(self.base+method, data=json.dumps(data or {}).encode(), headers={'Content-Type':'application/json'})
        return self._send(req, timeout)

    def send_png(self, chat_id, png, caption, timeout=8, *, reply_markup=None, protect_content=True):
        boundary = 'tg' + secrets.token_hex(16)
        chunks = []
        fields = {'chat_id':str(chat_id), 'protect_content':'true' if protect_content else 'false',
                  'caption':caption}
        if reply_markup is not None:
            fields['reply_markup'] = json.dumps(reply_markup, ensure_ascii=False)
        for key, value in fields.items():
            chunks.append((f'--{boundary}\r\nContent-Disposition: form-data; name="{key}"\r\n\r\n'
                           f'{value}\r\n').encode('utf-8'))
        chunks.extend([(f'--{boundary}\r\nContent-Disposition: form-data; name="photo"; '
                        'filename="test.png"\r\nContent-Type: image/png\r\n\r\n').encode(),
                       png, f'\r\n--{boundary}--\r\n'.encode()])
        req = urllib.request.Request(self.base+'sendPhoto', data=b''.join(chunks),
                                     headers={'Content-Type': 'multipart/form-data; boundary='+boundary})
        return self._send(req, timeout)

    def _send(self, req, timeout):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as response:
                result=json.load(response)
        except HTTPError as exc:
            try:
                result=json.load(exc)
            except (ValueError, OSError, HTTPException):
                raise TelegramError(exc.code) from None
            raise self.error(result, exc.code) from None
        except (URLError, TimeoutError, OSError, ValueError, HTTPException):
            raise TelegramError() from None
        if not isinstance(result, dict) or result.get('ok') is not True or 'result' not in result:
            raise self.error(result)
        return result['result']

    @staticmethod
    def error(result, http_code=0):
        if not isinstance(result, dict):
            return TelegramError(http_code)
        params = result.get('parameters')
        retry_after = params.get('retry_after', 0) if isinstance(params, dict) else 0
        code = result.get('error_code')
        description = result.get('description')
        return TelegramError(http_code or (code if type(code) is int else 0),
                             retry_after if type(retry_after) is int and retry_after > 0 else 0,
                             not_modified=isinstance(description, str) and 'message is not modified' in description.lower())
