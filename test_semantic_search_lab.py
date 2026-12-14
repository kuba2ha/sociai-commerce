import unittest,json
from unittest.mock import patch
import semantic_search_lab as s
import discovery as d
from isolated_env import setUpModule, tearDownModule

class SemanticSearchLabTests(unittest.TestCase):
    def setUp(self):
        self.rows=[
            d.product("a","Fiktivní A","SOCIAI LAB","base",500,description="Odvod potu",group="group-a"),
            d.product("b","Fiktivní B","SOCIAI LAB","base",600,description="Odvod potu",group="group-a"),
            d.product("c","Fiktivní C","SOCIAI LAB","gloves",900,description="Zimní rukavice"),
            d.product("private","Private","Test","base",900,kind="owner_upload")]
    def test_dense_has_no_lexical_prefilter(self):
        params=s.dense_params("sociai_preview_test",[0.1,0.2])
        self.assertEqual(params["q"],"*")
        self.assertNotIn("filter_by",params)
        self.assertNotIn("query_by",params)
        self.assertIn("embedding:",params["vector_query"])
        for invalid in ([],[float("nan")],[True]):
            with self.assertRaises(ValueError):s.dense_params("test",invalid)
    def test_restore_source_and_exclude_private_unknown(self):
        hits={"hits":[{"document":{"id":i,"price":0}} for i in ("a","private","unknown","a","b","c")]}
        rows=s.candidate_rows(hits,self.rows)
        self.assertEqual([r["sku"] for r in rows],["a","b","c"])
        self.assertEqual(rows[0]["price"],500)
        self.assertEqual([r["sku"] for r in s.shortlist(rows)],["a","c"])
    def test_model_selection_validation(self):
        for bad in ({"picks":[True]},{"picks":[4]},{"picks":[0,0]},{"picks":[-1]},{"picks":[],"claim":"x"},{}):
            with self.assertRaises(ValueError):s.validate_picks(bad,3)
        self.assertEqual(s.validate_picks({"picks":[]},3),[])
    def test_loopback_retrieval_and_selection(self):
        results={"results":[{"hits":[{"document":{"id":"a"}},{"document":{"id":"c"}}]}]}
        with patch("hybrid_lab.request",side_effect=[{"embeddings":[[0.1,0.2]]},results,{"response":json.dumps({"picks":[1]})}]) as request:
            candidates,_=s.retrieve("potím se","test-key","test",self.rows)
            self.assertEqual([r["sku"] for r in candidates],["a","c"])
            chosen=s.rerank("zima",candidates)
            self.assertEqual([r["sku"] for r in chosen],["c"])
            self.assertEqual([c.args[:2] for c in request.call_args_list],[(s.lab.OL,"/api/embed"),(s.lab.TS,"/multi_search"),(s.lab.OL,"/api/generate")])
            prompt=json.loads(request.call_args_list[2].args[2]["prompt"])
            self.assertEqual(len(prompt["candidates"]),2)
            self.assertNotIn("private",str(prompt))

    def test_compact_plan_and_missing_topic(self):
        with patch("hybrid_lab.request",return_value={"response":json.dumps({"categories":["base"],"search":"funkcni pradlo odvod potu"}),"eval_duration":1000000000}) as request:
            cats,q,stats=s.plan_query("V létě se mi lepí kombinéza na tělo")
            self.assertEqual((cats,q),(["base"],"funkcni pradlo odvod potu"))
            self.assertEqual(stats["timing_ms"]["eval_duration"],1000)
            payload=request.call_args.args[2]
            self.assertNotIn("candidates",json.loads(payload["prompt"]))
            self.assertEqual(payload["options"]["num_ctx"],1024)
            self.assertEqual(s.plan_query("Hledám olej 10W-40 JASO MA2.")[0],[])
            self.assertEqual(request.call_count,1)
    def test_category_filter_and_source_check(self):
        params=s.dense_params("test",[0.1,0.2],["gloves","base"])
        self.assertEqual(params["filter_by"],"category:=[base,gloves]")
        with self.assertRaises(ValueError):s.dense_params("test",[0.1],["bogus"])
        hits={"results":[{"hits":[{"document":{"id":"a"}},{"document":{"id":"c"}}]}]}
        with patch("hybrid_lab.request",side_effect=[{"embeddings":[[0.1,0.2]]},hits]):
            rows,_=s.retrieve("zimni rukavice","test-key","test",self.rows,["gloves"])
            self.assertEqual([r["sku"] for r in rows],["c"])
    def test_plan_rejects_bad_shape(self):
        for plan in ({"categories":["tyres"],"search":"pneu"},{"categories":["base","base"],"search":"triko"},{"categories":["base"],"search":""},{"categories":[],"search":False},{"categories":["base"],"search":"x"*141}):
            with self.subTest(plan=plan),self.assertRaises(ValueError):s.validate_plan(plan)
