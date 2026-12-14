import http.client
import json
import threading
import unittest
from http.server import ThreadingHTTPServer
from unittest.mock import patch
import app
import discovery as d
import discovery_assistant as assistant
import local_advisor as advisor
import need_parser
import unified_preview as unified
from isolated_env import setUpModule, tearDownModule

FAILED_QUERY="Za studeného rána mi mrznou prsty"

class NeedParserTests(unittest.TestCase):
    def test_parts_of_the_need(self):
        need=need_parser.parse(FAILED_QUERY)
        self.assertEqual((need["body"],need["categories"],need["cold"],need["waterproof"]),({"hands"},{"gloves"},True,False))
    def test_constraints_are_kept(self):
        need=need_parser.parse("Mrznou mi ruce, velikost XXL, skladem, pod 2000 Kč, chci RST",{"rst"})
        self.assertEqual((need["price"],need["strict_price"],need["size"],need["stock"],need["brands"]),(2000,True,"2XL",True,{"rst"}))
        self.assertEqual(need_parser.parse("Mrznou mi prsty, rozpočet do 2 tisíc")["price"],2000)
        self.assertIsNone(need_parser.parse("Mrznou mi prsty po 2 hodinách")["price"])
        self.assertEqual(need_parser.parse("Mrznou mi prsty při -5 °C")["unsupported"],["temperature"])
    def test_unread_words_and_exclusions_abstain(self):
        for q in ["Mrznou mi prsty, ale nechci kožené rukavice","Mrznou mi prsty bez membrány",
                  "Nemrznou mi prsty, chci letní rukavice","Mrznou mi ruce, chci dámské","Mrznou mi ruce na Hondě",
                  "Mrznou mi prsty, chci LS2 FF902","Mrznou mi prsty, do 1500 nebo do 2000 Kč",
                  "Mrznou mi prsty za 1500","Potím se a mrznou mi ruce","Bolí mě prsty","Mrzne mi telefon na řídítkách",
                  "Mrzne mi v noci auto","Mrznu v bundě","Je mi zima","Zimní rukavice","Mám studené ruce a brýle"]:
            with self.subTest(q=q):self.assertIsNone(need_parser.parse(q))

