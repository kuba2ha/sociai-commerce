"""Adaptive routing, abstention and the opt-in endpoint. Offline: the embedder is a
stand-in with chosen similarities, so nothing here measures a real model.
"""
import http.client
import json
import tempfile
import threading
import unittest
import urllib.parse
from pathlib import Path
from unittest.mock import patch

from discovery_next import adaptive, adaptive_eval, generate, knowledge, semantic, server
from discovery_next.search import Index
from isolated_env import setUpModule, tearDownModule
from test_discovery_next import product

PRODUCTS = [
    product("G1", "gloves", color="černá", insulated=True),
    product("G2", "gloves", color="bílá", insulated=False, heated=False),
    product("G3", "gloves"),
    product("J1", "jacket", color="černá"),
    product("H1", "integral", certification="ECE 22.05"),
    product("I1", "intercom", bluetooth=True),
    product("L1", "luggage"),
    product("B1", "brake_pads", model="BD-100"),
]
NOUNS = {"gloves": "rukavice", "jacket": "bunda", "integral": "helma", "intercom": "interkom",
         "luggage": "brašna", "brake_pads": "destičky"}
for item in PRODUCTS:
    item["name"] = f"SYN {item['model']} {NOUNS[item['category']]}"

AXES = ("intercom", "luggage", "gloves", "jacket", "integral", "brake_pads")
QUERY_AXES = {"povídat si": ("intercom",), "mezi dvěma": ("intercom", "luggage"), "ruce": ("gloves",),
              "prsty": ("gloves",)}


def unit_for(*categories):
    return semantic.unit([1.0 if axis in categories else 0.0 for axis in AXES] + [0.0])


class Embedder:
    def __init__(self, error=None):
        self.calls, self.error = [], error

    def __call__(self, texts):
        self.calls += texts
        if self.error:
            raise self.error
        out = []
        for text in texts:
            found = next((axes for key, axes in QUERY_AXES.items() if key in text), None)
            out.append(list(unit_for(*found)) if found else [0.0] * len(AXES) + [1.0])
        return out


def service(embedder=None, semantic_on=True, products=PRODUCTS):
    index = Index(knowledge.SYNTHETIC, products)
    if not semantic_on:
        return adaptive.Adaptive(index)
    vectors = {p["id"]: unit_for(p["category"]) for p in products}
    ranker = adaptive.Semantic(products, vectors, {"reject_below": 0.5, "single_margin": 0.1},
                               embed=embedder or Embedder())
    return adaptive.Adaptive(index, ranker)


def ids(public):
    return [r["id"] for r in public["results"]]


class RoutingTests(unittest.TestCase):
    def setUp(self):
        self.embed = Embedder()
        self.service = service(self.embed)

    def ask(self, query):
        return self.service.respond(query)

    def test_clear_requests_never_call_the_model(self):
        for query in ("rukavice", "černá bunda", "rukavice skladem do 3000", "KV-G1"):
            public, internal = self.ask(query)
            self.assertEqual(public["status"], "confirmed", query)
            self.assertIn(internal["route"], ("rules", "exact_identifier"), query)
        self.assertEqual(self.embed.calls, [])

    def test_unknown_identifier_is_never_substituted(self):
        for query in ("zx999999", "bunda zx999999", "8590000000000", "KV-G1 XY-123"):
            public, _internal = self.ask(query)
            self.assertEqual((public["status"], public["results"], public["suggestions"]),
                             ("no_verified_product", [], []), query)
        self.assertEqual(self.embed.calls, [])

    def test_code_made_of_known_words_asks_for_the_code(self):
        public, _internal = self.ask("KV-L2")
        self.assertEqual((public["status"], public["results"]), ("no_verified_product", []))
        products = [product("A1", "jacket", model="KV-100"), product("A2", "jacket", model="MD-200")]
        for item in products:
            item["name"] = "SYN " + item["model"].replace("-", " ")
        public, _internal = service(products=products).respond("KV-200")
        self.assertEqual((public["status"], public["results"]), ("no_verified_product", []))
        self.assertIn("kód", public["question"])

    def test_unverified_constraints_stay_mandatory(self):
        for query, word in (("tichá helma", "ticha"), ("lehká bunda", "lehka"), ("bunda velmor", "velmor"),
                            ("skladné rukavice", "skladne")):
            public, _internal = self.ask(query)
            self.assertEqual((public["status"], public["results"]), ("missing_attribute", []), query)
            self.assertIn(word, public["understood"]["unresolved"], query)
        public, _internal = self.ask("helma ECE 22.06")
        self.assertEqual(public["results"], [])
        self.assertNotEqual(public["status"], "confirmed")

    def test_a_stated_property_stops_the_semantic_route(self):
        for query in ("něco tichého na povídání", "povídat si, ale lehké"):
            public, _internal = self.ask(query)
            self.assertEqual(public["status"], "missing_attribute", query)
            self.assertEqual(public["suggestions"], [], query)
        self.assertEqual(self.embed.calls, [])

    def test_negation_and_relations_ask_back(self):
        for query in ("bunda bez membrány", "zámek na helmu s bundou"):
            public, _internal = self.ask(query)
            self.assertEqual((public["results"], public["suggestions"]), ([], []), query)
            self.assertIn(public["status"], ("ambiguous_intent", "missing_attribute"), query)
            self.assertTrue(public["question"], query)

    def test_vehicle_fitment_is_never_offered(self):
        for query in ("brzdové destičky na Yamaha MT-07", "něco na Hondu"):
            public, _internal = self.ask(query)
            self.assertEqual((public["status"], public["results"]), ("missing_attribute", []), query)
        self.assertEqual(self.embed.calls, [])

    def test_impossible_constraint_has_no_result(self):
        public, _internal = self.ask("černé rukavice do 10 Kč velikost 3XL")
        self.assertIn(public["status"], ("no_verified_product", "missing_attribute"))
        self.assertEqual(public["results"], [])


