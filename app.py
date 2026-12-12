import os, sqlite3, uuid, hashlib, base64
from pathlib import Path
import streamlit as st
import core as c
import pro as p
import views as ui

st.set_page_config(page_title="Invoice Desk Pro 2.0", page_icon="🧾", layout="wide")
font = base64.b64encode((c.ROOT / "vazir.woff2").read_bytes()).decode()
st.markdown(
    "<style>@font-face{font-family:Vazir;src:url(data:font/woff2;base64," + font + """)}
[data-testid=stMainBlockContainer],[data-testid=stSidebarContent],div[data-baseweb=popover]{direction:rtl;text-align:right}
.stApp :is(h1,h2,h3,p,label,input,textarea,button,small,li),[data-baseweb=select] div,[data-testid=stText]{font-family:Vazir,Tahoma,sans-serif!important}
input,textarea{direction:rtl;text-align:right!important} [data-testid=stDataFrame],[data-testid=stDataEditor]{direction:ltr}
[data-testid=stFileUploaderDropzoneInstructions] span:not([data-testid]),[data-testid=stFileUploaderDropzoneInstructions] small{display:none}
[data-testid=stFileUploaderDropzoneInstructions]::after{content:'فایل را اینجا رها کنید';font-family:Vazir}
[data-testid=stFileUploaderDropzone] button{font-size:0!important}
[data-testid=stFileUploaderDropzone] button:after{content:'انتخاب فایل';font:15px Vazir}
</style>""",
    unsafe_allow_html=True,
)
s = st.session_state
local = os.getenv("INVOICE_LOCAL") == "1"
from ai_ui import controls
from providers import AIError

root = None
company = "نسخه نمایشی وب"
path = ":memory:"
if local:
    root = Path(os.getenv("LOCALAPPDATA", Path.home())) / "InvoiceDeskData"
    root.mkdir(exist_ok=True)
    path = str(root / "ledger.sqlite3")
    company = (
        (root / "company.txt").read_text(encoding="utf8")
        if (root / "company.txt").exists()
        else "دفتر محلی"
    )

if "db" not in s:
    s.db = c.connect(path)
    s.queue = []
    s.gen = 0
    with s.db:
        s.db.execute(
            "INSERT INTO batches(name) SELECT 'عمومی' WHERE NOT EXISTS(SELECT 1 FROM batches)"
        )
db = s.db
batches = {
    i: f"{name} · {c.fa(i)}"
    for i, name, t in db.execute("SELECT * FROM batches ORDER BY id DESC")
}
with st.sidebar:
    st.title("Invoice Desk Pro 2.0")
    st.text(company)
    batch = st.selectbox("دسته فعال", list(batches), format_func=batches.get)
    with st.form("new", clear_on_submit=True):
        name = st.text_input(
            "نام دسته جدید", placeholder="خریدهای فروردین", max_chars=80
        )
        if st.form_submit_button("ساخت دسته") and name.strip():
            with db:
                db.execute("INSERT INTO batches(name) VALUES (?)", (name.strip(),))
            st.rerun()
    st.caption(
        "برای افزودن به سوابق قبلی، دسته مقصد را پیش از ورود اطلاعات انتخاب کنید."
    )
    service, key, model, endpoint, ready = controls(root)
    if not local:
        st.warning(
            "فقط اطلاعات ساختگی وارد کنید. با بارگذاری مجدد صفحه ممکن است سوابق پاک شوند. پیش از خروج اکسل بگیرید."
        )
    if s.queue:
        st.caption(c.fa(len(s.queue)) + " فاکتور در انتظار بررسی")
st.caption("دسته فعال: " + batches[batch])
tabs = ["خواندن فاکتور", "صدور فاکتور", "سوابق"]
if 'backup' in p.FEATURES:
    tabs.append('پشتیبان')
nav = [name for name in tabs if name != tabs[1] or 'generation' in p.FEATURES]
tab = st.segmented_control("بخش", nav, default=tabs[0], label_visibility="collapsed")
if s.get("notice"):
    st.success(s.pop("notice"))


def done(msg):
    s.notice = msg
    st.rerun()