class CompositionalNeedTests(unittest.TestCase):
    def setUp(self):
        self.rows=tuple(advisor.public_rows())
        for manager in (patch.dict("os.environ",{"SOCIAI_UNIFIED_PREVIEW":"1","SOCIAI_AI_ADVISOR":"1","SOCIAI_SMART_ROUTING":"1"}),
                        patch("discovery.catalogue",return_value=self.rows),
                        patch("hybrid_lab.request",side_effect=AssertionError("no service call expected"))):
            manager.start();self.addCleanup(manager.stop)
    def assertOnly(self,result,category,check=lambda r:r["winter"]):
        self.assertEqual(result["engine"],"evidence_recovery",result)
        self.assertTrue(result["results"],result)
        self.assertTrue(all(r["category"]==category and check(r) and not r["cart_allowed"] for r in result["results"]),result)
    def test_failed_owner_query_and_variations(self):
        for q in [FAILED_QUERY,"za studeneho rana mi mrznou prsty","Ráno na motorce mi křehnou prsty zimou",
                  "Při jízdě mi úplně promrzají ruce, co s tím?","Je mi strašná zima na ruce","Poraďte něco na studené prsty",
                  "Zmrzlé ruce po hodině na dálnici","Co na ruce do mrazu?","Prsty mi zebou hlavně večer",
                  "Chtěl bych, aby mi na podzim nemrzly ruce"]:
            for use_ai in (False,True):
                with self.subTest(q=q,use_ai=use_ai):
                    r=assistant.assist(q,use_ai=use_ai)
                    self.assertOnly(r,"gloves")
                    self.assertFalse(r["ai_available"])
                    self.assertIn("neuvádí",r["message"])
    def test_other_body_part(self):
        self.assertOnly(assistant.assist("Mrzne mi krk, když jedu"),"neck")
    def test_hard_filters(self):
        r=assistant.assist("Mrznou mi prsty, hledám něco do 1500 Kč")
        self.assertOnly(r,"gloves",lambda x:x["winter"] and x["price"]<=1500)
        r=assistant.assist("Mrznou mi prsty, chci RST")
        self.assertOnly(r,"gloves",lambda x:x["winter"] and d.norm(x["brand"])=="rst")
        r=assistant.assist("Mrznou mi prsty pod 10 Kč")
        self.assertFalse(r["results"]);self.assertTrue(r["question"])
    def test_missing_evidence_is_reported(self):
        for q in ["Mrznou mi prsty na nohou","Zebou mě ruce a potřebuju, aby nepromokly"]:
            with self.subTest(q=q):
                r=assistant.assist(q,use_ai=True)
                self.assertFalse(r["results"],r)
                self.assertIn("nemáme produkt doložený",r["message"])
        # One of two body parts is uncovered: say so, keep the other.
        r=assistant.assist("Mrznou mi prsty na nohou i na rukou a krk")
        self.assertEqual({x["category"] for x in r["results"]},{"gloves","neck"},r)
        self.assertIn("nemáme doloženou shodu",r["message"])
    def test_ambiguity_asks_instead_of_guessing(self):
        for q in ["Zebou mě nohy","Mrznou mi ruce a nohy","Mrznou mi ruce, ale chci bundu","Mrznou mi prsty při -10 stupních"]:
            with self.subTest(q=q):
                r=assistant.assist(q,use_ai=True)
                self.assertFalse(r["results"],r)
                self.assertEqual(r["engine"],"need_clarify",r)
                self.assertTrue(r["question"])
    def test_failed_query_over_http(self):
        class Quiet(app.Handler):
            def log_message(self,*args):pass
        server=ThreadingHTTPServer(("127.0.0.1",0),Quiet)
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        self.addCleanup(server.server_close);self.addCleanup(thread.join,5);self.addCleanup(server.shutdown)
        conn=http.client.HTTPConnection("127.0.0.1",server.server_port,timeout=10)
        self.addCleanup(conn.close)
        conn.request("POST","/api/discovery/assist",body=json.dumps({"query":FAILED_QUERY,"use_ai":True}),
            headers={"Host":"127.0.0.1:8765","Content-Type":"application/json"})
        res=conn.getresponse()
        self.assertEqual(res.status,200)
        self.assertOnly(json.loads(res.read()),"gloves")
    def test_owned_item_asks(self):
        for q in ["Mám rukavice, ale mrznou mi ruce","Mám zimní rukavice, ale mrznou mi ruce","Rukavice už mám a stejně mi zebou prsty"]:
            with self.subTest(q=q):
                r=assistant.assist(q,use_ai=True)
                self.assertFalse(r["results"],r)
                self.assertEqual(r["engine"],"need_clarify",r)
        self.assertIsNone(need_parser.parse("Mrzí mě prsty"))
    def test_exclusions_and_unread_needs_never_show_products(self):
        excluded=["Mrznou mi ruce, nechci rukavice","Mrznou mi prsty bez membrány","Mrznou mi ruce, kromě RST",
                  "Mrznou mi ruce, rukavice nemusí být","Mrznou mi ruce, místo rukavic chci něco jiného",
                  "Mrznou mi ruce, jiné než textilní","Mrznou mi ruce a nemám rád Rebelhorn"]
        unread=["Mrznou mi ruce, chci dámské","Mrznou mi ruce, chci kožené","Mrznou mi prsty, chci LS2 FF902",
                "Mrznou mi ruce na Hondě","Mrznou mi ruce, certifikace CE","Mrznou mi ruce, velikost 4XL"]
        flags={"SOCIAI_SEMANTIC_SUGGESTIONS":"1"}
        with patch.dict("os.environ",flags),patch("semantic_search_lab.plan_query",return_value=(["jacket","gloves"],"x",{})),\
             patch("semantic_suggestions.predict",return_value=("cold",.75,.09,"rain")):
            for q in excluded+unread:
                with self.subTest(q=q):
                    r=assistant.assist(q,use_ai=True)
                    self.assertFalse(r["results"],r)
                    # An exclusion must not come back as a suggested search either.
                    if q in excluded:self.assertFalse(r["options"],r)
    def test_preview_flag_still_gates(self):
        with patch.dict("os.environ",{"SOCIAI_UNIFIED_PREVIEW":"0"}):
            self.assertNotEqual(assistant.assist(FAILED_QUERY).get("engine"),"evidence_recovery")
    def test_model_cannot_move_to_another_body_part(self):
        self.assertEqual(unified.options("Mrznou mi prsty na Hondě",["jacket","gloves"],"bunda"),["Zimní rukavice"])
        self.assertEqual(unified.options("Mrznou mi prsty na Hondě",["jacket"],"bunda"),[])

if __name__=="__main__":unittest.main()
