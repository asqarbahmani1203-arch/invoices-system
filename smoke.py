from streamlit.testing.v1 import AppTest

app = AppTest.from_file('app.py',default_timeout=25).run()
assert not app.exception, app.exception
for label in ['آزمایش با نمونه','تأیید و افزودن به دسته']:
    next(b for b in app.button if b.label==label).click().run()
    assert not app.exception, app.exception
assert app.success
