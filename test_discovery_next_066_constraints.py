"""0.6.6 stabilization: typo repair never reverses a requirement; negated materials (CZ/SK),
unknown material facts, ambiguous negatives and conversation memory keep every stated condition.
Offline only: no model, no network."""
import unittest

import discovery_spell
from discovery_next import adaptive, ai_intent, knowledge, needs, queryplan
from discovery_next.search import Index
from isolated_env import setUpModule, tearDownModule  # noqa: F401
from test_discovery_next import product, variant
from test_discovery_next_066 import proposal

# "Kozene" in a product name puts "kozene" into the vocabulary: exactly what turned "nekožené" into "kožené".
PRODUCTS = [
    product("PL", "pants", model="Kozene", materials=["genuine_leather"], material_coverage_complete=True,
            gender="men", variants=[variant("PL-M", price=2400, stock=1, size="M")]),
    product("PT", "pants", model="Textilni", materials=["textile"], material_coverage_complete=True,
            gender="men", variants=[variant("PT-M", price=2200, stock=1, size="M")]),
    product("PM", "pants", model="Mix", materials=["textile", "genuine_leather"], material_coverage_complete=True,
            gender="women", variants=[variant("PM-S", price=2600, stock=1, size="S")]),
    product("PU", "pants", model="Neznamy", gender="women",  # material unknown
            variants=[variant("PU-S", price=1900, stock=1, size="S")]),
    product("PI", "pants", model="Castecny", materials=["textile"], material_coverage_complete=False,
            variants=[variant("PI-M", price=2000, stock=1, size="M")]),
    product("GT", "gloves", model="Textil", materials=["textile"], material_coverage_complete=True,
            gender="women", variants=[variant("GT-S", price=900, stock=1, size="S")]),
    product("GL", "gloves", model="Kozene", materials=["genuine_leather"], material_coverage_complete=True,
            gender="men", variants=[variant("GL-L", price=1500, stock=1, size="L")]),
    product("JW", "jacket", model="Damska", gender="women", materials=["textile"], material_coverage_complete=True,
            variants=[variant("JW-M", price=3000, stock=1, size="M")]),
    product("JM", "jacket", model="Panska", gender="men", materials=["textile"], material_coverage_complete=True,
            variants=[variant("JM-M", price=2800, stock=1, size="M")]),
]
INDEX = Index(knowledge.SYNTHETIC, PRODUCTS)
SERVICE = adaptive.Adaptive(INDEX)


def shown(query):
    public, _ = SERVICE.respond(query, 10)
    return public, {r["id"] for r in public["results"]}


class TypoRepairKeepsPolarity(unittest.TestCase):
    def test_negated_word_is_never_repaired_into_its_opposite(self):
        for typed, opposite in (("nekozene", "kozene"), ("nekozena", "kozena"), ("promokave", "nepromokave"),
                                ("neskladem", "skladem"), ("skladem", "neskladem")):
            for radius in (1, 2):
                self.assertFalse(discovery_spell.keeps_polarity(typed, opposite, radius), (typed, opposite))

    def test_unknown_polarity_is_not_repaired(self):
        # "nkozene" is one edit from "kozene" and one from "nekozene".
        self.assertFalse(discovery_spell.keeps_polarity("nkozene", "kozene", 1))
        self.assertFalse(discovery_spell.keeps_polarity("nkozene", "nekozene", 1))

    def test_ordinary_typos_are_still_repaired(self):
        self.assertTrue(discovery_spell.keeps_polarity("nepromokvae", "nepromokave", 2))
        self.assertTrue(discovery_spell.keeps_polarity("rukavcie", "rukavice", 2))
        words = ("kozene", "rukavice", "nepromokave")
        self.assertEqual(discovery_spell.corrected_word("rukavcie", words, frozenset()), "rukavice")
        self.assertEqual(discovery_spell.corrected_word("nekozene", words, frozenset()), "nekozene")
        self.assertEqual(discovery_spell.corrected_word("promokave", words, frozenset()), "promokave")

    def test_rules_repair_never_drops_ne(self):
        for query in ("kalhoty nekožené do 3000", "kalhoty nkožené", "kalhoty nekožné"):
            plan = queryplan.parse(query, INDEX.vocabulary)
            _corrected, changes = needs.repair(query, INDEX.vocabulary, plan)
            for typed, meant in changes:
                self.assertEqual(typed.startswith("ne"), meant.startswith("ne"), (query, typed, meant))
            public, _ = SERVICE.respond(query, 10)
            self.assertFalse(any(c["to"] == "kozene" for c in public["understood"]["corrections"]), query)

    def test_legacy_correction_keeps_negation(self):
        corrected, changes = discovery_spell.correct("kalhoty nekozene", ["syn kozene kalhoty"], ["syn"])
        self.assertIn("nekozene", corrected)
        self.assertFalse(any(c["to"] == "kozene" for c in changes))