class NeedTests(unittest.TestCase):
    def test_cold_need_requires_verified_warmth(self):
        public, internal = service().respond("mrznou mi prsty")
        self.assertEqual((public["status"], ids(public), internal["route"]), ("confirmed", ["G1"], "need"))
        self.assertEqual({c["status"] for c in public["results"][0]["checks"]}, {"satisfied"})
        self.assertEqual(internal["similarity"], [{"id": "G1", "rank": 1, "cosine": 1.0}])
        self.assertEqual(public["understood"]["requirements"][0]["text"], "mrznou")

    def test_need_is_confirmed_without_the_model(self):
        for ranker_on, error in ((False, None), (True, OSError("down"))):
            public, internal = service(Embedder(error), ranker_on).respond("zebou mě ruce do 3000")
            self.assertEqual((public["status"], ids(public)), ("confirmed", ["G1"]))
            self.assertEqual(internal["similarity"], [])

    def test_unexplained_word_blocks_the_need(self):
        for query in ("mrznou mi prsty tiché", "mrznou mi prsty velmor", "nemrznou mi ruce"):
            public, _internal = service().respond(query)
            self.assertNotEqual(public["status"], "confirmed", query)
            self.assertEqual(public["results"], [], query)

    def test_uncertain_needs_become_questions(self):
        for query in ("mrznou mi nohy", "je mi zima na motorce", "mám rukavice a mrznou mi ruce",
                      "mrznou mi ruce v rukavicích", "bunda aby mi nemrzly ruce"):
            public, _internal = service().respond(query)
            self.assertEqual((public["status"], public["results"]), ("ambiguous_intent", []), query)
            self.assertTrue(public["question"].endswith("?"), query)

    def test_low_similarity_does_not_veto_a_verified_need(self):
        products = [product("G1", "gloves", insulated=True)]
        adapted = service(Embedder(), products=products)
        adapted.semantic.vectors = {"G1": unit_for("jacket")}
        public, internal = adapted.respond("mrznou mi prsty")
        self.assertEqual((public["status"], ids(public)), ("confirmed", ["G1"]))
        self.assertLess(internal["similarity"][0]["cosine"], adapted.semantic.calibration["reject_below"])


class TypoTests(unittest.TestCase):
    def test_single_clear_typo_is_repaired_and_disclosed(self):
        embed = Embedder()
        public, internal = service(embed).respond("rukavcie")
        self.assertEqual((public["status"], internal["route"]), ("confirmed", "typo"))
        self.assertEqual(public["understood"]["corrections"], [{"from": "rukavcie", "to": "rukavice"}])
        self.assertIn("rukavice", public["message"])
        self.assertEqual(embed.calls, [])

    def test_words_are_not_repaired_into_constraints(self):
        for query in ("skladné brašny", "tenké rukavice", "lehké rukavice"):
            public, _internal = service().respond(query)
            self.assertEqual(public["understood"]["corrections"], [], query)
            self.assertEqual(public["results"], [], query)


