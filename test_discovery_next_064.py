"""0.6.4: owner-reported failures, recommendation-first answers, local opt-in events and the
offline ranking experiment. Developer-authored variations, negatives and ambiguous cases on
invented data. The owner's ten sentences are regression cases, not an independent holdout."""
import http.client
import json
import tempfile
import threading
import unittest
from dataclasses import replace
from pathlib import Path

from discovery_next import adaptive, demo, knowledge, learning, queryplan, recommend, server
from discovery_next.search import Index
from isolated_env import setUpModule, tearDownModule  # noqa: F401
from test_discovery_next import product, variant

PRODUCTS = [
    # Gloves: complete and incomplete material evidence, genuine and synthetic leather.
    product("G1", "gloves", color="černá", materials=["textile"], material_coverage_complete=True, insulated=True,
            variants=[variant("G1-L", price=1200, stock=0, size="L")]),
    product("G2", "gloves", color="bílá", materials=["synthetic_leather"], material_coverage_complete=True,
            heated=True, variants=[variant("G2-L", price=2400, stock=5, size="L")]),
    product("G3", "gloves", materials=["genuine_leather"], material_coverage_complete=True,
            variants=[variant("G3-L", price=1500, stock=2, size="L")]),
    product("G4", "gloves", materials=["textile", "genuine_leather"], material_coverage_complete=True),
    product("G5", "gloves", materials=["textile"], material_coverage_complete=False),
    product("G6", "gloves", genuine_leather=True),
    # Helmets for the highway + glasses sentence.
    product("H1", "integral", color="černá", glasses_ready=True, variants=[variant("H1-M", price=4000, stock=1, size="M")]),
    product("H2", "modular", color="bílá", glasses_ready=True, variants=[variant("H2-M", price=2800, stock=0, size="M")]),
    product("H3", "integral", color="černá", glasses_ready=False),
    # Boots: size 44 in stock on one, out of stock on another.
    product("B1", "boots", variants=[variant("B1-44", price=3500, stock=0, size="44"),
                                     variant("B1-45", price=3500, stock=4, size="45")]),
    product("B2", "boots", variants=[variant("B2-44", price=3900, stock=2, size="44")]),
    product("B3", "boots", variants=[variant("B3-44", price=1900, stock=1, size="44")]),
    product("P1", "pants", gender="men"),
    product("J1", "jacket", gender="men"),
    product("J2", "jacket", gender="women"),
    product("K1", "brake_pads", model="BD-100"),
]
INDEX = Index(knowledge.SYNTHETIC, PRODUCTS)


def plan(query):
    return queryplan.parse(query, INDEX.vocabulary)


def kinds(query):
    return {(r.kind, r.negated): r.value for r in plan(query).requirements}


def ids(public):
    return sorted(item["id"] for item in public["results"])


