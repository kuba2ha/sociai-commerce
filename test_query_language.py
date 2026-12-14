"""Czech language development regression: generated variants, not holdout traffic."""
import unittest
from unittest.mock import patch
import discovery_assistant as a
import query_language as lang
import discovery as d
import local_advisor as advisor
from isolated_env import setUpModule, tearDownModule

HELMET_WORDS=("helma","hemla","helam","přilba","prilab","blembák","blembka","škopek","skpoek","integrálka","vyklápěčka","překlápěčka")
MEASUREMENT_FORMS=("obvod 52cm","obvod hlavy 52 cm","obovd 52 cm","hlava 52","hlavu 52 cm","52cm","52 centimetrů","520 mm","obvod 52,0 cm","obvod hlavy 52")

class QueryLanguageTests(unittest.TestCase):
    def setUp(self):
        self.rows=tuple(advisor.public_rows())
        for target,value in [
            ("discovery.catalogue",self.rows),
        ]:
            manager=patch(target,return_value=value);manager.start();self.addCleanup(manager.stop)
        flags=patch.dict("os.environ",{"SOCIAI_PREPARED_SEARCH":"1","SOCIAI_SMART_ROUTING":"1","SOCIAI_HYBRID_PREVIEW":"1","SOCIAI_AI_ADVISOR":"1","SOCIAI_SEMANTIC_SUGGESTIONS":"0"})
        flags.start();self.addCleanup(flags.stop)

    def test_120_generated_helmet_measurements(self):
        for word in HELMET_WORDS:
            for form in MEASUREMENT_FORMS:
                q=word+" "+form
                with self.subTest(q=q):
                    measured,residual,issue=lang.extract(lang.normalize(q),a.DEMO_CHARTS)
                    self.assertFalse(issue)
                    self.assertEqual(measured,{"head":52.0})
                    self.assertTrue(set(d.intent(residual)["categories"])<=d.HELMETS)
                    self.assertTrue(d.intent(residual)["categories"])
                    self.assertNotIn("52",residual)
    def test_owner_case_and_other_measurement_variants(self):
        for q in ["helma obvod  52cm","52cm helma","hemla obovd 52 cm","integrálka 52 centimetrů","blembka obvod 52","helma obvod hlavy 52 cm do 3000 Kč","Dobrý den, sháním helmu na hlavu 52 cm"]:
            with self.subTest(q=q),patch("hybrid_lab.request",side_effect=AssertionError("measurements must stay local")) as service:
                r=a.assist(q,use_ai=True)
                self.assertTrue(r["sizing"])
                self.assertTrue(r["results"],r)
                self.assertIn("nemáme ověřenou velikost",r["message"])
                self.assertTrue(all(x["category"] in d.HELMETS and not x["cart_allowed"] and not x.get("suggested_size") for x in r["results"]))
                self.assertNotIn("52",str(r["context"]))
                if "3000" in q:self.assertTrue(all(x["price"] is not None and x["price"]<=3000 for x in r["results"]))
                service.assert_not_called()
    def test_no_unit_and_ambiguity(self):
        r=a.assist("helma 52")
        self.assertIn("obvod hlavy",r["question"])
        self.assertFalse(r["results"])
        self.assertTrue(a.assist(r["options"][0])["results"])
        for q in ["helma obvod 52 cm 58 cm","helma 52-54 cm","helma obvod 52 kg","helma a bunda obvod 52 cm","52cm"]:
            with self.subTest(q=q):
                r=a.assist(q,use_ai=True)
                self.assertTrue(r["question"])
                self.assertFalse(r["results"])
                self.assertFalse(r.get("ai_available"))
                self.assertNotIn("52",str(r["context"]))
    def test_other_body_dimensions_and_followup(self):
        for q,key,value in [("bunda obvod 108cm","chest",108),("kalhoty pas 92 cm","waist",92),("rukavky obvod 22cm","hand",22),("helma 520mm","head",52)]:
            with self.subTest(q=q):
                measured,_,issue=lang.extract(lang.normalize(q),a.DEMO_CHARTS)
                self.assertFalse(issue)
                self.assertEqual(measured[key],value)
        r=a.assist("helma měřím 190 cm vážím 100 kg")
        self.assertEqual(r["context"]["pending"],"measurement")
        result=a.assist("58",r["context"])
        self.assertTrue(any(x.get("suggested_size")=="M" for x in result["results"]))
    def test_hard_constraints_and_exact_codes(self):
        with patch("hybrid_lab.request",side_effect=AssertionError("unexpected service")):
            for q in ("ls2 ff909","apex mt399","helma do 2 kg","helma bez plexi"):
                with self.subTest(q=q):self.assertFalse(a.assist(q)["results"])
            r=a.assist("ls2 ff902")
            self.assertIn("MV-1256711",{x["sku"] for x in r["results"]})
            r=a.assist("helma obvod 52 cm do 100 Kč")
            self.assertFalse(r["results"])
    def test_colloquial_advice_uses_evidence_without_model(self):
        cases=[
            ("Na motorce je mi kosa, poraďte výbavu","cold"),
            ("Pod kombinézou ze mě teče pot, co si mám vzít?","heat"),
            ("Co si obléct při jízdě v lijáku?","rain"),
            ("Jsem nováček co mám koupit na moto","beginner"),
            ("Jakou helmu mám hledat když nosím brejle","glasses"),
        ]
        with patch("hybrid_lab.request",side_effect=AssertionError("unexpected service")) as service:
            for q,kind in cases:
                with self.subTest(q=q):
                    r=a.assist(q)
                    self.assertEqual(r.get("ai_intent"),kind,r)
                    self.assertTrue(r["results"])
                    self.assertTrue(all(not x["cart_allowed"] for x in r["results"]))
                    if kind=="heat":self.assertTrue(all(x["category"]=="base" and not x["winter"] for x in r["results"]))
            service.assert_not_called()
    def test_slanged_categories_keep_budget(self):
        for q,category in [("integrálka do 3000 Kč","integral"),("vyklápěčka do 5000 Kč","modular"),("otevřenka do 3000 Kč","open"),("rukavky do 1500 Kč","gloves")]:
            with self.subTest(q=q):
                r=a.assist(q)
                self.assertTrue(r["results"])
                self.assertTrue(all(x["category"]==category for x in r["results"]))
                self.assertTrue(all(x["price"]<=int(q.split()[-2]) for x in r["results"]))

    def test_colloquial_shopping_openings_and_budget(self):
        for q,limit,strict in [
            ("Sháním helmu do tří tisíc",3000,False),
            ("Máte nějakou integrálku max 3 litry",3000,False),
            ("Chtěl bych výklápěčku pod 5 litrů",5000,True),
            ("Čau, ukaž mi rukavky do 2 litrů",2000,False),
            ("Potřeboval bych helmu do 3000 Kč vel. M",3000,False)]:
            with self.subTest(q=q):
                r=a.assist(q)
                self.assertTrue(r["results"],r)
                self.assertTrue(all(x["price"] is not None and (x["price"]<limit if strict else x["price"]<=limit) for x in r["results"]))
                if "vel." in q:self.assertTrue(all("M" in x["sizes"].split(",") for x in r["results"]))
    def test_circumference_limit_is_not_silently_removed(self):
        r=a.assist("helma do 52 cm",use_ai=True)
        self.assertTrue(r["question"])
        self.assertFalse(r["results"])
        self.assertFalse(r.get("ai_available"))
    def test_preserve_unknown_qualifiers(self):
        self.assertEqual(lang.lexical_query("chci helma karbon do 3000 kc"),"helma karbon do 3000 kc")
        self.assertEqual(lang.lexical_query("nechci helma bez plexi"),"nechci helma bez plexi")
        self.assertEqual(lang.normalize("ls2 ff909"),"ls2 ff909")
        r=a.assist("Sháním helmu z neexistujiciho materialu")
        self.assertFalse(r["results"])
