import os,unittest
from unittest.mock import patch
import motovsem_demo as demo
import ai_search as ai
from isolated_env import setUpModule, tearDownModule
class SemanticPilot(unittest.TestCase):
    def setUp(self):self.rows=demo.products()
    def test_budget_thousands(self):
        rows,f=ai.shortlist('helma do 5 tisíc ECE 22.06',self.rows)
        self.assertEqual(f['max_price'],5000)
        self.assertEqual({r['sku'] for r in rows},{'MV-1095840','MV-1159681','MV-1169099','MV-1256711'})
    def test_stock_unknown(self):
        self.assertEqual(ai.shortlist('helma skladem',self.rows)[0],[])
    def test_strict_budget(self):
        rows,f=ai.shortlist('helma pod 4499 Kč',self.rows)
        self.assertEqual([r['sku'] for r in rows],['MV-1169099','MV-1159681','MV-1095840'])
    def test_brand(self):
        rows,f=ai.shortlist('Schuberth helma',self.rows)
        self.assertEqual({r['brand'] for r in rows},{'Schuberth'})
    def test_model_cannot_add_items(self):
        with patch.object(ai,'configured',return_value=True),patch.object(ai,'select_remote',return_value=['MV-1002442','MV-1169099','UNKNOWN']):
            d=demo.search('helma do 5000 Kč','openai')
        self.assertEqual([r['sku'] for r in d['results']],['MV-1169099'])
    def test_model_can_abstain(self):
        with patch.object(ai,'configured',return_value=True),patch.object(ai,'select_remote',return_value=[]):
            self.assertEqual(demo.search('nejtišší helma','openai')['total'],0)
    def test_missing_key(self):
        with patch.dict(os.environ,{'OPENAI_API_KEY':''}):
            self.assertIn('klíč',demo.search('helma do 5000 Kč','openai')['mode'])
    def test_remote_failure(self):
        with patch.object(ai,'configured',return_value=True),patch.object(ai,'select_remote',side_effect=TimeoutError):
            self.assertIn('nedostupné',demo.search('helma do 5000 Kč','openai')['mode'])
    def test_fallback_cannot_bypass_hard_budget(self):
        with patch.object(ai,'configured',return_value=False):
            d=ai.search('helma do 5000 Kč',self.rows,lambda:{'results':self.rows})
        self.assertEqual({r['sku'] for r in d['results']},{'MV-1095840','MV-1159681','MV-1169099','MV-1256711'})
