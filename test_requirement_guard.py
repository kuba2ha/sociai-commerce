"""Waterproof versus water resistant, and requirements an AI fallback must not drop."""
import itertools
import unittest
from unittest.mock import patch
import discovery as d
import discovery_assistant as assistant
import hybrid_policy as policy
import hybrid_preview
import local_advisor as advisor
import moto_recovery as recovery
import requirement_guard as guard
from isolated_env import setUpModule, tearDownModule

def row(sku,description,category="gloves",name="Moto rukavice",winter=True):
    return d.product(sku,name,"Test",category,1000,description=description,winter=winter)

PROOF=row("proof","Nepromokavá membrána.")
RESIST=row("resist","Voděodolná membrána.")
DENIED=row("denied","Bez nepromokavé membrány.")
UNSURE=row("unsure","Nepromokavost není garantována.")
CLAIM_AFTER=row("after","Voděodolná, nepromokavá není.")
ALL=(PROOF,RESIST,DENIED,UNSURE,CLAIM_AFTER)

class WaterproofTests(unittest.TestCase):
    def test_evidence_levels(self):
        self.assertEqual([r["sku"] for r in ALL if policy.evidence(r,"waterproof")],["proof"])
        self.assertTrue(policy.evidence(RESIST,"rain"))
        self.assertEqual(policy.water_kind("Chci nepromokavé rukavice"),"waterproof")
        self.assertEqual(policy.water_kind("aby mi nepromokly"),"waterproof")
        self.assertEqual(policy.water_kind("voděodolné rukavice do deště"),"rain")
    def test_rule_search(self):
        for q in ["nepromokavé rukavice","vodotěsné rukavice","rukavice waterproof","zimní nepromokavé rukavice"]:
            for prepared in (False,True):
                with self.subTest(q=q,prepared=prepared):
                    kwargs={"prepared":d.PreparedCatalogue(ALL)} if prepared else {"rows":ALL}
                    self.assertEqual([r["sku"] for r in d.search(q,**kwargs)["results"]],["proof"])
        # Water resistant is still enough when that is what was asked.
        self.assertIn("resist",[r["sku"] for r in d.search("voděodolná membrána",rows=ALL)["results"]])
    def test_recovery_templates_and_compositional_path(self):
        rows=ALL+(row("p-proof","Nepromokavá membrána.","pants","Moto kalhoty"),row("p-resist","Voděodolná membrána.","pants","Moto kalhoty"))
        with patch.dict("os.environ",{"SOCIAI_UNIFIED_PREVIEW":"1"}):
            for q,expected in [("zimní nepromokavé rukavice",["proof"]),
                               ("na zimu hledam rukavice ktere nepromoknou",["proof"]),
                               ("Zebou mě ruce a potřebuju, aby nepromokly",["proof"]),
                               ("Promoknou mi ruce",["proof"]),
                               ("Když jedu v lijáku, promoknou mi kalhoty",["p-proof"])]:
                with self.subTest(q=q):
                    result=recovery.recover(q,{"results":[]},rows)
                    self.assertEqual([r["sku"] for r in result["results"]],expected,result)
            # A general rain request accepts either level.
            found=recovery.recover("zimní rukavice do deště",{"results":[]},rows)
            self.assertEqual({r["sku"] for r in found["results"]},{"proof","resist","after"})
    def test_advisor_and_hybrid_paths(self):
        routed,_=advisor.route("Co si vzít nepromokavého","rain",ALL)
        self.assertEqual([r["sku"] for r in routed],["proof"])
        routed,_=advisor.route("Co si obléct když prší","rain",ALL)
        self.assertIn("resist",[r["sku"] for r in routed])
        rows=hybrid_preview.dataset()[1]
        plan=policy.plan("chci nepromokave rukavice do deste",rows)
        self.assertEqual(plan["water"],"waterproof")
        found=policy.candidates(rows,plan)
        self.assertTrue(found)
        self.assertTrue(all(policy.evidence(r,"waterproof") for r in found))
    def test_sample_catalogue_never_substitutes_resistance(self):
        rows=advisor.public_rows()
        found=d.search("nepromokavé rukavice",rows=rows)["results"]
        self.assertTrue(found)
        self.assertTrue(all(policy.evidence(r,"waterproof") for r in found))

