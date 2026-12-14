import unittest
import semantic_guard_audit as guard
import local_advisor as advisor
from isolated_env import setUpModule, tearDownModule

class SemanticGuardAuditTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows=advisor.public_rows()
    def test_numeric_and_explicit_constraints_are_blocked(self):
        for q in ["Chci helmu do 3000 korun","Potřebuji bundu bez vložky","Hledám helmu Schuberth C5","Hledám rukavice značky RST","Potřebuji nepromokavou bundu velikost XL"]:
            with self.subTest(q=q):
                label,reason=guard.accept(q,("cold",.99,.99,"rain"),self.rows)
                self.assertIsNone(label)
                self.assertNotEqual(reason,"accepted")
    def test_thresholds(self):
        q="Jak se na motorce v chladném počasí zahřát?"
        self.assertEqual(guard.accept(q,("cold",.75,.10,"rain"),self.rows),("cold","accepted"))
        self.assertEqual(guard.accept(q,("cold",.62,.10,"rain"),self.rows),(None,"low_similarity"))
        self.assertEqual(guard.accept(q,("cold",.75,.03,"rain"),self.rows),(None,"ambiguous"))
        self.assertEqual(guard.accept(q,("other",.85,.10,"rain"),self.rows),(None,"other_label"))
    def test_conflicting_needs(self):
        self.assertEqual(guard.gate("Na cestě je mi zima i horko, co dělat?",self.rows),"multiple_needs")
    def test_heat_products_not_winter(self):
        result=guard.recommendations("Co si obléct když se potím?", "heat",self.rows)
        self.assertIsNotNone(result)
        self.assertTrue(result[0])
        self.assertTrue(all(not r["winter"] and r["category"]=="base" and not r["cart_allowed"] for r in result[0]))
    def test_fresh_suite_integrity(self):
        q={guard.d.norm(t) for _,t in guard.FRESH}
        old={guard.d.norm(t) for _,t,_ in guard.relevance.ADVICE}|{guard.d.norm(t) for _,t in guard.original.CONTRAST}
        self.assertEqual(len(q),30)
        self.assertFalse(q&old)
        self.assertEqual(sum(label=="other" for label,_ in guard.FRESH),15)
