"""0.6.0 language slots: Slovak forms, purchase intents, currency, vehicles and fitment.

Developer-authored variations, negatives and ambiguous cases; not relevance proof.
"""
import tempfile
import unittest
from pathlib import Path

from discovery_next import adaptive, generate, knowledge, language, queryplan
from discovery_next.search import Index, check_fitment, verify
from isolated_env import setUpModule, tearDownModule
from test_discovery_next import product, variant


def kinds(query, vocabulary=queryplan.Vocabulary()):
    plan = queryplan.parse(query, vocabulary)
    return plan, {r.kind: r.value for r in plan.requirements}


def fit(make, model, start, end, variant="*", position=None):
    return {"make": make, "model": model, "variant": variant, "year_from": start, "year_to": end,
            "position": position}


VEHICLES = (("BMW", "r1250gs", "R 1250 GS", "bmw"), ("Yamaha", "mt07", "MT-07", "yamaha"))
VOCAB = queryplan.Vocabulary(vehicles=VEHICLES)


class IntentTests(unittest.TestCase):
    def test_talking_to_people_on_the_bike_is_an_intercom_with_a_rider_count(self):
        for query, riders in (("Chci si povídat se spolujezdcem.", 2), ("chci mluvit se spolujezdkyní", 2),
                              ("bavit se s kámošem na motorce", 2), ("chcem hovoriť so spolujazdkyňou", 2),
                              ("Chci komunikovat se třemi kamarády na motorce.", 4),
                              ("spojení se dvěma dalšími motorkáři", 3), ("komunikátor pro šest motorek", 6),
                              ("interkom pro 4 jezdce", 4), ("povídat si ve třech", 3)):
            plan, found = kinds(query)
            self.assertEqual((plan.categories, found.get("riders_min")), (("intercom",), riders), query)

    def test_talking_alone_or_off_the_bike_is_not_an_intercom(self):
        for query in ("povídat si", "mluvit", "chci si povídat o helmách", "komunikace se zákazníky"):
            plan, found = kinds(query)
            self.assertNotIn("intercom", plan.categories, query)
            self.assertNotIn("riders_min", found, query)

    def test_a_group_without_a_number_asks_how_many(self):
        for query in ("chci mluvit s kamarády na motorce", "interkom pro celou partu", "interkom pro skupinu"):
            _plan, found = kinds(query)
            self.assertIn("riders_unknown", found, query)
            self.assertNotIn("riders_min", found, query)

    def test_intercom_word_alone_keeps_its_meaning(self):
        for query in ("mesh komunikátor", "interkom", "komunikátory"):
            plan, found = kinds(query)
            self.assertEqual(plan.categories, ("intercom",), query)
            self.assertNotIn("riders_min", found, query)

    def test_fogging_is_read_only_as_fogging(self):
        for query in ("helma, ve které se mi nebude mlžit plexi", "helma proti mlžení", "aby se mi nemlžil štít",
                      "helma co se nerosí", "prilba aby sa nehmlila"):
            self.assertTrue(kinds(query)[1].get("anti_fog"), query)
        for query in ("prosím vás, jaké máte zimní boty?", "prosíme o radu helma", "bunda do mlhy a deště",
                      "prosím helmu"):
            self.assertNotIn("anti_fog", kinds(query)[1], query)

    def test_anti_fog_is_met_only_by_pinlock_in_the_box(self):
        plan = queryplan.parse("helma proti mlžení")
        ready = product("H1", "integral", pinlock_ready=True)
        boxed = product("H2", "integral", pinlock_ready=True, pinlock_included=True)
        self.assertEqual(verify(ready, plan)[0], "unknown")
        self.assertEqual(verify(boxed, plan)[0], "satisfied")

    def test_rider_count_needs_the_catalogue_value(self):
        plan = queryplan.parse("interkom pro 4 jezdce")
        self.assertEqual(verify(product("I1", "intercom", riders_max=2), plan)[0], "violated")
        self.assertEqual(verify(product("I2", "intercom", riders_max=4), plan)[0], "satisfied")
        self.assertEqual(verify(product("I3", "intercom"), plan)[0], "unknown")


class SlovakTests(unittest.TestCase):
    def test_slovak_words_read_like_czech(self):
        cases = (("prilba na motorku", ("modular", "integral", "open", "offroad_helmet"), {}),
                 ("nohavice nepremokavé", ("pants",), {"water": "waterproof"}),
                 ("topánky veľkosť 43 skladom", ("boots",), {"size": ("43",), "in_stock": True}),
                 ("bunda nie čierna do 3000 korún", ("jacket",), {"price_max": (3000.0, False)}),
                 ("najlacnejšie rukavice", ("gloves",), {}))
        for query, categories, expected in cases:
            plan, found = kinds(query)
            self.assertEqual(plan.categories, categories, query)
            for key, value in expected.items():
                self.assertEqual(found.get(key), value, query)
            self.assertEqual([r.value for r in plan.requirements if r.kind == "unread"], [], query)

    def test_mapping_only_touches_slovak_words(self):
        self.assertEqual(language.normalize("cerna bunda do 3000"), "cerna bunda do 3000")
        self.assertEqual(language.normalize("rukavice do dvou tisic"), "rukavice do 2 tisic")

    def test_display_keeps_what_the_customer_wrote(self):
        plan = queryplan.parse("nohavice nepremokavé")
        self.assertEqual(plan.query, "nohavice nepremokavé")
        self.assertEqual(plan.text, "kalhoty nepromokave")


