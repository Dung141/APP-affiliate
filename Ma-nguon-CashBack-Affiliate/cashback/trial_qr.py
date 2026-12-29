"""Local text QR for a simulated withdrawal. Never encode bank payment instructions."""
from io import BytesIO

from .core import InputError, money
from .trial_requests import DESTINATIONS


def reference(row):
    return f"TEST HOANPHI T{row['id']}"


def payload(row):
    if (row['state'] != 'processing' or not row['can_handle']
            or (row['bank'], row['number'], row['holder']) not in DESTINATIONS.values()
            or type(row['amount']) is not int or row['amount'] <= 0):
        raise InputError('QR TEST chỉ dành cho Admin đang xử lý yêu cầu hợp lệ.')
    return '\n'.join([
        'TEST-01 | MO PHONG | KHONG CHUYEN TIEN',
        f"Ma: T{row['id']}", f"NH: {row['bank']}", f"STK mau: {row['number']}",
        f"Ten mau: {row['holder']}", f"Tien: {row['amount']} VND", 'ND: '+reference(row),
    ])


def render(row):
    text = payload(row)
    try:
        from reportlab.graphics.barcode import qrencoder
        from PIL import Image, ImageDraw, ImageFont
    except ImportError:
        raise InputError('Thiếu thư viện QR. Cài requirements-qr.txt cho Python chạy bot.') from None
    qr = qrencoder.QRCode(None, qrencoder.QRErrorCorrectLevel.M)
    qr.addData(qrencoder.QR8bitByte(text))
    qr.make()
    size = qr.getModuleCount()
    scale, margin = 12, 4
    side = (size + margin*2)*scale
    image = Image.new('RGB', (side, side+124), 'white')
    draw = ImageDraw.Draw(image)
    draw.rectangle((0,0,side,69),fill='#81223a')
    draw.text((side//2,35), 'TEST  /  KHONG CHUYEN TIEN', anchor='mm',
              font=ImageFont.load_default(size=29),fill='white')
    for y in range(size):
        for x in range(size):
            if qr.isDark(y,x):
                left, top = (margin+x)*scale, 70+(margin+y)*scale
                draw.rectangle((left,top,left+scale-1,top+scale-1),fill='black')
    draw.text((side//2,side+90), f"T{row['id']}    /    {row['amount']:,} VND    /    TEST",
              anchor='mm', font=ImageFont.load_default(size=21),fill='#81223a')
    result = BytesIO()
    image.save(result,format='PNG')
    return result.getvalue()


def caption(row):
    return (f"🧪 QR TEST · T{row['id']} · {money(row['amount'])}\n"
            f"{row['bank']} · {row['number']}\n{row['holder']}\n"
            f"Nội dung · {reference(row)}\n\n"
            "Dùng camera đọc văn bản. Không chuyển khoản.\n"
            f"Ảnh không cập nhật trạng thái. Kiểm tra bằng /testwallet T{row['id']}.")