def editor(d, prefix):
    data = {}
    cols = st.columns(3)
    for i, k in enumerate(c.FIELDS):
        data[k] = (
            cols[i % 3]
            .text_input(
                c.LABEL[k],
                d.get(
                    k, "تومان" if k == "currency" and prefix.startswith("gen") else ""
                ),
                key=prefix + k,
                placeholder="۱۴۰۴/۰۱/۱۵" if k == "date" else None,
            )
            .strip()
        )
    st.markdown("**کالا و خدمات**")
    lines = d.get("items", [])
    data["items"] = []
    count = st.number_input(
        "تعداد ردیف‌ها", 0, value=max(1, len(lines)), step=1, key=prefix + "count"
    )
    for n in range(count):
        cols = st.columns([3, 1, 2, 2])
        line = {}
        for j, k in enumerate(c.ITEM):
            line[k] = (
                cols[j]
                .text_input(
                    c.LABEL[k] + " · " + c.fa(n + 1),
                    lines[n][k] if n < len(lines) else "",
                    key=prefix + k + str(n),
                )
                .strip()
            )
        if any(line.values()):
            data["items"].append(line)
    st.caption(
        "کنترل نهایی: جمع جزء + مالیات − تخفیف. مالیات و تخفیف خالی صفر فرض می‌شوند. اصلاح اعداد دستی است."
    )
    return data


def store(d, photo=None, record=None, version=None):
    if not any(d[k] for k in ("number", "buyer", "seller", "total")):
        st.error("شماره، نام یکی از طرفین یا مبلغ نهایی را وارد کنید.")
        return False
    try:
        c.save(db, batch, d, photo, record, version)
        s.pop('snapshot',None)
        return True
    except sqlite3.IntegrityError:
        st.error("این تصویر قبلاً در همین دسته ثبت شده است.")
    except ValueError as e:
        st.error(str(e))
    return False


def enqueue(d, photo, label):
    s.queue.append((uuid.uuid4().hex, d, photo, label))


def scan():
    st.header("تبدیل عکس فاکتور به اکسل")
    if not s.queue:
        files = st.file_uploader(
            "حداکثر ۱۰ عکس، هر عکس یک فاکتور · JPG، PNG یا WebP · هر فایل تا ۱۰ مگابایت",
            type=["png", "jpg", "jpeg", "webp"],
            accept_multiple_files=True,
        )
        st.caption(
            "ارسال تصویر به مقصد انتخابی تابع شرایط و هزینه آن است. ورود دستی سرویس هوش مصنوعی را فراخوانی نمی‌کند."
        )
        destination = (service, model, endpoint)
        if s.get("destination") != destination:
            s.destination = destination
            s.authorized = False
        ok = st.checkbox(
            f"برای ارسال تصاویر به {service} با مدل {model} مجوز دارم.",
            key="authorized",
        )
        a, b, f = st.columns(3)
        ai = a.button(
            "استخراج هوشمند", disabled=not (ready and ok and files), type="primary"
        )
        manual = b.button("ورود دستی")
        if f.button("آزمایش با نمونه"):
            enqueue(
                c.SAMPLE,
                (c.ROOT / "sample.png").read_bytes(),
                "نمونه فارسی بدون فراخوانی هوش مصنوعی",
            )
            st.rerun()
        if ai or manual:
            if len(files) > 10:
                st.error("حداکثر ۱۰ عکس انتخاب کنید.")
                return
            if any(file.size > 10*1024**2 for file in files):
                st.error('هر تصویر باید حداکثر ۱۰ مگابایت باشد.')
                return
            if not files:
                enqueue({}, None, "ورود دستی")
            seen=set()
            skipped=0
            for n, file in enumerate(files):
                with st.spinner(c.fa(f"پردازش تصویر {n+1} از {len(files)}")):
                    try:
                        photo = c.normalize(file.getvalue())
                    except Exception:
                        enqueue(
                            {},
                            None,
                            file.name + " · تصویر نامعتبر یا بزرگ‌تر از ۱۶ مگاپیکسل",
                        )
                        continue
                    digest=hashlib.sha256(photo).hexdigest()
                    if digest in seen or db.execute('SELECT 1 FROM invoices WHERE digest=?',(digest,)).fetchone():
                        skipped+=1
                        continue
                    seen.add(digest)
                    try:
                        d = (
                            c.extract(photo, key, model, service, endpoint)
                            if ai
                            else {}
                        )
                        label = file.name
                    except AIError as exc:
                        d = {}
                        label = file.name + " · " + str(exc)
                    except Exception:
                        d = {}
                        label = (
                            file.name
                            + " · استخراج ناموفق؛ اتصال، کلید و اعتبار را بررسی کنید یا اطلاعات را دستی وارد کنید."
                        )
                    enqueue(d, photo, label if not d else ('AI · '+label))
            if skipped:
                s.notice=c.fa(f'{skipped} تصویر تکراری بدون ارسال رد شد. برای بررسی به سوابق بروید.')
            st.rerun()
    else:
        uid, d, photo, label = s.queue[0]
        st.text(c.fa(len(s.queue)) + " مورد باقی‌مانده · " + label)
        data=ui.review(d,photo,uid,editor)
        allowed=ui.controls(db,data,'استخراج تصویر' if d and photo else 'ورود دستی',uid,photo)
        if st.button("تأیید و افزودن به دسته", type="primary",disabled=not allowed) and store(data, photo):
            s.queue.pop(0)
            done("ذخیره شد. برای دریافت اکسل به سوابق بروید.")
        if st.button("رد کردن این مورد"):
            s.queue.pop(0)
            done("این مورد ثبت نشد.")