class CurrencyTests(unittest.TestCase):
    def test_foreign_prices_are_asked_not_converted(self):
        for query in ("helma do 150 eur", "rukavice do 50 €", "bunda max 200 EUR", "hľadám prilbu do 150 eur"):
            plan, found = kinds(query)
            self.assertIn("currency", found, query)
            self.assertNotIn("price_max", found, query)

    def test_currency_question_shows_nothing(self):
        public = adaptive.Adaptive(Index(knowledge.SYNTHETIC, [product("G1", "gloves")])).respond(
            "rukavice do 50 €")[0]
        self.assertEqual((public["status"], public["results"]), ("ambiguous_intent", []))
        self.assertIn("korun", public["question"])


class FitmentTests(unittest.TestCase):
    def test_vehicle_reading(self):
        for query, expected in (("kufry na BMW R 1250 GS 2021", ("BMW", "R 1250 GS", 2021, None)),
                                ("Mám BMW R1250GS a hledám kufry", ("BMW", "R 1250 GS", None, None)),
                                ("přední destičky Yamaha MT-07 2019", ("Yamaha", "MT-07", 2019, "front")),
                                ("zadní destičky na Yamahu MT07 2021", ("Yamaha", "MT-07", 2021, "rear")),
                                ("destičky na Hondu", ("Honda", "", None, None))):
            plan, found = kinds(query, VOCAB)
            self.assertEqual(plan.fit, expected, query)
            self.assertNotIn("unread", found, query)

    def test_exact_rows_only(self):
        rows = [fit("Yamaha", "MT-07", 2014, 2020, position="front")]
        self.assertEqual(check_fitment(rows, ("Yamaha", "MT-07", 2019, "front"))[0], "satisfied")
        self.assertEqual(check_fitment(rows, ("Yamaha", "MT-07", 2021, "front"))[0], "violated")
        self.assertEqual(check_fitment(rows, ("Yamaha", "MT-07", 2019, "rear"))[0], "violated")
        self.assertEqual(check_fitment(rows, ("Yamaha", "MT-07", 2019, None))[0], "unknown")
        self.assertEqual(check_fitment(rows, ("Yamaha", "MT-07", None, "front"))[0], "unknown")
        self.assertEqual(check_fitment(rows, ("Yamaha", "MT-09", 2019, "front"))[0], "violated")
        self.assertEqual(check_fitment([], ("Yamaha", "MT-07", 2019, "front"))[0], "unknown")
        self.assertEqual(check_fitment([fit("Yamaha", "MT-07", 2014, 2020, variant="ABS")],
                                       ("Yamaha", "MT-07", 2019, None))[0], "unknown")

    def service(self):
        products = [product("L1", "luggage"), product("B1", "brake_pads"), product("B2", "brake_pads"),
                    product("L2", "luggage"), product("J1", "jacket")]
        products[0]["fitment"] = [fit("BMW", "R 1250 GS", 2019, 2023)]
        products[1]["fitment"] = [fit("Yamaha", "MT-07", 2014, 2020, position="front")]
        products[2]["fitment"] = [fit("Yamaha", "MT-07", 2014, 2020, position="rear")]
        return adaptive.Adaptive(Index(knowledge.SYNTHETIC, products))

    def test_missing_year_model_or_axle_is_asked(self):
        engine = self.service()
        for query, words in (("Mám BMW R 1250 GS a hledám kompatibilní kufry", "roku"),
                             ("destičky na Yamahu", "model"),
                             ("brzdové destičky Yamaha MT-07 2019", "přední, nebo zadní")):
            public = engine.respond(query)[0]
            self.assertEqual((public["status"], public["results"]), ("ambiguous_intent", []), query)
            self.assertIn(words, public["question"], query)

    def test_verified_rows_confirm_and_nothing_else_is_shown(self):
        engine = self.service()
        public = engine.respond("kufry na BMW R 1250 GS 2021")[0]
        self.assertEqual([r["id"] for r in public["results"]], ["L1"])
        self.assertTrue(any("ověřena" in n for n in public["notices"]))
        self.assertTrue(any("smyšlená" in n for n in public["notices"]))
        public = engine.respond("přední destičky Yamaha MT-07 2019")[0]
        self.assertEqual([r["id"] for r in public["results"]], ["B1"])
        for query in ("kufry na BMW R 1250 GS 2015", "destičky Yamaha MT-07 2023 přední",
                      "kufry na Ducati Monster 2015", "BD-100 na Hondu"):
            public = engine.respond(query)[0]
            self.assertEqual(public["results"], [], query)

    def test_parts_without_any_fitment_data_keep_the_old_refusal(self):
        engine = adaptive.Adaptive(Index(knowledge.SYNTHETIC, [product("B1", "brake_pads")]))
        public = engine.respond("brzdové destičky Yamaha MT-07 2019")[0]
        self.assertEqual((public["status"], public["results"]), ("missing_attribute", []))


