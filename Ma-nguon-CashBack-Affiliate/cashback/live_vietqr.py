"""VietQR NAPAS transfer to account, rendered entirely on the admin host."""
import base64
from binascii import crc_hqx
from io import BytesIO
import json
from .core import InputError
from .live_payout import bin_for


def field(tag, value):
    if not value.isascii() or len(value)>99:
        raise ValueError
    return f'{tag}{len(value):02d}{value}'


def payload(bank, number, amount, memo):
    code = bin_for(bank)
    if (not code or not number.isascii() or not number.isdigit() or not 6 <= len(number) <= 20
            or type(amount) is not int or not 1 <= amount <= 10**12 or len(memo)>25):
        raise InputError('Thông tin chuyển khoản không hợp lệ.')
    account = field('00',code)+field('01',number)
    merchant = field('00','A000000727')+field('01',account)+field('02','QRIBFTTA')
    data = '000201010212'+field('38',merchant)+'5303704'+field('54',str(amount))+'5802VN'
    data += field('62',field('08',memo))+'6304'
    return data + f'{crc_hqx(data.encode("ascii"), 0xffff):04X}'


def render(text):
    from reportlab.graphics.barcode import qrencoder
    from PIL import Image, ImageDraw
    qr = qrencoder.QRCode(None, qrencoder.QRErrorCorrectLevel.M)
    qr.addData(qrencoder.QR8bitByte(text))
    qr.make()
    n = qr.getModuleCount()
    image = Image.new('1', ((n+8)*8,)*2, 1)
    draw = ImageDraw.Draw(image)
    for y in range(n):
        for x in range(n):
            if qr.isDark(y,x):
                i,j=(x+4)*8,(y+4)*8
                draw.rectangle((i,j,i+7,j+7),fill=0)
    out=BytesIO()
    image.save(out, format='PNG')
    return base64.b64encode(out.getvalue()).decode('ascii')


def preview(path, r, aad):
    try:
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        from cryptography.exceptions import InvalidTag
        from .recipient import validate
        from .api_reader import ApiError
        key = (path.parent/'usb'/(path.name+'.payout.key')).read_bytes()
        blob = r['destination']
        try:
            target = validate(json.loads(AESGCM(key).decrypt(blob[:12],blob[12:],aad)))
        except (InvalidTag, ValueError, ApiError):
            raise InputError('Không xác minh được tài khoản nhận.') from None
        if target['bank'] != r['bank'] or target['number'][-4:] != r['suffix']:
            raise InputError('Thông tin nhận tiền không khớp.')
        memo = 'HOANPHI L'+str(r['id'])
        text = payload(target['bank'], target['number'], r['amount'], memo)
        return dict(target, amount=r['amount'], memo=memo, png=render(text))
    except (ImportError,OSError):
        raise InputError('Thiếu khóa giải mã hoặc thư viện QR trên máy quản trị.') from None
