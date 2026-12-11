import streamlit as st
import pandas as pd
import google.generativeai as genai
import json
import io
from PIL import Image
from pydantic import BaseModel
from typing import List

# ==========================================
# ۱. تنظیمات صفحه و طرح‌واره‌های داده (Pydantic)
# ==========================================
st.set_page_config(page_title="سیستم جامع مدیریت فاکتور", layout="wide")

class InvoiceItem(BaseModel):
    description: str
    quantity: float
    unit_price: float
    discount: float
    final_price: float

class InvoiceHeader(BaseModel):
    seller_name: str
    buyer_name: str
    invoice_number: str
    date: str
    phone: str
    tax: float
    total_amount: float

class InvoiceData(BaseModel):
    header: InvoiceHeader
    items: List[InvoiceItem]

# ==========================================
# ۲. رابط کاربری اصلی و تب‌بندی
# ==========================================
st.title("سیستم جامع هوشمند مدیریت فاکتور 🧾")

# دریافت کلید API از تنظیمات Streamlit (یا منوی سایدبار)
api_key = st.secrets.get("GEMINI_API_KEY", "")
if not api_key:
    api_key = st.sidebar.text_input("🔑 کلید دسترسی Google Gemini API را وارد کنید:", type="password")

if api_key:
    genai.configure(api_key=api_key)

# ایجاد دو تب مجزا برای دو کارکرد متفاوت
tab1, tab2 = st.tabs(["📥 ۱. استخراج اطلاعات از عکس فاکتور (AI)", "✍️ ۲. صدور فاکتور فروش (Word)"])

# ==========================================
# تب اول: استخراج از عکس فاکتور (OCR هوشمند)
# ==========================================
with tab1:
    st.header("استخراج اطلاعات از تصویر فاکتورها")
    st.info("در این بخش می‌توانید عکس فاکتورهای خرید/فروش را آپلود کنید تا هوش مصنوعی اطلاعات آن‌ها را خوانده و در قالب اکسل به شما تحویل دهد.")
    
    uploaded_files = st.file_uploader(
        "تصاویر فاکتور خود را انتخاب کنید (فرمت‌های jpg, png, webp):",
        type=["png", "jpg", "jpeg", "webp"],
        accept_multiple_files=True
    )

    if uploaded_files:
        if st.button("🚀 شروع استخراج داده‌ها", type="primary"):
            if not api_key:
                st.error("لطفاً ابتدا کلید API را وارد کنید.")
            else:
                progress_bar = st.progress(0)
                client = genai.Client(api_key=api_key)
                
                all_headers = []
                all_items = []

                for i, file in enumerate(uploaded_files):
                    try:
                        image = Image.open(file)
                        
                        prompt = """
                        تو یک دستیار حسابداری دقیق هستی. تصویر فاکتور پیوست شده را به دقت بررسی کن.
                        اطلاعات سربرگ و تک تک اقلام فاکتور را استخراج کن.
                        اعداد را به صورت عدد انگلیسی وارد کن.
                        اگر مقداری در فاکتور وجود نداشت، برای فیلدهای متنی کلمه 'ندارد' و برای فیلدهای عددی عدد 0 را وارد کن.
                        """
                        
                        response = client.models.generate_content(
                            model='gemini-2.5-flash',
                            contents=[prompt, image],
                            config=genai.types.GenerateContentConfig(
                                response_mime_type="application/json",
                                response_schema=InvoiceData,
                                temperature=0.1
                            ),
                        )
                        
                        invoice_data = json.loads(response.text)
                        
                        # پردازش هدر
                        header_dict = invoice_data["header"]
                        header_dict["نام فایل"] = file.name
                        all_headers.append(header_dict)
                        
                        # پردازش اقلام
                        invoice_number = header_dict.get("invoice_number", "نامشخص")
                        for item in invoice_data["items"]:
                            item_dict = item
                            item_dict["شماره فاکتور مرجع"] = invoice_number
                            item_dict["نام فایل"] = file.name
                            all_items.append(item_dict)
                            
                    except Exception as e:
                        st.error(f"خطا در پردازش فایل {file.name}: {e}")
                    
                    progress_bar.progress((i + 1) / len(uploaded_files))

                st.success("✅ استخراج اطلاعات با موفقیت انجام شد!")

                # نمایش و تولید خروجی اکسل
                if all_headers and all_items:
                    df_headers = pd.DataFrame(all_headers)
                    df_items = pd.DataFrame(all_items)
                    
                    # ترجمه نام ستون‌ها برای نمایش بهتر
                    df_headers.rename(columns={
                        "seller_name": "نام فروشنده", "buyer_name": "نام خریدار",
                        "invoice_number": "شماره فاکتور", "date": "تاریخ",
                        "phone": "شماره تماس", "tax": "مالیات", "total_amount": "مبلغ کل"
                    }, inplace=True)
                    
                    df_items.rename(columns={
                        "description": "شرح کالا / خدمات", "quantity": "تعداد",
                        "unit_price": "قیمت واحد", "discount": "تخفیف", "final_price": "قیمت کل"
                    }, inplace=True)

                    excel_buffer = io.BytesIO()
                    with pd.ExcelWriter(excel_buffer, engine='openpyxl') as writer:
                        df_headers.to_excel(writer, sheet_name='اطلاعات کلی', index=False)
                        df_items.to_excel(writer, sheet_name='اقلام فاکتورها', index=False)
                    
                    st.download_button(
                        label="📥 دانلود گزارش اکسل (Excel)",
                        data=excel_buffer.getvalue(),
                        file_name="Extracted_Invoices.xlsx",
                        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        use_container_width=True
                    )

