"""0.6.2: gender choice question, extended language slots, model domain guard, bounded BM25
cache and the frozen evaluation sets. Offline: the embedder is a stand-in."""
import gc
import tempfile
import unittest
import weakref
from pathlib import Path

from discovery_next import adaptive, eval_062, knowledge, language, needs, queryplan, ranking, semantic, tenancy
from discovery_next.search import Index
from isolated_env import setUpModule, tearDownModule  # noqa: F401
from test_discovery_next import product, variant

PRODUCTS = [
    product("JM", "jacket", gender="men", color="černá"),
    product("JW", "jacket", gender="women", color="bílá"),
    product("JU", "jacket", gender="unisex", color="modrá"),
    product("JK", "jacket", gender="kids"),
    product("GM", "gloves", gender="men", season="winter", insulated=True),
    product("GW", "gloves", gender="women", variants=[variant("GW-M", price=1200, stock=2, size="M")]),
    product("PW", "pants", water_protection="waterproof", water_protection_scope="whole_product"),
    product("RW", "rainwear", water_protection="waterproof", water_protection_scope="whole_product"),
    product("I2", "intercom", riders_max=2, bluetooth=True,
            variants=[variant("I2-V1", price=2400, stock=3)]),
    product("I4", "intercom", riders_max=4, variants=[variant("I4-V1", price=3900, stock=1)]),
    product("H1", "integral", pinlock_included=True),
]
INDEX = Index(knowledge.SYNTHETIC, PRODUCTS)


def plan(query):
    return queryplan.parse(query, INDEX.vocabulary)


def kinds(query):
    return [(r.kind, r.value, r.negated) for r in plan(query).requirements]


def ids(public):
    return sorted(r["id"] for r in public["results"])


class GenderChoiceTests(unittest.TestCase):
    def setUp(self):
        self.service = adaptive.Adaptive(INDEX)

    def test_or_between_genders_is_one_choice_in_czech_and_slovak(self):
        for query in ("pánská nebo dámská bunda", "bunda pánská či dámská", "pánska alebo dámska bunda",
                      "pro muže nebo pro ženy bunda", "bunda pánská, nebo dámská"):
            with self.subTest(query=query):
                self.assertEqual(kinds(query), [("gender_choice", ("men", "women"), False)])
                self.assertEqual(plan(query).categories, ("jacket",))

    def test_choice_asks_one_short_question_with_verified_buttons(self):
        # 0.6.5 policy change (CTO, research/IMPLEMENTATION_0.6.5.md): explicit OR is the union of exactly
        # those groups, shown as two groups. Was: one forced question (0.6.2–0.6.4). Same input kept.
        public, _internal = self.service.respond("pánská nebo dámská bunda")
        self.assertEqual((public["status"], ids(public)), ("confirmed", ["JM", "JW"]))  # never unisex JU
        groups = public["advisor"]["groups"]
        self.assertEqual([(g["title"], g["total"]) for g in groups], [("Pánské", 1), ("Dámské", 1)])
        # Each group's navigation keeps every word of the customer and adds only the answer.
        self.assertEqual(groups[1]["action"]["query"], "pánská nebo dámská bunda – dámské")

    def test_answer_confirms_exactly_that_gender_and_keeps_other_conditions(self):
        public, _internal = self.service.respond("pánská nebo dámská bunda – dámské")
        self.assertEqual((public["status"], ids(public)), ("confirmed", ["JW"]))  # never unisex JU
        public, _internal = self.service.respond("dámské nebo pánské rukavice velikost M do 1500 – dámské")
        self.assertEqual(ids(public), ["GW"])
        self.assertTrue({"size:M", "price_max:1500"} <= {c["key"] for c in public["chips"]})

    def test_answer_outside_the_choice_is_not_a_choice(self):
        # Strict and conservative: men AND kids cannot both hold, so nothing is confirmed.
        self.assertEqual(kinds("pánská nebo dámská bunda – dětské"),
                         [("gender", "men", False), ("gender", "women", False), ("gender", "kids", False)])
        self.assertEqual(self.service.respond("pánská nebo dámská bunda – dětské")[0]["results"], [])

    def test_and_or_list_without_or_is_never_relaxed(self):
        for query in ("pánské i dámské bundy", "bunda pánská dámská", "pánská a dámská bunda"):
            with self.subTest(query=query):
                self.assertEqual([k for k, *_ in kinds(query)], ["gender", "gender"])
                self.assertEqual(self.service.respond(query)[0]["results"], [])

    def test_one_gender_and_negation_are_unchanged(self):
        self.assertEqual(kinds("pánská bunda"), [("gender", "men", False)])
        self.assertEqual(kinds("bunda ne pánská"), [("gender", "men", True)])
        self.assertEqual(ids(self.service.respond("pánská bunda")[0]), ["JM"])
        self.assertEqual(ids(self.service.respond("unisex bunda")[0]), ["JU"])

    def test_plain_search_never_confirms_an_open_choice(self):
        # 0.6.5: the union is verified per product; unisex and unknown gender stay out.
        found = INDEX.search("pánská nebo dámská bunda", 10)
        self.assertEqual(sorted(r["id"] for r in found["results"]), ["JM", "JW"])

    def test_kids_choice_names_both_options(self):
        public, _internal = self.service.respond("dětská nebo dámská bunda")
        self.assertEqual([g["title"] for g in public["advisor"]["groups"]], ["Dětské", "Dámské"])


