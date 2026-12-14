import unittest,tempfile,uuid,base64,io,zipfile
from pathlib import Path
import app,commerce2 as v
from isolated_env import setUpModule, tearDownModule
class V2(unittest.TestCase):
 def setUp(self):
  self.t=tempfile.TemporaryDirectory();self.old=app.DB;app.DB=Path(self.t.name)/'db';app.init();self.s=str(uuid.uuid4())
 def tearDown(self):app.DB=self.old;self.t.cleanup()
 def chat(self,q):return v.chat(q,self.s)
 def test_context(self):
  a=self.chat('Výklopná helma do 8 000 Kč ECE 22.06 skladem');self.assertEqual([r['sku'] for r in a['results']],['DEMO-01']);b=self.chat('A velikost M');self.assertEqual(b['filters']['max_price'],8000);self.assertEqual(b['filters']['size'],'M');self.assertIn('konkrétní velikosti',b['message']);self.assertEqual(self.chat('Do 5 tisíc')['total'],0)
 def test_compare(self):
  self.chat('Výklopná helma do 8000 Kč');self.assertTrue(self.chat('Porovnej je')['compare']);self.assertEqual(self.chat('Porovnej je')['total'],4)
 def test_new_category(self):
  self.chat('Výklopná helma ECE 22.06');d=self.chat('Rukavice do 1500 Kč');self.assertEqual(d['filters']['homologation'],None);self.assertEqual(d['total'],1)
 def test_xml(self):
  xml=b'<SHOP><SHOPITEM><ITEM_ID>X</ITEM_ID><PRODUCTNAME>Test</PRODUCTNAME><PRICE_VAT>123</PRICE_VAT><STOCK>0</STOCK></SHOPITEM></SHOP>';self.assertEqual(v.import_file('x.xml',base64.b64encode(xml)),1)
  with app.conn() as c:self.assertEqual(c.execute("select price,stock from products where sku='X'").fetchone()[:],(123,0))
 def test_bad_xml(self):
  with self.assertRaises(ValueError):v.import_file('x.xml',base64.b64encode(b'<!DOCTYPE x><x/>'),True)
  self.assertEqual(app.stats()['products'],12)
 def test_csv_alias(self):
  self.assertEqual(v.import_file('x.csv',base64.b64encode('kod;nazev;cena;sklad\nX;A;100;0'.encode())),1)
 def test_xlsx(self):
  b=io.BytesIO()
  with zipfile.ZipFile(b,'w') as z:
   z.writestr('xl/workbook.xml','<workbook xmlns:r="r"><sheets><sheet r:id="r1"/></sheets></workbook>');z.writestr('xl/_rels/workbook.xml.rels','<Relationships><Relationship Id="r1" Target="worksheets/sheet1.xml"/></Relationships>');z.writestr('xl/worksheets/sheet1.xml','<worksheet><sheetData><row><c r="A1" t="inlineStr"><is><t>sku</t></is></c><c r="B1" t="inlineStr"><is><t>name</t></is></c><c r="C1" t="inlineStr"><is><t>price</t></is></c></row><row><c r="A2" t="inlineStr"><is><t>X</t></is></c><c r="B2" t="inlineStr"><is><t>Test</t></is></c><c r="C2"><v>150</v></c></row></sheetData></worksheet>')
  self.assertEqual(v.import_file('x.xlsx',base64.b64encode(b.getvalue())),1)
 def test_lab_no_events(self):
  self.assertTrue(all(x['passed'] for x in v.lab()));self.assertEqual(app.stats()['queries'],0)
 def test_isolation(self):
  self.chat('Výklopná helma');self.assertEqual(v.chat('Rukavice',str(uuid.uuid4()))['total'],1)
 def test_minprice(self):
  d=self.chat('Výklopná helma od 5000 do 8000 Kč');self.assertEqual(d['filters']['min_price'],5000);self.assertEqual(d['total'],2)
if __name__=='__main__':unittest.main()
