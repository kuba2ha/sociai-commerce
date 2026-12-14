import unittest
from unittest.mock import patch
import hybrid_preview as p
import discovery as d
import hybrid_policy as policy
from isolated_env import setUpModule, tearDownModule

class PreviewTests(unittest.TestCase):
    def baseline(self,q):
        return d.search(q,rows=p.public_rows())
    def test_default_off(self):
        with patch.dict("os.environ",{"SOCIAI_HYBRID_PREVIEW":"0"}):
            b=self.baseline("helma")
            self.assertIs(p.search("helma",b),b)
    def test_dataset_public_only(self):
        n,rows=p.dataset()
        self.assertTrue(n.startswith("sociai_preview_v1_"))
        self.assertEqual(len(rows),len({r["id"] for r in rows}))
        self.assertFalse(any(r["source_kind"]=="owner_upload" for r in rows))
    def test_preserve_exact_code(self):
        q="LS2 ff 902";b=self.baseline(q)
        with patch.dict("os.environ",{"SOCIAI_HYBRID_PREVIEW":"1","SOCIAI_TYPESENSE_KEY":"test"}),patch("hybrid_preview.rank",side_effect=AssertionError):
            r=p.search(q,b)
        self.assertEqual(r["results"],b["results"])
    def test_budget_and_source_restoration(self):
        q="hemla do 2";b=self.baseline(q)
        with patch.dict("os.environ",{"SOCIAI_HYBRID_PREVIEW":"1","SOCIAI_TYPESENSE_KEY":"test"}),patch("hybrid_preview.rank",side_effect=lambda n,q,a,k:list(reversed(a))[:3]):
            r=p.search(q,b)
        self.assertEqual({x["sku"] for x in r["results"]},{x["sku"] for x in b["results"]})
        self.assertTrue(all(x["price"]<=2000 for x in r["results"]))
        self.assertTrue(any(x.get("url") for x in r["results"]))
    def test_semantic_rain(self):
        q="chci jezdit v desti";b=self.baseline(q)
        with patch.dict("os.environ",{"SOCIAI_HYBRID_PREVIEW":"1","SOCIAI_TYPESENSE_KEY":"test"}),patch("hybrid_preview.rank",side_effect=lambda n,q,a,k:a):
            r=p.search(q,b)
        self.assertTrue(r["results"])
        self.assertTrue(all(policy.evidence(x,"rain") for x in r["results"]))
    def test_semantic_heat(self):
        q="hodne se potim v kombineze";b=self.baseline(q)
        with patch.dict("os.environ",{"SOCIAI_HYBRID_PREVIEW":"1","SOCIAI_TYPESENSE_KEY":"test"}),patch("hybrid_preview.rank",side_effect=lambda n,q,a,k:a[:5]):
            r=p.search(q,b)
        self.assertTrue(r["results"])
        self.assertTrue(all(x["category"]=="base" and policy.evidence(x,"heat") for x in r["results"]))
    def test_semantic_preserves_additional_words(self):
        n,rows=p.dataset()
        q="cerna bunda do desti"
        plan=policy.plan(q,rows)
        a=p.semantic_candidates(q,plan,rows)
        self.assertTrue(all("cerna" in d.norm(x["name"]+" "+x["description"]) for x in a))
    def test_unavailable_vector_keeps_evidence(self):
        q="hodne se potim v kombineze";b=self.baseline(q)
        with patch.dict("os.environ",{"SOCIAI_HYBRID_PREVIEW":"1","SOCIAI_TYPESENSE_KEY":"test"}),patch("hybrid_preview.rank",side_effect=OSError):
            r=p.search(q,b)
        self.assertEqual(r["engine"],"guarded_local_fallback")
        self.assertTrue(r["results"])
        self.assertTrue(all(policy.evidence(x,"heat") for x in r["results"]))
    def test_private_baseline_preserved(self):
        b=self.baseline("helma")
        b["results"]=[d.product("PRIVATE","Soukromy produkt","X","modular",kind="owner_upload")]
        with patch.dict("os.environ",{"SOCIAI_HYBRID_PREVIEW":"1","SOCIAI_TYPESENSE_KEY":"test"}),patch("hybrid_preview.rank",side_effect=AssertionError):
            r=p.search("helma",b)
        self.assertEqual(r["results"],b["results"])
    def test_ordinary_failure_fallback(self):
        q="helma do 2";b=self.baseline(q)
        with patch.dict("os.environ",{"SOCIAI_HYBRID_PREVIEW":"1","SOCIAI_TYPESENSE_KEY":"test"}),patch("hybrid_preview.rank",side_effect=OSError):
            r=p.search(q,b)
        self.assertEqual(r["results"],b["results"])
        self.assertEqual(r["engine"],"rules_fallback")

    def test_public_items_before_synthetic_even_if_omitted_by_vector(self):
        q="vyklopna helma";b=self.baseline(q)
        with patch.dict("os.environ",{"SOCIAI_HYBRID_PREVIEW":"1","SOCIAI_TYPESENSE_KEY":"test"}),patch("hybrid_preview.rank",side_effect=lambda n,q,a,k:[r for r in a if r["source_kind"]=="synthetic_demo"][:5]):
            r=p.search(q,b)
        self.assertEqual(r["results"][0]["source_kind"],"public_demo")

    def test_owner_reported_sweat_phrase(self):
        q="Pod kombinézou jsem úplně propocený";b=self.baseline(q)
        with patch.dict("os.environ",{"SOCIAI_HYBRID_PREVIEW":"1","SOCIAI_TYPESENSE_KEY":"test"}),patch("hybrid_preview.rank",side_effect=lambda n,q,a,k:[r for r in a if r["source_kind"]=="synthetic_demo"][:5]):
            r=p.search(q,b)
        self.assertTrue(r["results"])
        self.assertEqual(r["results"][0]["source_kind"],"public_demo")
        self.assertTrue(any(x["brand"]=="SIXS" for x in r["results"]))
        self.assertTrue(all(x["category"]=="base" and policy.evidence(x,"heat") for x in r["results"]))
    def test_owner_phrase_without_vector_services(self):
        q="Pod kombinézou jsem úplně propocený";b=self.baseline(q)
        with patch.dict("os.environ",{"SOCIAI_HYBRID_PREVIEW":"1","SOCIAI_TYPESENSE_KEY":"test"}),patch("hybrid_preview.rank",side_effect=OSError):
            r=p.search(q,b)
        self.assertTrue(any(x["brand"]=="SIXS" for x in r["results"]))
