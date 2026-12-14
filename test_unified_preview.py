import json,http.client,threading,unittest
from http.server import ThreadingHTTPServer
from unittest.mock import patch
import app
import discovery as d
import discovery_assistant as assistant
import local_advisor as advisor
import smart_search as smart
import unified_preview as unified
from isolated_env import setUpModule, tearDownModule

Q="Co si vzít na ruce při studeném větru?"
class UnifiedPreviewTests(unittest.TestCase):
    def setUp(self):
        self.rows=tuple(advisor.public_rows())
        for manager in (patch.dict("os.environ",{"SOCIAI_UNIFIED_PREVIEW":"1","SOCIAI_PREPARED_SEARCH":"0","SOCIAI_HYBRID_PREVIEW":"0","SOCIAI_AI_ADVISOR":"1","SOCIAI_SMART_ROUTING":"1","SOCIAI_SEMANTIC_SUGGESTIONS":"0","SOCIAI_STRUCTURED_ASSORTMENT":"0"}),patch("discovery.catalogue",return_value=self.rows)):
            manager.start();self.addCleanup(manager.stop)
    def test_original_need_and_controlled_options(self):
        self.assertEqual(unified.options(Q,["gloves"],"rukavice"),["Zimní rukavice"])
        self.assertEqual(unified.options("V létě se mi lepí kombinéza na tělo",["base"],"zimní termoprádlo"),["Pod kombinézou jsem úplně propocený"])
        self.assertEqual(unified.options("V létě se mi lepí kombinéza na tělo",["base"],"prádlo"),["Pod kombinézou jsem úplně propocený"])
        self.assertEqual(unified.options("Chci přilbu která nebude hučet na dálnici",["boots"],"boty"),[])
        self.assertEqual(unified.options("Chci rukavice na výlet",["jacket","gloves"],"rukavice"),["Rukavice"])
    def test_first_pass_and_confirmation(self):
        with patch("semantic_search_lab.plan_query",return_value=(["gloves"],"rukavice",{})) as model:
            first=assistant.assist(Q)
            self.assertTrue(first["ai_available"],first)
            self.assertFalse(first["results"])
            model.assert_not_called()
            second=assistant.assist(Q,use_ai=True)
            self.assertEqual(second["engine"],"unified_clarify",second)
            self.assertEqual(second["options"],["Zimní rukavice"])
            self.assertFalse(second["results"])
            self.assertFalse(second["ai_available"])
            self.assertIn("nepřenášejí",second["message"])
            self.assertEqual(second["context"]["item"],d.norm(Q))
            model.assert_called_once()
            selected=assistant.assist(second["options"][0])
            self.assertTrue(selected["results"])
            self.assertTrue(all(r["category"]=="gloves" and r["winter"] for r in selected["results"]))
            model.assert_called_once()
    def test_constraints_and_existing_results_not_replaced(self):
        baseline={"results":[],"suggestions":[]}
        for q in ["Chci bundu do 3000 Kč","Chci rukavice bez membrány","Hledám olej 10W-40","Chci rukavice velikost XL","Chci textilní bundu","Chci helmu LS2 FF902","Kdy mi dorazí objednávka"]:
            with self.subTest(q=q):
                self.assertFalse(unified.eligible(q,baseline))
        with patch("semantic_search_lab.plan_query") as model:
            r=assistant.assist("ls2 ff902",use_ai=True)
            self.assertTrue(r["results"])
            model.assert_not_called()
    def test_model_failure_and_disabled(self):
        baseline={"results":[],"suggestions":[]}
        with patch("semantic_search_lab.plan_query",side_effect=TimeoutError):
            r=unified.resolve(Q,baseline,True)
            self.assertFalse(r["results"])
            self.assertEqual(r["ai_status"],"fallback")
            self.assertFalse(r["ai_available"])
        with patch.dict("os.environ",{"SOCIAI_UNIFIED_PREVIEW":"0"}),patch("semantic_search_lab.plan_query") as model:
            self.assertIsNone(unified.resolve(Q,baseline,True))
            model.assert_not_called()
    def test_actual_http_handler_two_pass(self):
        class Quiet(app.Handler):
            def log_message(self,*args):pass
        server=ThreadingHTTPServer(("127.0.0.1",0),Quiet)
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        self.addCleanup(server.server_close);self.addCleanup(thread.join,5);self.addCleanup(server.shutdown)
        def request(query,use_ai=False):
            conn=http.client.HTTPConnection("127.0.0.1",server.server_port,timeout=10)
            try:
                conn.request("POST","/api/discovery/assist",body=json.dumps({"query":query,"use_ai":use_ai}),headers={"Host":"127.0.0.1:8765","Content-Type":"application/json"})
                res=conn.getresponse();data=json.loads(res.read())
                self.assertEqual(res.status,200,data)
                return data
            finally:conn.close()
        with patch("semantic_search_lab.plan_query",return_value=(["gloves"],"rukavice",{})) as model:
            first=request(Q);self.assertTrue(first["ai_available"],first)
            model.assert_not_called()
            second=request(Q,True);self.assertEqual(second["options"],["Zimní rukavice"],second)
            self.assertFalse(second["results"])
            confirmed=request(second["options"][0]);self.assertTrue(confirmed["results"])
            model.assert_called_once()

    def test_owner_needs_use_catalogue_evidence_without_model(self):
        import moto_recovery as recovery
        cases=[
            ("V létě se mi lepí kombinéza na tělo","base",("heat","under_suit","not_winter")),
            ("Co si vzít na ruce, aby mi za studeného rána nezábly prsty?","gloves",("winter",)),
            ("V přilbě mě tlačí obroučky dioptrických brýlí",None,("glasses","glasses_text")),
            ("Když jedu v lijáku, promoknou mi kalhoty","pants",("waterproof",)),
        ]
        with patch("semantic_search_lab.plan_query",side_effect=AssertionError("model not needed")) as model:
            for q,cat,required in cases:
                with self.subTest(q=q):
                    r=assistant.assist(q,use_ai=True)
                    self.assertEqual(r["engine"],"evidence_recovery",r)
                    self.assertTrue(r["results"],r)
                    self.assertTrue(all((x["category"]==cat if cat else x["category"] in d.HELMETS) and not x["cart_allowed"] and all(recovery.evidence(x,k) for k in required) for x in r["results"]))
                    if cat=="pants":self.assertIn("fiktivní",r["message"])
            for q in ["Chci komunikovat se spolujezdcem bez kabelu","Chci přilbu, která nebude hučet na dálnici."]:
                with self.subTest(q=q):
                    r=assistant.assist(q,use_ai=True)
                    self.assertFalse(r["results"],r)
                    self.assertTrue(r["question"],r)
                    self.assertEqual(r["engine"],"need_clarify",r)
            model.assert_not_called()
    def test_new_recovery_rejects_unproven_properties(self):
        import moto_recovery as recovery
        baseline={"results":[]}
        rows=[d.product("x","Letní kalhoty","Test","pants",1000,description="Voděodolná membrána"),
              d.product("y","Moto kalhoty","Test","pants",2000,description="Bez nepromokavé membrány"),
              d.product("z","Nepromokavé moto kalhoty","Test","pants",2500,description="Nepromokavá membrána")]
        result=recovery.recover("Když jedu v lijáku, promoknou mi kalhoty",baseline,rows)
        self.assertEqual([x["sku"] for x in result["results"]],["z"])
        self.assertIsNone(recovery.recover("Když jedu v lijáku, promoknou mi kalhoty velikost XL",baseline,rows))

    def test_local_status_distinguishes_cloud_flag(self):
        with patch("ai_search.configured",return_value=False):
            status=d.status()
            self.assertFalse(status["ai_configured"])
            self.assertFalse(status["openai_configured"])
            self.assertTrue(status["local_advisor_enabled"])
            self.assertTrue(status["unified_preview_enabled"])
            self.assertFalse(status["hybrid_preview_enabled"])
