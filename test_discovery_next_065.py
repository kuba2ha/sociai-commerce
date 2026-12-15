"""0.6.5: shopping advisor answers for the four owner journeys that were still partial or wrong.

Developer-authored variations, negatives and ambiguous cases on invented data. The owner's
sentences are regression inputs, not an independent holdout and not proof of relevance.
The strict reply (status, results, counts, recommendation) must stay as before; the advisor
is an additive field built from strict follow-ups and catalogue facts only."""
import http.client
import json
import threading
import unittest

from discovery_next import adaptive, advisor, demo, knowledge, labels, server
from discovery_next.search import Index
from isolated_env import setUpModule, tearDownModule  # noqa: F401
from test_discovery_next import product, variant

PRODUCTS = [
    # Helmets: Pinlock in the box, ready only, neither; glasses-ready ones at different prices.
    product("H1", "integral", color="černá", pinlock_included=True, pinlock_ready=True, glasses_ready=True,
            variants=[variant("H1-M", price=7000, stock=2, size="M")]),
    product("H2", "integral", color="bílá", pinlock_included=True, pinlock_ready=True, glasses_ready=True,
            variants=[variant("H2-M", price=2500, stock=1, size="M")]),
    product("H3", "modular", color="bílá", pinlock_ready=True, glasses_ready=True,
            variants=[variant("H3-M", price=4500, stock=0, size="M")]),
    product("H4", "open", color="modrá", pinlock_ready=False, glasses_ready=False,
            variants=[variant("H4-M", price=1500, stock=3, size="M")], brand="SYN Brisel", model="BS-4000"),
    product("H5", "integral", color="modrá", glasses_ready=True, variants=[variant("H5-M", price=9500, stock=1, size="M")]),
    # Two helmets that share a brand, for an ambiguous own-model lookup.
    product("H6", "integral", brand="SYN Tarvo", model="TV-1", pinlock_ready=True),
    product("H7", "integral", brand="SYN Tarvo", model="TV-12", pinlock_ready=True),
    product("H8", "integral", brand="SYN Tarvo", model="TV-1", color="bílá", pinlock_ready=True),
    # Rain: waterproof whole product, water resistant, no protection, scope unknown.
    product("R1", "rainwear", water_protection="waterproof", water_protection_scope="whole_product"),
    product("R2", "rainwear", water_protection="water_resistant", water_protection_scope="whole_product"),
    product("J1", "jacket", gender="men", water_protection="waterproof", water_protection_scope="whole_product",
            variants=[variant("J1-L", price=4000, stock=1, size="L")]),
    product("J2", "jacket", gender="women", water_protection="water_resistant", water_protection_scope="whole_product",
            variants=[variant("J2-M", price=3000, stock=0, size="M")]),
    product("J3", "jacket", gender="unisex", water_protection="waterproof", water_protection_scope="whole_product",
            variants=[variant("J3-L", price=2000, stock=1, size="L")]),
    product("J4", "jacket", water_protection="none", variants=[variant("J4-L", price=2500, stock=1, size="L")]),
    product("J5", "jacket", gender="men", color="černá", variants=[variant("J5-M", price=6000, stock=1, size="M")]),
    product("J6", "jacket", gender="women", color="černá", variants=[variant("J6-L", price=5500, stock=1, size="L")]),
    product("J7", "jacket", gender="kids", variants=[variant("J7-S", price=1500, stock=1, size="S")]),
    product("G1", "gloves", water_protection="water_resistant", water_protection_scope="whole_product", gender="men"),
    product("G2", "gloves", water_protection="waterproof", water_protection_scope="whole_product", gender="women",
            model="GL-200"),
    product("B1", "boots", water_protection="none"),
]
INDEX = Index(knowledge.SYNTHETIC, PRODUCTS)
BY_ID = {p["id"]: p for p in PRODUCTS}


def ids(items):
    return sorted(item["id"] for item in items)


def fact(pid, key):
    return BY_ID[pid]["facts"].get(key, [None])[0]