class OwnerLanguageTests(unittest.TestCase):
    def setUp(self):
        self.service = adaptive.Adaptive(INDEX)

    def ask(self, query, **more):
        return self.service.respond(query, 24, **more)[0]

    def test_negation_before_a_product_type_with_its_property_aims_at_the_property(self):
        for query in ("Nechci rukavice z pravé kůže", "nechci rukavice z kůže", "rukavice, ale nechci rukavice z pravé kůže",
                      "nechci kožené rukavice", "rukavice ne z pravé kůže", "chci rukavice bez kůže"):
            with self.subTest(query=query):
                read = plan(query)
                self.assertEqual(read.categories, ("gloves",))
                self.assertEqual(read.excluded_categories, ())
                self.assertEqual(kinds(query).get(("material", True)), "genuine_leather")

    def test_only_complete_material_evidence_confirms_leather_free(self):
        public = self.ask("Nechci rukavice z pravé kůže")
        # G1 textile and G2 synthetic leather are proven; G3/G4/G6 contain leather; G5 is incomplete.
        self.assertEqual((public["status"], ids(public)), ("confirmed", ["G1", "G2"]))
        self.assertIn("bez: pravá kůže", [chip["label"] for chip in public["chips"]])

    def test_synthetic_leather_stays_distinct_from_genuine_leather(self):
        self.assertEqual(kinds("rukavice z umělé kůže").get(("material", False)), "synthetic_leather")
        self.assertEqual(ids(self.ask("rukavice z umělé kůže")), ["G2"])

    def test_a_bare_negated_product_type_is_still_excluded(self):
        for query in ("nechci rukavice", "bez rukavic", "nechci rukavice ani bundu"):
            with self.subTest(query=query):
                self.assertIn("gloves", plan(query).excluded_categories)

    def test_negated_colour_after_a_product_type(self):
        for query in ("nechci helmu v černé barvě", "nechci helmu černou"):
            with self.subTest(query=query):
                self.assertEqual(kinds(query).get(("color", True)), "black")
                self.assertEqual(self.ask(query)["status"], "confirmed")
                self.assertNotIn("H1", ids(self.ask(query)))

    def test_the_noun_barva_belongs_to_its_colour(self):
        for query in ("helma v černé barvě", "helma barvy černé", "barva černá helma"):
            with self.subTest(query=query):
                self.assertEqual(self.ask(query)["understood"]["unresolved"], [])
                self.assertEqual(kinds(query).get(("color", False)), ("black",))

    def test_wearing_glasses_is_the_glasses_slot(self):
        for query in ("helma, nosím brýle", "nosím dioptrické brýle, hledám helmu", "helma pro brýle",
                      "nosíme brýle helma"):
            with self.subTest(query=query):
                self.assertIs(kinds(query).get(("glasses_ready", False)), True)

    def test_highway_is_explained_never_verified_or_guessed(self):
        public = self.ask("Chci helmu na dálnici a nosím brýle")
        self.assertEqual((public["status"], public["results"]), ("missing_attribute", []))
        self.assertIn("dálnici", public["message"])
        self.assertIn("pro brýle", [chip["label"] for chip in public["chips"]])
        self.assertEqual(public["relax"]["drop"], ["usage:highway"])
        after = self.ask("Chci helmu na dálnici a nosím brýle", drop=["usage:highway"])
        self.assertEqual((after["status"], ids(after)), ("confirmed", ["H1", "H2"]))
        self.assertEqual([item["label"] for item in after["removed"]], ["na dálnici (neověřitelné)"])

    def test_highway_alone_never_confirms_in_the_rules_route(self):
        self.assertEqual(INDEX.search("helma na dálnici", 10)["results"], [])

    def test_highway_variations(self):
        for query in ("helma pro dálnici", "integrální helma po dálnici do 5000", "helmu na dálnice"):
            with self.subTest(query=query):
                self.assertEqual(kinds(query).get(("usage", False)), "highway")
                self.assertEqual(self.ask(query)["status"], "missing_attribute")

    def test_gender_choice_chip_has_a_customer_label(self):
        public = self.ask("Pánská nebo dámská bunda")
        self.assertEqual(public["status"], "confirmed")  # 0.6.5: union, no forced choice
        labels = [chip["label"] for chip in public["chips"]]
        self.assertNotIn("gender_choice", " ".join(labels))
        self.assertIn("pánské nebo dámské", labels)

    def test_rain_policy_unchanged(self):
        # Owner did not approve a policy change: rain without a type still asks for the garment.
        self.assertEqual(self.ask("Chci jezdit v dešti")["status"], "ambiguous_intent")