def generate():
    st.header("صدور فاکتور فارسی")
    st.download_button("دریافت قالب خام ورد", c.template(), "قالب-فاکتور.docx")
    opts = ["ورد آماده", "ورد سفارشی", "قالب تصویری"]
    choice = st.radio("نوع خروجی", opts, horizontal=True)
    raw = None
    layout = []
    if choice != opts[0]:
        img = choice == opts[2]
        upload = st.file_uploader(
            "قالب خالی و معتبر را انتخاب کنید",
            type=["jpg", "png", "jpeg"] if img else ["docx"],
        )
        if not upload:
            return
        if upload.size > 10*1024**2:
            st.error('حداکثر حجم قالب ۱۰ مگابایت است.')
            return
        raw = upload.getvalue()
        if img:
            try:
                w, h = c.image(raw).size
            except Exception:
                st.error("تصویر معتبر نیست یا بیش از حد بزرگ است.")
                return
            st.image(raw, width=480)
            st.caption(
                c.fa(
                    f"ابعاد {w} × {h} پیکسل. مختصات لبه راست نوشته را از چپ و بالای تصویر تنظیم کنید. خروجی را از نظر تداخل متن بررسی کنید."
                )
            )
            keys = c.FIELDS + ["items"]
            config = st.data_editor(
                [
                    {
                        "عنوان": c.LABEL[k],
                        "از چپ": w * 7 // 10,
                        "از بالا": (n + 2) * h // 16,
                        "قلم": max(6, min(120, h // 55)),
                    }
                    for n, k in enumerate(keys)
                ],
                disabled=["عنوان"],
                key=hashlib.sha256(raw).hexdigest(),
            )
            layout = [
                dict(field=k, x=r["از چپ"], y=r["از بالا"], px=r["قلم"])
                for k, r in zip(keys, config)
            ]
        else:
            st.caption(
                "قالب آماده را ویرایش کنید و نشانه‌هایی مانند {{buyer}} را در متن یا جدول نگه دارید."
            )
        st.caption('برای نگهداری خروجی سفارشی، پیش از ثبت آن را دانلود کنید. ثبت، فرم را پاک می‌کند.')
    if st.button("پاک کردن فرم"):
        s.gen += 1
        st.rerun()
    d = editor({}, "gen" + str(s.gen))
    allowed=ui.controls(db,d,'صدور','gen'+str(s.gen))
    if st.button("ثبت در سوابق",disabled=not allowed) and store(d):
        s.gen+=1
        done('سند ذخیره شد. نسخه ورد استاندارد از سوابق در دسترس است.')
    try:
        if choice == opts[2]:
            out = c.overlay(d, raw, layout)
            st.image(out, width=540)
            ext = "png"
        else:
            out, missing = c.word(d, raw or c.template())
            ext = "docx"
            if missing:
                st.warning(
                    "در قالب نیست: " + "، ".join(c.LABEL[k] for k in sorted(missing))
                )
        st.download_button(
            "دریافت فاکتور " + ext.upper(), out, "فاکتور." + ext, type="primary", disabled=not allowed
        )
    except Exception as e:
        st.error(
            "قالب و محل نوشته‌ها را بررسی کنید. "
            + (str(e) if isinstance(e, ValueError) else "")
        )


def norm(value):
    return (
        c.fa(value)
        .casefold()
        .translate(str.maketrans("يك", "یک"))
        .replace("\u200c", "")
    )


def history():
    st.header("سوابق فاکتورها")
    records = c.rows(db)
    current = c.rows(db, batch)
    a, b = st.columns(2)
    a.download_button(
        c.fa(f"اکسل همه دسته‌ها · {len(records)} فاکتور"),
        c.excel(records),
        "همه-فاکتورها.xlsx",
        type="primary",
    )
    b.download_button(
        c.fa(f"اکسل دسته فعال · {len(current)} فاکتور"),
        c.excel(current),
        f"دسته-{batch}.xlsx",
    )
    pool = records if st.checkbox("نمایش همه دسته‌ها") else current
    term = norm(st.text_input("جست‌وجوی شماره، نام، تاریخ یا کالا").strip())
    pool = ui.filters([r for r in pool if term in norm(r[3])])
    if not pool:
        st.info("فاکتوری یافت نشد. دسته یا عبارت جست‌وجو را بررسی کنید.")
        return
    st.dataframe(
        [
            {
                "شناسه": i,
                "دسته": name,
                'منبع': d.get('source','قدیمی'), 'وضعیت': d.get('status','ثبت‌شده'),
                **{
                    c.LABEL[k]: d[k]
                    for k in ["number", "date", "buyer", "seller", "currency", "total"]
                },
            }
            for i, name, t, d, v in pool
        ],
        hide_index=True,
        width="stretch",
    )
    lookup = {r[0]: r for r in pool}
    if 'excel_selection' in p.FEATURES:
        ids=st.multiselect('انتخاب اسناد برای اکسل (خالی: همه نتایج)',list(lookup),format_func=lambda n:f"{c.fa(n)} · {lookup[n][3]['number']}")
        chosen=[lookup[n] for n in ids] or pool
        st.download_button(c.fa(f'اکسل انتخاب · {len(chosen)} سند'),c.excel(chosen),'selection.xlsx')
    i = st.selectbox(
        "مشاهده و ویرایش",
        list(lookup),
        format_func=lambda n: f"{c.fa(n)} · {lookup[n][3]['number']} · {lookup[n][3]['buyer']}",
    )
    _, name, t, d, v = lookup[i]
    st.text(f"{name} · ثبت به وقت جهانی: {c.fa(t)} · نسخه {c.fa(v)}")
    photo = db.execute("SELECT photo FROM invoices WHERE id=?", (i,)).fetchone()[0]
    if 'history_versions' in p.FEATURES:
        with st.expander('نسخه‌های پیشین'):
            for ver,payload,stamp in db.execute('SELECT version,payload,changed FROM revisions WHERE invoice=? ORDER BY version DESC',(i,)):
                st.text(c.fa(f'نسخه {ver} · زمان تغییر UTC: {stamp}'))
                st.json(c.json.loads(payload))
    st.download_button("اکسل همین فاکتور", c.excel([lookup[i]]), f"فاکتور-{i}.xlsx")
    st.download_button("نسخه ورد", c.word(d, c.template())[0], f"فاکتور-{i}.docx")
    prefix=f'e{i}-{v}'
    updated=ui.review(d,photo,prefix,editor)
    allowed=ui.controls(db,updated,d.get('source','قدیمی'),prefix,record=i,status=d.get('status','ثبت‌شده'))
    if st.button("ذخیره تغییرات", type="primary",disabled=not allowed) and store(
        updated, record=i, version=v
    ):
        done("تغییرات ذخیره شد.")


if tab == tabs[0]:
    scan()
elif tab == tabs[1]:
    generate()
elif tab == 'پشتیبان':
    ui.archive_tools(db)
elif tab is None:
    scan()
elif tab == tabs[2]:
    history()
