import streamlit as st
import pandas as pd
from docxtpl import DocxTemplate
from io import BytesIO
from PIL import Image
from pydantic import BaseModel, Field
from typing import List, Optional
from google import genai
from google.genai import types
import concurrent.futures

# -----------------------------
# تنظیمات صفحه
# -----------------------------
st.set_page_config(
    page_title="راهکار فردا | سامانه هوشمند فاکتور",
    page_icon="🧾",
    layout="wide",
    initial_sidebar_state="expanded"
)

# -----------------------------
# استایل اختصاصی CSS (Glassmorphism & RTL)
# -----------------------------
st.markdown("""
<style>
    @import url('https://fonts.googleapis.com/css2?family=Vazirmatn:wght@300;400;600;700;800&display=swap');
    
    * {
        font-family: 'Vazirmatn', sans-serif !important;
        direction: rtl;
    }
    
    .stApp {
        background: radial-gradient(circle at top right, #111827, #0b0f19 80%);
    }

    .hero-container {
        background: rgba(255, 255, 255, 0.03);
        border: 1px solid rgba(255, 255, 255, 0.08);
        border-radius: 20px;
        padding: 2.2rem 2.5rem;
        margin-bottom: 2rem;
        backdrop-filter: blur(14px);
        box-shadow: 0 8px 32px 0 rgba(0, 0, 0, 0.36);
        text-align: right;
    }
    
    .badge-saas {
        display: inline-block;
        padding: 4px 14px;
        font-size: 0.85rem;
        font-weight: 600;
        background: linear-gradient(135deg, rgba(59, 130, 246, 0.2), rgba(147, 51, 234, 0.2));
        border: 1px solid rgba(99, 102, 241, 0.4);
        border-radius: 20px;
        color: #93c5fd;
        margin-bottom: 0.8rem;
    }

    .hero-title {
        font-size: 2.2rem !important;
        font-weight: 800 !important;
        background: linear-gradient(90deg, #ffffff 0%, #cbd5e1 50%, #94a3b8 100%);
        -webkit-background-clip: text;
        -webkit-text-fill-color: transparent;
        margin-bottom: 0.6rem;
    }

    .hero-subtitle {
        color: #94a3b8;
        font-size: 1rem;
        line-height: 1.7;
    }

    .metric-card {
        background: rgba(255, 255, 255, 0.04);
        border: 1px solid rgba(255, 255, 255, 0.07);
        border-radius: 16px;
        padding: 1.3rem;
        text-align: center;
        backdrop-filter: blur(10px);
        box-shadow: 0 4px 20px rgba(0, 0, 0, 0.2);
        transition: transform 0.2s ease;
    }
    .metric-card:hover {
        transform: translateY(-3px);
        border-color: rgba(99, 102, 241, 0.4);
    }
    .metric-label {
        font-size: 0.88rem;
        color: #94a3b8;
        margin-bottom: 0.4rem;
    }
    .metric-val {
        font-size: 1.6rem;
        font-weight: 700;
        color: #f8fafc;
    }

    div.stButton > button:first-child {
        width: 100%;
        background: linear-gradient(135deg, #4f46e5 0%, #7c3aed 100%) !important;
        color: white !important;
        font-weight: 700 !important;
        border: none !important;
        border-radius: 12px !important;
        padding: 0.75rem 1.5rem !important;
        font-size: 1.05rem !important;
        box-shadow: 0 4px 18px rgba(99, 102, 241, 0.35);
        transition: all 0.3s ease;
    }
    div.stButton > button:first-child:hover {
        transform: translateY(-2px);
        box-shadow: 0 6px 25px rgba(124, 58, 237, 0.5);
    }

    section[data-testid="stSidebar"] {
        background: #090d16 !important;
        border-left: 1px solid rgba(255, 255, 255, 0.05);
    }
    
    section[data-testid="stFileUploaderDropzone"] {
        background: rgba(255, 255, 255, 0.02) !important;
        border: 2px dashed rgba(255, 255, 255, 0.15) !important;
        border-radius: 16px !important;
        padding: 1.5rem !important;
    }
</style>
""", unsafe_allow_html=True)