class RecommendationTests(unittest.TestCase):
    def setUp(self):
        self.service = adaptive.Adaptive(INDEX)

    def ask(self, query, **more):
        return self.service.respond(query, 24, **more)[0]

    def test_a_pick_needs_verified_stock_of_the_matched_size(self):
        public = self.ask("boty velikost 44 do 4000 Kč")
        reco = public["recommendation"]
        self.assertEqual(reco["mode"], "pick")
        primary = next(item for item in public["results"] if item["id"] == reco["primary"])
        self.assertGreater(primary["variant"]["stock_qty"], 0)
        self.assertEqual(primary["variant"]["size"], "44")
        self.assertIn("velikost 44 skladem", reco["reasons"][reco["primary"]])
        self.assertNotEqual(reco["primary"], "B1")  # B1 has 45 in stock, not 44

    def test_stock_price_and_size_come_from_the_same_eligible_variant(self):
        # Only the over-budget size is in stock: neither a pick nor a stock reason may use it.
        catalogue = [product("V1", "gloves", variants=[variant("V1-M", price=1500, stock=0, size="M"),
                                                       variant("V1-XL", price=3500, stock=9, size="XL")]),
                     product("V2", "gloves", variants=[variant("V2-M", price=1800, stock=0, size="M")])]
        public = adaptive.Adaptive(Index(knowledge.SYNTHETIC, catalogue)).respond("rukavice do 2000", 24)[0]
        reco = public["recommendation"]
        self.assertEqual(reco["mode"], "neutral")
        for item in public["results"]:
            self.assertLessEqual(item["variant"]["price_czk"], 2000)
            self.assertFalse(any("skladem" in r for r in reco["reasons"].get(item["id"], [])))
        # With an eligible variant in stock, the phrase names exactly that variant.
        catalogue[1]["variants"][0]["stock_qty"] = 2
        reco = adaptive.Adaptive(Index(knowledge.SYNTHETIC, catalogue)).respond("rukavice do 2000", 24)[0]["recommendation"]
        self.assertEqual((reco["mode"], reco["primary"]), ("pick", "V2"))
        self.assertIn("skladem 2 ks ve velikosti M", reco["reasons"]["V2"])

    def test_cheaper_alternative_is_verified_and_labelled_with_the_difference(self):
        reco = self.ask("boty velikost 44 do 4000 Kč")["recommendation"]
        self.assertLessEqual(len(reco["alternatives"]), 2)
        self.assertNotIn(reco["primary"], reco["alternatives"])
        cheaper = [key for key, tag in reco["labels"].items() if tag.startswith("Levnější o")]
        for key in cheaper:
            self.assertIn(key, reco["alternatives"])

    def test_no_differentiating_fact_gives_neutral_matches(self):
        catalogue = [product(f"N{i}", "gloves", variants=[variant(f"N{i}-L", price=1000 + i, stock=2)]) for i in range(4)]
        public = adaptive.Adaptive(Index(knowledge.SYNTHETIC, catalogue)).respond("rukavice", 24)[0]
        reco = public["recommendation"]
        self.assertEqual((reco["mode"], reco["heading"]), ("neutral", "Doporučené shody"))
        self.assertEqual([reco["primary"]] + reco["alternatives"], [r["id"] for r in public["results"][:3]])
        self.assertEqual(set(reco["labels"].values()), {""})

    def test_unknown_stock_is_not_a_reason(self):
        catalogue = [product("U1", "gloves", variants=[variant("U1-L", stock=None)]),
                     product("U2", "gloves", variants=[variant("U2-L", stock=None)])]
        reco = adaptive.Adaptive(Index(knowledge.SYNTHETIC, catalogue)).respond("rukavice", 24)[0]["recommendation"]
        self.assertEqual(reco["mode"], "neutral")
        self.assertFalse(any("skladem" in r for rs in reco["reasons"].values() for r in rs))

    def test_reasons_name_the_verified_fact_behind_a_need(self):
        reco = self.ask("mrznou mi prsty")["recommendation"]
        phrases = {r for rs in reco["reasons"].values() for r in rs}
        self.assertTrue(phrases & {"vyhřívané", "zateplené"})

    def test_exact_code_shows_exactly_that_item(self):
        public = self.ask("G3")
        reco = public["recommendation"]
        self.assertEqual((reco["mode"], reco["primary"], reco["alternatives"]), ("exact", "G3", []))

    def test_explicit_price_sort_has_no_recommendation(self):
        self.assertIsNone(self.ask("nejlevnější rukavice")["recommendation"])
        self.assertIsNone(self.ask("rukavice", filters={"sort": "price_asc"})["recommendation"])

    def test_later_pages_and_questions_carry_no_recommendation(self):
        self.assertIsNone(self.ask("rukavice", offset=2)["recommendation"])
        self.assertNotIn("recommendation", self.ask("Chci jezdit v dešti"))
        # 0.6.5: an explicit gender OR shows both groups; one pick would choose a gender for the customer.
        self.assertIsNone(self.ask("Pánská nebo dámská bunda")["recommendation"])

    def test_recommendation_only_uses_returned_verified_items(self):
        public = self.ask("rukavice do 2500")
        reco = public["recommendation"]
        shown = {item["id"] for item in public["results"]}
        self.assertTrue({reco["primary"], *reco["alternatives"]} <= shown)
        self.assertTrue(all(item["variant"]["price_czk"] <= 2500 for item in public["results"]))

    def test_complements_need_an_explicit_relation_and_another_type(self):
        service = adaptive.Adaptive(INDEX)
        service.relations = {"B2": [("P1", "set"), ("B3", "set"), ("K1", "accessory")]}
        public = service.respond("boty velikost 44 do 4000 Kč", 24)[0]
        reco = public["recommendation"]
        if reco["primary"] == "B2":
            self.assertEqual([c["id"] for c in reco["complements"]], ["P1"])  # never boots, never a part
            self.assertEqual(reco["complements"][0]["relation"], "tvoří komplet podle katalogu")
        self.assertEqual(adaptive.Adaptive(INDEX).respond("boty", 24)[0]["recommendation"]["complements"], [])

    def test_relation_file_is_validated(self):
        known = {p["id"] for p in PRODUCTS}
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "rel.json"
            for bad in ({"relations": []}, {"source": "x", "relations": [{"product": "B2", "related": "ZZ", "kind": "set"}]},
                        {"source": "x", "relations": [{"product": "B2", "related": "P1", "kind": "fits"}]},
                        {"source": "x", "relations": [{"product": "B2", "related": "B2", "kind": "set"}]}):
                path.write_text(json.dumps(bad), encoding="utf-8")
                with self.assertRaises(ValueError, msg=bad):
                    recommend.load_relations(path, known)
            path.write_text(json.dumps({"source": "demo", "relations": [
                {"product": "B2", "related": "P1", "kind": "set"}, {"product": "B2", "related": "P1", "kind": "set"}]}),
                encoding="utf-8")
            self.assertEqual(recommend.load_relations(path, known), {"B2": [("P1", "set")]})