class Base(unittest.TestCase):
    def setUp(self):
        self.service = adaptive.Adaptive(INDEX)

    def ask(self, query, **more):
        return self.service.respond(query, 24, **more)[0]

    def follow(self, action, limit=24):
        """Run an advisor action exactly as a page would send it back."""
        return self.service.respond(action["query"], limit, choose=action["choose"], drop=action["drop"],
                                    filters=action["filters"], owned=action["owned"])[0]


class OwnedProblemTests(Base):
    def test_fog_on_an_owned_helmet_gives_tips_a_model_check_and_an_optional_purchase(self):
        for query in ("Mlží se mi plexi na helmě", "zamlžuje se mi plexi na helmě", "zahmlieva sa mi prilba"):
            with self.subTest(query=query):
                public = self.ask(query)
                # The strict reply is the 0.6.4 one: a question, no products, one verified purchase button.
                self.assertEqual((public["status"], public["results"], len(public["suggestions"])),
                                 ("ambiguous_intent", [], 1))
                adv = public["advisor"]
                self.assertEqual((adv["kind"], adv["topic"]), ("owned_problem", "fog"))
                self.assertTrue(adv["tips"] and adv["tips_note"].startswith("Obecné rady"))
                self.assertEqual(adv["ask_model"]["query"], query)
                self.assertEqual(len(adv["actions"]), 1)  # buying is offered, never forced
                self.assertNotIn("results", adv)

    def test_tips_promise_nothing(self):
        for tips in advisor.TIPS.values():
            text = " ".join(tips).lower()
            for word in ("zaručen", "garant", "vždy", "100 %", "kompatibilní"):
                self.assertNotIn(word, text)

    def test_purchase_path_keeps_budget_and_exclusions(self):
        public = self.ask("Mlží se mi plexi na helmě do 8000 bez černé")
        action = public["advisor"]["actions"][0]
        self.assertEqual(action["count"], public["suggestions"][0]["verified_count"])
        shown = self.follow(action)
        self.assertEqual(shown["status"], "confirmed")
        self.assertEqual(ids(shown["results"]), ["H2"])  # H1 black, H5 over budget and no Pinlock
        self.assertTrue({"price_max:8000"} <= {c["key"] for c in shown["chips"]})

    def test_ui_filters_travel_with_every_action(self):
        public = self.ask("Mlží se mi plexi na helmě", filters={"price_max": "5000"})
        adv = public["advisor"]
        self.assertEqual(adv["ask_model"]["filters"], {"price_max": "5000"})
        self.assertEqual(adv["actions"][0]["filters"], {"price_max": "5000"})
        self.assertEqual(ids(self.follow(adv["actions"][0])["results"]), ["H2"])

    def test_own_model_reports_catalogue_facts_only(self):
        found = self.ask("Mlží se mi plexi na helmě", owned="SYN Brisel BS-4000")["advisor"]["owned"]
        self.assertEqual((found["status"], found["id"]), ("found", "H4"))
        self.assertEqual(found["facts"], [{"label": "Příprava na Pinlock", "value": "ne"},
                                          {"label": "Pinlock v balení", "value": "katalog neuvádí"}])
        self.assertIn("přípravu na Pinlock nemá", found["text"])
        ready = self.ask("Mlží se mi plexi na helmě", owned="KV-H3")["advisor"]["owned"]
        self.assertEqual(ready["id"], "H3")
        self.assertIn("ověřenou nemáme", ready["text"])  # no claim that an insert fits
        boxed = self.ask("Mlží se mi plexi na helmě", owned="kv-h1")["advisor"]["owned"]
        self.assertIn("součástí balení", boxed["text"])

    def test_unknown_or_ambiguous_model_is_said_honestly(self):
        missing = self.ask("Mlží se mi plexi na helmě", owned="Značka X model 9")["advisor"]["owned"]
        self.assertEqual(missing["status"], "not_found")
        self.assertIn("nic neověříme", missing["text"])
        several = self.ask("Mlží se mi plexi na helmě", owned="SYN Tarvo TV-1")["advisor"]["owned"]
        # Two products share the model TV-1: both are offered, none is chosen for the customer.
        self.assertEqual(several["status"], "several")
        self.assertEqual(sorted(a["owned"] for a in several["choices"]), ["H6", "H8"])
        # TV-12 contains TV-1, but only the longer, exact model counts.
        self.assertEqual(self.ask("Mlží se mi plexi na helmě", owned="SYN Tarvo TV-12")["advisor"]["owned"]["id"], "H7")
        chosen = self.follow(several["choices"][1])["advisor"]["owned"]
        self.assertEqual((chosen["status"], chosen["id"]), ("found", "H8"))
        self.assertEqual(self.ask("Mlží se mi plexi na helmě", owned="SYN Tarvo")["advisor"]["owned"]["status"],
                         "not_found")  # a brand alone names no helmet

    def test_a_longer_or_different_code_never_reads_as_a_catalogue_model(self):
        # Codes not in the catalogue that contain a catalogue code: never another helmet's facts.
        for owned in ("SYN Tarvo TV-123", "KV-H10", "SYN Brisel BS-40000", "SYN Tarvo TV-1X", "KV-H1X",
                      "SYN Tarvo XTV-12"):
            with self.subTest(owned=owned):
                found = self.ask("Mlží se mi plexi na helmě", owned=owned)["advisor"]["owned"]
                self.assertEqual(found["status"], "not_found")
        # Separators and case are still ignored for a whole code.
        for owned in ("SYN Tarvo tv12", "syn tarvo TV 12", "KV H3", "kvh3"):
            with self.subTest(owned=owned):
                self.assertEqual(self.ask("Mlží se mi plexi na helmě", owned=owned)["advisor"]["owned"].get("id"),
                                 "H7" if "12" in owned else "H3")

    def test_own_model_is_looked_up_only_in_the_complaint_family(self):
        # A glove code is not a helmet.
        self.assertEqual(self.ask("Mlží se mi plexi na helmě", owned="KV-GL-200")["advisor"]["owned"]["status"],
                         "not_found")
        gloves = self.ask("promokají mi rukavice", owned="KV-GL-200")["advisor"]
        self.assertEqual((gloves["topic"], gloves["owned"]["id"]), ("wet_gloves", "G2"))
        self.assertIn("nepromokavé", gloves["owned"]["text"])

    def test_owned_text_is_bounded(self):
        with self.assertRaises(ValueError):
            self.ask("Mlží se mi plexi na helmě", owned="x" * 81)

    def test_explicit_new_helmet_search_is_unchanged(self):
        public = self.ask("chci novou helmu, ve které se plexi nemlží")
        self.assertEqual((public["status"], ids(public["results"])), ("confirmed", ["H1", "H2"]))
        self.assertNotIn("advisor", public)

    def test_wet_gloves_and_glasses_complaints_are_not_a_forced_purchase(self):
        for query, topic in (("promokají mi rukavice", "wet_gloves"), ("tlačí mi brýle v helmě", "glasses")):
            with self.subTest(query=query):
                public = self.ask(query)
                self.assertEqual((public["status"], public["results"]), ("ambiguous_intent", []))
                self.assertEqual(public["advisor"]["topic"], topic)
                self.assertTrue(public["advisor"]["tips"])


