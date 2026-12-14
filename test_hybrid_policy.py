import unittest
from unittest.mock import patch
import hybrid_lab as h
import hybrid_policy as p
from isolated_env import setUpModule, tearDownModule

class GuardedLabTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows=h.corpus()
    def eligible(self,q):
        return p.candidates(self.rows,p.plan(q,self.rows))
    def test_budget(self):
        r=self.eligible("hemla do 2")
        self.assertTrue(r)
        self.assertTrue(all(x["category"] in p.HELMETS and 0<=x["price"]<=2000 for x in r))
    def test_exact_brand(self):
        r=self.eligible("shrk do 5000")
        self.assertTrue(r)
        self.assertTrue(all(h.d.norm(x["brand"])=="shark" and 0<=x["price"]<=5000 for x in r))
    def test_exact_model(self):
        r=self.eligible("LS2 ff 902")
        self.assertEqual(len(r),1)
        self.assertFalse(self.eligible("LS2 ff 903"))
    def test_glasses(self):
        r=self.eligible("helma na dalnici pro cloveka s brylemi")
        self.assertTrue(r)
        self.assertTrue(all(x["glasses"] and x["category"] in {"modular","integral"} for x in r))
    def test_cold(self):
        r=self.eligible("rukavcie na zimu")
        self.assertTrue(r)
        self.assertTrue(all(x["category"]=="gloves" and x["winter"] for x in r))
    def test_sweat_evidence(self):
        r=self.eligible("hodne se potim v kombineze")
        self.assertTrue(r)
        self.assertTrue(all(x["category"]=="base" and p.evidence(x,"heat") for x in r))
    def test_rain_no_inference(self):
        self.assertFalse(p.evidence({"name":"Moto bunda","description":"Letni cestovni bunda"},"rain"))
        self.assertFalse(p.evidence({"name":"Moto bunda","description":"Neni nepromokava"},"rain"))
        self.assertTrue(all(p.evidence(x,"rain") for x in self.eligible("chci jezdit v desti")))
    def test_blocked(self):
        for q in ["Kawasaki Z900 2023","helma bez plexi","helma do 2 kg","zzqxwv","helma od 2000 kc"]:
            self.assertFalse(self.eligible(q),q)
    def test_single_expected_item(self):
        case=next(c for c in h.CASES if c[0]=="LS2 ff 902")
        r=self.eligible(case[0])
        self.assertEqual(h.measure(case,r),.2)
        self.assertEqual(h.evaluate(case,r,self.rows)["coverage"],1)
        self.assertEqual(h.evaluate(case,r,self.rows)["precision"],1)
    def test_backend_cannot_bypass(self):
        allowed=self.eligible("hemla do 2")
        foreign=next(r for r in self.rows if r["category"]=="jacket")
        self.assertEqual(p.rank_hits([foreign,allowed[0]],allowed),[allowed[0]])
    def test_exact_no_service_call(self):
        with patch("hybrid_lab.request",side_effect=AssertionError),patch("hybrid_lab.embed",side_effect=AssertionError):
            r,_=h.guarded("lab","LS2 ff 902",self.rows,"fake")
        self.assertEqual(len(r),1)
    def test_prefilter(self):
        allowed=self.eligible("hemla do 2")
        with patch("hybrid_lab.embed",return_value=[[0.1,0.2]]),patch("hybrid_lab.request",return_value={"results":[{"hits":[{"document":r} for r in allowed]}]}) as request:
            r,_=h.guarded("lab","hemla do 2",self.rows,"fake")
        filt=request.call_args.args[2]["searches"][0]["filter_by"]
        self.assertTrue(filt.startswith("lab_key:["))
        self.assertTrue(all(x in allowed for x in r))