# ==========================================
# تب دوم: صدور فاکتور فروش و تولید Word
# ==========================================
with tab2:
    st.header("صدور فاکتور رسمی جدید")
    st.info("اطلاعات مشتری و کالاها را در فرم زیر وارد کنید تا فایل Word فاکتور به صورت خودکار برای شما ساخته شود.")
    
    col1, col2, col3, col4 = st.columns(4)
    with col1:
        gen_seller = st.text_input("🏢 نام فروشنده / شرکت شما", value="شرکت راهکار فردا")
    with col2:
        gen_buyer = st.text_input("👤 نام خریدار / مشتری", placeholder="مثلا: علی احمدی")
    with col3:
        gen_invoice_id = st.text_input("🔢 شماره فاکتور", value="1001")
    with col4:
        gen_date = st.text_input("📅 تاریخ", placeholder="1403/09/20")

    st.markdown("#### 🛒 لیست اقلام فاکتور")
    # ایجاد یک جدول قابل ویرایش برای کاربر
    default_items = pd.DataFrame([
        {"شرح کالا": "", "تعداد": 1, "قیمت واحد (تومان)": 0}
    ])
    
    edited_df = st.data_editor(
        default_items, 
        num_rows="dynamic", 
        use_container_width=True,
        hide_index=True
    )

    if st.button("📄 تولید و دانلود فایل Word فاکتور", type="primary"):
        # فیلتر کردن ردیف‌های خالی
        valid_items = edited_df[edited_df["شرح کالا"].str.strip() != ""]
        
        if valid_items.empty:
            st.warning("لطفاً حداقل یک کالا در جدول وارد کنید.")
        else:
            items_for_docx = []
            grand_total = 0
            
            for _, row in valid_items.iterrows():
                desc = row["شرح کالا"]
                qty = float(row["تعداد"]) if pd.notna(row["تعداد"]) else 1
                price = float(row["قیمت واحد (تومان)"]) if pd.notna(row["قیمت واحد (تومان)"]) else 0
                total_row = qty * price
                grand_total += total_row
                
                items_for_docx.append({
                    "desc": str(desc),
                    "qty": f"{qty:g}",
                    "price": f"{int(price):,}",
                    "total": f"{int(total_row):,}"
                })
            
            context = {
                "seller_name": gen_seller,
                "buyer_name": gen_buyer,
                "invoice_id": gen_invoice_id,
                "date": gen_date,
                "items": items_for_docx,
                "grand_total": f"{int(grand_total):,}",
                "notes": "صادر شده توسط سامانه راهکار فردا"
            }
            
            try:
                from docxtpl import DocxTemplate
                # خواندن قالب
                doc = DocxTemplate("template_tahoma.docx")
                doc.render(context)
                
                word_output = io.BytesIO()
                doc.save(word_output)
                
                st.success("✅ فاکتور با موفقیت ایجاد شد!")
                st.download_button(
                    label=f"📥 دانلود فاکتور {gen_invoice_id} (Word)",
                    data=word_output.getvalue(),
                    file_name=f"Invoice_{gen_invoice_id}.docx",
                    mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                    use_container_width=True
                )
            except ImportError:
                st.error("کتابخانه docxtpl نصب نیست. لطفاً آن را به requirements.txt اضافه کنید.")
            except FileNotFoundError:
                st.error("فایل قالب (template_tahoma.docx) در کنار برنامه پیدا نشد! لطفاً آن را آپلود کنید.")