def impression(search="a" * 16, shown=("G1", "G2", "G3"), **more):
    return json.dumps({"v": 1, "type": "impression", "session": "b" * 16, "search": search,
                       "intent": {"categories": ["gloves"], "requirements": ["warmth:True"]},
                       "shown": list(shown)} | more).encode()


def event(kind, search="a" * 16, **more):
    return json.dumps({"v": 1, "type": kind, "session": "b" * 16, "search": search} | more).encode()


class EventTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.path = Path(self.folder.name) / "events.jsonl"
        self.now = [1_800_000_000.0]
        self.collector = learning.Collector(self.path, "local", 3, "rules-0.6.4", known=lambda p: p in {
            item["id"] for item in PRODUCTS}, clock=lambda: self.now[0])

    def tearDown(self):
        self.folder.cleanup()

    def test_intent_carries_no_query_words(self):
        intent = learning.intent_of(plan("rukavice do 3000 zázračné modré Petr Novák"))
        text = json.dumps(intent, ensure_ascii=False).lower()
        for word in ("zázra", "zazra", "petr", "novak", "novák"):
            self.assertNotIn(word, text)
        self.assertTrue(all(learning.INTENT_KEY.fullmatch(k) for k in intent["requirements"]))

    def test_valid_events_are_stamped_by_the_server(self):
        self.assertEqual(self.collector.add(impression()), (True, "stored"))
        self.assertEqual(self.collector.add(event("click", product="G2")), (True, "stored"))
        stored = [json.loads(line) for line in self.path.read_text(encoding="utf-8").splitlines()]
        self.assertEqual(stored[1]["rank"], 2)
        self.assertEqual({(e["tenant"], e["generation"], e["ranking"]) for e in stored}, {("local", 3, "rules-0.6.4")})
        self.assertEqual(stored[0]["ts"] % 60, 0)

    def test_no_personal_or_free_text_fields(self):
        for extra in ({"query": "rukavice"}, {"email": "x@y.cz"}, {"url": "http://x"}, {"ip": "1.2.3.4"}, {"user": "u"}):
            with self.subTest(extra=extra), self.assertRaises(learning.Rejected):
                self.collector.add(impression(**extra))

    def test_malformed_events_are_refused(self):
        for raw in (b"", b"{", b"[]", b"x" * 5000, event("unknown"), impression(search="short"),
                    impression(shown=()), impression(shown=["G1"] * 2), impression(shown=["NOPE"]),
                    json.dumps({"v": 2, "type": "impression"}).encode(),
                    impression(intent={"categories": ["Gloves!"], "requirements": []}),
                    impression(offset=-1), event("feedback", product="G1", value="maybe"),
                    event("filter", filter="name"), event("clarification", value="<b>")):
            with self.subTest(raw=raw[:40]), self.assertRaises(learning.Rejected):
                self.collector.add(raw)

    def test_a_click_must_belong_to_a_shown_product_of_the_same_search(self):
        with self.assertRaises(learning.Rejected):
            self.collector.add(event("click", product="G1"))  # no impression yet
        self.collector.add(impression())
        with self.assertRaises(learning.Rejected):
            self.collector.add(event("click", product="H1"))  # known, but not shown
        with self.assertRaises(learning.Rejected):
            self.collector.add(event("click", search="c" * 16, product="G1"))

    def test_duplicates_are_ignored(self):
        self.collector.add(impression())
        self.assertEqual(self.collector.add(event("click", product="G1"))[0], True)
        self.assertEqual(self.collector.add(event("click", product="G1")), (False, "duplicate"))
        self.assertEqual(self.collector.add(impression()), (False, "duplicate"))
        self.assertEqual(self.collector.status()["events"], 2)

    def test_retention_size_bound_and_clear(self):
        self.collector.add(impression())
        self.now[0] += (learning.RETENTION_DAYS + 1) * 86400
        reloaded = learning.Collector(self.path, "local", known=lambda p: True, clock=lambda: self.now[0])
        self.assertEqual(reloaded.status()["events"], 0)
        small = learning.Collector(self.path, "local", known=lambda p: True, max_events=3, clock=lambda: self.now[0])
        for n in range(6):
            small.add(impression(search=f"{n:016x}"))
        self.assertEqual(small.status()["events"], 3)
        self.assertEqual(len(self.path.read_text(encoding="utf-8").splitlines()), 3)
        small.clear()
        self.assertFalse(self.path.exists())
        self.assertEqual(small.status()["events"], 0)

    def test_tenants_stay_separate(self):
        self.collector.add(impression())
        other = learning.Collector(self.path, "shop-b", known=lambda p: True, clock=lambda: self.now[0])
        self.assertEqual(other.status()["events"], 0)
        events = [json.loads(line) for line in self.path.read_text(encoding="utf-8").splitlines()]
        self.assertEqual(learning.aggregate(events, tenant="shop-b"), {})