class PartialMatchTests(Base):
    def test_highway_and_glasses_keeps_strict_reply_and_adds_labelled_partial_matches(self):
        for query in ("Chci helmu na dálnici a nosím brýle", "helma na dálnici pro brýle", "helmu na dálnice, nosím brýle"):
            with self.subTest(query=query):
                public = self.ask(query)
                self.assertEqual((public["status"], public["results"], public["total_confirmed"]),
                                 ("missing_attribute", [], 0))
                self.assertEqual(public["relax"]["drop"], ["usage:highway"])  # 0.6.4 explicit path stays
                adv = public["advisor"]
                self.assertEqual((adv["kind"], adv["verified"], adv["unverified"]), ("partial", ["pro brýle"], ["na dálnici"]))
                self.assertEqual(adv["total"], 4)
                for item in adv["items"]:
                    self.assertIs(fact(item["id"], "glasses_ready"), True)
                    self.assertEqual(item["unverified"], ["na dálnici"])
                self.assertLessEqual(len(adv["items"]), advisor.PARTIAL_ITEMS)
                self.assertNotIn("nejlepší", json.dumps(adv, ensure_ascii=False).lower())

    def test_partial_matches_meet_every_other_stated_condition(self):
        public = self.ask("integrální helma na dálnici pro brýle do 5000 bílá")
        adv = public["advisor"]
        self.assertEqual(ids(adv["items"]), ["H2"])
        self.assertEqual(adv["budget"], [])  # budget already stated: no budget question
        self.assertIn("do 5 000 Kč", adv["verified"])

    def test_budget_is_asked_only_when_absent_and_keeps_the_situation(self):
        adv = self.ask("Chci helmu na dálnici a nosím brýle")["advisor"]
        self.assertEqual([(a["label"], a["count"]) for a in adv["budget"]],
                         [("do 3 000 Kč", 1), ("do 5 000 Kč", 2), ("do 8 000 Kč", 3)])
        narrowed = self.follow(adv["budget"][1])
        # Still the honest highway answer, now with the budget as a removable filter.
        self.assertEqual(narrowed["status"], "missing_attribute")
        self.assertEqual(ids(narrowed["advisor"]["items"]), ["H2", "H3"])
        self.assertIn("price_max:5000", {c["key"] for c in narrowed["chips"]})
        self.assertEqual(self.ask("helma na dálnici pro brýle", filters={"price_max": "3000"})["advisor"]["budget"], [])

    def test_explicit_acceptance_shows_them_as_results(self):
        adv = self.ask("Chci helmu na dálnici a nosím brýle")["advisor"]
        accepted = self.follow(adv["actions"][0])
        self.assertEqual(accepted["status"], "confirmed")
        self.assertEqual(accepted["total_confirmed"], adv["total"])
        self.assertEqual([r["label"] for r in accepted["removed"]], ["na dálnici (neověřitelné)"])

    def test_no_partial_match_for_anything_but_the_riding_situation(self):
        for query in ("helma na dálnici pro brýle certifikace ECE 22.06",  # certification stays strict
                      "helma na dálnici pro brýle kxq",                    # unread word: never relaxed here
                      "helma na dálnici pro brýle bez Pinlocku",          # negation stays
                      "helma na dálnici velikost XXL"):                    # size: no partial
            with self.subTest(query=query):
                adv = self.ask(query).get("advisor")
                if adv:
                    self.assertEqual(adv["unverified"], ["na dálnici"])
                    for item in adv["items"]:
                        product_ = BY_ID[item["id"]]
                        self.assertNotIn(item["id"], ("H4",))
                        self.assertTrue(all(c["status"] == "satisfied" for c in item["checks"]), product_["id"])

    def test_partial_matches_are_never_inserted_into_confirmed_results(self):
        public = self.ask("Chci helmu na dálnici a nosím brýle")
        self.assertEqual(public["results"], [])
        self.assertIsNone(public.get("recommendation"))


