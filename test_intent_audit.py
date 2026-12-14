import unittest
import intent_audit as a
from isolated_env import setUpModule, tearDownModule
class IntentAuditTests(unittest.TestCase):
    def test_classify_and_margin(self):
        p={"cold":[[1.,0.]],"heat":[[0.,2.]],"other":[[-1.,0.]]}
        label,score,margin,next_label=a.classify([3.,0.],p)
        self.assertEqual(label,"cold")
        self.assertEqual(score,1.)
        self.assertEqual(margin,1.)
        self.assertEqual(next_label,"heat")
    def test_dimensions_and_zero(self):
        with self.assertRaises(ValueError):a.unit([0.,0.])
        with self.assertRaises(ValueError):a.classify([1.,0.],{"a":[[1.]],"b":[[1.,0.]]})
    def test_prototypes_distinct_from_diagnostics(self):
        queries={q.casefold() for _,q,_ in a.audit.ADVICE}|{q.casefold() for _,q in a.CONTRAST}
        self.assertFalse(queries&{x.casefold() for examples in a.PROTOTYPES.values() for x in examples})
        self.assertEqual(len(a.CONTRAST),10)
