import os, json
import streamlit as st
import core as c
from providers import SERVICES, LOCAL, target, valid, AIError


def controls(root):
    cfg = {}
    if root:
        path = root / "ai.json"
        if path.exists():
            cfg = json.loads(path.read_text(encoding="utf8"))
    else:
        try:
            cfg = dict(st.secrets)
        except FileNotFoundError:
            pass

    def setting(k, default=""):
        return str(cfg.get(k, os.getenv(k, default))).strip()

    names = [n for n in SERVICES if root or n not in LOCAL]
    default = setting("INVOICE_PROVIDER", "OpenAI")
    with st.sidebar.expander("تنظیمات هوش مصنوعی", expanded=True):
        name = st.selectbox(
            "ارائه‌دهنده", names, index=names.index(default) if default in names else 0
        )
        prefix = name.upper()
        url, initial = SERVICES[name]
        if name == "Custom":
            url = setting("CUSTOM_ENDPOINT")
        if name == "OpenAI":
            initial = setting("INVOICE_MODEL", initial)
        models = [
            x.strip()
            for x in setting(prefix + "_MODEL", initial).split(",")
            if x.strip()
        ]
        if root:
            model = st.text_input(
                "شناسه مدل تصویری",
                value=models[0] if models else "",
                key="model_" + name,
            ).strip()
            key = ""
            if os.name == "nt":
                import win32cred, pywintypes

                try:
                    key = win32cred.CredRead(target(name, url), 1)[
                        "CredentialBlob"
                    ].decode("utf-16-le")
                except pywintypes.error:
                    pass
            if st.button("ذخیره انتخاب و مدل پیش‌فرض", disabled=not model):
                cfg.update(INVOICE_PROVIDER=name, **{prefix + "_MODEL": model})
                path.write_text(json.dumps(cfg), encoding="utf8")
                st.success("ذخیره شد.")
            st.caption("مدیریت کلیدها و نشانی سفارشی: Configure.cmd")
        else:
            model = st.selectbox("مدل تصویری", models or [""], key="model_" + name)
            key = setting(prefix + "_API_KEY")
        ready = bool(
            model and (key or name in LOCAL) and (name != "Custom" or valid(url))
        )
        if name in LOCAL:
            st.warning(
                "از مدل نصب‌شده محلی استفاده کنید؛ مدل ابری یا سرور واسط ممکن است تصویر را خارج از دستگاه بفرستد."
            )
        if not ready:
            st.info("تنظیمات کامل نیست. ورود دستی همچنان فعال است.")
        if url:
            st.text(url)
        st.caption(
            "آزمون، تصویر نمونه ساختگی را ارسال می‌کند و ممکن است هزینه داشته باشد."
        )
        if st.button("آزمون اتصال و خواندن نمونه فارسی", disabled=not ready):
            try:
                d = c.extract(
                    c.normalize((c.ROOT / "sample.png").read_bytes()),
                    key,
                    model,
                    name,
                    url,
                )
                st.success("پاسخ ساختاریافته دریافت شد. اعداد را مقایسه کنید.")
                for k in ("number", "seller", "total"):
                    st.text(f"{c.LABEL[k]}: {d[k]} | نمونه: {c.SAMPLE[k]}")
            except AIError as exc:
                st.error(str(exc))
    return name, key, model, url, ready