class RainTests(Base):
    def test_rain_without_a_type_shows_a_small_verified_selection_and_keeps_the_question(self):
        public = self.ask("Chci jezdit v dešti")
        self.assertEqual((public["status"], public["results"]), ("ambiguous_intent", []))  # policy unchanged
        self.assertTrue({"bundu", "pláštěnku"} <= {s["label"] for s in public["suggestions"]})
        adv = public["advisor"]
        self.assertEqual(adv["kind"], "situation")
        self.assertEqual(adv["groups"][0]["key"], "rainwear")  # over what the customer already has
        self.assertIn("Voděodolné není nepromokavé", adv["text"])
        self.assertIn("nepotvrzujeme", adv["notice"])
        for group in adv["groups"]:
            self.assertLessEqual(len(group["items"]), 2)
            self.assertEqual(self.follow(group["action"])["total_confirmed"], group["total"])
            for item in group["items"]:
                self.assertIn(fact(item["id"], "water_protection"), ("waterproof", "water_resistant"))
        self.assertNotIn("boots", [g["key"] for g in adv["groups"]])  # B1 has no protection

    def test_each_item_names_the_water_protection_the_catalogue_states(self):
        adv = self.ask("Chci jezdit v dešti")["advisor"]
        named = {item["id"]: item["why"] for group in adv["groups"] for item in group["items"]}
        self.assertEqual(named["R2"], ["voděodolné"])  # never shown as waterproof
        self.assertEqual(named["R1"], ["nepromokavé"])
        self.assertEqual(self.ask("bunda do deště")["results"][0]["why"][0] in ("voděodolné", "nepromokavé"), True)

    def test_only_an_explicit_waterproof_answer_requires_waterproofness(self):
        adv = self.ask("Chci jezdit v dešti")["advisor"]
        self.assertEqual([a["label"] for a in adv["actions"]], ["Jen nepromokavé"])
        strict = self.follow(adv["actions"][0])["advisor"]
        self.assertEqual(strict["actions"], [])
        for group in strict["groups"]:
            for item in group["items"]:
                self.assertEqual(fact(item["id"], "water_protection"), "waterproof")
        self.assertIn("Ukazujeme jen nepromokavé", strict["text"])

    def test_rain_keeps_budget_and_filters(self):
        adv = self.ask("Chci jezdit v dešti do 3500")["advisor"]
        jackets = next(g for g in adv["groups"] if g["key"] == "jacket")
        self.assertEqual(ids(jackets["items"]), ["J2", "J3"])  # J1 is over budget
        adv = self.ask("Chci jezdit v dešti", filters={"stock": "1"})["advisor"]
        jackets = next(g for g in adv["groups"] if g["key"] == "jacket")
        self.assertEqual(jackets["action"]["filters"], {"stock": "1"})
        self.assertNotIn("J2", ids(jackets["items"]))

    def test_rain_with_a_type_is_unchanged(self):
        public = self.ask("bunda do deště")
        self.assertEqual(public["status"], "confirmed")
        self.assertNotIn("advisor", public)

    def test_cold_without_a_type_gets_the_same_kind_of_answer(self):
        public = self.ask("chci něco zatepleného")
        self.assertEqual((public["status"], public["advisor"]["topic"]), ("ambiguous_intent", "cold"))
        self.assertEqual(public["advisor"]["actions"], [])  # no waterproof path for cold