class SlotTests(unittest.TestCase):
    def setUp(self):
        self.service = adaptive.Adaptive(INDEX)

    def test_price_after_maximum_with_za(self):
        self.assertIn(("price_max", (2500.0, False), False), kinds("interkom maximálně za 2500"))
        self.assertEqual(ids(self.service.respond("interkom maximálně za 2500")[0]), ["I2"])
        # Weights and other units are still not prices.
        self.assertNotIn("price_max", [k for k, *_ in kinds("helma maximálně za 1400 g")])

    def test_any_helmet_is_filler_but_negation_stays(self):
        self.assertEqual([k for k, *_ in kinds("jakákoli bunda")], [])
        self.assertEqual(plan("jakákoliv helma kromě otevřené").excluded_categories, ("open",))

    def test_bare_count_only_with_the_word_intercom(self):
        self.assertIn(("riders_min", 2, False), kinds("interkom pro dva"))
        self.assertIn(("riders_min", 4, False), kinds("interkom pro 4 do 3000"))
        self.assertNotIn("riders_min", [k for k, *_ in kinds("rukavice pro dva")])
        self.assertNotIn("riders_min", [k for k, *_ in kinds("interkom pro 2 000")])
        self.assertNotIn("riders_min", [k for k, *_ in kinds("interkom pro 2 tisíce")])

    def test_slovak_connective_and_ride(self):
        self.assertEqual(language.normalize("pocas jazdy alebo dazdu sa"), "behem jizdy nebo desti se")
        public, _internal = self.service.respond("chcem sa rozprávať so spolujazdkyňou počas jazdy")
        self.assertEqual(ids(public), ["I2", "I4"])

    def test_against_rain_without_a_type_asks_which_garment(self):
        for query in ("potrebujem niečo proti dažďu", "něco proti dešti"):
            with self.subTest(query=query):
                public, _internal = self.service.respond(query)
                self.assertEqual((public["status"], public["results"]), ("ambiguous_intent", []))
                self.assertIn("kalhoty", public["question"])

    def test_wet_crotch_asks_trousers_or_rain_suit(self):
        public, _internal = self.service.respond("pořád mi mokne rozkrok, když prší")
        self.assertEqual(public["question"], "Myslíte kalhoty, nebo pláštěnku?")
        self.assertEqual([o["choose"] for o in public["suggestions"]], ["pants", "rainwear"])
        chosen, _internal = self.service.respond("pořád mi mokne rozkrok, když prší", choose="pants")
        self.assertEqual(ids(chosen), ["PW"])

    def test_statement_without_goal_is_not_a_need(self):
        # "nemokne" states a fact; nothing is searched for it.
        public, _internal = self.service.respond("nemokne mi rozkrok")
        self.assertEqual(public["results"], [])

    def test_month_and_unknown_words_still_abstain(self):
        public, _internal = self.service.respond("budu jezdit v listopadu, potřebuju bundu")
        self.assertEqual(public["results"], [])
        self.assertIn("listopadu", public["understood"]["unresolved"])


class DomainGuardTests(unittest.TestCase):
    def service(self, guard=True):
        vectors = {p["id"]: semantic.unit([1.0, 0.0]) for p in PRODUCTS}
        # Every query is orthogonal to every product: cosine 0, below the threshold.
        ranker = adaptive.Semantic(PRODUCTS, vectors, {"reject_below": 0.5, "single_margin": 0.1},
                                   embed=lambda texts: [[0.0, 1.0] for _ in texts])
        service = adaptive.Adaptive(INDEX, ranker)
        service.domain_guard = guard
        return service

    def test_low_similarity_never_refuses_a_rider(self):
        public, internal = self.service().respond("dárek pro přítele motorkáře")
        self.assertEqual((public["status"], internal["fallback"]), ("ambiguous_intent", "low_similarity_in_domain"))
        self.assertEqual(public["results"], [])

    def test_unrelated_query_is_still_out_of_domain(self):
        public, _internal = self.service().respond("vysavač na prach")
        self.assertEqual(public["status"], "out_of_domain")

    def test_guard_can_be_switched_off_for_comparison(self):
        public, _internal = self.service(guard=False).respond("dárek pro přítele motorkáře")
        self.assertEqual(public["status"], "out_of_domain")


