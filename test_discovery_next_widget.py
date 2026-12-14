"""Constraint preservation of follow-ups, filters, autocomplete and the demo routes.

Offline and invented data; the embedder is a stand-in. The follow-up requests
are really sent and their results checked, not just the suggestion text.
"""
import http.client
import json
import tempfile
import threading
import unittest
import urllib.parse
from pathlib import Path

from discovery_next import adaptive, adaptive_eval, complete, demo, knowledge, semantic, server
from discovery_next.search import Index
from isolated_env import setUpModule, tearDownModule
from test_discovery_next import product, variant
from test_discovery_next_adaptive import Embedder, unit_for

PRODUCTS = [
    product("G1", "gloves", color="černá", insulated=True, variants=[variant("G1-M", price=900, size="M")]),
    product("G2", "gloves", color="bílá", insulated=True, variants=[variant("G2-L", price=2500)]),
    product("B1", "boots", color="černá", insulated=True, variants=[variant("B1-42", price=1800, size="42")]),
    product("B2", "boots", color="černá", insulated=False, heated=False),
    product("B3", "boots", color="modrá", insulated=True, variants=[variant("B3-43", price=4000, size="43")]),
    product("P1", "pants", insulated=True, variants=[variant("P1-L", price=2900, stock=0)]),
    product("I1", "intercom", bluetooth=True, variants=[variant("I1-V", price=1990, size=None)]),
    product("I2", "intercom", bluetooth=True, variants=[variant("I2-V", price=5990, size=None)]),
    product("L1", "luggage", color="černá"),
    product("D1", "brake_pads", model="BD-100"),
]
NOUNS = {"gloves": "rukavice", "boots": "boty", "pants": "kalhoty", "intercom": "interkom",
         "luggage": "brašna", "brake_pads": "destičky"}
for item in PRODUCTS:
    item["name"] = f"SYN Korvan {item['model']} {NOUNS[item['category']]}"


def adapted(embedder=None):
    # The stand-in embedder has no axis for boots or pants; those products are orthogonal to every query.
    vectors = {p["id"]: unit_for(p["category"]) if p["category"] not in ("boots", "pants")
               else semantic.unit([0.0] * 6 + [1.0]) for p in PRODUCTS}
    ranker = adaptive.Semantic(PRODUCTS, vectors, {"reject_below": 0.5, "single_margin": 0.1},
                               embed=embedder or Embedder())
    return adaptive.Adaptive(Index(knowledge.SYNTHETIC, PRODUCTS), ranker)


def ids(public):
    return sorted(item["id"] for item in public["results"])