class GenderUnionTests(Base):
    def test_explicit_or_is_the_union_of_exactly_those_groups(self):
        for query in ("Pánská nebo dámská bunda", "bunda pánská či dámská", "pánska alebo dámska bunda",
                      "pro muže nebo pro ženy bunda"):
            with self.subTest(query=query):
                public = self.ask(query)
                self.assertEqual(public["status"], "confirmed")
                self.assertEqual(ids(public["results"]), ["J1", "J2", "J5", "J6"])  # no unisex J3, no unknown J4
                groups = public["advisor"]["groups"]
                self.assertEqual([g["key"] for g in groups], ["men", "women"])
                self.assertEqual(sum(g["total"] for g in groups), public["total_confirmed"])
                self.assertIsNone(public["recommendation"])  # one pick would choose a gender

    def test_each_product_names_the_group_it_was_verified_for(self):
        public = self.ask("Pánská nebo dámská bunda")
        self.assertEqual({r["id"]: r["why"] for r in public["results"]},
                         {"J1": ["pánské"], "J2": ["dámské"], "J5": ["pánské"], "J6": ["dámské"]})

    def test_groups_navigate_with_the_same_conditions(self):
        public = self.ask("pánská nebo dámská bunda do 5000", filters={"size": "L"})
        self.assertEqual(ids(public["results"]), ["J1"])
        groups = {g["key"]: g for g in public["advisor"]["groups"]}
        self.assertEqual((groups["men"]["total"], groups["women"]["total"]), (1, 0))
        women = self.follow(groups["women"]["action"])
        self.assertEqual(women["total_confirmed"], 0)
        men = self.follow(groups["men"]["action"])
        self.assertEqual(ids(men["results"]), ["J1"])
        self.assertIn("size:L", {c["key"] for c in men["chips"]})

    def test_paging_and_sorting_over_the_union_are_consistent_and_without_duplicates(self):
        whole = self.service.respond("pánská nebo dámská bunda", 50, filters={"sort": "price_asc"})[0]
        prices = [r["variant"]["price_czk"] for r in whole["results"]]
        self.assertEqual(prices, sorted(prices))
        pages = []
        for offset in range(0, whole["total_confirmed"], 1):
            pages += self.service.respond("pánská nebo dámská bunda", 1, offset=offset, filters={"sort": "price_asc"})[0]["results"]
        self.assertEqual([r["id"] for r in pages], [r["id"] for r in whole["results"]])
        self.assertEqual(len({r["id"] for r in pages}), len(pages))
        self.assertNotIn("advisor", self.service.respond("pánská nebo dámská bunda", 1, offset=1)[0])

    def test_and_contradiction_negation_and_single_gender_keep_their_meaning(self):
        for query in ("pánská a dámská bunda", "pánské i dámské bundy", "pánská nebo dámská bunda – dětské"):
            with self.subTest(query=query):
                self.assertEqual(self.ask(query)["results"], [])
        self.assertEqual(ids(self.ask("bunda ne pánská")["results"]), ["J2", "J3", "J6", "J7"])
        self.assertEqual(ids(self.ask("pánská bunda")["results"]), ["J1", "J5"])
        self.assertEqual(ids(self.ask("pánská nebo dámská bunda – dámské")["results"]), ["J2", "J6"])

    def test_union_can_be_removed_like_a_single_gender(self):
        public = self.ask("Pánská nebo dámská bunda")
        chip = next(c for c in public["chips"] if c["key"].startswith("gender_choice"))
        self.assertTrue(chip["removable"])
        self.assertEqual(chip["label"], "pánské nebo dámské")
        dropped = self.ask("Pánská nebo dámská bunda", drop=[chip["key"]])
        self.assertEqual(dropped["total_confirmed"], 7)

    def test_label_has_no_internal_key(self):
        public = self.ask("dětská nebo dámská bunda")
        self.assertEqual([g["title"] for g in public["advisor"]["groups"]], ["Dětské", "Dámské"])
        self.assertNotIn("gender_choice", json.dumps(public["advisor"], ensure_ascii=False))
        self.assertEqual(labels.GENDER["kids"], "dětské")