class SemanticTests(unittest.TestCase):
    def test_neighbour_is_only_a_question(self):
        # 0.6.0 reads "povídat si se spolujezdcem" with rules (see the next test), so the
        # semantic path is exercised with words the rules still cannot read.
        query = "povídat si při vyjížďkách do 3000"
        public, internal = service().respond(query)
        self.assertEqual((public["status"], public["results"], internal["route"]),
                         ("ambiguous_intent", [], "semantic"))
        self.assertEqual(public["question"], "Hledáte interkom?")
        option = public["suggestions"][0]
        self.assertEqual((option["query"], option["choose"]), (query, "intercom"))
        # The words the type cannot prove are named before the customer accepts.
        self.assertEqual(option["drop"], ["povidat", "pri", "vyjizdkach"])
        self.assertIn("„povídat, při, vyjížďkách“", option["confirmation"])
        self.assertNotIn("Bez ověření", option["confirmation"])
        accepted, _internal = service().respond(option["query"], choose=option["choose"], drop=option["drop"])
        self.assertEqual(ids(accepted), ["I1"])
        self.assertIn("price_max:3000", [c["key"] for c in accepted["chips"]])

    def test_talking_to_a_passenger_is_read_by_rules_and_needs_rider_data(self):
        embed = Embedder()
        public, internal = service(embed).respond("povídat si se spolujezdcem do 3000")
        self.assertEqual(internal["route"], "rules")
        self.assertEqual(public["understood"]["categories"], ["intercom"])
        self.assertIn("riders_min:2", [c["key"] for c in public["chips"]])
        # These intercoms carry no rider count, so nothing is confirmed and no model is asked.
        self.assertEqual((public["status"], public["results"]), ("missing_attribute", []))
        self.assertEqual(embed.calls, [])

    def test_two_close_types_are_both_offered(self):
        public, _internal = service().respond("mezi dvěma")
        self.assertEqual(len(public["suggestions"]), 2)
        self.assertIn(", nebo ", public["question"])

    def test_out_of_domain_is_rejected(self):
        public, internal = service().respond("recept na guláš")
        self.assertEqual((public["status"], public["results"], public["suggestions"]), ("out_of_domain", [], []))
        self.assertLess(internal["similarity"][0]["cosine"], 0.5)

    def test_public_response_has_no_diagnostics(self):
        for query in ("povídat si", "recept na guláš", "mrznou mi prsty", "bunda", "tichá bunda"):
            public, _internal = service().respond(query)
            text = json.dumps(public)
            for key in ("cosine", "similarity", "score", "diagnostic", "unconfirmed", "model_digest"):
                self.assertNotIn(key, text, (query, key))

    def test_query_embedding_is_cached_and_bounded(self):
        embed = Embedder()
        adapted = service(embed)
        self.assertFalse(adapted.respond("povídat si")[1]["cache_hit"])
        self.assertTrue(adapted.respond("  Povídat si ")[1]["cache_hit"])
        self.assertEqual(len(embed.calls), 1)
        with patch.object(adaptive, "CACHE_SIZE", 2):
            for number in range(4):
                adapted.respond("povídat si " + "a " * number)
        self.assertLessEqual(len(adapted.semantic._cache), 2)

    def test_timeout_and_failure_fall_back_without_results(self):
        for error, counter in ((TimeoutError(), "timeouts"), (OSError("refused"), "failures")):
            adapted = service(Embedder(error))
            public, internal = adapted.respond("povídat si")
            self.assertEqual((public["status"], public["results"], internal["fallback"]),
                             ("model_unavailable", [], "model_unavailable"))
            self.assertEqual(adapted.semantic.stats[counter], 1)
            self.assertEqual(len(adapted.semantic._cache), 0)
        public, internal = service(semantic_on=False).respond("povídat si")
        self.assertEqual((public["status"], internal["fallback"]), ("model_unavailable", "semantic_off"))


class CalibrationTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.dir = Path(folder.name)

    def test_thresholds_from_observations(self):
        reject, margin = adaptive_eval.choose(
            [(0.3, False), (0.4, False), (0.6, True), (0.7, True)],
            [(0.001, False), (0.05, True), (0.2, True)])
        self.assertEqual((reject, margin), (0.5, 0.05))
        self.assertEqual(adaptive_eval.choose([(0.3, False), (0.6, True)], [(0.1, False)])[1], 1.0)

    def test_calibration_is_bound_to_model_and_corpus(self):
        stats = {"model": "m", "model_digest": "d", "doc_version": "v", "corpus_digest": "c"}
        path = self.dir / "calibration.json"
        path.write_text(json.dumps(stats | {"reject_below": 0.4, "single_margin": 0.1}), encoding="utf-8")
        self.assertEqual(adaptive.load_calibration(stats, path)["reject_below"], 0.4)
        for key in stats:
            with self.assertRaises(semantic.Unavailable):
                adaptive.load_calibration(stats | {key: "other"}, path)
        with self.assertRaises(semantic.Unavailable):
            adaptive.load_calibration(stats, self.dir / "missing.json")

    def test_frozen_file_matches_the_default_fixture(self):
        generate.write(self.dir)
        records = list(knowledge.fixture_records(self.dir))
        stats = semantic.document_vectors(records, {"model": "x", "digest": "y"}, self.dir / "c.sqlite3",
                                          lambda texts: [[1.0]] * len(texts))[1]
        frozen = json.loads(adaptive.CALIBRATION.read_text(encoding="utf-8"))
        self.assertEqual(frozen["corpus_digest"], stats["corpus_digest"])
        self.assertEqual(frozen["doc_version"], semantic.DOC_VERSION)

    def test_model_is_refused_outside_small_synthetic_data(self):
        for index in (Index(knowledge.ACTUAL, PRODUCTS), Index(knowledge.SYNTHETIC, PRODUCTS)):
            with patch.object(adaptive, "MAX_PRODUCTS", 2), self.assertRaises(semantic.Unavailable):
                adaptive.open_semantic(index)

    def test_offline_evaluation_has_no_unsafe_answer(self):
        generate.write(self.dir / "fixture")
        db = self.dir / "synthetic.sqlite3"
        knowledge.build(knowledge.fixture_records(self.dir / "fixture"), db, knowledge.SYNTHETIC)
        adapted = adaptive.Adaptive(Index.open(db))
        truth = adaptive_eval.benchmark.Truth(db)
        for cases in adaptive_eval.SPLITS.values():
            summary = adaptive_eval.summarize(adaptive_eval.score(adapted, truth, cases))
            self.assertEqual(summary["hard_constraint_violations"], 0)
            self.assertTrue(summary["false_confirmations"].startswith("0/"), summary)

    def test_dev_and_holdout_do_not_share_queries(self):
        dev, holdout = ({q for _g, q, _e, _s in split} for split in adaptive_eval.SPLITS.values())
        self.assertFalse(dev & holdout)


class EndpointTests(unittest.TestCase):
    def serve(self, **options):
        httpd = server.make_server(Index(knowledge.SYNTHETIC, PRODUCTS), 0, **options)
        thread = threading.Thread(target=httpd.serve_forever)
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(httpd.server_close)
        self.addCleanup(httpd.shutdown)
        return httpd.server_address[1]

    def get(self, port, query, mode=""):
        connection = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
        self.addCleanup(connection.close)
        connection.request("GET", "/next/search?q=" + urllib.parse.quote(query) + mode)
        response = connection.getresponse()
        return response.status, json.loads(response.read())

    def test_adaptive_mode_is_opt_in(self):
        port = self.serve()
        self.assertEqual(self.get(port, "bunda", "&mode=adaptive")[0], 400)
        status, data = self.get(port, "bunda")
        self.assertEqual((status, "status" in data, "unconfirmed" in data), (200, False, True))

    def test_adaptive_mode_keeps_the_default(self):
        port = self.serve(service=service())
        self.assertNotIn("status", self.get(port, "bunda")[1])
        status, data = self.get(port, "mrznou mi prsty", "&mode=adaptive")
        self.assertEqual((status, data["status"]), (200, "confirmed"))
        self.assertNotIn("diagnostics", data)
        self.assertEqual(self.get(port, "bunda", "&mode=magic")[0], 400)

    def test_diagnostics_only_on_request(self):
        port = self.serve(service=service(), diagnostics=True)
        data = self.get(port, "recept na guláš", "&mode=adaptive")[1]
        self.assertEqual(data["diagnostics"]["route"], "semantic")


if __name__ == "__main__":
    unittest.main()
