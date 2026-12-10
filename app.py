import streamlit as st
import pandas as pd
from io import BytesIO
from PIL import Image
from pydantic import BaseModel, Field
from typing import List, Optional
from google import genai
from google.genai import types

# Page Configuration
st.set_page_config(
    page_title="سامانه استخراج فاکتور راهکار فردا",
    page_icon="🧾",
    layout="wide"
)

# Pydantic Schemas for Structured Output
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

# Sidebar Configuration
st.sidebar.title("تنظیمات")

# Check secrets first, fallback to sidebar input
default_api_key = ""
try:
    default_api_key = st.secrets.get("GEMINI_API_KEY", "")
except Exception:
    default_api_key = ""

api_key = st.sidebar.text_input(
    "Google Gemini API Key",
    value=default_api_key,
    type="password",
    help="کلید اختصاصی خود را وارد کنید یا در Secrets تنظیم نمایید."
)

st.sidebar.markdown("---")
st.sidebar.info("توسعه‌داده شده توسط **راهکار فردا**")

# Main Page UI
st.title("🧾 سامانه هوشمند استخراج اقلام فاکتور")
st.markdown("تصاویر فاکتورهای خود را بارگذاری کنید تا اقلام و اطلاعات مالی آن‌ها به‌صورت خودکار استخراج و در قالب اکسل تحویل داده شوند.")

uploaded_files = st.file_uploader(
    "بارگذاری تصاویر فاکتور (امکان انتخاب همزمان چند فایل)",
    type=["png", "jpg", "jpeg", "webp"],
    accept_multiple_files=True
)

if uploaded_files:
    st.write(f"📁 تعداد فایل‌های انتخاب‌شده: **{len(uploaded_files)}**")
    
    if st.button("🚀 پردازش و استخراج داده‌ها", type="primary"):
        if not api_key:
            st.error("لطفاً کلید API جمینای را وارد کنید.")
            st.stop()
            
        client = genai.Client(api_key=api_key)
        
        invoices_summary_list = []
        all_items_list = []
        
        progress_bar = st.progress(0)
        status_text = st.empty()
        
        for idx, file in enumerate(uploaded_files):
            file_name = file.name
            status_text.text(f"در حال پردازش فایل ({idx + 1}/{len(uploaded_files)}): {file_name}...")
            
            try:
                img = Image.open(file)
                
                prompt = (
                    "اطلاعات این فاکتور را به دقت استخراج کن. تمام اقلام، مقادیر، تخفیف، مالیات و مشخصات خریدار و فروشنده را پر کن."
                    "اگر مقداری در فاکتور وجود نداشت، برای متن‌ها خالی و برای اعداد 0 بگذار."
                )
                
                response = client.models.generate_content(
                    model='gemini-2.5-flash',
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
            
        status_text.text("✅ پردازش تمام فایل‌ها با موفقیت به پایان رسید!")
        
        if invoices_summary_list:
            df_summary = pd.DataFrame(invoices_summary_list)
            df_items = pd.DataFrame(all_items_list)
            
            st.subheader("📋 خلاصه فاکتورها")
            st.dataframe(df_summary, use_container_width=True)
            
            st.subheader("📦 جزئیات تمام اقلام استخراج‌شده")
            st.dataframe(df_items, use_container_width=True)
            
            # Export to multi-sheet Excel
            output = BytesIO()
            with pd.ExcelWriter(output, engine='openpyxl') as writer:
                df_summary.to_excel(writer, sheet_name='خلاصه فاکتورها', index=False)
                df_items.to_excel(writer, sheet_name='ریز اقلام', index=False)
                
            output.seek(0)
            
            st.download_button(
                label="📥 دانلود خروجی اکسل کامل (دو شیت)",
                data=output,
                file_name="invoices_extracted.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            )