class FollowUpTests(unittest.TestCase):
    def follow(self, query, pick=0, engine=None):
        engine = engine or adapted()
        first = engine.respond(query)[0]
        option = first["suggestions"][pick]
        second = engine.respond(option["query"], choose=option["choose"], drop=option["drop"])[0]
        self.assertEqual(second["total_confirmed"], option["verified_count"])
        return first, option, second

    def test_answer_keeps_the_original_query_and_price(self):
        first, option, second = self.follow("mrznou mi nohy do 3000", pick=1)
        self.assertEqual((first["results"], option["query"], option["choose"], option["drop"]),
                         ([], "mrznou mi nohy do 3000", "boots", []))
        self.assertEqual((second["status"], ids(second)), ("confirmed", ["B1"]))

    def test_answer_keeps_a_negated_colour(self):
        _first, option, second = self.follow("mrznou mi nohy ne černé")
        self.assertEqual((option["query"], option["choose"], second["status"], ids(second)),
                         ("mrznou mi nohy ne černé", "boots", "confirmed", ["B3"]))
        self.assertIn("not_color:black", [chip["key"] for chip in second["chips"]])

    def test_semantic_answer_needs_consent_and_keeps_price_and_exclusion(self):
        engine = adapted()
        first, option, second = self.follow("povídat si cestou pod 3000", engine=engine)
        self.assertEqual(first["results"], [])
        self.assertTrue(option["confirmation"].startswith("Ukážeme interkomy; slova „povídat, cestou“"))
        self.assertEqual(ids(second), ["I1"])
        self.assertTrue(any("Na váš pokyn" in note for note in second["notices"]))
        # Choosing the type without consent leaves the words mandatory.
        kept = engine.respond(option["query"], choose="intercom")[0]
        self.assertEqual((kept["status"], kept["results"]), ("missing_attribute", []))

    def test_no_type_is_offered_when_a_word_cannot_be_dropped(self):
        for query in ("povídat si nesnáším", "povídat si alespoň trochu", "povídat si 5"):
            public = adapted().respond(query)[0]
            self.assertEqual((public["results"], public["suggestions"]), ([], []), query)

    def test_excluded_category_stays_excluded(self):
        public = adapted().respond("mrznou mi nohy ne kalhoty")[0]
        self.assertNotIn("pants", [option["choose"] for option in public["suggestions"]])
        self.assertNotIn("P1", ids(public))

    def test_only_unread_words_and_harmless_conditions_can_be_dropped(self):
        engine = adapted()
        relax = engine.respond("tiché rukavice do 3000")[0]["relax"]
        self.assertEqual((relax["drop"], relax["words"]), (["tiche"], ["tiché"]))
        after = engine.respond("tiché rukavice do 3000", drop=relax["drop"])[0]
        self.assertEqual((after["status"], ids(after)), ("confirmed", ["G1", "G2"]))
        self.assertEqual([item["label"] for item in after["removed"]], ["„tiché“"])
        for query, drop in (("rukavice na Yamaha MT-07", ["fitment:mt-07"]), ("helma ECE 22.06", ["certification:22.06"]),
                            ("rukavice do 3000", ["category"]), ("rukavice", ["tiche"]),
                            ("bunda bez membrány", ["membrany"]), ("rukavice do 5", ["do"])):
            with self.assertRaises(ValueError, msg=(query, drop)):
                engine.respond(query, drop=drop)

    def test_dropping_a_condition_keeps_the_others(self):
        public = adapted().respond("černé rukavice do 1000", drop=["color:black"])[0]
        self.assertEqual(ids(public), ["G1"])
        public = adapted().respond("černé rukavice do 1000", drop=["price_max:1000"])[0]
        self.assertEqual(ids(public), ["G1"])
        self.assertIn("barva černá", [chip["label"] for chip in public["chips"]])

    def test_chosen_type_must_fit_the_query(self):
        for query, choose in (("rukavice", "boots"), ("rukavice", "nonsense")):
            with self.assertRaises(ValueError):
                adapted().respond(query, choose=choose)

    def test_low_similarity_still_confirms_a_verified_need(self):
        engine = adapted()
        engine.semantic.vectors = {pid: [0.0] * len(vector) for pid, vector in engine.semantic.vectors.items()}
        public = engine.respond("mrznou mi ruce do 1000")[0]
        self.assertEqual((public["status"], ids(public)), ("confirmed", ["G1"]))
        for query in ("mrznou mi ruce velmor", "mrznou mi nohy"):
            self.assertNotEqual(engine.respond(query)[0]["status"], "confirmed", query)


