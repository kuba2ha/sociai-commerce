import unittest
from unittest.mock import patch
import discovery as d
import scale_audit as scale

class PreparedCatalogueTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows=scale.make_corpus(700)
        cls.prepared=d.PreparedCatalogue(cls.rows)
    def compare(self,q,**kwargs):
        a=d.search(q,rows=self.rows,**kwargs)
        b=d.search(q,prepared=self.prepared,**kwargs)
        a.pop("elapsed_ms")
        b.pop("elapsed_ms")
        self.assertEqual(a,b,q)
    def test_full_workload_parity(self):
        for _,case in scale.cases(self.rows):
            with self.subTest(q=case[1]):
                self.compare(case[1])
    def test_extra_filters(self):
        for q,kw in [
            ("helma",{"category":"modular","budget":4000,"stock":True}),
            ("bunda",{"sort":"price_asc"}),
            ("helma",{"sort":"price_desc","real_only":True}),
            ("ls2 ff90",{}),
            ("ls2 ff903",{}),
            ("helma bez plexi",{}),
            ("helma do 1 kg",{}),
            ("zimní bunda",{}),
            ("helma velikost M",{}),
            ("scorpion",{"real_only":True}),
            ("funkční prádlo",{}),
            ("Co si vzít na moto když je mi zima",{})]:
            with self.subTest(q=q,kw=kw):self.compare(q,**kw)
    def test_no_vocabulary_rebuild(self):
        with patch("discovery_spell.vocabulary",side_effect=AssertionError("unexpected rebuild")),patch("discovery.brand_constraints",side_effect=AssertionError("unexpected brand scan")):
            result=d.search("ls2 ff902",prepared=self.prepared)
            self.assertTrue(result["results"])
    def test_snapshot_isolated(self):
        rows=[dict(self.rows[0])]
        p=d.PreparedCatalogue(rows)
        rows[0]["price"]=1
        self.assertNotEqual(p.rows[0]["price"],1)
        with self.assertRaises(ValueError):d.search("helma",rows=rows,prepared=p)
