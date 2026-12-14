import unittest
from unittest.mock import patch
import moto_query_plan as plan
import moto_domain as domain
import discovery_assistant as assistant
import discovery as d
import local_advisor as advisor
from isolated_env import setUpModule, tearDownModule

class MotoQueryPlanTests(unittest.TestCase):
    def test_expanded_taxonomy(self):
        self.assertGreaterEqual(len(domain.TOPICS),110)
        self.assertGreaterEqual(len(domain.EXACT),450)
    def test_explicit_and_nonleading_subjects(self):
        for q,topic in [
            ("Dámská bunda s chrániči loktů","jacket"),
            ("Měřím 190 cm a hledám přilbu","helmet"),
            ("Chci levný páteřák level 2","back_protector"),
            ("Mám MT07 2020 a sháním vzduchový filtr","air_filter"),
            ("Hledám přední brzdový kotouč na MT07 2020","discs"),
            ("Helma s pinlockem","helmet"),
            ("Zámek na kotouč s alarmem","lock"),
            ("Motorový olej 10W-40","oil"),
            ("Olej do vidlic 10W","fork_oil"),
            ("Pneu 180/55 ZR17","tyres"),
            ("Nabíječka motobaterie","charging"),
            ("Hliníkový kufr","hard_luggage")]:
            with self.subTest(q=q):
                self.assertEqual(plan.analyze(q)["topic"],topic)
    def test_multiple_attributes_and_exclusions(self):
        p=plan.analyze("Dámská textilní bunda na Alpy s membránou a odvětráním bez vložky do 5000 Kč velikost M")
        self.assertEqual(p["topic"],"jacket")
        self.assertTrue({"waterproof","ventilation"}.issubset(p["features"]))
        self.assertIn("textile",p["materials"])
        self.assertIn("touring",p["riding"])
        self.assertTrue(p["has_exclusions"])
        self.assertEqual(p["price_expressions"],["do 5000 kc"])
        self.assertEqual(p["specs"]["size"],["velikost m"])
    def test_exact_specifications(self):
        for q,key,value in [
            ("Pneu 180/55 ZR17","tyre_size","180/55 zr17"),
            ("Olej 10W-40 JASO MA2","viscosity","10w-40"),
            ("Olej 10W-40 JASO MA2","oil_standard","jaso ma2"),
            ("Brzdová kapalina DOT 5.1","brake_fluid","dot 5.1"),
            ("Řetězovka 525","chain_pitch","525"),
            ("Helma ECE 22.06","helmet_standard","ece 22.06"),
            ("Páteřák level 2","protection_level","level 2"),
            ("Motobaterie YTX9-BS","battery_code","ytx9-bs")]:
            with self.subTest(q=q):self.assertIn(value,plan.analyze(q)["specs"][key])
        self.assertNotIn("chain_pitch",plan.analyze("helma obvod 520 mm")["specs"])
    def test_implied_needs_are_candidates_not_claims(self):
        p=plan.analyze("Mlží se mi hledí v helmě")
        self.assertIsNone(p["topic"])
        self.assertIn(("fogging",["pinlock","visor"]),p["needs"])
        p=plan.analyze("Jak mám mluvit se spolujezdcem za jízdy")
        self.assertIn(("communication",["intercom"]),p["needs"])
    def test_missing_requests_do_not_return_unrelated_fitment(self):
        state=assistant.assist("MT07 2020")["context"]
        for q,topic in [
            ("Mám MT07 2020 a sháním vzduchový filtr","air_filter"),
            ("Hledám přední brzdový kotouč na MT07 2020","discs"),
            ("Náhradní brzdová páčka na MT07 2020","lever"),
            ("Nabíječka motobaterie","charging"),
            ("Olej do vidlic","fork_oil")]:
            with self.subTest(q=q):
                r=assistant.assist(q,state,use_ai=True)
                self.assertEqual(r.get("domain_topic"),topic,r)
                self.assertFalse(r["results"])
                self.assertFalse(r["ai_available"])
    def test_gear_request_not_vehicle_fixture(self):
        for q in ["Bunda na Yamaha MT07 2020","Helma na Honda CB500F 2022"]:
            with self.subTest(q=q):
                r=assistant.assist(q)
                self.assertFalse(r.get("demo_fitment"))
                self.assertTrue(all(x["category"] in d.HELMETS|{"jacket"} for x in r["results"]))
    def test_supplier_plate_holder_preserved(self):
        r=assistant.assist("Držák SPZ na MT07 2020")
        self.assertEqual([x["sku"] for x in r["results"]],["SUP-motopoint-140.7108N"])
        self.assertFalse(r["results"][0]["cart_allowed"])
    def test_recovery_keeps_suffix_and_digits(self):
        self.assertEqual(domain.recovery_query("motobtoy do 3000 kc"),"boty do 3000 kc")
        self.assertEqual(domain.recovery_query("ls2 ff909"),"ls2 ff909")
        self.assertEqual(domain.recovery_query("vzduhcovy filtr mt07"),"vzduhcovy filtr mt07")

    def test_plate_holder_followups_do_not_substitute_mounts(self):
        r=assistant.assist("Držák SPZ")
        self.assertEqual(r["context"]["pending"],"model")
        r=assistant.assist("MT07",r["context"])
        self.assertEqual(r["context"]["pending"],"year")
        r=assistant.assist("2020",r["context"])
        self.assertEqual([x["sku"] for x in r["results"]],["SUP-motopoint-140.7108N"])