class ExperimentTests(unittest.TestCase):
    def test_clicks_count_once_per_search_and_sparse_rows_are_ignored(self):
        events = [{"type": "impression", "search": "s1", "shown": ["A", "B"], "intent": {"categories": ["gloves"]}},
                  {"type": "click", "search": "s1", "product": "B"}, {"type": "click", "search": "s1", "product": "B"}]
        table = learning.aggregate(events)
        self.assertEqual(table["gloves#@B"]["clicks"], 1)
        self.assertEqual(learning.boosts(table), {})  # 1 impression < MIN_IMPRESSIONS

    def test_moves_are_bounded_and_never_change_the_set(self):
        experiment = learning.Experiment({"gloves#@E": 1.0, "gloves#@A": -1.0})
        items = [{"id": key} for key in "ABCDEF"]
        after = [i["id"] for i in experiment.reorder(items, {"categories": ["gloves"]})]
        self.assertEqual(sorted(after), list("ABCDEF"))
        alone = learning.Experiment({"gloves#@E": 1.0}).reorder(items, {"categories": ["gloves"]})
        self.assertEqual([i["id"] for i in alone].index("E"), 2)  # moved up exactly MAX_SHIFT
        self.assertEqual([i["id"] for i in experiment.reorder(items, {"categories": ["boots"]})], list("ABCDEF"))
        for key in "ABCDEF":
            self.assertLessEqual(abs("ABCDEF".index(key) - after.index(key)), learning.MAX_SHIFT)

    def test_the_bound_holds_when_many_items_are_boosted_or_demoted(self):
        import random
        rng = random.Random(7)
        for _ in range(300):
            n = rng.randint(1, 24)
            keys = [f"P{i}" for i in range(n)]
            preference = {f"gloves#@{k}": rng.choice((-1.0, -0.5, 0.0, 0.5, 1.0)) for k in keys}
            after = [i["id"] for i in learning.Experiment(preference).reorder([{"id": k} for k in keys],
                                                                              {"categories": ["gloves"]})]
            self.assertEqual(sorted(after), sorted(keys))
            self.assertLessEqual(max(abs(keys.index(k) - after.index(k)) for k in keys), learning.MAX_SHIFT)

    def test_experiment_is_off_by_default_and_never_touches_exact_codes_or_price_sort(self):
        service = adaptive.Adaptive(INDEX)
        self.assertEqual(service.respond("rukavice", 24)[0]["ranking"], recommend.RANKING_VERSION)
        base = [r["id"] for r in service.respond("rukavice", 24)[0]["results"]]
        last = base[-1]
        service.experiment = learning.Experiment({learning.intent_signature(
            learning.intent_of(plan("rukavice"))) + "@" + last: 1.0})
        moved = service.respond("rukavice", 24)[0]
        self.assertTrue(moved["ranking"].startswith("rules-0.6.4+fb-"))
        self.assertEqual(sorted(r["id"] for r in moved["results"]), sorted(base))
        self.assertNotEqual([r["id"] for r in moved["results"]], base)
        self.assertEqual([r["id"] for r in service.respond("G3", 24)[0]["results"]], ["G3"])
        cheap = [r["variant"]["price_czk"] for r in service.respond("rukavice", 24, filters={"sort": "price_asc"})[0]["results"]]
        self.assertEqual(cheap, sorted(cheap))

    def test_simulated_replay_reports_baseline_and_candidate(self):
        catalogue = [product(f"S{i:02d}", "gloves") for i in range(10)] + [product(f"T{i:02d}", "boots") for i in range(10)]
        report = learning.replay(catalogue)
        self.assertTrue(report["simulated"])
        self.assertTrue(report["all_same_products"])
        self.assertLessEqual(report["max_move"], learning.MAX_SHIFT)
        self.assertLessEqual(report["candidate_mean_rank"], report["baseline_mean_rank"])

    def test_experiment_file_is_validated(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "exp.json"
            for bad in ({"preference": {}}, {"schema": "ranking-experiment-1", "preference": {"x": 5}}):
                path.write_text(json.dumps(bad), encoding="utf-8")
                with self.assertRaises(ValueError):
                    learning.Experiment.load(path)


class ServerEventTests(unittest.TestCase):
    def start(self, events):
        service = adaptive.Adaptive(INDEX)
        httpd = server.make_server(INDEX, 0, service, brand=demo.load_brand(), events=events)
        thread = threading.Thread(target=httpd.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(lambda: (httpd.shutdown(), httpd.server_close()))
        return httpd.server_address[1]

    def call(self, port, method, path, body=None, headers=None):
        connection = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
        connection.request(method, path, body=body, headers={"Host": f"127.0.0.1:{port}"} | (headers or {}))
        reply = connection.getresponse()
        data = reply.read()
        connection.close()
        return reply.status, data

    def test_collection_is_off_by_default(self):
        port = self.start(None)
        self.assertEqual(self.call(port, "POST", "/next/demo/events", impression(),
                                   {"Content-Type": "application/json"})[0], 405)
        self.assertEqual(self.call(port, "GET", "/next/demo/events/status")[0], 404)
        self.assertFalse(json.loads(self.call(port, "GET", "/next/demo/config.json")[1])["events"])
        self.assertEqual(self.call(port, "POST", "/next/v1/search?q=rukavice")[0], 405)

    def test_enabled_collector_accepts_only_local_json_events(self):
        with tempfile.TemporaryDirectory() as folder:
            port = self.start(Path(folder) / "ev.jsonl")
            json_type = {"Content-Type": "application/json"}
            self.assertEqual(self.call(port, "POST", "/next/demo/events", impression(), json_type)[0], 202)
            self.assertEqual(self.call(port, "POST", "/next/demo/events", impression(),
                                       json_type | {"Origin": "http://evil.example"})[0], 403)
            self.assertEqual(self.call(port, "POST", "/next/demo/events", impression(),
                                       {"Content-Type": "text/plain"})[0], 415)
            self.assertEqual(self.call(port, "POST", "/next/demo/events", b"x" * 5000, json_type)[0], 413)
            self.assertEqual(self.call(port, "POST", "/next/demo/events", b"{bad", json_type)[0], 400)
            self.assertEqual(self.call(port, "POST", "/next/v1/search", impression(), json_type)[0], 405)
            status = json.loads(self.call(port, "GET", "/next/demo/events/status")[1])
            self.assertEqual(status["events"], 1)
            self.assertEqual(self.call(port, "POST", "/next/demo/events/clear", b"{}", json_type)[0], 200)
            self.assertEqual(json.loads(self.call(port, "GET", "/next/demo/events/status")[1])["events"], 0)


if __name__ == "__main__":
    unittest.main()
