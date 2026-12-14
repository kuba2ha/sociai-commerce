import unittest
import app
import motovsem_demo as demo
from isolated_env import setUpModule, tearDownModule

class MotoVsemDemoTests(unittest.TestCase):
    def ids(self,q):
        return [r['sku'] for r in demo.search(q)['results']]
    def test_sample(self):
        rows=demo.products()
        self.assertEqual(len(rows),9)
        self.assertEqual(len({r['sku'] for r in rows}),9)
        self.assertTrue(all(r['stock'] is None for r in rows))
    def test_budget(self):
        self.assertEqual(self.ids('Výklopná helma do 5000 Kč'),['MV-1169099','MV-1256711'])
    def test_budget_cert(self):
        self.assertEqual(self.ids('Helma do 8000 Kč ECE 22.06'),['MV-1095840','MV-1159681','MV-1169099','MV-1256711','MV-1278979'])
    def test_brand(self):
        self.assertEqual(self.ids('Schuberth'),['MV-1002442','MV-1093915'])
    def test_carbon(self):
        self.assertEqual(self.ids('Karbonová helma'),['MV-1197194'])
    def test_no_false_stock(self):
        self.assertEqual(self.ids('Helma skladem'),[])
    def test_no_false_budget(self):
        self.assertEqual(self.ids('Helma do 1000 Kč'),[])
    def test_isolated_no_database(self):
        from unittest.mock import patch
        with patch.object(app,'conn',side_effect=AssertionError('Must not touch main DB')):
            self.assertEqual(len(self.ids('Výklopná helma')),7)
    def test_short_budget(self):
        self.assertEqual(self.ids('helma do 2'),['MV-1095840','MV-1159681'])
    def test_explicit_czk(self):
        self.assertEqual(self.ids('helma do 2 Kč'),[])
    def test_short_budget_modular(self):
        self.assertEqual(self.ids('výklopná helma do 2'),[])
    def test_weight_is_not_price(self):
        self.assertEqual(self.ids('helma pod 1500 gramů'),['MV-1095840'])
