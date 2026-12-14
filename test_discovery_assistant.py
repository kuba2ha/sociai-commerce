import unittest
import discovery_assistant as a
from isolated_env import setUpModule, tearDownModule

class AssistantTests(unittest.TestCase):
    def test_year_prompt(self):
        r=a.assist('příslušenství na mt 07')
        self.assertEqual(r['context']['pending'],'year')
        self.assertIn('2020',r['options'])
        self.assertFalse(r['results'])
    def test_followup_year(self):
        r=a.assist('MT-07')
        x=a.assist('2020',r['context'])
        self.assertEqual(x['context']['year'],2020)
        self.assertEqual(len(x['results']),7)
        self.assertTrue(all(y['fitment_kind'] in ('synthetic_demo','supplier_reference') and not y['cart_allowed'] for y in x['results']))
    def test_bike_context(self):
        r=a.assist('příslušenství na mt07 rok 2020')
        x=a.assist('brzdové destičky',r['context'])
        self.assertEqual(len(x['results']),2)
        self.assertTrue(all(y['category']=='brakes' for y in x['results']))
    def test_model_without_year(self):
        self.assertEqual(a.assist('brzdové destičky MT07')['context']['pending'],'year')
    def test_part_without_bike(self):
        self.assertEqual(a.assist('brzdové destičky')['context']['pending'],'model')
    def test_model_after_part(self):
        r=a.assist('brzdové destičky')
        x=a.assist('MT07 2020',r['context'])
        self.assertEqual(len(x['results']),2)
    def test_unknown_model(self):
        r=a.assist('MT07 2020')
        self.assertFalse(a.assist('brzdové destičky Kawasaki Z900',r['context'])['results'])
    def test_wrong_year(self):
        self.assertEqual([y['fitment_kind'] for y in a.assist('MT07 2018')['results']],['supplier_reference'])
    def test_year_change(self):
        x=a.assist('MT07 2021',a.assist('MT07 2020')['context'])
        self.assertEqual(x['context']['year'],2021)
        self.assertEqual(len(x['results']),3)
    def test_budget(self):
        x=a.assist('brzdové destičky MT07 2020 do 800 Kč')
        self.assertEqual(len(x['results']),1)
        self.assertEqual(x['results'][0]['price'],690)
    def test_size_helmet(self):
        r=a.assist('helma obvod hlavy 58 cm')
        self.assertTrue(r['sizing'])
        self.assertTrue(any(x.get('suggested_size')=='M' for x in r['results']))
        self.assertTrue(all(x['source_kind']=='synthetic_demo' for x in r['results'] if x.get('suggested_size')))
    def test_size_jacket(self):
        r=a.assist('zimní bunda hrudník 108 cm')
        self.assertTrue(any(x.get('suggested_size')=='L' for x in r['results']))
    def test_height_asks(self):
        r=a.assist('helma měřím 190 cm vážím 100 kg')
        self.assertIn('obvod hlavy',r['question'])
        self.assertEqual(r['context']['pending'],'measurement')
        x=a.assist('58 cm',r['context'])
        self.assertTrue(any(y.get('suggested_size')=='M' for y in x['results']))
    def test_measurement_not_persisted(self):
        x=a.assist('helma obvod hlavy 58 cm')
        self.assertNotIn('58',str(x['context']))
    def test_regular_search(self):
        r=a.assist('hemla do 2')
        self.assertGreater(r['total'],0)
        self.assertTrue(all(x['price']<=2000 for x in r['results']))
    def test_real_sizing_never_guessed(self):
        r=a.assist('helma obvod hlavy 58 cm')
        for x in r['results']:
            if x['source_kind']!='synthetic_demo':
                self.assertFalse(x['cart_allowed'])
                self.assertNotIn('suggested_size',x)
    def test_invalid_context(self):
        r=a.assist('helma',{'model':[],'part':{},'pending':[], 'year':'2020'})
        self.assertGreater(r['total'],0)

    def test_budget_survives_year_question(self):
        r=a.assist('brzdové destičky MT07 do 800 Kč')
        x=a.assist('2020',r['context'])
        self.assertEqual([y['price'] for y in x['results']],[690])
    def test_price_is_not_year(self):
        x=a.assist('brzdové destičky MT07 2020 do 2000 Kč')
        self.assertEqual(x['context']['year'],2020)
        self.assertEqual(len(x['results']),2)
    def test_unknown_code_with_context(self):
        r=a.assist('MT07 2020')
        x=a.assist('brzdové destičky Z 900 do 2000 Kč',r['context'])
        self.assertFalse(x['results'])
    def test_unlabelled_height_weight(self):
        r=a.assist('bunda 190 cm 100 kg')
        self.assertIn('obvod hrudníku',r['question'])

    def test_supplier_fitment_not_cart(self):
        x=a.assist('MT07 2020')
        rows=[r for r in x['results'] if r['fitment_kind']=='supplier_reference']
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]['sku'],'SUP-motopoint-140.7108N')
        self.assertFalse(rows[0]['cart_allowed'])

    def test_unsupported_model_clears_previous_vehicle(self):
        x=a.assist('Kawasaki Z900 2023',a.assist('MT07 2020')['context'])
        self.assertFalse(x['results'])
        self.assertFalse(x['vehicle_label'])
        self.assertEqual(x['context']['model'],'')
