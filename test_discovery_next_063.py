"""0.6.3: a problem with an owned product is not a purchase. Developer-authored variations,
negatives and ambiguous cases; not relevance proof, not seller judgments."""
import unittest

from discovery_next import adaptive, knowledge, language, queryplan
from discovery_next.search import Index
from isolated_env import setUpModule, tearDownModule  # noqa: F401
from test_discovery_next import product, variant

PRODUCTS = [
    product("H1", "integral", pinlock_included=True, color="bílá", variants=[variant("H1-V", price=4200, stock=3)]),
    product("H2", "modular", pinlock_included=True, color="černá", variants=[variant("H2-V", price=7800, stock=2)]),
    product("H3", "open", pinlock_included=False, glasses_ready=True),
    product("G1", "gloves", water_protection="waterproof", water_protection_scope="whole_product"),
    product("G2", "gloves"),
    product("GL", "gloves", season="winter", insulated=True),
]
INDEX = Index(knowledge.SYNTHETIC, PRODUCTS)

COMPLAINTS = (
    "zamlžuje se mi plexi na helmě", "zahmlieva sa mi prilba", "mlží se mi plexi", "plexi se mi mlží",
    "moje helma se mlží", "mám helmu, která se mlží", "zamlžuje se mi štít na přilbě", "rosí se mi plexi",
    "zahmlieva sa mi hledi", "stará helma se mi mlží", "nové plexi se mi mlží",
)
PURCHASES = (
    "chci helmu, co se nebude zamlžovat", "nová helma, ať se mi nemlží", "helma proti mlžení", "helma co se nemlží",
    "prilba aby sa nehmlila", "aby se mi nemlžil štít", "helma, ve které se mi nebude mlžit plexi",
    "hledám helmu, protože se mi mlží stará", "mlží se mi plexi, chci novou helmu", "zahmlieva sa mi prilba, chcem novú",
)


def kinds(query):
    return {r.kind: r.value for r in queryplan.parse(query, INDEX.vocabulary).requirements}


class IntentSplitTests(unittest.TestCase):
    def test_a_symptom_on_an_owned_helmet_is_a_complaint_not_an_anti_fog_need(self):
        for query in COMPLAINTS:
            with self.subTest(query=query):
                found = kinds(query)
                self.assertEqual(found.get("complaint"), "fog")
                self.assertNotIn("anti_fog", found)

    def test_explicit_wishes_stay_purchases_in_czech_and_slovak(self):
        for query in PURCHASES:
            with self.subTest(query=query):
                found = kinds(query)
                self.assertNotIn("complaint", found)
                self.assertTrue(found.get("anti_fog"))

    def test_other_clear_ownership_complaints(self):
        for query, kind in (("promokají mi rukavice", "wet_gloves"), ("moje rukavice propouštějí vodu", "wet_gloves"),
                            ("rukavice mi promokají", "wet_gloves"), ("tlačí mi brýle v helmě", "glasses"),
                            ("brýle mě tlačí v helmě", "glasses")):
            with self.subTest(query=query):
                self.assertEqual(kinds(query).get("complaint"), kind)

    def test_a_bare_need_without_ownership_stays_a_shopping_need(self):
        for query in ("zebou mě prsty", "v zimě mi mrznou ruce", "nepromokavé rukavice", "helma pro brýle",
                      "rukavice do deště"):
            with self.subTest(query=query):
                self.assertNotIn("complaint", kinds(query))

    def test_symptom_words_never_stay_unread_next_to_a_purchase(self):
        for query in ("promokají mi rukavice, chci nové nepromokavé", "tlačí mi brýle, chci novou helmu"):
            with self.subTest(query=query):
                self.assertEqual(adaptive.Adaptive(INDEX).respond(query, 5)[0]["understood"]["unresolved"], [])

    def test_wished_forms_are_not_symptoms(self):
        for text in ("nemlzi se mi", "aby se mi nemlzilo", " proti mlzeni "):
            self.assertIsNone(language.complaint(text), text)


