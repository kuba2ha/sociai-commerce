import unittest
from unittest.mock import patch
import os
import performance_audit as a
from isolated_env import setUpModule, tearDownModule

class AuditTests(unittest.TestCase):
    def test_reference_ids_exist(self):
        rows=a.advisor.public_rows()
        ids={r["sku"] for r in rows}
        for kind,q,target in a.CASES:
            if kind=="name":
                self.assertTrue(target.issubset(ids),q)
    def test_scores(self):
        self.assertTrue(a.score(("name","x",{"A"}),{"results":[{"sku":"A"}]}))
        self.assertFalse(a.score(("name","x",{"A"}),{"results":[{"sku":"B"}]*5+[{"sku":"A"}]}))
        self.assertTrue(a.score(("unknown","x",None),{"results":[]}))
        self.assertFalse(a.score(("budget","x",2000),{"results":[{"category":"modular","price":2001}]}))
        self.assertFalse(a.score(("budget","x",2000),{"results":[]}))
    def test_percentile(self):
        self.assertEqual(a.percentile95(list(range(1,21))),19)
        self.assertIsNone(a.percentile95([]))
    def test_modes_and_environment(self):
        case=("name","abc",{"A"})
        response={"results":[{"sku":"A","name":"Example"}],"ai_available":True}
        with patch.dict(os.environ,{"SOCIAI_AI_ADVISOR":"original","SOCIAI_HYBRID_PREVIEW":"original"}),patch("performance_audit.assistant.assist",return_value=response) as call:
            self.assertTrue(a.measure(case,"rules")["ok"])
            call.assert_called_once_with("abc")
            call.reset_mock()
            self.assertTrue(a.measure(case,"llm")["ok"])
            self.assertEqual(call.call_count,2)
            self.assertEqual(call.call_args.kwargs,{"use_ai":True})
            self.assertEqual(os.environ["SOCIAI_AI_ADVISOR"],"original")
            self.assertEqual(os.environ["SOCIAI_HYBRID_PREVIEW"],"original")
    def test_measure_observes_real_request_boundary(self):
        case=("unknown","x",None)
        def run(q):
            a.lab.request(a.lab.OL,"/api/embed",{})
            return {"results":[]}
        with patch("performance_audit.assistant.assist",side_effect=run),patch("hybrid_lab.request",return_value={"load_duration":2000000}):
            r=a.measure(case,"hybrid")
        self.assertEqual(len(r["calls"]),1)
        self.assertEqual(r["calls"][0]["kind"],"embedding")
        self.assertEqual(r["calls"][0]["load_duration"],2)
        self.assertTrue(r["calls"][0]["ok"])
