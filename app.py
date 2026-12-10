import streamlit as st
import pandas as pd
import io
from PIL import Image
from google import genai
from pydantic import BaseModel, Field

# ==========================================
# 1. Pydantic Schemas (ساختار داده خروجی)
# ==========================================
class InvoiceItem(BaseModel):
    description: str = Field(description="شرح کالا")
    quantity: float = Field(description="تعداد")
    unit_price: float = Field(description="فی (ریال یا تومان)")
    discount: str = Field(description="تخفیف")
    final_price: float = Field(description="مبلغ کل (ریال یا تومان)")

class InvoiceHeader(BaseModel):
    seller_name: str = Field(description="نام فروشنده/ارائه دهنده")
    buyer_name: str = Field(description="نام خریدار")
    invoice_number: str = Field(description="شماره فاکتور")
    date: str = Field(description="تاریخ")
    phone: str = Field(description="شماره تماس")
    tax: str = Field(description="مالیات")
    total_amount: float = Field(description="مبلغ نهایی/کل مبلغ")

class InvoiceData(BaseModel):
    header: InvoiceHeader
    items: list[InvoiceItem]

# ==========================================
# 2. Streamlit UI Setup (تنظیمات ظاهر داشبورد)
# ==========================================
st.set_page_config(page_title="Rahkar Farda - Invoice OCR", layout="wide")

st.title("🧾 سیستم هوشمند استخراج اطلاعات فاکتور")
st.markdown("**راهکار فردا** - پردازش دسته‌ای فاکتورها با هوش مصنوعی")

# دریافت API Key از کاربر (برای امنیت و مدل SaaS)
 api_key = st.secrets.get("GEMINI_API_KEY", "")
st.sidebar.markdown("---")
st.sidebar.info("این سیستم از فرمت‌های JPG, JPEG, PNG و WEBP پشتیبانی می‌کند.")

# آپلودر فایل با قابلیت انتخاب چند فایل
uploaded_files = st.file_uploader(
    "فاکتورهای خود را آپلود کنید (می‌توانید چندین عکس را همزمان انتخاب کنید)",
    type=["png", "jpg", "jpeg", "webp"],
    accept_multiple_files=True
)

# ==========================================
# 3. Processing Logic (منطق پردازش)
# ==========================================
if st.button("🚀 پردازش فاکتورها", use_container_width=True):
    if not api_key:
        st.error("لطفاً ابتدا API Key خود را در منوی سمت چپ وارد کنید.")
    elif not uploaded_files:
        st.warning("لطفاً حداقل یک تصویر فاکتور آپلود کنید.")
    else:
        client = genai.Client(api_key=api_key)
        
        all_headers = []
        all_items = []
        
        # نوار پیشرفت
        progress_bar = st.progress(0)
        status_text = st.empty()
        
        for i, file in enumerate(uploaded_files):
            status_text.text(f"⏳ در حال پردازش: {file.name} ...")
            
            # خواندن تصویر با PIL
            image = Image.open(file)
            
            try:
                # ارسال درخواست به جمنای
                response = client.models.generate_content(
                    model='gemini-2.5-flash', # یا gemini-3.6-flash بسته به دسترسی شما
                    contents=[
                        image,
                        "Extract the invoice details exactly as defined in the schema. The text is in Persian. If a field is empty or not found, return 'ندارد' or 0."
                    ],
                    config={
                        "response_mime_type": "application/json",
                        "response_schema": InvoiceData,
                    },
                )
                
                # استخراج داده‌های ساختاریافته
                data = response.parsed
                
                # ذخیره هدر فاکتور
                header_dict = data.header.model_dump()
                header_dict["نام فایل"] = file.name # اضافه کردن نام فایل برای رهگیری
                all_headers.append(header_dict)
                
                # ذخیره اقلام فاکتور
                for item in data.items:
                    item_dict = item.model_dump()
                    item_dict["شماره فاکتور مرجع"] = data.header.invoice_number
                    item_dict["نام فایل"] = file.name
                    all_items.append(item_dict)
                    
            except Exception as e:
                st.error(f"❌ خطا در پردازش فایل {file.name}: {e}")
            
            # آپدیت نوار پیشرفت
            progress_bar.progress((i + 1) / len(uploaded_files))
            
        status_text.success("✅ پردازش تمامی فاکتورها با موفقیت به پایان رسید!")
        
        # ==========================================
        # 4. Display & Export (نمایش و خروجی اکسل)
        # ==========================================
        if all_headers:
            df_headers = pd.DataFrame(all_headers)
            df_items = pd.DataFrame(all_items)
            
            st.subheader("📊 اطلاعات کلی فاکتورها")
            st.dataframe(df_headers, use_container_width=True)
            
            st.subheader("🛒 اقلام استخراج شده")
            st.dataframe(df_items, use_container_width=True)
            
            # ساخت فایل اکسل در حافظه (بدون نیاز به ذخیره روی هارد)
            output = io.BytesIO()
            with pd.ExcelWriter(output, engine='openpyxl') as writer:
                df_headers.to_excel(writer, sheet_name='اطلاعات کلی', index=False)
                df_items.to_excel(writer, sheet_name='اقلام فاکتورها', index=False)
            excel_data = output.getvalue()
            
            st.download_button(
                label="📥 دانلود فایل اکسل تجمیعی",
                data=excel_data,
                file_name="RahkarFarda_Invoices.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                use_container_width=True
            )