class ClarificationTests(unittest.TestCase):
    def setUp(self):
        self.service = adaptive.Adaptive(INDEX)

    def ask(self, query):
        return self.service.respond(query, 10)[0]

    def test_both_reported_false_confirmations_now_ask_and_show_nothing(self):
        for query in ("zamlžuje se mi plexi na helmě", "zahmlieva sa mi prilba"):
            with self.subTest(query=query):
                public = self.ask(query)
                self.assertEqual(public["status"], "ambiguous_intent")
                self.assertEqual(public["results"], [])
                self.assertEqual(public["total_confirmed"], 0)
                self.assertIn("už máte", public["question"])

    def test_wording_makes_no_cure_or_compatibility_claim(self):
        public = self.ask("zamlžuje se mi plexi na helmě")
        text = " ".join([public["message"], public["question"]] + [s["confirmation"] for s in public["suggestions"]]).lower()
        for banned in ("spolehlivě", "vyřeší", "zaručuje se", "sedí na", "kompatibiln"):
            self.assertNotIn(banned, text)

    def test_the_button_runs_the_original_words_plus_an_explicit_purchase(self):
        for query in ("zamlžuje se mi plexi na helmě", "zahmlieva sa mi prilba", "mlží se mi plexi"):
            with self.subTest(query=query):
                option = self.ask(query)["suggestions"][0]
                self.assertTrue(option["query"].startswith(query))
                follow = self.ask(option["query"])
                self.assertEqual(follow["status"], "confirmed")
                self.assertEqual({r["id"] for r in follow["results"]}, {"H1", "H2"})
                self.assertEqual(option["verified_count"], follow["total_confirmed"])

    def test_budget_and_exclusions_survive_the_question_and_the_answer(self):
        query = "zamlžuje se mi plexi na helmě do 5000 bez černé"
        public = self.ask(query)
        self.assertEqual({r["kind"] for r in public["understood"]["requirements"]}, {"price_max", "color"})
        follow = self.ask(public["suggestions"][0]["query"])
        self.assertEqual({r["id"] for r in follow["results"]}, {"H1"})
        tight = self.ask("zamlžuje se mi plexi na helmě do 1000")
        self.assertEqual(tight["suggestions"], [])  # no verified follow-up, so no button

    def test_wet_gloves_and_glasses_ask_first_and_keep_their_answer_verified(self):
        gloves = self.ask("promokají mi rukavice")
        self.assertEqual((gloves["status"], gloves["results"]), ("ambiguous_intent", []))
        self.assertEqual({r["id"] for r in self.ask(gloves["suggestions"][0]["query"])["results"]}, {"G1"})
        glasses = self.ask("tlačí mi brýle v helmě")
        self.assertEqual((glasses["status"], glasses["results"]), ("ambiguous_intent", []))
        self.assertEqual({r["id"] for r in self.ask(glasses["suggestions"][0]["query"])["results"]}, {"H3"})

    def test_explicit_purchase_despite_ownership_confirms_helmets_with_a_pinlock(self):
        for query in ("mám helmu, která se mlží, chci novou do 6000", "zahmlieva sa mi prilba, chcem novú"):
            with self.subTest(query=query):
                public = self.ask(query)
                self.assertEqual(public["status"], "confirmed")
                self.assertTrue(public["results"])
                self.assertTrue(all(r["id"] in ("H1", "H2") for r in public["results"]))

    def test_no_helmet_type_purchase_wording_is_not_overconfident(self):
        public = self.ask("proti mlžení")
        self.assertNotIn("spolehlivě", public["message"])


class SlovakFormTests(unittest.TestCase):
    def test_slovak_wishes_with_the_new_forms_are_read_completely(self):
        service = adaptive.Adaptive(INDEX)
        for query in ("hľadám prilbu, ktorá sa nezahmlieva", "chcem novú prilbu proti zahmlievaniu",
                      "prilba proti zahmlievaniu do 5000"):
            with self.subTest(query=query):
                public = service.respond(query, 10)[0]
                self.assertEqual((public["status"], public["understood"]["unresolved"]), ("confirmed", []))
                self.assertTrue(all(r["id"] in ("H1", "H2") for r in public["results"]))

    def test_glasses_wearers_is_the_glasses_requirement_and_nothing_else(self):
        self.assertEqual(kinds("helma pro nositele brýlí"), {"glasses_ready": True})
        self.assertNotIn("glasses_ready", kinds("helma pro nositele"))

    def test_an_unread_ownership_word_still_abstains(self):
        public = adaptive.Adaptive(INDEX).respond("mám starou helmu a mlží se mi, chci novou do 7000", 10)[0]
        self.assertEqual((public["status"], public["results"]), ("missing_attribute", []))
        self.assertIn("starou", public["message"])


class CatalogueFactsTests(unittest.TestCase):
    def test_unknown_pinlock_is_never_shown_as_anti_fog(self):
        public = adaptive.Adaptive(INDEX).respond("helma proti mlžení", 10)[0]
        self.assertNotIn("H3", {r["id"] for r in public["results"]})

    def test_a_negated_colour_chip_is_one_word(self):
        chips = adaptive.Adaptive(INDEX).respond("helma bez černé", 10)[0]["chips"]
        self.assertIn("ne barva černá", [c["label"] for c in chips])


if __name__ == "__main__":
    unittest.main()
