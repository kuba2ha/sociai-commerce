import unittest
from unittest.mock import patch
import moto_domain as m
import moto_domain_audit as audit
import discovery_assistant as assistant
import discovery as d
import local_advisor as advisor
from isolated_env import setUpModule, tearDownModule

class MotoDomainTests(unittest.TestCase):
    def setUp(self):
        flags=patch.dict('os.environ',{'SOCIAI_STRUCTURED_ASSORTMENT':'0','SOCIAI_HYBRID_PREVIEW':'0','SOCIAI_AI_ADVISOR':'0','SOCIAI_SEMANTIC_SUGGESTIONS':'0'})
        flags.start();self.addCleanup(flags.stop)
    def test_domain_map_and_generated_cases(self):
        self.assertGreaterEqual(len(m.TOPICS),60)
        self.assertEqual(len(m.BY_ID),len(m.TOPICS))
        self.assertGreater(len(m.EXACT),200)
        cases=list(audit.generated())
        self.assertGreater(len(cases),5000)
        self.assertEqual(len({q for _,_,q in cases}),len(cases))
        groups,failures=audit.evaluate(cases)
        self.assertFalse(failures,failures[:10])
    def test_explicit_category_not_feature(self):
        for q,topic in [
            ("helma s pinlockem","helmet"),("helma s airbagem","helmet"),
            ("bunda s chranici","jacket"),("boty do deste","boots"),
            ("vzduchovy filtr na MT07 2020","air_filter"),
            ("olejovy filtr na MT07 2020","oil_filter"),
            ("drzak telefonu na MT07 2020","phone_mount"),
            ("brzdove kotouce na MT07 2020","discs"),
            ("brzdove desticky na MT07 2020","brakes"),
            ("plexi do helmy LS2 FF902","visor")]:
            with self.subTest(q=q):
                self.assertEqual(m.recognize(q)[0],topic)
        self.assertIsNone(m.preview_action("helma s pinlockem"))
        self.assertIsNone(m.preview_action("bunda s chranici"))
    def test_no_invented_fitment_or_wrong_accessory(self):
        with patch("hybrid_lab.request",side_effect=AssertionError("unexpected AI")) as service:
            state=assistant.assist("MT07 2020")["context"]
            for q,topic in [
                ("vzduchový filtr na MT07 2020","air_filter"),
                ("držák mobilu na MT07 2020","phone_mount"),
                ("brzdové kotouče na MT07 2020","discs"),
                ("motopneu 180/55 ZR17","tyres"),
                ("olej 10W-40","oil"),
                ("baterie YTX9-BS","battery"),
                ("pinlock na LS2 FF902","pinlock"),
                ("kombinéza na okruh","suit"),
                ("páteřák level 2","back_protector"),
                ("vyhřívané rukavice","heated"),
                ("reklamace interkomu","returns")]:
                with self.subTest(q=q):
                    r=assistant.assist(q,state,use_ai=True)
                    self.assertEqual(r.get("domain_topic"),topic)
                    self.assertFalse(r["results"])
                    self.assertFalse(r["ai_available"])
            service.assert_not_called()
    def test_equivalent_preserves_qualifiers(self):
        self.assertEqual(m.equivalent_query("motoboty do 3000 kc velikost 44"),"boty do 3000 kc velikost 44")
        self.assertEqual(m.equivalent_query("integrala bez plexi do 5000 kc"),"integralni helma bez plexi do 5000 kc")
        self.assertEqual(m.equivalent_query("ls2 ff909"),"ls2 ff909")
        self.assertEqual(m.equivalent_query("kevlarove rifle"),"kevlarove rifle")
    def test_existing_product_searches(self):
        rows=tuple(advisor.public_rows())
        with patch("discovery.catalogue",return_value=rows),patch.dict("os.environ",{"SOCIAI_PREPARED_SEARCH":"1","SOCIAI_HYBRID_PREVIEW":"0","SOCIAI_AI_ADVISOR":"0"}):
            for q,category,limit in [
                ("motoboty do 4000 kc","boots",4000),
                ("bundicka do 5000 kc","jacket",5000),
                ("integrala do 3000 kc","integral",3000),
                ("intercom do 5000 kc","intercom",5000),
                ("podhelmovka do 1000 kc","neck",1000)]:
                with self.subTest(q=q):
                    r=assistant.assist(q)
                    self.assertTrue(r["results"],r)
                    self.assertTrue(all(x["category"]==category and x["price"]<=limit for x in r["results"]))

    def test_missing_part_typos_do_not_return_other_parts(self):
        for q,topic in [("vzduhcovy filtr na MT07 2020","air_filter"),("brzdove kotoce na MT07 2020","discs"),("motopenu 180/55 ZR17","tyres")]:
            # Only generated single deletion/transposition variants are promised.
            with self.subTest(q=q):
                r=assistant.assist(q,use_ai=True)
                self.assertEqual(r.get("domain_candidate"),topic,r)
                self.assertFalse(r["results"])
                self.assertFalse(r["ai_available"])
