import tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import semantic_suggestions as s
import discovery as d
import discovery_assistant as assistant
import local_advisor as advisor
import smart_search as smart
from isolated_env import setUpModule, tearDownModule

class SemanticSuggestionTests(unittest.TestCase):
    def setUp(self):
        self.rows=advisor.public_rows()
        self.flags={"SOCIAI_SMART_ROUTING":"1","SOCIAI_HYBRID_PREVIEW":"1","SOCIAI_AI_ADVISOR":"1","SOCIAI_SEMANTIC_SUGGESTIONS":"1"}
    def test_only_choices_never_products(self):
        q="Na motorce je mi kosa, poraďte výbavu"
        b=d.search(q,rows=self.rows)
        with patch.dict("os.environ",self.flags),patch("semantic_suggestions.predict",return_value=("cold",.75,.09,"rain")) as model,patch("local_advisor.enhance") as old:
            first=smart.resolve(q,b)
            self.assertTrue(first["ai_available"])
            model.assert_not_called()
            second=smart.resolve(q,b,use_ai=True)
            self.assertEqual(second["results"],b["results"])
            self.assertEqual(second["suggestions"],[s.CHOICES["cold"]])
            self.assertFalse(second["ai_available"])
            self.assertIn("nepřenáší",second["advice"])
            old.assert_not_called()
    def test_choices_and_ambiguity(self):
        self.assertEqual(s.choices(("heat",.72,.02,"cold")),[s.CHOICES["heat"],s.CHOICES["cold"]])
        self.assertEqual(s.choices(("other",.9,.2,"cold")),[])
        self.assertEqual(s.choices(("cold",.60,.1,"rain")),[])
    def test_constraints_not_reinterpreted(self):
        for q in ["Chci helmu do 3000 korun","Hledám helmu Schuberth C5","Potřebuji bundu bez vložky","Hledám rukavice značky RST","Potřebuji nepromokavou bundu velikost XL"]:
            with self.subTest(q=q):
                self.assertFalse(s.eligible(q,self.rows))
    def test_existing_matches_untouched(self):
        q="scor exo"
        b=d.search(q,rows=self.rows)
        with patch.dict("os.environ",self.flags),patch("semantic_suggestions.predict") as model:
            r=smart.resolve(q,b,use_ai=True)
            self.assertEqual(r["results"],b["results"])
            model.assert_not_called()
    def test_assistant_confirmation(self):
        with patch.dict("os.environ",self.flags),patch("discovery.catalogue",return_value=self.rows),patch("semantic_suggestions.predict",return_value=("cold",.75,.09,"rain")):
            r=assistant.assist("Na motorce se necítím komfortně, co si mám vzít?",use_ai=True)
            self.assertFalse(r["results"])
            self.assertEqual(r["question"],"Myslíte některou z těchto potřeb?")
            for key,query in s.CHOICES.items():
                with self.subTest(intent=key):
                    chosen=assistant.assist(query)
                    self.assertTrue(chosen["results"])
                    self.assertEqual(chosen["ai_intent"],key)
                    self.assertFalse(chosen["ai_available"])
    def test_unavailable_cache(self):
        b={"results":[]}
        with patch("semantic_suggestions.predict",side_effect=ValueError("missing")):
            r=s.clarify("query",b)
        self.assertEqual(r["results"],[])
        self.assertEqual(r["ai_status"],"fallback")
    def test_cache_identity(self):
        with tempfile.TemporaryDirectory() as tmp:
            with patch.object(s,"CACHE",Path(tmp)/"vectors.json"),patch("semantic_suggestions.model_digest",return_value="test-digest") as digest,patch("hybrid_lab.embed",side_effect=lambda texts:[[1.,0.] for _ in texts]):
                try:
                    self.assertEqual(s.prepare(),sum(map(len,s.PROTOTYPES.values())))
                    self.assertEqual(set(s.load_cached()),set(s.PROTOTYPES))
                    s.load_cached.cache_clear()
                    digest.return_value="different"
                    with self.assertRaises(ValueError):s.load_cached()
                finally:s.load_cached.cache_clear()
