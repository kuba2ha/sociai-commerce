import unittest,tempfile,json
from pathlib import Path
from unittest.mock import patch
import structured_assortment as s
import discovery_assistant as a
from isolated_env import setUpModule, tearDownModule

class StructuredAssortmentTests(unittest.TestCase):
    def setUp(self):
        self.data=s.load(s.SAMPLE,True)
    def test_exact_contrast_pairs(self):
        for topic,q,sku in [
            ("oil","olej 10w-40 jaso ma2","015"),
            ("tyres","motopneu 180/55 zr17","019"),
            ("fluid","brzdova kapalina dot 5.1","018"),
            ("chain","retezovka 525","021"),
            ("back_protector","paterak level 2 velikost m","007"),
            ("hard_luggage","hlinikovy kufr 45 l","012")]:
            with self.subTest(q=q):
                r=s.search(topic,q,self.data)
                self.assertEqual([x["sku"] for x in r],["DEMO-STRUCT-"+sku])
                self.assertFalse(r[0]["cart_allowed"])
                self.assertEqual(r[0]["source_kind"],"synthetic_demo")
    def test_unknown_and_constraints(self):
        self.assertEqual(s.search("oil","olej 10w-60",self.data),[])
        self.assertEqual(s.search("back_protector","paterak level 2 pod 1790 kc",self.data),[])
        self.assertEqual(s.search("back_protector","paterak level 2 velikost xs",self.data),[])
        self.assertEqual(s.search("heated","vyhrivana vesta",self.data),[])
        self.assertIsNone(s.search("tyres","motopneu 180/55 zr17 na mt07 2020",self.data))
        self.assertIsNone(s.search("oil","olej 10w-40 bez aditiv",self.data))
    def test_integration_opt_in(self):
        with patch.dict("os.environ",{"SOCIAI_STRUCTURED_ASSORTMENT":"0"}):
            self.assertFalse(a.assist("Motopneu 180/55 ZR17")["results"])
        with patch.dict("os.environ",{"SOCIAI_STRUCTURED_ASSORTMENT":"1"}),patch("structured_assortment.rows",return_value=self.data):
            r=a.assist("Motopneu 180/55 ZR17",use_ai=True)
            self.assertEqual(r["engine"],"structured_catalogue")
            self.assertEqual(len(r["results"]),1)
            self.assertFalse(r["ai_available"])
            self.assertFalse(a.assist("Motopneu 180/55 ZR17 na MT07 2020")["results"])
    def test_invalid_source_and_duplicate_rejected(self):
        x=json.loads(s.SAMPLE.read_text(encoding="utf-8").splitlines()[0])
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"test.jsonl"
            for change in ({"source":""},{"price":-1},{"stock":True},{"heads":["olej"]},{"specs":{"unknown":"x"}}):
                p.write_text(json.dumps(dict(x,**change)),encoding="utf-8")
                with self.assertRaises(ValueError):s.load(p,True)
            p.write_text(json.dumps(x)+"\n"+json.dumps(x),encoding="utf-8")
            with self.assertRaises(ValueError):s.load(p,True)
    def test_local_replaces_sample(self):
        with patch("structured_assortment.load",return_value=()) as loader:
            s.cached.cache_clear()
            try:s.cached((1,1),(2,2))
            finally:s.cached.cache_clear()
            loader.assert_called_once_with(s.LOCAL)
