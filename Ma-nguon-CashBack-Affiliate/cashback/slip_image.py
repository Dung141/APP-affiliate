"""Draw a receipt in memory with local Vietnamese fonts only."""
from functools import lru_cache
from io import BytesIO

from PIL import Image, ImageDraw, ImageFont

from .order_slip import LABELS, DELAY

TEAL, MINT, INK, SUB = '#007865', '#E2F6EE', '#162E33', '#627780'
COLORS = {'paid':('#0DAD76', TEAL, '#E3F8F0'), 'wait':('#F4AB21','#935600','#FFF5DE'),
          'cancel':('#F47372','#BB3842','#FFEBEC'), 'hold':('#8973D6','#6249AC','#F0ECFF')}


@lru_cache(maxsize=64)
def font(size, bold):
    for face in (('segoeuib.ttf','DejaVuSans-Bold.ttf') if bold else ('segoeui.ttf','DejaVuSans.ttf')):
        try:
            return ImageFont.truetype(face, size)
        except OSError:
            pass
    raise OSError('Missing font')


def render(page, name):
    h = 920 + 126*max(1,len(page.items))
    im = Image.new('RGB', (1080,h), MINT)
    d = ImageDraw.Draw(im)

    def label(x,y,s,size,color=INK,bold=False,align='l',width=None,shrink=False):
        face = font(size,bold)
        if width:
            while shrink and size > 19 and d.textlength(s,font=face) > width:
                size -= 2
                face = font(size,bold)
            if d.textlength(s,font=face) > width:
                lo,hi = 0,len(s)
                while lo < hi:
                    mid = (lo+hi+1)//2
                    if d.textlength(s[:mid]+'…',font=face) <= width:
                        lo = mid
                    else:
                        hi = mid-1
                s = s[:lo].rstrip()+'…'
        d.text((x,y),s,font=face,fill=color,anchor=align+'m')

    for x in range(15,1080,30):
        for y in range(15,h,30):
            d.ellipse((x,y,x+2,y+2),'#CBEADF')
    d.ellipse((720,-300,1320,300),outline='#C7ECE0',width=66)
    d.rounded_rectangle((50,47,122,119),22,TEAL)
    d.line([(68,85),(81,98),(105,70)],'white',8)
    label(140,78,'Hoàn Phí',46,TEAL,True)
    d.rounded_rectangle((535,53,1030,113),30,'white')
    label(782,81,'Cập nhật  ·  '+page.updated,25,INK,True,'m',465)
    label(53,166,'Chào '+(' '.join((name or '').split())[:64] or 'bạn')+'!',35,INK,False,'l',650)
    label(53,224,'ĐÃ GHI CÓ TRÊN TRANG NÀY',24,TEAL,True)
    label(48,303,page.total('paid'),87,INK,True,'l',720,True)
    d.rounded_rectangle((50,374,665,438),32,'white')
    d.ellipse((76,397,94,415),COLORS['wait'][0])
    label(112,404,'Chờ hoàn  ·  '+page.total('wait'),30,INK,True,'l',530,True)
    for x,y,r in [(971,181,40),(870,290,70),(762,393,26)]:
        d.ellipse((x-r+4,y-r+8,x+r+4,y+r+8),'#BFDFCF')
        d.ellipse((x-r,y-r,x+r,y+r),'#FFD96A','#ECA529',4)
        d.ellipse((x-r+8,y-r+8,x+r-8,y+r-8),'#FFC74C','#FFE991',3)
        label(x,y-3,'đ',r,'#A45B03',True,'m')

    d.rounded_rectangle((39,478,1041,h-46),38,'#C9E9DE')
    d.rounded_rectangle((39,470,1041,h-65),38,'white')
    for x in range(72,1008,36):
        d.polygon([(x-18,h-78),(x+18,h-78),(x,h-52)],'white')
    label(84,524,'ĐƠN HÀNG SHOPEE',28,TEAL,True)
    label(994,524,page.scope,27,SUB,True,'r')
    keys = list(COLORS) if page.count('hold') or page.group=='hold' else list(COLORS)[:3]
    d.rounded_rectangle((84,568,996,593),12,'#EAF1F0')
    x = 84
    for j,key in enumerate(keys):
        c,fg,bg = COLORS[key]
        n = page.count(key)
        if n:
            end = x + round(912*n/len(page.items))
            d.rounded_rectangle((x,568,end-2,593),7,c)
            x = end
        pos = 84+j*(912//len(keys))
        d.rounded_rectangle((pos,634,pos+17,651),5,c)
        label(pos+30,640,LABELS[key],26,SUB)
        label(pos,690,f'{n} đơn',34,fg,True)
    for x in range(84,990,24):
        d.line((x,747,x+12,747),'#CADBD9',2)
    y = 766
    if not page.items:
        label(540,y+45,page.empty,32,INK,True,'m')
        label(540,y+92,DELAY,25,SUB,False,'m')
        y += 126
    for i,item in enumerate(page.items):
        c,fg,bg = COLORS[item.group]
        if i:
            d.line((158,y,996,y),'#DFEAE8',2)
        d.rounded_rectangle((80,y+33,137,y+90),18,bg)
        d.ellipse((98,y+51,119,y+72),c)
        label(158,y+39,item.title,30,INK,True,'l',524)
        label(158,y+85,item.info,24,SUB,False,'l',590)
        label(997,y+38,item.amount,32,fg,True,'r',300,True)
        d.rounded_rectangle((818,y+67,997,y+107),18,bg)
        label(907,y+85,LABELS[item.group],23,fg,True,'m')
        y += 126
    d.line((84,y+5,996,y+5),'#DFEAE8',2)
    label(84,y+48,'Tiền chờ có thể thay đổi khi sàn duyệt.',25,SUB)
    label(996,y+48,f'Trang {page.number+1}/{page.pages}',25,TEAL,True,'r')
    buf = BytesIO()
    im.save(buf, 'PNG')
    return buf.getvalue()
