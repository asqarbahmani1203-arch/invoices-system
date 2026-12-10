import streamlit as st
import pandas as pd
from io import BytesIO
from PIL import Image
from pydantic import BaseModel, Field
from typing import List, Optional
from google import genai
from google.genai import types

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
    
    /* پس‌زمینه کلی و هماهنگی تاریک */
    .stApp {
        background: radial-gradient(circle at top right, #111827, #0b0f19 80%);
    }

    /* هدر اصلی هیرو */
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
        font-size: 2.3rem !important;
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

    /* کارت‌های شاخص‌های مالی (KPIs) */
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

    /* استایل دکمه اصلی */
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

    /* سایدبار شیک */
    section[data-testid="stSidebar"] {
        background: #090d16 !important;
        border-left: 1px solid rgba(255, 255, 255, 0.05);
    }
    
    /* آپلود باکس */
    section[data-testid="stFileUploaderDropzone"] {
        background: rgba(255, 255, 255, 0.02) !important;
        border: 2px dashed rgba(255, 255, 255, 0.15) !important;
        border-radius: 16px !important;
        padding: 1.5rem !important;
    }
    section[data-testid="stFileUploaderDropzone"]:hover {
        border-color: #6366f1 !important;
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

# خواندن امن کلید API از تنظیمات استریم‌لیت
GAPGPTMASKTOKENr9mt8skzemnX0X = st.secrets.get("GEMINI_API_KEY", "")

# -----------------------------
# سایدبار
# -----------------------------
with st.sidebar:
    st.markdown("### 🏢 راهکار فردا")
    st.caption("سیستم‌های هوش مصنوعی سازمانی")
    st.markdown("---")
    
    st.markdown("""
    **ویژگی‌های سامانه:**
    - ⚡ پردازش چندفایلی موازی
    - 🔍 استخراج ارقام با دقت بالا
    - 📊 تفکیک هوشمند مالیات و تخفیف
    - 📥 تولید خودکار شیت‌های اکسل
    """)
    st.markdown("---")
    st.success("🟢 موتور هوش مصنوعی: **gemini-3.6-flash**")
    st.caption("نسخه ۱.۱ ابری | طراحی شده برای مقیاس‌پذیری")

# -----------------------------
# هیرو سکشن لندینگ
# -----------------------------
st.markdown("""
<div class="hero-container">
    <div class="badge-saas">✨ پلتفرم نسل جدید تحلیل اسناد مالی</div>
    <div class="hero-title">سامانه هوشمند استخراج و تحلیل اقلام فاکتور</div>
    <div class="hero-subtitle">
        تصاویر فاکتورهای دستی، تایپی یا دیجیتال خود را آپلود کنید تا هوش مصنوعی اقلام، مقادیر، مالیات و مشخصات طرفین را استخراج کرده و به‌صورت یکپارچه در قالب اکسل به شما تحویل دهد.
    </div>
</div>
""", unsafe_allow_html=True)

# -----------------------------
# بخش آپلود فایل
# -----------------------------
uploaded_files = st.file_uploader(
    "تصاویر فاکتورها را بکشید و اینجا رها کنید (امکان انتخاب همزمان چند فایل)",
    type=["png", "jpg", "jpeg", "webp"],
    accept_multiple_files=True
)

if uploaded_files:
    st.markdown(f"<div style='margin-bottom: 1rem; color: #94a3b8;'>📁 اسناد آماده پردازش: <b style='color:#f8fafc;'>{len(uploaded_files)}</b> فایل</div>", unsafe_allow_html=True)
    
    if st.button("🚀 شروع پردازش و استخراج خودکار"):
        if not GAPGPTMASKTOKENr9mt8skzemnX1X:
            st.error("کلید ارتباطی با موتور هوش مصنوعی در سرور یافت نشد.")
            st.stop()
            
        client = genai.Client(GAPGPTMASKTOKENr9mt8skzemnX2X=GAPGPTMASKTOKENr9mt8skzemnX3X)
        
        invoices_summary_list = []
        all_items_list = []
        
        progress_bar = st.progress(0)
        status_box = st.empty()
        
        for idx, file in enumerate(uploaded_files):
            file_name = file.name
            status_box.info(f"⏳ در حال آنالیز سند ({idx + 1}/{len(uploaded_files)}): {file_name}")
            
            try:
                img = Image.open(file)
                prompt = (
                    "اطلاعات این فاکتور را به دقت استخراج کن. تمام اقلام، مقادیر، تخفیف، مالیات و مشخصات خریدار و فروشنده را پر کن."
                    "اگر مقداری در فاکتور وجود نداشت، برای متن‌ها خالی و برای اعداد 0 بگذار."
                )
                
                response = client.models.generate_content(
                    model='gemini-3.6-flash',
                    contents=[img, prompt],
                    config=types.GenerateContentConfig(
                        response_mime_type="application/json",
                        response_schema=InvoiceData,
                        temperature=0.1
                    ),
                )
                
                invoice_obj = InvoiceData.model_validate_json(response.text)
                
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
                    
            except Exception as e:
                st.error(f"خطا در پردازش فایل {file_name}: {str(e)}")
            
            progress_bar.progress((idx + 1) / len(uploaded_files))
            
        status_box.success("✅ پردازش تمام اسناد با موفقیت کامل شد!")
        
        if invoices_summary_list:
            df_summary = pd.DataFrame(invoices_summary_list)
            df_items = pd.DataFrame(all_items_list)
            
            # کارت‌های شاخص آماری (KPIs)
            total_sum = int(df_summary["مبلغ کل"].sum())
            total_items_count = len(df_items)
            total_files_count = len(df_summary)
            
            st.markdown("<br>", unsafe_allow_html=True)
            col1, col2, col3 = st.columns(3)
            with col1:
                st.markdown(f"""
                <div class="metric-card">
                    <div class="metric-label">📄 مجموع فاکتورها</div>
                    <div class="metric-val">{total_files_count} عدد</div>
                </div>
                """, unsafe_allow_html=True)
            with col2:
                st.markdown(f"""
                <div class="metric-card">
                    <div class="metric-label">📦 مجموع کل اقلام استخراج‌شده</div>
                    <div class="metric-val">{total_items_count} ردیف</div>
                </div>
                """, unsafe_allow_html=True)
            with col3:
                st.markdown(f"""
                <div class="metric-card">
                    <div class="metric-label">💰 جمع مبالغ فاکتورها</div>
                    <div class="metric-val">{total_sum:,.0f} ریال</div>
                </div>
                """, unsafe_allow_html=True)
                
            st.markdown("<br>", unsafe_allow_html=True)
            
            # دانلود اکسل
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
            
            # نمایش جداول داده
            st.markdown("### 📋 خلاصه اسناد")
            st.dataframe(df_summary, use_container_width=True)
            
            st.markdown("### 📦 ریز اقلام و کالاها")
            st.dataframe(df_items, use_container_width=True)
