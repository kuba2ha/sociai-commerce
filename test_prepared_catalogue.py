import unittest
from unittest.mock import patch
import discovery as d
import scale_audit as scale
from isolated_env import setUpModule, tearDownModule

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

    def test_inverted_candidates_preserve_all_normal_matches(self):
        for words in [[],["scorp"],["902"],["ff902"],["ff909"],["zx100000"],["zatepl"],["synteticka"],["ls2","scope"],["2020"],["nonexistent"]]:
            with self.subTest(words=words):
                expected={i for i,r in enumerate(self.prepared.rows) if d.score(r,words) is not None}
                self.assertEqual(set(self.prepared.normal_candidates(set(),set(),words)),expected)
    def test_indexed_model_suggestions_match_reference(self):
        for q in ["ls2 ff90","ls2 ff 90","ls2 fx902","ls2 ff909","scorpion exo932","velmor zx999999","zx999998"]:
            with self.subTest(q=q):
                self.assertEqual(d.model_suggestions(q,self.rows),d.model_suggestions(q,self.prepared.rows,self.prepared))
    def test_prefix_retrieval_is_selective(self):
        ids=self.prepared.normal_candidates(set(),set(),["scorp","exo"])
        self.assertTrue(ids)
        self.assertLess(len(ids),len(self.rows))
        self.assertFalse(self.prepared.normal_candidates(set(),set(),["zx999999"]))

    def test_broad_price_fast_path_exact_count_and_order(self):
        for q,kw in [
            ("helma",{}),("helma do 9000 Kč",{}),
            ("helma pod 3500 Kč",{}),("helma pod 3500 Kč",{"budget":3000}),
            ("helma pod 3500 Kč",{"budget":3500}),
            ("helma do 100 Kč",{}),("helma",{"category":"modular"}),
            ("helma",{"budget":0}),("helma",{"stock":True}),
            ("helma",{"sort":"price_desc"}),("zimní bunda",{}),
            ("helma velikost M",{}),("helma",{"real_only":True})]:
            with self.subTest(q=q,kw=kw):self.compare(q,**kw)
    def test_broad_price_boundaries_unknown_price_and_source_order(self):
        rows=[d.product("x"+str(i),"Helma","Test","modular",p,kind=k)
              for i,(p,k) in enumerate([(None,"public_demo"),(0,"synthetic_demo"),(100,"public_demo"),(100,"owner_upload"),(100,"synthetic_demo"),(101,"public_demo")])]
        snapshot=d.PreparedCatalogue(rows)
        for q in ["helma","helma do 100 Kč","helma pod 100 Kč"]:
            a=d.search(q,rows=rows);b=d.search(q,prepared=snapshot)
            self.assertEqual({k:v for k,v in a.items() if k!="elapsed_ms"},{k:v for k,v in b.items() if k!="elapsed_ms"},q)
    def test_missing_model_skips_contextual_scan(self):
        with patch("discovery.contextual_name_score",side_effect=AssertionError("impossible numeric match")):
            r=d.search("velmor zx999999",prepared=self.prepared)
            self.assertFalse(r["results"])
        self.assertFalse(self.prepared.contextual_candidates({"velmor"},set(),["zx999999"]))
        self.assertTrue(self.prepared.contextual_candidates({"ls2"},set(),["ff902","socp"]))
