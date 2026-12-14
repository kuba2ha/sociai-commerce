import re
import unittest
from unittest.mock import patch
import relevance_audit as r
import performance_audit as a
from isolated_env import setUpModule, tearDownModule

class RelevanceAuditTests(unittest.TestCase):
    def test_frozen_suite(self):
        cases=r.cases()
        self.assertEqual(len(cases),80)
        self.assertEqual(len({a.d.norm(c[1]) for _,c in cases}),80)
        self.assertFalse({a.d.norm(c[1]) for _,c in cases}&{a.d.norm(c[1]) for c in a.CASES})
        self.assertEqual(r.name_cases(),r.name_cases())
        for group in ("prefix","one_edit","two_edits"):
            self.assertEqual(sum(g==group for g,c in cases),20)
    def test_target_provenance_and_digits(self):
        ids={x["sku"] for x in a.advisor.public_rows() if x["source_kind"]=="public_demo"}
        originals=dict(r.ANCHORS)
        for group,case in r.name_cases():
            sku=next(iter(case[2]))
            self.assertIn(sku,ids)
            self.assertNotEqual(case[1],originals[sku])
            self.assertEqual(re.findall(r'\b[a-z0-9]*\d[a-z0-9]*\b',case[1]),re.findall(r'\b[a-z0-9]*\d[a-z0-9]*\b',originals[sku]))
    def test_heat_rejects_winter(self):
        case=("heat","x",None)
        row={"category":"base","name":"funkční triko","description":"Odvod potu.","winter":True}
        self.assertTrue(a.score(case,{"results":[row]}))
        self.assertFalse(r.strict_score(case,{"results":[row]}))
        self.assertTrue(r.strict_score(case,{"results":[dict(row,winter=False)]}))
    def test_first_pass_only(self):
        case=("name","x",{"A"})
        response={"results":[{"sku":"A","name":"Example"}],"ai_available":True}
        with patch("performance_audit.assistant.assist",return_value=response) as call:
            actual=a.measure(case,"smart",second_pass=False)
        call.assert_called_once_with("x")
        self.assertTrue(actual["needs_ai"])
        self.assertEqual(actual["second_ms"],0)
        self.assertTrue(actual["ok"])
