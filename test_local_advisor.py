import json,unittest
from unittest.mock import patch
import discovery as d
import discovery_assistant as assistant
import local_advisor as a
import hybrid_policy as p
from isolated_env import setUpModule, tearDownModule

class LocalAdvisorTests(unittest.TestCase):
    def setUp(self):
        a.cached_plan.cache_clear()
        self.rows=a.public_rows()
    def baseline(self,q):
        return d.search(q,rows=self.rows)
    def run_ai(self,q,plan,b=None):
        with patch.dict("os.environ",{"SOCIAI_AI_ADVISOR":"1"}),patch("local_advisor.cached_plan",return_value=plan):
            return a.enhance(q,self.baseline(q) if b is None else b)
    def test_default_off(self):
        b=self.baseline("scor exo")
        with patch.dict("os.environ",{"SOCIAI_AI_ADVISOR":"0"}):
            self.assertIs(a.enhance("scor exo",b),b)
    def test_cold_question(self):
        q="Co si vzít na moto, když mi je zima?"
        r=self.run_ai(q,("cold",[]))
        self.assertEqual(r["engine"],"ai_advisor")
        self.assertTrue(r["results"])
        self.assertTrue(all(x["winter"] and x["category"] in d.WARM for x in r["results"]))
        self.assertGreaterEqual(len({x["category"] for x in r["results"][:5]}),3)
    def test_heat_question(self):
        r=self.run_ai("Pod kombinézou jsem úplně propocený",("heat",[]))
        self.assertTrue(any(x["brand"]=="SIXS" for x in r["results"]))
        self.assertTrue(all(x["category"]=="base" and p.evidence(x,"heat") for x in r["results"]))
    def test_rain_question(self):
        r=self.run_ai("Co si obléct když venku prší?",("rain",[]))
        self.assertTrue(r["results"])
        self.assertTrue(all(p.evidence(x,"rain") for x in r["results"]))
    def test_beginner(self):
        r=self.run_ai("Co si mám koupit když začínám jezdit?",("beginner",[]))
        self.assertTrue(r["results"])
        self.assertGreaterEqual(len({x["category"] for x in r["results"][:5]}),3)
    def test_name_uses_model(self):
        q="scor exo";b=self.baseline(q)
        r=self.run_ai(q,("name",[1,0]),b)
        self.assertEqual(r["engine"],"ai_name")
        self.assertEqual({x["sku"] for x in r["results"]},{x["sku"] for x in b["results"]})
        self.assertEqual(r["results"][0]["sku"],b["results"][1]["sku"])
    def test_exact_digits_unchanged(self):
        q="LS2 ff902";b=self.baseline(q)
        r=self.run_ai(q,("cold",[0]),b)
        self.assertEqual(r["results"],b["results"])
        q="LS2 ff903";r=self.run_ai(q,("name",[]))
        self.assertFalse(r["results"])
    def test_constraints_not_relaxed(self):
        q="Co si vzít na moto když mi je zima do 2000 Kč"
        b=self.baseline(q)
        r=self.run_ai(q,("cold",[]),b)
        self.assertEqual(r["results"],b["results"])
        self.assertFalse(a.safe_expansion(q,self.rows))
    def test_private_skipped(self):
        b=self.baseline("helma")
        b["results"]=[d.product("PRIVATE","Soukromy","X","modular",kind="owner_upload")]
        with patch.dict("os.environ",{"SOCIAI_AI_ADVISOR":"1"}),patch("local_advisor.cached_plan",side_effect=AssertionError):
            r=a.enhance("helma",b)
        self.assertEqual(r["ai_status"],"private")
    def test_unavailable_model_keeps_results(self):
        q="scor exo";b=self.baseline(q)
        with patch.dict("os.environ",{"SOCIAI_AI_ADVISOR":"1"}),patch("local_advisor.cached_plan",side_effect=OSError):
            r=a.enhance(q,b)
        self.assertEqual(r["results"],b["results"])
        self.assertEqual(r["ai_status"],"fallback")
    def test_actual_payload_and_validation(self):
        candidates=[{"name":"Public helmet","category":"modular"}]
        with patch("local_advisor.lab.request",return_value={"response":json.dumps({"intent":"name","picks":[0]})}) as req:
            self.assertEqual(a.generate("helm",candidates),("name",[0]))
        args=req.call_args.args
        self.assertEqual(args[0],"http://127.0.0.1:11434")
        self.assertEqual(args[1],"/api/generate")
        self.assertEqual(args[2]["model"],"qwen2.5:7b")
        with patch("local_advisor.lab.request",return_value={"response":'{"intent":"name","picks":[99]}'}):
            with self.assertRaises(ValueError):a.generate("helm",candidates)
    def test_assist_only_second_pass(self):
        with patch.dict("os.environ",{"SOCIAI_AI_ADVISOR":"1","SOCIAI_HYBRID_PREVIEW":"0","SOCIAI_SMART_ROUTING":"0"}),patch("local_advisor.cached_plan",return_value=("cold",[])) as model:
            r=assistant.assist("Co si vzít na moto, když mi je zima?")
            self.assertTrue(r["ai_available"])
            model.assert_not_called()
            r=assistant.assist("Co si vzít na moto, když mi je zima?",use_ai=True)
            self.assertEqual(r["engine"],"ai_advisor")
            self.assertEqual(r["ai_status"],"used")
            model.assert_called_once()
    def test_vehicle_and_size_skip(self):
        with patch.dict("os.environ",{"SOCIAI_AI_ADVISOR":"1"}),patch("local_advisor.cached_plan",side_effect=AssertionError):
            self.assertTrue(assistant.assist("MT07",use_ai=True)["question"])
            self.assertTrue(assistant.assist("helma obvod hlavy 58 cm",use_ai=True)["results"])
