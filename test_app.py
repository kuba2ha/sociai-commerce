import tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import app
from isolated_env import setUpModule, tearDownModule
class TestCommerce(unittest.TestCase):
 def setUp(self):
  self.t=tempfile.TemporaryDirectory(); self.old=app.DB; app.DB=Path(self.t.name)/'test.sqlite3'; app.init()
 def tearDown(self): app.DB=self.old; self.t.cleanup()
 def ids(self,q): return [r['sku'] for r in app.search(q)['results']]
 def test_filters(self): self.assertEqual(self.ids('Výklopná helma do 8 000 Kč ECE 22.06 skladem'),['DEMO-01'])
 def test_no_stock_requirement(self): self.assertEqual(self.ids('Výklopná helma do 8000 Kč ECE 22.06'),['DEMO-01','DEMO-05'])
 def test_no_match(self): self.assertEqual(self.ids('Výklopná helma do 500 Kč'),[])
 def test_size(self): self.assertEqual(self.ids('Integrální helma velikost M'),['DEMO-04'])
 def test_unknown_text(self): self.assertEqual(self.ids('helma neexistujiciznacka'),[])
 def test_import_atomic(self):
  with self.assertRaises(ValueError): app.import_rows('sku,name,price\nA,Test,100\nB,Invalid,-5',replace=True)
  self.assertEqual(app.stats()['products'],12)
 def test_feedback_schema(self): self.assertEqual(app.stats()['feedback'],0)
 def test_ollama_invalid_ids(self):
  import io,json
  class Fake(io.BytesIO): pass
  with patch('app.urllib.request.urlopen',return_value=Fake(json.dumps({'message':{'content':json.dumps({'ids':['NONEXISTENT','DEMO-01']})}}).encode())):
   data=app.search('Výklopná helma do 8000 Kč ECE 22.06','mock'); self.assertEqual([x['sku'] for x in data['results']],['DEMO-01','DEMO-05'])
if __name__=='__main__': unittest.main()
