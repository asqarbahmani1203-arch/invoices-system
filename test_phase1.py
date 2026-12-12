import json, sqlite3, unittest, io
from openpyxl import load_workbook
import core as c
import pro as p


class PhaseOne(unittest.TestCase):
    def setUp(self):
        self.db = c.connect()
        self.addCleanup(self.db.close)
        with self.db:
            self.db.execute("INSERT INTO batches(name) VALUES ('الف'), ('ب')")
        self.photo = (c.ROOT / 'sample.png').read_bytes()
        self.d = dict(c.SAMPLE, source=p.SOURCES[0], status=p.STATES[0])
        self.i = c.save(self.db, 1, self.d, self.photo)

    def test_controls(self):
        self.assertEqual(p.check(self.d), [])
        self.assertTrue(any('ریال' in s for s in p.check(dict(self.d,total='2520000'))))
        self.assertTrue(p.check(dict(self.d,items=[dict(self.d['items'][0],amount='20')])))
        self.assertEqual(p.date('۱۴۰۴-۱-۲'),14040102)
        self.assertEqual(p.rial(self.d),2520000)

    def test_matches(self):
        self.assertIn(self.i,p.duplicate(self.db,self.d,self.photo))
        self.assertIn(self.i,p.duplicate(self.db,dict(self.d,number='00101',total='1')))
        self.assertIn(self.i,p.duplicate(self.db,dict(self.d,number='other',total='2520000',currency='ریال')))
        self.assertFalse(p.duplicate(self.db,self.d,record=self.i))

    def test_restore_versions(self):
        c.save(self.db,1,dict(self.d,status='ابطال‌شده'),record=self.i,version=1)
        with self.assertRaises(ValueError):
            c.save(self.db,1,self.d,record=self.i,version=1)
        backup=p.backup(self.db)
        c.save(self.db,2,self.d)
        p.restore(self.db,backup)
        self.assertEqual(p.backup(self.db),backup)
        self.assertEqual(json.loads(backup)['versions'][0][1],1)
        invalid=json.loads(backup)
        invalid['invoices'][0][1]=999
        with self.assertRaises(sqlite3.IntegrityError):
            p.restore(self.db,json.dumps(invalid))
        self.assertEqual(p.backup(self.db),backup)

    def test_export_selection(self):
        c.save(self.db,2,self.d)
        book=load_workbook(io.BytesIO(c.excel(c.rows(self.db,1))))
        self.assertEqual(book.active.max_row,2)
        self.assertEqual(book.active['P2'].value,self.d['status'])
        self.assertEqual(book['اقلام'].max_row,2)