# -----------------------------
# اسکیمای داده‌ها
# -----------------------------
class InvoiceItem(BaseModel):
    description: str = Field(default="", description="شرح کالا یا خدمات")
    quantity: float = Field(default=0.0, description="تعداد یا مقدار")
    unit_price: float = Field(default=0.0, description="قیمت واحد")
    discount: float = Field(default=0.0, description="تخفیف")
    final_price: float = Field(default=0.0, description="مبلغ کل پس از کسر تخفیف")

class InvoiceData(BaseModel):
    seller_name: Optional[str] = Field(default="", description="نام فروشنده")
    buyer_name: Optional[str] = Field(default="", description="نام خریدار")
    invoice_number: Optional[str] = Field(default="", description="شماره فاکتور")
    invoice_date: Optional[str] = Field(default="", description="تاریخ فاکتور")
    phone: Optional[str] = Field(default="", description="شماره تماس یا تلفن")
    tax: Optional[float] = Field(default=0.0, description="مالیات و عوارض ارزش افزوده")
    total_amount: Optional[float] = Field(default=0.0, description="مبلغ کل نهایی فاکتور")
    items: List[InvoiceItem] = Field(default_factory=list, description="لیست اقلام فاکتور")

# خواندن مستقیم کلید از Secrets استریم‌لیت
api_key = st.secrets.get("GEMINI_API_KEY", "")

# -----------------------------
# سایدبار
# -----------------------------
with st.sidebar:
    st.markdown("### 🏢 راهکار فردا")
    st.caption("سیستم‌های هوش مصنوعی سازمانی")
    st.markdown("---")
    st.markdown("""
    **قابلیت‌های سامانه:**
    - ⚡ پردازش گروهی و موازی اسناد
    - 🔍 استخراج ارقام با دقت بالا
    - 📊 تفکیک خودکار مالیات و تخفیف
    - 📥 تولید فایل اکسل استاندارد دو شیتی
    """)
    st.markdown("---")
    st.success("🟢 وضعیت موتور هوش مصنوعی: فعال")
    st.caption("نسخه ۱.۲ ابری | پردازش سریع موازی")

# -----------------------------
# لندینگ و عنوان اصلی
# -----------------------------
st.markdown("""
<div class="hero-container">
    <div class="badge-saas">✨ پلتفرم نسل جدید تحلیل اسناد مالی</div>
    <div class="hero-title">سامانه هوشمند استخراج و تحلیل اقلام فاکتور</div>
    <div class="hero-subtitle">
        تصاویر فاکتورهای دستی، تایپی یا دیجیتال خود را آپلود کنید تا هوش مصنوعی به صورت موازی اقلام، مقادیر، مالیات و مشخصات را استخراج کرده و به‌صورت یکپارچه در قالب اکسل به شما تحویل دهد.
    </div>
</div>
""", unsafe_allow_html=True)

# -----------------------------
# تابع پردازش تصویر
# -----------------------------
def process_single_invoice(client_instance, file_bytes, file_name, idx):
    try:
        img = Image.open(BytesIO(file_bytes))
        img.thumbnail((1600, 1600), Image.Resampling.LANCZOS)
        
        prompt = (
            "اطلاعات این فاکتور را به دقت استخراج کن. تمام اقلام، مقادیر، تخفیف، مالیات و مشخصات خریدار و فروشنده را پر کن."
            "اگر مقداری در فاکتور وجود نداشت، برای متن‌ها خالی و برای اعداد 0 بگذار."
        )
        
        response = client_instance.models.generate_content(
            model='gemini-3.5-flash-lite',
            contents=[img, prompt],
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                response_schema=InvoiceData,
                temperature=0.1
            ),
        )
        
        invoice_obj = InvoiceData.model_validate_json(response.text)
        return idx, file_name, invoice_obj, None
    except Exception as e:
        return idx, file_name, None, str(e)

# -----------------------------
# آپلود فایل و اجرای موازی
# -----------------------------
uploaded_files = st.file_uploader(
    "تصاویر فاکتورها را بکشید و اینجا رها کنید (امکان انتخاب همزمان چند فایل)",
    type=["png", "jpg", "jpeg", "webp"],
    accept_multiple_files=True
)