class ServerTests(unittest.TestCase):
    def setUp(self):
        service = adaptive.Adaptive(INDEX)
        httpd = server.make_server(INDEX, 0, service, brand=demo.load_brand())
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        self.addCleanup(lambda: (httpd.shutdown(), httpd.server_close()))
        self.port = httpd.server_address[1]

    def get(self, path):
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        connection.request("GET", path, headers={"Host": f"127.0.0.1:{self.port}"})
        reply = connection.getresponse()
        body = reply.read()
        headers = dict(reply.getheaders())
        connection.close()
        return reply.status, body, headers

    def test_both_prototypes_are_served_with_the_same_strict_policy_and_the_default_page_is_unchanged(self):
        for path in ("/next/demo/a", "/next/demo/b"):
            status, body, headers = self.get(path)
            self.assertEqual(status, 200)
            self.assertIn("script-src 'self'", headers["Content-Security-Policy"])
            self.assertNotIn(b"<script>", body)  # no inline script
            self.assertNotIn(b"http", body.replace(b"http-equiv", b""))  # no external resource
        for path in ("/next/demo/advisor-core.js", "/next/demo/variant-a.js", "/next/demo/variant-b.js",
                     "/next/demo/shop.css", "/next/demo/variant-a.css", "/next/demo/variant-b.css"):
            self.assertEqual(self.get(path)[0], 200, path)
        status, body, _headers = self.get("/next/demo")
        self.assertIn(b"/next/demo/widget.js", body)
        self.assertEqual(self.get("/next/demo/c")[0], 404)

    def test_owned_parameter_reaches_the_advisor_and_is_part_of_the_cache_key(self):
        q = "/next/v1/search?q=Ml%C5%BE%C3%AD%20se%20mi%20plexi%20na%20helm%C4%9B"
        plain = json.loads(self.get(q)[1])
        own = json.loads(self.get(q + "&owned=KV-H1")[1])
        self.assertIsNone(plain["advisor"]["owned"])
        self.assertEqual(own["advisor"]["owned"]["id"], "H1")
        self.assertEqual(self.get(q + "&owned=" + "x" * 81)[0], 400)

    def test_learning_stays_off(self):
        config = json.loads(self.get("/next/demo/config.json")[1])
        self.assertFalse(config["events"])
        self.assertEqual(self.get("/next/demo/events/status")[0], 404)


if __name__ == "__main__":
    unittest.main()
