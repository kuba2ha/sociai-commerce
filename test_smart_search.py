import unittest
from unittest.mock import patch
import discovery_assistant as assistant
import discovery as d
import smart_search as smart
import performance_audit as audit
import local_advisor as advisor
from isolated_env import setUpModule, tearDownModule

class SmartSearchTests(unittest.TestCase):
    def setUp(self):
        self.flags={"SOCIAI_SMART_ROUTING":"1","SOCIAI_AI_ADVISOR":"1","SOCIAI_HYBRID_PREVIEW":"1"}
        self.rows=advisor.public_rows()
    def test_audit_first_pass_all_known_cases_without_model(self):
        # Same fixed reference cases as the original audit, no claim of holdout quality.
        with patch.dict("os.environ",self.flags),patch("discovery.catalogue",return_value=self.rows),patch("hybrid_lab.request",side_effect=AssertionError("unexpected service call")) as service:
            for case in audit.CASES:
                with self.subTest(q=case[1]):
                    r=assistant.assist(case[1])
                    self.assertTrue(audit.score(case,r),r["message"])
                    self.assertFalse(r.get("ai_available"))
                    if case[0]=="heat":
                        self.assertTrue(any(x["brand"]=="SIXS" for x in r["results"]))
                        self.assertFalse(any(x["winter"] for x in r["results"]))
            service.assert_not_called()
    def test_advice_more_wording(self):
        for q,kind in [("Co si vzít na moto když je mi zima","cold"),("Pod kombinézou jsem úplně propocený","heat"),("Co si obléct když venku prší","rain"),("Co mám koupit když začínám jezdit","beginner"),("Jakou helmu mám hledat když nosím brýle","glasses")]:
            with self.subTest(q=q):
                self.assertEqual(smart.broad_intent(q),kind)
    def test_extra_requirements_not_expanded(self):
        for q in ["Co si vzít na moto když mi je zima do 2000 Kč","Co si mám vzít když mrznu bez rukavic","Co si vzít když mrznu a prší","Chci černou bundu do deště","Co si mám vzít když mrznu značka Richa","Co si mám vzít když mrznu nepromokavé oblečení","Co si mám vzít když mrznu jen merino"]:
            with self.subTest(q=q):
                self.assertIsNone(smart.broad_intent(q))
    def test_unresolved_question_can_call_model(self):
        q="Co si mám koupit na dlouhé výlety"
        b=d.search(q,rows=self.rows)
        b=dict(b,results=[],suggestions=[])
        with patch.dict("os.environ",self.flags),patch("local_advisor.enhance",return_value=dict(b,ai_status="used")) as model:
            r=smart.resolve(q,b)
            self.assertTrue(r["ai_available"])
            model.assert_not_called()
            r=smart.resolve(q,b,use_ai=True)
            model.assert_called_once()
            self.assertFalse(r["ai_available"])
    def test_no_model_for_resolved_names_even_on_submit(self):
        q="scor exo"
        b=d.search(q,rows=self.rows)
        with patch.dict("os.environ",self.flags),patch("local_advisor.enhance") as model,patch("hybrid_preview.search") as hybrid:
            r=smart.resolve(q,b,use_ai=True)
            self.assertEqual(r["results"],b["results"])
            self.assertFalse(r["ai_available"])
            model.assert_not_called()
            hybrid.assert_not_called()
    def test_advisory_cart_disabled(self):
        with patch.dict("os.environ",self.flags),patch("discovery.catalogue",return_value=self.rows):
            r=assistant.assist("Co si vzít na moto když mi je zima")
        self.assertTrue(r["results"])
        self.assertTrue(all(not x["cart_allowed"] for x in r["results"]))

    def test_hot_is_not_cold(self):
        self.assertEqual(smart.broad_intent("Co si mám vzít když je mi teplo"),"heat")
        self.assertEqual(smart.broad_intent("Teplé oblečení na motorce"),"cold")
        self.assertIsNone(smart.broad_intent("Co si mám vzít když mi není zima"))

    def test_hot_returns_nonwinter_base_layers(self):
        with patch.dict("os.environ",self.flags),patch("discovery.catalogue",return_value=self.rows):
            r=assistant.assist("Co si mám vzít když je mi teplo")
        self.assertTrue(r["results"])
        self.assertEqual(r["ai_intent"],"heat")
        self.assertTrue(all(x["category"]=="base" and not x["winter"] for x in r["results"]))
        self.assertIsNone(smart.broad_intent("Chci kombinézu do horka"))
