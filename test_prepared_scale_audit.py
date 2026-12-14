import unittest
from unittest.mock import patch
import prepared_scale_audit as p
from isolated_env import setUpModule, tearDownModule

class PreparedScaleAuditTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows=p.scale.make_corpus(700)
        cls.snapshot=p.d.PreparedCatalogue(cls.rows)
    def test_workload_and_parity_subset(self):
        cases=p.workload(self.rows)
        self.assertEqual(len(cases),81)
        self.assertEqual(len({c[1] for g,c in cases}),81)
        self.assertEqual(cases,p.workload(self.rows))
        subset=p.parity_cases(cases)
        self.assertEqual({g for g,c in subset},{g for g,c in cases})
        self.assertEqual(len(subset),14)
    def test_first_and_repeat_identical(self):
        cases=p.parity_cases(p.workload(self.rows))
        a,ar=p.first_pass(self.snapshot,cases)
        b,br=p.serial(self.snapshot,cases)
        self.assertEqual(ar,br)
        self.assertEqual([x[3] for x in a],[x[3] for x in b])
    def test_extended_generator(self):
        rows=p.scale.make_corpus(10001)
        self.assertEqual(len(rows),10001)
        self.assertEqual(len({r["sku"] for r in rows}),10001)
        with self.assertRaises(ValueError):p.scale.make_corpus(170001)
    def test_extra_constraint_checks(self):
        for _,case in p.EXTRA:
            with self.subTest(q=case[1]):
                self.assertTrue(p.audit.score(case,p.d.search(case[1],prepared=self.snapshot)))
