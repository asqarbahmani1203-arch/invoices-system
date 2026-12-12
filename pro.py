import base64, hashlib, json, os, re
from decimal import Decimal, getcontext
import core as c

getcontext().prec = 64
FEATURES = {'excel_selection', 'backup', 'generation', 'history_versions'} - set(os.getenv('INVOICE_DISABLED','').split(','))
STATES = ['تأییدشده','پیش‌نویس','در انتظار بازبینی','نیازمند اصلاح','صادرشده','بایگانی‌شده','ابطال‌شده','ثبت‌شده']
SOURCES = ['استخراج تصویر','ورود دستی','صدور','قدیمی']


def number(x):
    text = c.numeric(x)
    if re.fullmatch(r'-?\d{1,18}(?:\.\d{1,8})?',text):
        return Decimal(text)


def norm(x):
    return re.sub(r'[\s\u200c]+','',c.fa(x).casefold().translate(str.maketrans('يك','یک')))


def date(x):
    parts = re.fullmatch(r'(\d{4})[./-](\d{1,2})[./-](\d{1,2})',c.numeric(x))
    if parts:
        y,m,d = map(int,parts.groups())
        if 1<=m<=12 and 1<=d<=(31 if m<=6 else 30):
            return y*10000+m*100+d


def factor(x):
    return {'ریال':1,'تومان':10,'irr':1,'irt':10}.get(norm(x))


def rial(d):
    n,f = number(d['total']),factor(d['currency'])
    if n is not None and f:
        return n*f


def check(d):
    warnings=[]
    def compare(label,actual,expected):
        if actual != expected:
            hint=' · احتمال اختلاف ریال و تومان' if actual in (expected*10,expected/10) else ''
            warnings.append(c.fa(f'{label}: مقدار محاسبه‌شده {expected:,f}، مقدار ثبت‌شده {actual:,f}{hint}'))
    if not factor(d['currency']):
        warnings.append('واحد پول را ریال یا تومان تعیین کنید.')
    if not date(d['date']):
        warnings.append('تاریخ شمسی با قالب سال/ماه/روز وارد کنید.')
    amounts=[]
    for i,line in enumerate(d['items'],1):
        q,p,a=[number(line[k]) for k in c.ITEM[1:]]
        if None in (q,p,a):
            warnings.append(c.fa(f'ردیف {i}: تعداد، قیمت یا مبلغ ناقص یا نامعتبر است.'))
        if q is not None and p is not None:
            if a is not None:
                compare(f'ردیف {i}',a,q*p)
            else:
                a=q*p
        amounts.append(a)
    sub,tax,disc,total=[number(d[k] or ('0' if k in ('tax','discount') else '')) for k in ['subtotal','tax','discount','total']]
    if amounts and None not in amounts:
        if sub is not None:
            compare('جمع جزء',sub,sum(amounts))
        else:
            warnings.append('جمع جزء خالی یا نامعتبر است؛ جمع اقلام مبنا قرار گرفت.')
            sub=sum(amounts)
    if None in (sub,tax,disc,total):
        warnings.append('کنترل مبلغ نهایی ممکن نیست؛ اعداد و جمع جزء را بررسی کنید.')
    else:
        compare('مبلغ نهایی',total,sub+tax-disc)
    return warnings


def duplicate(db,d,photo=None,record=None):
    matches={}
    if photo:
        for i, in db.execute('SELECT id FROM invoices WHERE digest=?',(hashlib.sha256(photo).hexdigest(),)):
            matches[i]='تصویر یکسان'
    for i,_,_,old,_ in c.rows(db):
        if i==record or i in matches or not norm(d['seller']) or norm(old['seller'])!=norm(d['seller']):
            continue
        if norm(d['number']) and norm(old['number'])==norm(d['number']):
            matches[i]='شماره و فروشنده یکسان'
        elif date(d['date']) and date(d['date'])==date(old['date']) and rial(d) is not None and rial(d)==rial(old):
            matches[i]='فروشنده، تاریخ و ارزش یکسان'
    return matches


def backup(db):
    with db:
        db.execute('BEGIN')
        data={'format':'IDP2','batches':db.execute('SELECT * FROM batches').fetchall(),
              'versions':db.execute('SELECT * FROM revisions').fetchall(),'invoices':[]}
        for i,b,p,img,t,v in db.execute('SELECT id,batch,payload,photo,created,version FROM invoices'):
            data['invoices'].append([i,b,p,base64.b64encode(img).decode() if img else None,t,v])
    return json.dumps(data,ensure_ascii=False).encode()


def restore(db,raw):
    data=json.loads(raw)
    def validate(text):
        d=json.loads(text)
        if not isinstance(d,dict) or not all(isinstance(d[k],str) for k in c.FIELDS) or not isinstance(d['items'],list):
            raise ValueError
        if not all(isinstance(row[k],str) for row in d['items'] for k in c.ITEM):
            raise ValueError
        if d.get('status',STATES[0]) not in STATES or d.get('source',SOURCES[-1]) not in SOURCES:
            raise ValueError
    if data['format']!='IDP2' or not data['batches']:
        raise ValueError
    with db:
        for table in ('revisions','invoices','batches'):
            db.execute('DELETE FROM '+table)
        db.executemany('INSERT INTO batches VALUES(?,?,?)',data['batches'])
        for i,b,p,img,t,v in data['invoices']:
            validate(p)
            if not b or type(v)!=int or v<1:
                raise ValueError
            photo=base64.b64decode(img,validate=True) if img else None
            if photo:
                c.image(photo)
            db.execute('INSERT INTO invoices VALUES(?,?,?,?,?,?,?)',(i,b,p,photo,hashlib.sha256(photo).hexdigest() if photo else None,t,v))
        for i,v,p,t in data['versions']:
            validate(p)
            db.execute('INSERT INTO revisions VALUES(?,?,?,?)',(i,v,p,t))