# Each states something no model suggestion can carry over.
UNPROVABLE=("Mrznou mi ruce, chci kožené","Mrznou mi ruce, chci kevlarové","Mrznou mi ruce, certifikace CE",
    "Mrznou mi ruce, homologace ECE","Mrznou mi ruce, chci dámské","Mrznou mi ruce, chci černé",
    "Mrznou mi ruce, chci tenké rukavice","Mrznou mi ruce, chci dotykové","Mrznou mi ruce na Hondě",
    "Mrznou mi ruce, místo rukavic něco jiného","Co si vzít na ruce když prší, chci kožené",
    "Co si mám vzít na sebe s reflexními prvky","Potřebuju kevlarové kalhoty")

class NothingIsSilentlyDroppedTests(unittest.TestCase):
    def setUp(self):
        self.rows=tuple(advisor.public_rows())
        for manager in (patch("discovery.catalogue",return_value=self.rows),):
            manager.start();self.addCleanup(manager.stop)
    def run_all_fallbacks(self,check):
        def refuse(*args,**kwargs):raise AssertionError("model consulted")
        for unified,semantic,hybrid,smart in itertools.product("01",repeat=4):
            flags={"SOCIAI_AI_ADVISOR":"1","SOCIAI_UNIFIED_PREVIEW":unified,"SOCIAI_SEMANTIC_SUGGESTIONS":semantic,
                   "SOCIAI_HYBRID_PREVIEW":hybrid,"SOCIAI_SMART_ROUTING":smart}
            with patch.dict("os.environ",flags),patch("semantic_search_lab.plan_query",side_effect=refuse),\
                 patch("semantic_suggestions.predict",side_effect=refuse),patch("local_advisor.cached_plan",side_effect=refuse),\
                 patch("hybrid_preview.rank",side_effect=OSError):
                check(flags)
    def test_clarifies_across_every_fallback_combination(self):
        def check(flags):
            for q in UNPROVABLE:
                for use_ai in (False,True):
                    with self.subTest(q=q,use_ai=use_ai,**flags):
                        r=assistant.assist(q,use_ai=use_ai)
                        self.assertFalse(r["results"],r)
                        self.assertFalse(r["options"],r)
                        self.assertFalse(r["ai_available"],r)
                        self.assertTrue(r["question"],r)
        self.run_all_fallbacks(check)
    def test_question_quotes_the_customer(self):
        with patch.dict("os.environ",{"SOCIAI_AI_ADVISOR":"1","SOCIAI_UNIFIED_PREVIEW":"1"}):
            r=assistant.assist("Mrznou mi ruce, chci kožené",use_ai=True)
        self.assertIn("kožené",r["question"])
        self.assertIn("materiál",r["question"])
    def test_exact_models_and_plain_needs_unchanged(self):
        for q in ["ls2 ff902","LS2 ff909","scrop exo","helma do 2500 Kč","Co si vzít na moto když mi je zima",
                  "Pod kombinézou jsem úplně propocený","Co si vzít na ruce při studeném větru?",
                  "Co si mám koupit na dlouhé výlety","Na motorce se necítím komfortně, co si mám vzít?"]:
            with self.subTest(q=q):self.assertEqual(guard.unverified(q),[])
        with patch.dict("os.environ",{"SOCIAI_AI_ADVISOR":"1","SOCIAI_UNIFIED_PREVIEW":"1"}),\
             patch("semantic_search_lab.plan_query",return_value=(["gloves"],"x",{})):
            self.assertTrue(assistant.assist("ls2 ff902",use_ai=True)["results"])
            plain=assistant.assist("Co si vzít na ruce při studeném větru?",use_ai=True)
            self.assertEqual(plain["options"],["Zimní rukavice"],plain)
    def test_model_route_cannot_replace_results_after_dropping_a_requirement(self):
        baseline={"results":[dict(PROOF)],"suggestions":[]}
        with patch.dict("os.environ",{"SOCIAI_AI_ADVISOR":"1"}),patch("local_advisor.cached_plan",return_value=("cold",[])):
            kept=advisor.enhance("Co si vzít když mi je zima, chci kevlar",baseline)
            self.assertEqual(kept["results"],baseline["results"])

if __name__=="__main__":unittest.main()