if uploaded_files:
    st.markdown(f"<div style='margin-bottom: 1rem; color: #94a3b8;'>📁 اسناد آماده پردازش: <b style='color:#f8fafc;'>{len(uploaded_files)}</b> فایل</div>", unsafe_allow_html=True)
    
    if st.button("🚀 شروع پردازش سریع (موازی)"):
        if not api_key:
            st.error("کلید ارتباطی GEMINI_API_KEY در تنظیمات Secrets یافت نشد. لطفاً در پنل Streamlit Cloud بخش Secrets آن را ثبت کنید.")
            st.stop()
            
        client = genai.Client(api_key=api_key)
        
        file_data_list = [(f.read(), f.name) for f in uploaded_files]
        
        invoices_summary_list = []
        all_items_list = []
        
        progress_bar = st.progress(0)
        status_box = st.empty()
        status_box.info(f"⏳ در حال پردازش موازی {len(file_data_list)} سند...")
        
        processed_count = 0
        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as executor:
            future_to_idx = {
                executor.submit(process_single_invoice, client, f_bytes, f_name, idx): idx 
                for idx, (f_bytes, f_name) in enumerate(file_data_list)
            }
            
            for future in concurrent.futures.as_completed(future_to_idx):
                processed_count += 1
                progress_bar.progress(processed_count / len(file_data_list))
                
                idx, file_name, invoice_obj, error = future.result()
                
                if error:
                    st.error(f"خطا در پردازش فایل {file_name}: {error}")
                    continue
                
                invoices_summary_list.append({
                    "شماره فایل": idx + 1,
                    "نام فایل": file_name,
                    "فروشنده": invoice_obj.seller_name,
                    "خریدار": invoice_obj.buyer_name,
                    "شماره فاکتور": invoice_obj.invoice_number,
                    "تاریخ فاکتور": invoice_obj.invoice_date,
                    "تلفن": invoice_obj.phone,
                    "مالیات": invoice_obj.tax,
                    "مبلغ کل": invoice_obj.total_amount,
                    "تعداد اقلام": len(invoice_obj.items)
                })
                
                for item in invoice_obj.items:
                    all_items_list.append({
                        "شماره فایل": idx + 1,
                        "نام فایل": file_name,
                        "شماره فاکتور": invoice_obj.invoice_number,
                        "شرح کالا/خدمات": item.description,
                        "تعداد/مقدار": item.quantity,
                        "قیمت واحد": item.unit_price,
                        "تخفیف": item.discount,
                        "مبلغ نهایی": item.final_price
                    })
                    
        status_box.success("✅ پردازش تمام اسناد با موفقیت کامل شد!")
        
        if invoices_summary_list:
            df_summary = pd.DataFrame(invoices_summary_list).sort_values(by="شماره فایل")
            df_items = pd.DataFrame(all_items_list).sort_values(by="شماره فایل")
            
            total_sum = int(df_summary["مبلغ کل"].sum())
            total_items_count = len(df_items)
            total_files_count = len(df_summary)
            
            st.markdown("<br>", unsafe_allow_html=True)
            c1, c2, c3 = st.columns(3)
            with c1:
                st.markdown(f"""
                <div class="metric-card">
                    <div class="metric-label">📄 مجموع فاکتورها</div>
                    <div class="metric-val">{total_files_count} عدد</div>
                </div>
                """, unsafe_allow_html=True)
            with c2:
                st.markdown(f"""
                <div class="metric-card">
                    <div class="metric-label">📦 مجموع کل اقلام استخراج‌شده</div>
                    <div class="metric-val">{total_items_count} ردیف</div>
                </div>
                """, unsafe_allow_html=True)
            with c3:
                st.markdown(f"""
                <div class="metric-card">
                    <div class="metric-label">💰 جمع مبالغ فاکتورها</div>
                    <div class="metric-val">{total_sum:,.0f} ریال</div>
                </div>
                """, unsafe_allow_html=True)
                
            st.markdown("<br>", unsafe_allow_html=True)
            
            output = BytesIO()
            with pd.ExcelWriter(output, engine='openpyxl') as writer:
                df_summary.to_excel(writer, sheet_name='خلاصه فاکتورها', index=False)
                df_items.to_excel(writer, sheet_name='ریز اقلام', index=False)
            output.seek(0)
            
            st.download_button(
                label="📥 دریافت فایل اکسل کامل (شامل هر دو شیت)",
                data=output,
                file_name="rahkar_invoices_extracted.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            )
            # ==========================================
            # ۵. ساخت و صدور خودکار فاکتور رسمی Word
            # ==========================================
            st.markdown("---")
            st.subheader("📄 صدور فاکتور رسمی Word")

            if not df_summary.empty:
                # لیست فاکتورهای موجود بر اساس شماره فاکتور یا نام فایل
                invoice_options = df_summary.apply(
                    lambda r: f"فاکتور: {r.get('شماره فاکتور', '---')} | فروشنده: {r.get('نام فروشنده', '---')} | فایل: {r.get('نام فایل', '')}", axis=1
                ).tolist()

                selected_inv = st.selectbox("فاکتور مورد نظر برای صدور فایل Word را انتخاب کنید:", invoice_options)
                selected_idx = invoice_options.index(selected_inv)
                selected_header = df_summary.iloc[selected_idx]

                # فیلتر کردن اقلام مربوط به همین فاکتور
                # (بر اساس شماره فاکتور یا نام فایل مشترک)
                if 'نام فایل' in df_items.columns and 'نام فایل' in selected_header:
                    matched_items = df_items[df_items['نام فایل'] == selected_header['نام فایل']]
                else:
                    matched_items = df_items

                items_for_docx = []
                for _, item in matched_items.iterrows():
                    qty = item.get('تعداد', 1)
                    price = item.get('قیمت واحد', 0)
                    total = item.get('قیمت کل', 0)

                    items_for_docx.append({
                        "desc": str(item.get('شرح کالا / خدمات', '-')),
                        "qty": qty if pd.notna(qty) else 1,
                        "price": f"{int(price):,}" if pd.notna(price) and isinstance(price, (int, float)) else str(price),
                        "total": f"{int(total):,}" if pd.notna(total) and isinstance(total, (int, float)) else str(total)
                    })

                tot_amt = selected_header.get('مبلغ کل', 0)
                grand_total_str = f"{int(tot_amt):,}" if pd.notna(tot_amt) and isinstance(tot_amt, (int, float)) else str(tot_amt)

                context = {
                    "seller_name": str(selected_header.get('نام فروشنده', 'نامشخص')),
                    "buyer_name": str(selected_header.get('نام خریدار', 'نامشخص')),
                    "invoice_id": str(selected_header.get('شماره فاکتور', '---')),
                    "date": str(selected_header.get('تاریخ', '---')),
                    "items": items_for_docx,
                    "grand_total": grand_total_str,
                    "notes": "این سند به صورت هوشمند از روی تصویر فاکتور بازتولید شده است."
                }

                try:
                    from docxtpl import DocxTemplate
                    doc = DocxTemplate("template_tahoma.docx")  # یا template.docx
                    doc.render(context)
                    
                    word_output = BytesIO()
                    doc.save(word_output)
                    word_data = word_output.getvalue()

                    st.download_button(
                        label=f"📥 دانلود فاکتور رسمی Word ({selected_header.get('شماره فاکتور', 'سند')})",
                        data=word_data,
                        file_name=f"Invoice_{selected_header.get('شماره فاکتور', 'rahkar')}.docx",
                        mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                        use_container_width=True
                    )
                except FileNotFoundError:
                    st.warning("فایل قالب (template_tahoma.docx یا template.docx) در ریشه پروژه پیدا نشد.")
                    st.warning("فایل template.docx در کنار برنامه پیدا نشد؛ لطفا قالب را در مسیر اصلی پروژه قرار دهید.")

            st.markdown("### 📋 خلاصه اسناد")
            st.dataframe(df_summary, use_container_width=True)
            
            st.markdown("### 📦 ریز اقلام و کالاها")
            st.dataframe(df_items, use_container_width=True)
