import json, hashlib
import streamlit as st
import core as c
import pro as p


def review(d, photo, prefix, editor):
    if not photo:
        return editor(d,prefix)
    left,right=st.columns([5,6])
    with left.container(height=620):
        angle=st.select_slider('چرخش تصویر',options=[0,90,180,270],key=prefix+'angle')
        scale=st.slider('بزرگ‌نمایی (%)',100,300,100,25,key=prefix+'zoom')
        img=c.image(photo).rotate(-angle,expand=True)
        if scale>100:
            w,h=img.size
            x=st.slider('افقی',0,100,50,key=prefix+'x')*(w-w*100//scale)//100
            y=st.slider('عمودی',0,100,50,key=prefix+'y')*(h-h*100//scale)//100
            img=img.crop((x,y,x+w*100//scale,y+h*100//scale))
        st.image(img,width='stretch')
    with right.container(height=620):
        return editor(d,prefix)


def controls(db,d,source,prefix,photo=None,record=None,status=None):
    d['source']=source
    d['status']=st.selectbox('وضعیت سند',p.STATES,index=p.STATES.index(status or ('صادرشده' if source=='صدور' else 'تأییدشده')),key=prefix+'state')
    issues=p.check(d)
    matches=p.duplicate(db,d,photo,record)
    if p.rial(d) is not None:
        st.caption(c.fa(f"معادل مبلغ نهایی: {p.rial(d):,f} ریال · {p.rial(d)/10:,f} تومان"))
    for text in issues:
        st.warning(text)
    if matches:
        st.warning('احتمال ثبت تکراری در آرشیو')
        with st.expander('مقایسه با سوابق مشابه',expanded=True):
            st.dataframe([{'شناسه':i,'دسته':b,'دلیل':matches[i],**{c.LABEL[k]:old[k] for k in ('seller','number','date','total','currency')}} for i,b,_,old,_ in c.rows(db) if i in matches],hide_index=True)
    if issues or matches:
        token=hashlib.sha256(repr((d,matches)).encode()).hexdigest()
        return st.checkbox('هشدارها را بررسی کردم و ثبت با این اطلاعات را تأیید می‌کنم.',key=prefix+token)
    return True


def filters(pool):
    with st.expander('فیلترهای بیشتر · تاریخ شمسی و مبلغ به تومان'):
        a,b=st.columns(2)
        sources=a.multiselect('منبع سند',p.SOURCES)
        states=b.multiselect('وضعیت',p.STATES)
        seller=p.norm(a.text_input('نام فروشنده'))
        buyer=p.norm(b.text_input('نام خریدار'))
        start=a.text_input('از تاریخ',placeholder='۱۴۰۴/۰۱/۰۱')
        end=b.text_input('تا تاریخ',placeholder='۱۴۰۴/۱۲/۲۹')
        low=a.text_input('حداقل مبلغ')
        high=b.text_input('حداکثر مبلغ')
    def between(v,x,y):
        return (x is None or v is not None and v>=x) and (y is None or v is not None and v<=y)
    for text,fn in [(start,p.date),(end,p.date),(low,p.number),(high,p.number)]:
        if text and fn(text) is None:
            st.error('قالب تاریخ یا مبلغ فیلتر معتبر نیست.')
            return []
    def keep(d):
        value=p.rial(d)
        return ((not sources or d.get('source','قدیمی') in sources) and (not states or d.get('status','ثبت‌شده') in states)
                and seller in p.norm(d['seller']) and buyer in p.norm(d['buyer'])
                and between(p.date(d['date']),p.date(start),p.date(end))
                and between(None if value is None else value/10,p.number(low),p.number(high)))
    return [r for r in pool if keep(r[3])]


def archive_tools(db):
    st.header('پشتیبان‌گیری و بازیابی')
    st.warning('فایل شامل سوابق، تصویرها و نسخه‌های قبلی است و رمزگذاری نشده است. کلیدها و تنظیمات سرویس در آن نیست. فقط نسخه مطمئن خودتان را بازیابی کنید.')
    if st.button('ساخت نسخه پشتیبان'):
        st.session_state.snapshot=p.backup(db)
    if 'snapshot' in st.session_state:
        st.download_button('دانلود آخرین نسخه ساخته‌شده',st.session_state.snapshot,'InvoiceDesk-2.json')
    raw=st.file_uploader('جایگزینی کل آرشیو با نسخه پشتیبان',type=['json'])
    if raw and st.checkbox('پشتیبان فعلی را ذخیره کرده‌ام، سایر پنجره‌ها را بسته‌ام و جایگزینی کل داده‌ها و حذف صف را می‌پذیرم.',key=hashlib.sha256(raw.getvalue()).hexdigest()) and st.button('بازیابی نهایی'):
        try:
            p.restore(db,raw.getvalue())
        except Exception:
            st.error('بازیابی انجام نشد؛ ساختار و سلامت فایل را بررسی کنید.')
            return
        st.session_state.clear()
        st.session_state.db=db
        st.session_state.queue=[]
        st.session_state.gen=0
        st.session_state.notice='بازیابی انجام شد.'
        st.rerun()