class FilterTests(unittest.TestCase):
    def test_filters_only_narrow(self):
        engine = adapted()
        self.assertEqual(ids(engine.respond("rukavice do 3000", filters={"color": "black"})[0]), ["G1"])
        self.assertEqual(ids(engine.respond("rukavice do 1000", filters={"price_max": "5000"})[0]), ["G1"])
        self.assertEqual(ids(engine.respond("boty", filters={"size": "42"})[0]), ["B1"])

    def test_price_size_and_stock_hold_on_one_variant(self):
        public = adapted().respond("kalhoty", filters={"stock": "1"})[0]
        self.assertEqual((public["status"], public["results"]), ("no_verified_product", []))
        self.assertIn("filtr", public["message"])
        self.assertIsNotNone(public["facets"])  # The customer can undo the filter.

    def test_facets_offer_known_values_of_the_query(self):
        public = adapted().respond("boty", filters={"color": "black"})[0]
        self.assertEqual(public["facets"]["sizes"], ["L", "42", "43"])
        self.assertEqual(public["facets"]["colors"], ["black", "blue"])  # The other colour stays selectable.
        self.assertEqual((public["facets"]["price_min"], public["facets"]["price_max"]), (1800, 4000))
        chip = [c for c in public["chips"] if c["source"] == "filter"]
        self.assertEqual([(c["key"], c["removable"]) for c in chip], [("color:black", True)])

    def test_invalid_filters_are_refused(self):
        for filters in ({"price_max": "-1"}, {"size": "huge"}, {"color": "pink"}, {"brand": "nobody"},
                        {"sort": "random"}, {"other": "1"}):
            with self.assertRaises(ValueError, msg=filters):
                adapted().respond("boty", filters=filters)

    def test_display_fields_carry_only_known_facts(self):
        item = adapted().respond("D1 BD-100")[0]["results"] or adapted().respond("BD-100")[0]["results"]
        self.assertEqual((item[0]["facts"], item[0]["provenance"], item[0]["url"]), ([], "synthetic_fixture", ""))
        public = adapted().respond("boty do 2000")[0]
        self.assertEqual({f["label"] for f in public["results"][0]["facts"]}, {"Barva", "Zateplené"})


class CompleteTests(unittest.TestCase):
    def setUp(self):
        self.embed = Embedder()
        self.completer = complete.Completer(adapted(self.embed))

    def texts(self, typed):
        return [item["text"] for item in self.completer.suggest(typed)["completions"]]

    def test_completion_never_rewrites_what_was_typed(self):
        self.assertIn("černé rukavice", self.texts("černé ruka"))
        for typed in ("černé ruka", "mrznou mi prs", "boty do 2000 skl"):
            head = typed.rsplit(" ", 1)[0]
            for text in self.texts(typed):
                self.assertTrue(text.startswith(head.split()[0]), (typed, text))
        for typed in ("bunda ne", "rukavice bez", "ruk ", "r", ""):
            self.assertEqual(self.texts(typed), [], typed)

    def test_typing_unknown_words_never_calls_the_model(self):
        for typed in ("povídat si skl", "recept na guláš ruka", "xyz černá"):
            self.completer.suggest(typed)
        self.assertEqual(self.embed.calls, [])

    def test_only_verified_completions_with_counts_and_no_model(self):
        for item in self.completer.suggest("rukav")["completions"]:
            self.assertGreater(item["count"], 0, item)
        self.assertEqual(self.texts("kožen"), [])
        self.assertEqual(self.embed.calls, [])

    def test_products_match_every_typed_word(self):
        self.assertEqual([p["id"] for p in self.completer.suggest("korvan BD-100")["products"]], ["D1"])
        self.assertEqual(self.completer.suggest("korvan do 2000")["products"], [])
        with self.assertRaises(ValueError):
            self.completer.suggest("x" * 101)


class SellerFormTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "seller.csv"

    def test_blank_form_is_never_overwritten(self):
        adaptive_eval.seller_form(self.path, rows=2)
        text = self.path.read_text(encoding="utf-8-sig")
        self.assertEqual(text.splitlines()[0].split(";"), list(adaptive_eval.SELLER_FIELDS))
        with self.assertRaises(ValueError):
            adaptive_eval.seller_score(adapted(), self.path)  # Nothing filled in yet.
        with self.assertRaises(FileExistsError):
            adaptive_eval.seller_form(self.path)

    def test_filled_form_reports_unsafe_answers(self):
        self.path.write_text("\n".join((";".join(adaptive_eval.SELLER_FIELDS),
                                        "S01;rukavice do 1000;confirm;G1;G2;",
                                        "S02;tiché rukavice;ask;;;",
                                        "S03;boty;refuse;;B1;")), encoding="utf-8")
        report = adaptive_eval.seller_score(adapted(), self.path)
        self.assertEqual((report["queries"], report["behaviour_correct"], report["false_confirmations"],
                          report["forbidden_shown"]), (3, 2, 1, 1))
        self.path.write_text(";".join(adaptive_eval.SELLER_FIELDS) + "\nS01;boty;maybe;;;", encoding="utf-8")
        with self.assertRaises(ValueError):
            adaptive_eval.seller_score(adapted(), self.path)