class NegatedMaterials(unittest.TestCase):
    NEGATIVE = ("kalhoty nekožené do 3000", "kalhoty nekožené", "nekožené kalhoty", "nekozene kalhoty",
                "kalhoty ne kožené", "kalhoty, ale ne kožené", "kalhoty bez kůže", "kalhoty ne z kůže",
                "kalhoty jiné než kožené", "nechci kožené kalhoty", "kalhoty, ale žádné kožené",
                # Slovak
                "nohavice nekožené", "nekožené nohavice", "nohavice bez kože", "nohavice nie z kože",
                "nohavice nie kožené", "nohavice, ale nie kožené")

    def test_negated_leather_shows_only_complete_non_leather(self):
        for query in self.NEGATIVE:
            public, ids = shown(query)
            self.assertEqual(public["status"], "confirmed", query)
            self.assertEqual(ids, {"PT"}, query)  # not leather, not the mix, not unknown, not incomplete
            labels = {r["label"] for r in public["understood"]["requirements"]}
            self.assertTrue(any(label.startswith("not_material:genuine_leather") or
                                label.startswith("material:") for label in labels), query)

    def test_negation_is_kept_in_the_reading(self):
        for query in ("kalhoty nekožené", "nohavice bez kože"):
            plan = queryplan.parse(query, INDEX.vocabulary)
            leather = [r for r in plan.requirements if r.kind == "material" and r.value == "genuine_leather"]
            self.assertEqual(len(leather), 1, query)
            self.assertTrue(leather[0].negated, query)

    def test_budget_survives_with_negated_material(self):
        public, ids = shown("kalhoty nekožené do 2100")
        self.assertEqual(ids, set())
        self.assertNotEqual(public["status"], "confirmed")

    def test_positive_leather_still_means_complete_genuine_leather(self):
        for query in ("kožené kalhoty", "kalhoty z kůže", "nohavice z kože"):
            public, ids = shown(query)
            self.assertEqual(ids, {"PL"}, query)

    def test_unknown_material_is_never_confirmed_either_way(self):
        for query in ("kalhoty nekožené", "kožené kalhoty", "textilní kalhoty"):
            _public, ids = shown(query)
            self.assertNotIn("PU", ids, query)

    def test_ambiguous_negatives_do_not_confirm(self):
        for query in ("kalhoty ne moc kožené", "kalhoty spíš nekožené", "kalhoty nkožené", "kalhoty nekožné"):
            public, ids = shown(query)
            self.assertEqual(ids, set(), query)
            self.assertTrue(public["question"], query)

    def test_contradiction_asks(self):
        for query in ("kalhoty kožené nebo nekožené", "kalhoty kožené a ne kožené", "bunda černá a ne černá"):
            public, ids = shown(query)
            self.assertEqual(public["status"], "ambiguous_intent", query)
            self.assertEqual(ids, set(), query)

    def test_different_values_are_not_a_contradiction(self):
        plan = queryplan.parse("bunda černá a ne červená", INDEX.vocabulary)
        self.assertFalse(any(r.kind == "negation" for r in plan.requirements))

    def test_goat_words_are_not_mapped_to_leather(self):
        plan = queryplan.parse("rukavice koza", INDEX.vocabulary)
        self.assertFalse(any(r.kind == "material" for r in plan.requirements))


def req(kind, value, negated=False):
    return queryplan.Requirement(kind, value, kind, negated)