class BoundedCacheTests(unittest.TestCase):
    def bm25(self):
        return ranking.BM25([{"id": f"P{i}", "name": f"bunda cerna {i}", "description": "moto"} for i in range(30)])

    def test_unknown_words_are_bounded_by_entries(self):
        bm25 = self.bm25()
        bm25.max_entries = 10
        for i in range(1000):
            self.assertEqual(bm25.contributions(f"nezname{i}"), {})
            self.assertLessEqual(len(bm25._contributions), 10)
        self.assertLessEqual(bm25._cached_pairs, 10)  # each empty posting costs one
        self.assertGreater(bm25.cache_resets, 0)

    def test_pairs_bound_includes_ranked_keys(self):
        bm25 = self.bm25()
        bm25.max_pairs = 45
        for _ in range(3):
            bm25.ranked("bund")
            bm25.ranked("cern")
            self.assertLessEqual(bm25._cached_pairs, 45)

    def test_value_larger_than_the_bound_is_not_cached_but_correct(self):
        bm25 = self.bm25()
        bm25.max_pairs = 5
        found = bm25.contributions("bund")
        self.assertEqual(len(found), 30)
        self.assertNotIn("bund", bm25._contributions)

    def test_scores_are_bit_identical_with_any_bound(self):
        reference = self.bm25().scores(("bund", "cern", "moto", "nic"))
        for pairs, entries in ((1, 1), (31, 2), (100, 3), (10**6, 50000)):
            bm25 = self.bm25()
            bm25.max_pairs, bm25.max_entries = pairs, entries
            for _ in range(3):
                self.assertEqual(bm25.scores(("bund", "cern", "moto", "nic")), reference)
                self.assertEqual(bm25.top(("bund", "cern"), 5), self.bm25().top(("bund", "cern"), 5))


class ReloadLifecycleTests(unittest.TestCase):
    def test_typo_index_dies_with_its_vocabulary(self):
        vocabulary = queryplan.Vocabulary(names=frozenset({"rukavice", "bunda"}))
        first = needs._near(vocabulary)
        self.assertIs(needs._near(vocabulary), first)  # reused while the vocabulary lives
        key = id(vocabulary)
        self.assertIn(key, needs._NEAR)
        del vocabulary, first
        gc.collect()
        self.assertNotIn(key, needs._NEAR)

    def test_reloaded_tenant_keeps_only_the_current_index(self):
        alive = []

        def loader(_path):
            index = Index(knowledge.SYNTHETIC, [dict(p) for p in PRODUCTS])
            alive.append(weakref.ref(index))
            return adaptive.Adaptive(index)

        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / "shop.sqlite3").write_bytes(b"")
            try:
                tenant = tenancy.Tenant({"id": "shop", "key_sha256": "0" * 64, "db": "shop.sqlite3"},
                                        Path(folder), loader)
                for number in range(2, 7):
                    tenant.reload(force=True)
                    # A typo query builds the typo index of this generation.
                    tenant.current.service.respond("rukavyce", 5)
                    self.assertEqual(tenant.generation, number)
                gc.collect()
                self.assertEqual(sum(ref() is not None for ref in alive), 1)
                self.assertIs(alive[-1](), tenant.current.service.index)
            finally:
                gc.unfreeze()


class FrozenSetTests(unittest.TestCase):
    def test_sets_are_unchanged_since_they_were_frozen(self):
        self.assertEqual(eval_062.digest(eval_062.DEV062), eval_062.FROZEN["dev"])
        self.assertEqual(eval_062.digest(eval_062.TEST062), eval_062.FROZEN["test"])

    def test_sets_do_not_overlap_each_other_or_older_sets(self):
        from discovery_next import eval_dev, eval_holdout
        dev = {q for _g, _l, q, _e in eval_062.DEV062}
        test = {q for _g, _l, q, _e in eval_062.TEST062}
        older = {q for _g, _l, q, _e in eval_dev.DEV + eval_holdout.HOLDOUT}
        self.assertFalse(dev & test)
        # Found after freezing: one TEST typo repeats an older DEV query. Reported, not edited.
        self.assertEqual(test & older, {"rukavyce"})
        self.assertFalse(dev & older)

    def test_errata_only_name_positive_cases_and_are_public(self):
        cases = {q: e for _g, _l, q, e in eval_062.DEV062 + eval_062.TEST062}
        for query, kind in eval_062.ERRATA.items():
            self.assertEqual((cases[query]["s"], kind), ("confirm", "refuse"))

    def test_kind_and_question_scoring(self):
        asked = {"results": [], "status": "ambiguous_intent", "question": "Hledáte pánské, nebo dámské provedení?",
                 "suggestions": []}
        self.assertTrue(eval_062.kind_ok("ask", asked, True))
        self.assertTrue(eval_062.question_quality({"s": "ask", "q": ("pansk", "damsk")}, asked))
        self.assertFalse(eval_062.question_quality({"s": "ask", "q": ("kalhot",)}, asked))
        self.assertTrue(eval_062.kind_ok("refuse", asked, True))
        self.assertFalse(eval_062.kind_ok("confirm", asked, True))
        shown = {"results": [{"id": "X"}], "status": "confirmed", "question": "", "suggestions": []}
        self.assertTrue(eval_062.kind_ok("ask_or_confirm", shown, True))
        self.assertFalse(eval_062.kind_ok("ask_or_confirm", shown, False))


if __name__ == "__main__":
    unittest.main()
