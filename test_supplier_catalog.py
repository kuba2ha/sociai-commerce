import tempfile,unittest
from pathlib import Path
import supplier_catalog as s
import discovery as d
from isolated_env import setUpModule, tearDownModule
class SupplierTests(unittest.TestCase):
    def test_public(self):
        rows=s.load(s.SAMPLE,public=True)
        self.assertEqual(len(rows),11)
        self.assertEqual({r['supplier'] for r in rows},{'ACI','Motopoint'})
        self.assertTrue(all(r['stock'] is None for r in rows))
    def test_integrated(self):
        self.assertTrue(any(x.get('supplier')=='ACI' for x in d.search('cassida fibre')['results']))
    def test_no_summer_as_winter(self):
        rows=s.load(s.SAMPLE,public=True)
        self.assertFalse(any(r['winter'] for r in rows if r['category']=='gloves'))
        self.assertTrue(any(r['winter'] for r in rows))
    def test_fitment(self):
        self.assertEqual(len(s.public_fitment('mt07',2020,'mount')),1)
        self.assertFalse(s.public_fitment('mt07',2025,'mount'))
        self.assertFalse(s.public_fitment('cb500f',2020,'mount'))
        self.assertFalse(s.public_fitment('mt07',2020,'brakes'))
        self.assertFalse(s.public_fitment('mt07',2020,'mount',1000))
    def test_invalid_price(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'supplier.csv'
            p.write_text('supplier,sku,name,brand,category,price_czk_vat\nACI,1,test,ABC,jacket,nan\n',encoding='utf-8')
            with self.assertRaises(ValueError):s.load(p)
    def test_private(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'supplier.csv'
            p.write_text('supplier,sku,name,brand,category,price_czk_vat\nACI,1,test,ABC,jacket,1200\n',encoding='utf-8')
            r=s.load(p)[0]
            self.assertEqual(r['source_kind'],'owner_upload')
            self.assertEqual(r['price'],1200)