class WeatherTests(unittest.TestCase):
    def test_rain_without_a_garment_asks_which(self):
        products = [product("J1", "jacket", water_protection="waterproof", water_protection_scope="whole_product"),
                    product("R1", "rainwear", water_protection="waterproof", water_protection_scope="whole_product")]
        engine = adaptive.Adaptive(Index(knowledge.SYNTHETIC, products))
        for query in ("Jezdím každý den do práce i v dešti.", "jezdím i když prší",
                      "chodím do práce na motorke aj v daždi"):
            public = engine.respond(query)[0]
            self.assertEqual((public["status"], public["results"]), ("ambiguous_intent", []), query)
            self.assertEqual(sorted(o["choose"] for o in public["suggestions"]), ["jacket", "rainwear"], query)
        option = engine.respond("jezdím i když prší")[0]["suggestions"][0]
        follow = engine.respond(option["query"], choose=option["choose"], drop=option["drop"])[0]
        self.assertEqual(follow["status"], "confirmed")
        self.assertIn("water:rain", [c["key"] for c in follow["chips"]])


class GeneratorTests(unittest.TestCase):
    def test_new_attributes_leave_earlier_values_unchanged(self):
        with tempfile.TemporaryDirectory() as folder:
            plain = generate.write(Path(folder) / "a", 300)
            demo = generate.write(Path(folder) / "b", 300, fitment=True)
        self.assertNotEqual(plain["sha256"], demo["sha256"])
        for index in range(300):
            a, b = generate.product(index), generate.product(index, fitment=True)
            self.assertEqual({k: v for k, v in a.items() if k != "fitment"},
                             {k: v for k, v in b.items() if k != "fitment"})
            for row in b.get("fitment", ()):
                self.assertEqual(row["source_type"], "synthetic_fixture")
                self.assertIn(b["category"], generate.FITTED)


if __name__ == "__main__":
    unittest.main()


class ConversationTests(unittest.TestCase):
    """Natural follow-ups: answers on buttons, customer wording, pages without overlap."""

    @classmethod
    def setUpClass(cls):
        intercoms = [product(f"I{n}", "intercom", riders_max=n) for n in (2, 2, 4, 4, 6)]
        cls.engine = adaptive.Adaptive(Index(knowledge.SYNTHETIC, intercoms))

    def test_rider_count_options_answer_in_words_and_keep_the_query(self):
        public = self.engine.respond("chci mluvit s kamarády na motorce do 5000")[0]
        self.assertEqual((public["status"], public["results"]), ("ambiguous_intent", []))
        answers = {o["answer"]: o for o in public["suggestions"]}
        self.assertIn("Celkem 4 jezdci", answers)
        # No option is offered that no product can meet.
        self.assertFalse(any("8" in a for a in answers))
        follow = self.engine.respond(answers["Celkem 4 jezdci"]["query"])[0]
        self.assertEqual(follow["status"], "confirmed")
        self.assertTrue(all(r["id"] in ("I4", "I6") for r in follow["results"]))
        self.assertIn("price_max:5000", [c["key"] for c in follow["chips"]])
        self.assertIn("riders_min:4", [c["key"] for c in follow["chips"]])

    def test_understood_intent_is_customer_wording(self):
        public = self.engine.respond("Chci si povídat se spolujezdcem")[0]
        self.assertEqual(public["intents"], ["interkom pro komunikaci mezi jezdcem a spolujezdcem"])
        for internal in ("Bez ověření", "riders_min", "riders_unknown"):
            self.assertNotIn(internal, public["message"] + (public.get("question") or ""), internal)

    def test_pages_do_not_overlap_and_end(self):
        first = self.engine.respond("interkom", 2)[0]
        second = self.engine.respond("interkom", 2, offset=2)[0]
        last = self.engine.respond("interkom", 2, offset=4)[0]
        pages = [[r["id"] for r in page["results"]] for page in (first, second, last)]
        self.assertEqual([len(p) for p in pages], [2, 2, 1])
        self.assertEqual(first["total_confirmed"], 5)


class TextNormTests(unittest.TestCase):
    def test_same_output_as_the_legacy_normaliser(self):
        import discovery
        from discovery_next import textnorm
        samples = ("Žluťoučký kůň úpěl ďábelské ódy", "PRILBA veľkosť XL – 4 000 Kč", "ŠŤASTNÉ ŘÍJNOVÉ ÚTERÝ",
                   "Ölçü ½ x³ ﬁ", "tab\tnew\nline  ", "", "BMW R1250GS (2021–2023)", "ä ô ĺ ŕ ľ")
        for text in samples:
            self.assertEqual(textnorm.norm(text), discovery.norm(text), text)
