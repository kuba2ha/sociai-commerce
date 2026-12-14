import unittest
from unittest.mock import patch
import discovery_assistant as assistant
import discovery as d
import local_advisor as advisor
import moto_recovery as recovery
from isolated_env import setUpModule, tearDownModule

class MotoRecoveryTests(unittest.TestCase):
    def setUp(self):
        rows=tuple(advisor.public_rows())
        for manager in (patch("discovery.catalogue",return_value=rows),
                        patch.dict("os.environ",{"SOCIAI_PREPARED_SEARCH":"1","SOCIAI_HYBRID_PREVIEW":"0","SOCIAI_AI_ADVISOR":"1","SOCIAI_SMART_ROUTING":"1","SOCIAI_SEMANTIC_SUGGESTIONS":"0","SOCIAI_STRUCTURED_ASSORTMENT":"0"})):
            manager.start();self.addCleanup(manager.stop)
    def test_crash_protection_is_not_a_plate_holder(self):
        r=assistant.assist("Padáky na MT-07 2020",use_ai=True)
        self.assertEqual(r.get("domain_topic"),"crash_protection")
        self.assertFalse(r["results"])
        self.assertFalse(r["ai_available"])
    def test_recover_shirt_and_cold_hands(self):
        for q,category,features in [
            ("Funkční triko pod kombinézu","base",("shirt","under_suit")),
            ("Zebou mě ruce na dálnici, co na ně?","gloves",("winter",)),
            ("Hledám textilní bundu s membránou do 7000 Kč","jacket",("textile","membrane"))]:
            with self.subTest(q=q):
                r=assistant.assist(q)
                self.assertTrue(r["results"],r)
                self.assertEqual(r["engine"],"evidence_recovery")
                self.assertTrue(all(x["category"]==category and not x["cart_allowed"] and all(recovery.evidence(x,k) for k in features) for x in r["results"]))
                if "7000" in q:self.assertTrue(all(x["price"]<=7000 for x in r["results"]))
    def test_hard_conditions_and_negation_not_discarded(self):
        baseline={"results":[]}
        rows=[d.product("x","Textilní bunda","Test","jacket",3000,description="Membrána",kind="synthetic_demo"),
              d.product("y","Textilní bunda","Test","jacket",2000,description="Bez membrány",kind="synthetic_demo")]
        r=recovery.recover("textilni bunda s membranou pod 3000 kc",baseline,rows)
        self.assertFalse(r["results"])
        self.assertTrue(r["clarification"])
        r=recovery.recover("textilni bunda s membranou do 3000 kc",baseline,rows)
        self.assertEqual([x["sku"] for x in r["results"]],["x"])
        for q in ["textilni bunda s membranou velikost m","textilni bunda s membranou bez vlozky","textilni bunda s membranou rst","textilni bunda s membranou do 3000 kc skladem","ls2 ff909"]:
            with self.subTest(q=q):self.assertIsNone(recovery.recover(q,baseline,rows))
    def test_need_clarification_does_not_invent_products(self):
        for q in ["Mlží se mi hledí v helmě, potřebuju vložku","Jak mám mluvit se spolujezdcem za jízdy?","Co na hlavu když nosím dioptrické brýle?"]:
            with self.subTest(q=q):
                r=assistant.assist(q,use_ai=True)
                self.assertTrue(r["question"],r)
                self.assertFalse(r["results"])
                self.assertFalse(r["ai_available"])
    def test_sizing_and_service(self):
        r=assistant.assist("Měřím obvod hlavy 56 cm a chci helmu")
        self.assertTrue(r["sizing"])
        self.assertTrue(r["results"])
        self.assertNotIn("56",str(r["context"]))
        for q,topic in [("Kdy mi dorazí objednávka","delivery"),("Kde máte nejbližší prodejnu?","store"),("Potřebuju náhradní brzdovou páčku","lever")]:
            with self.subTest(q=q):
                r=assistant.assist(q)
                self.assertEqual(r.get("domain_topic"),topic,r)
                self.assertFalse(r["results"])

    def test_full_offline_audit_runs(self):
        import io
        import contextlib
        import moto_domain_audit as audit
        # Deliberately simulate the owner running tests from a demo-enabled shell.
        with patch.dict("os.environ",{"SOCIAI_STRUCTURED_ASSORTMENT":"1"}), contextlib.redirect_stdout(io.StringIO()):
            counts=audit.preview_probes()
            import os
            self.assertEqual(os.environ["SOCIAI_STRUCTURED_ASSORTMENT"],"1")
        print("Offline 143-query outcomes:",dict(sorted(counts.items())),flush=True)
        self.assertEqual(sum(counts.values()),len(audit.PROBES))
        self.assertEqual(counts.get("review_wrong_or_unverified_category",0),0)
        self.assertGreater(counts.get("category_candidates",0),7)
