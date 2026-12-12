import unittest, io, tempfile
from pathlib import Path
from unittest.mock import patch
from openpyxl import load_workbook
import core as c


class PersianTests(unittest.TestCase):
    def test_ledger(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "test.sqlite"
            db = c.connect(path)
            with db:
                db.execute("INSERT INTO batches(name) VALUES (?)", ("آزمون",))
            i = c.save(db, 1, c.SAMPLE)
            db.close()
            db = c.connect(path)
            c.save(
                db, 1, dict(c.SAMPLE, phone="۰۹۱۲", buyer="آزمایش"), record=i, version=1
            )
            c.save(db, 1, c.SAMPLE)
            r = c.rows(db)
            db.close()
            self.assertEqual(len(r), 2)
            wb = load_workbook(io.BytesIO(c.excel(r)))
            self.assertTrue(wb.active.sheet_view.rightToLeft)
            self.assertEqual(wb.active["H3"].value, "۰۹۱۲")
            self.assertEqual(wb.active["M2"].value, 252000)
            self.assertEqual(wb["اقلام"]["B2"].value, "چراغ مطالعه")

    def test_word(self):
        out, missing = c.word(c.SAMPLE, c.template())
        self.assertFalse(missing)
        doc = c.Document(io.BytesIO(out))
        self.assertIn("w:bidi", doc._element.xml)
        self.assertIn("چراغ مطالعه", doc.paragraphs[-1].text)

    def test_image(self):
        raw = (c.ROOT / "blank.png").read_bytes()
        w, h = c.image(raw).size
        layout = [
            dict(field=k, x=w * 7 // 10, y=(n + 2) * h // 16, px=h // 55)
            for n, k in enumerate(c.FIELDS + ["items"])
        ]
        for mode in (True, False):
            if mode and not c.ImageFont.core.HAVE_RAQM:
                continue
            with patch("PIL.features.check", return_value=mode):
                self.assertEqual(c.image(c.overlay(c.SAMPLE, raw, layout)).size, (w, h))