class CarryConditions(unittest.TestCase):
    def test_new_value_of_same_kind_replaces_wish(self):
        out = ai_intent.carry((req("price_max", (3000.0, False)), req("gender", ("women",))),
                              (req("price_max", (4000.0, False)),))
        self.assertIn(req("price_max", (4000.0, False)), out)
        self.assertNotIn(req("price_max", (3000.0, False)), out)
        self.assertIn(req("gender", ("women",)), out)

    def test_exclusion_survives_another_wish_of_same_kind(self):
        out = ai_intent.carry((req("material", "genuine_leather", True),), (req("material", "textile"),))
        self.assertIn(req("material", "genuine_leather", True), out)
        self.assertIn(req("material", "textile"), out)

    def test_exclusion_ends_only_when_that_value_is_asked_for(self):
        out = ai_intent.carry((req("material", "genuine_leather", True),), (req("material", "genuine_leather"),))
        self.assertEqual(out, (req("material", "genuine_leather"),))

    def test_wish_ends_when_that_value_is_excluded(self):
        out = ai_intent.carry((req("color", ("black",)),), (req("color", "black", True),))
        self.assertEqual(out, (req("color", "black", True),))

    def test_size_gender_and_budget_are_kept(self):
        earlier = (req("size", "M"), req("gender", ("women",)), req("price_max", (3000.0, False)))
        out = ai_intent.carry(earlier, (req("color", ("black",)),))
        for r in earlier:
            self.assertIn(r, out)


class ConversationContext(unittest.TestCase):
    def test_topic_change_flags_person_conditions(self):
        talk = ai_intent.Conversation()
        talk.state = {"categories": ("jacket",), "sort": "relevance", "pending": (),
                      "requirements": (req("gender", ("women",)), req("price_max", (3000.0, False)))}
        previous = talk.previous_for(queryplan.parse("a rukavice", INDEX.vocabulary))
        self.assertEqual(previous["dropped"], ("gender", "price_max"))
        plan = queryplan.parse("a rukavice", INDEX.vocabulary)
        out = ai_intent.merge(SERVICE, "a rukavice", plan, proposal(category="gloves", category_evidence="rukavice"),
                              previous)
        self.assertIsNone(out["plan"])
        self.assertEqual(out["reason"], "earlier_conditions_unclear")

    def test_topic_change_restating_conditions_is_a_new_topic(self):
        talk = ai_intent.Conversation()
        talk.state = {"categories": ("jacket",), "sort": "relevance", "pending": (),
                      "requirements": (req("gender", ("women",)),)}
        self.assertIsNone(talk.previous_for(queryplan.parse("pánské rukavice", INDEX.vocabulary)))

    def test_topic_change_without_person_conditions_is_a_new_topic(self):
        talk = ai_intent.Conversation()
        talk.state = {"categories": ("jacket",), "sort": "relevance", "pending": (),
                      "requirements": (req("color", ("black",)),)}
        self.assertIsNone(talk.previous_for(queryplan.parse("rukavice", INDEX.vocabulary)))

    def test_earlier_vehicle_blocks_suggestions(self):
        previous = {"categories": ("gloves",), "requirements": (), "sort": "relevance", "pending": (),
                    "compatibility": True}
        plan = queryplan.parse("a radši černé", INDEX.vocabulary)
        out = ai_intent.merge(SERVICE, "a radši černé", plan, proposal(), previous)
        self.assertEqual(out["reason"], "earlier_compatibility")
        self.assertIsNone(out["plan"])

    def test_exclusion_and_size_carried_into_follow_up(self):
        previous = {"categories": ("pants",), "sort": "relevance", "pending": (),
                    "requirements": (req("material", "genuine_leather", True), req("size", "M"))}
        plan = queryplan.parse("textilní", INDEX.vocabulary)
        out = ai_intent.merge(SERVICE, "textilní", plan, proposal(), previous)
        if out["plan"] is not None:
            labels = {r.label() for r in out["plan"].requirements}
            self.assertIn("not_material:genuine_leather", labels)
            self.assertIn("size:M", labels)

    def test_unanswered_turn_keeps_read_conditions(self):
        talk = ai_intent.Conversation()
        text = "něco pro manželku do 3000"
        base, _ = SERVICE.respond(text, 10)
        public = dict(base, ai={"preview": [], "reason": ""})
        talk.advance(SERVICE, text, base, public, None)
        if base["status"] != "confirmed":
            kinds = {r.kind for r in talk.state["requirements"]}
            self.assertIn("price_max", kinds)

    def test_ai_stays_off_by_default(self):
        self.assertFalse(ai_intent.Client(transport=lambda *a, **k: None).enabled)


if __name__ == "__main__":
    unittest.main()
