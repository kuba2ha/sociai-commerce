import unittest
import hybrid_lab as h
from isolated_env import setUpModule, tearDownModule
class HybridLabTests(unittest.TestCase):
    def test_public_only(self):
        r=h.corpus()
        self.assertTrue(r)
        self.assertFalse(any(x["source_kind"]=="owner_upload" for x in r))
        self.assertEqual(len(r),len({x["id"] for x in r}))
    def test_price(self):
        c=h.CASES[0]
        self.assertTrue(h.passes({"category":"open","price":1999},c))
        self.assertFalse(h.passes({"category":"open","price":2001},c))
        self.assertFalse(h.passes({"category":"open","price":-1},c))
    def test_numeric_typos_disabled(self):
        p=h.search_params("test","LS2 ff 902",[0.1,0.2])
        self.assertFalse(p["enable_typos_for_numerical_tokens"])
        self.assertFalse(p["enable_typos_for_alpha_numerical_tokens"])
        self.assertIn("embedding:",p["vector_query"])
    def test_schema_dimension(self):
        self.assertEqual(h.schema("test",1024)["fields"][-1]["num_dim"],1024)
    def test_metric_empty(self):
        self.assertEqual(h.measure(h.CASES[0],[]),0)