class DemoRouteTests(unittest.TestCase):
    def serve(self, **options):
        httpd = server.make_server(Index(knowledge.SYNTHETIC, PRODUCTS), 0, **options)
        thread = threading.Thread(target=httpd.serve_forever)
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(httpd.server_close)
        self.addCleanup(httpd.shutdown)
        return httpd.server_address[1]

    def get(self, port, path, headers=None):
        connection = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
        self.addCleanup(connection.close)
        connection.request("GET", path, headers=headers or {})
        response = connection.getresponse()
        return response.status, dict(response.getheaders()), response.read()

    def test_sandbox_is_opt_in(self):
        for options in ({}, {"service": adapted()}, {"brand": demo.load_brand()}):
            port = self.serve(**options)
            for path in ("/next/demo", "/next/demo/widget.js", "/next/demo/config.json", "/next/suggest?q=ruk"):
                self.assertEqual(self.get(port, path)[0], 404, (options.keys(), path))

    def test_static_files_config_and_suggest(self):
        port = self.serve(service=adapted(), brand=demo.load_brand())
        for path, (_name, content_type) in demo.FILES.items():
            status, headers, body = self.get(port, path)
            self.assertEqual((status, headers["Content-Type"], headers["X-Content-Type-Options"]),
                             (200, content_type, "nosniff"), path)
            self.assertTrue(body, path)
        self.assertIn("default-src 'none'", self.get(port, "/next/demo")[1]["Content-Security-Policy"])
        config = json.loads(self.get(port, "/next/demo/config.json")[2])
        self.assertEqual((config["dataset"], config["semantic"], config["api"]), ("synthetic", True, "v1"))
        self.assertEqual(json.loads(self.get(port, "/next/v1/search?q=rukavice&limit=2&offset=2")[2])["offset"], 2)
        data = json.loads(self.get(port, "/next/suggest?q=" + urllib.parse.quote("černé ruk"))[2])
        self.assertEqual(data["completions"][0]["text"], "černé rukavice")

    def test_no_traversal_and_loopback_only(self):
        port = self.serve(service=adapted(), brand=demo.load_brand())
        for path in ("/next/demo/../server.py", "/next/demo/%2e%2e/server.py", "/next/demo/brand.json"):
            self.assertEqual(self.get(port, path)[0], 404, path)
        for headers in ({"Host": "evil.example"}, {"Origin": "http://evil.example"}):
            self.assertEqual(self.get(port, "/next/demo", headers)[0], 403, headers)

    def test_follow_up_and_filters_over_http(self):
        port = self.serve(service=adapted(), brand=demo.load_brand())

        def search(**params):
            status, _headers, body = self.get(
                port, "/next/search?" + urllib.parse.urlencode({"mode": "adaptive"} | params, doseq=True))
            return status, json.loads(body)

        status, data = search(q="mrznou mi nohy do 3000", choose="boots")
        self.assertEqual((status, ids(data)), (200, ["B1"]))
        status, data = search(q="tiché rukavice", drop=["tiche"], color="black", sort="price_asc")
        self.assertEqual((status, ids(data), data["sort"]), (200, ["G1"], "price_asc"))
        for bad in ({"drop": ["x"] * 13}, {"choose": "x"}, {"price_max": "abc"}):
            self.assertEqual(search(q="rukavice", **bad)[0], 400, bad)

    def test_brand_settings_are_validated(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "brand.json"
            for data in ({"accent": "red"}, {"accent": "#000000", "css": "x"}, {"accent": "#000000", "theme": "x"},
                         {"accent": "#000000", "name": "x" * 81}, []):
                path.write_text(json.dumps(data), encoding="utf-8")
                with self.assertRaises(ValueError, msg=data):
                    demo.load_brand(path)


if __name__ == "__main__":
    unittest.main()
