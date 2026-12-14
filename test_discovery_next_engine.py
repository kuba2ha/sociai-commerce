"""0.6.1 performance engine: differential parity with the reference full scan, the exact
gender policy, and tenant generation coherence.

Index.search() (indexed screening) must return byte-for-byte the answer of
Index.search_reference() (the 0.6.0 full scan, kept unchanged): results, order, counts,
facets, paging, notices and excluded_by with its key order. All data is invented.
"""
import json
import os
import random
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from discovery_next import adaptive, complete, eval_dev, generate, knowledge, queryplan, search, server, tenancy
from discovery_next.search import Index
from isolated_env import setUpModule, tearDownModule

KNOWN = "synthetic_fixture"
COLORS = ("černá", "bílá", "modrá", "šedá", "červená", "zelenkavá")
GENDERS = ("men", "women", "unisex", "kids", "female")  # "female" is not a valid value: unknown.


def _facts(values):
    return {k: (v, KNOWN, "test") for k, v in values.items() if v is not None}


def random_catalog(seed, count):
    """Generated products with extra mixed unknowns, invalid values, odd types and codes."""
    rng = random.Random(seed)
    products = []
    for i in range(count):
        record = generate.product(i, seed, fitment=True)
        values = {k: a["value"] for k, a in record["attributes"].items()}
        draw = rng.random()
        if draw < 0.15:
            values["gender"] = rng.choice(GENDERS)
        if rng.random() < 0.1:
            values["color"] = rng.choice(COLORS)
        if rng.random() < 0.05:
            values["mesh"] = rng.choice((True, False, 1, None))  # 1 is not True for the verifier.
        if rng.random() < 0.05:
            values["certification"] = rng.choice((["EN 17092-4 A"], "EN 13594:2015 level 2", ["ECE 22.06"], ["x"]))
        if rng.random() < 0.05:
            values["materials"] = rng.choice((["textile"], ("textile",), ["genuine_leather"], []))
            values["material_coverage_complete"] = rng.choice((True, None))
        variants = []
        for v in record["variants"]:
            v = dict(v, ean=None, mpn=None, availability=None)
            if v["stock_qty"] is None and rng.random() < 0.5:
                v["availability"] = rng.choice(("in_stock", "out_of_stock", "on_order"))
            if rng.random() < 0.05:
                v["size"] = None
            if rng.random() < 0.03:
                v["ean"] = f"859{seed:03d}{i:06d}"
            variants.append(v)
        if rng.random() < 0.03:
            variants = []
        category = "unknown" if rng.random() < 0.04 else record["category"]
        fitment = [dict(r) for r in record.get("fitment", ())]
        for row in fitment:
            row["position"] = row.get("position")
            if rng.random() < 0.2:
                row["variant"] = rng.choice(("*", "", "ABS"))
        products.append({
            "id": record["id"], "sku": record["sku"], "ean": None, "name": record["name"],
            "brand": record["brand"] if rng.random() > 0.02 else "", "model": record["model"],
            "category": category, "description": record["description"], "url": "",
            "source_type": KNOWN, "source_ref": "test", "mpn": f"MPN{i}" if rng.random() < 0.05 else None,
            "name_alt": None, "images": [], "facts": _facts(values), "variants": variants, "fitment": fitment})
    return products


def generated_queries(products, rng, count):
    heads = ("bunda", "kalhoty", "rukavice", "boty", "helma", "integrální helma", "výklopná prilba",
             "funkční prádlo", "pláštěnka", "interkom", "brašna", "destičky", "baterie", "")
    words = ("pánská", "dámska", "dětské", "ne pánská", "kromě dámské", "černá", "nie modrá", "ne bílá",
             "nepromokavá", "zateplené", "vyhřívané", "s pinlockem", "se sluneční clonou", "kožená",
             "textilní", "letní", "zimní", "prodyšné", "skladem", "nejlevnější", "nejdražší")
    limits = ("do 1000", "pod 1000", "do 2000", "od 2000", "nad 3000", "do 3500,-", "pod 2500 Kč")
    sizes = ("vel L", "velikost M", "veľkosť XL", "XS", "vel. 42")
    vehicles = ("Yamaha MT-07 2021", "Honda CB500F 2015 přední", "BMW R 1250 GS 2020 zadní", "KTM 390 Duke")
    out = []
    for _ in range(count):
        parts = [rng.choice(heads)]
        parts += rng.sample(words, rng.randrange(0, 3))
        if rng.random() < 0.5:
            parts.append(rng.choice(limits))
        if rng.random() < 0.3:
            parts.append(rng.choice(sizes))
        if rng.random() < 0.1:
            parts.append(rng.choice(vehicles))
        if rng.random() < 0.08:
            product = rng.choice(products)
            parts = [rng.choice([product["sku"], product["model"]] + [v["sku"] for v in product["variants"]])]
            if rng.random() < 0.5:
                parts.append(rng.choice(limits + sizes))
        rng.shuffle(parts) if rng.random() < 0.2 else None
        out.append(" ".join(p for p in parts if p) or "bunda")
    return out


FILTERS = (
    {}, {"facets": True}, {"sort": "price_asc", "facets": True}, {"sort": "price_desc", "offset": 24},
    {"offset": 48, "limit": 10}, {"extra": [queryplan.Requirement("size", ("L",), "filtr")], "facets": True},
    {"extra": [queryplan.Requirement("in_stock", True, "filtr"),
               queryplan.Requirement("price_max", (2000.0, False), "filtr")], "sort": "price_desc"},
    {"extra": [queryplan.Requirement("color", ("cerna",), "filtr")], "limit": 5},
)


def dumped(answer):
    return json.dumps(answer, ensure_ascii=False)


class DifferentialTests(unittest.TestCase):
    """search() and search_reference() on many catalogues, queries, filters, sorts and pages."""

    def compare(self, index, queries, filters=FILTERS):
        compared = 0
        for query in queries:
            plan = queryplan.parse(query, index.vocabulary)
            for options in filters:
                options = dict(options)
                limit = options.pop("limit", 24)
                fast = index.search(query, limit, plan=plan, **options)
                reference = index.search_reference(query, limit, plan=plan, **options)
                self.assertEqual(dumped(fast), dumped(reference), (query, options))
                compared += 1
        self.assertEqual(index.engine_stats["fallbacks"], 0)
        return compared

    def test_generated_catalogues_with_mixed_unknowns(self):
        compared = 0
        for seed in (11, 12, 13):
            products = random_catalog(seed, 360)
            index = Index(knowledge.SYNTHETIC, products)
            queries = generated_queries(products, random.Random(seed), 70)
            compared += self.compare(index, queries)
        self.assertGreater(compared, 1500)

    def test_dev_queries_on_the_imported_fixture(self):
        with tempfile.TemporaryDirectory() as folder:
            generate.write(Path(folder) / "f", 450, seed=7, fitment=True)
            db = Path(folder) / "f.sqlite3"
            knowledge.build(knowledge.fixture_records(Path(folder) / "f"), db, knowledge.SYNTHETIC)
            index = Index.open(db)
        queries = list(dict.fromkeys(q for _g, _l, q, _e in eval_dev.DEV))
        self.compare(index, queries, FILTERS[:4])

    def test_identifiers_without_digits_and_variant_codes(self):
        products = random_catalog(21, 120)
        products[5]["sku"] = "ALPHA-SKU"
        products[6]["variants"] = [dict(v, sku="BETA-" + v["id"]) for v in products[6]["variants"]]
        index = Index(knowledge.SYNTHETIC, products)
        codes = ["ALPHA-SKU", products[7]["id"], products[8]["model"]]
        codes += [v["sku"] for v in products[6]["variants"]] + [v["sku"] for v in products[9]["variants"]]
        queries = codes + [c + " do 2000 vel L" for c in codes]
        plans = [replace_identifiers(queryplan.parse(q, index.vocabulary), c) for q, c in zip(queries, codes * 2)]
        for query, plan in zip(queries, plans):
            for options in FILTERS[:5]:
                options = dict(options)
                limit = options.pop("limit", 24)
                self.assertEqual(dumped(index.search(query, limit, plan=plan, **options)),
                                 dumped(index.search_reference(query, limit, plan=plan, **options)), query)

    def test_whole_catalogue_without_a_category(self):
        products = random_catalog(31, 200)
        index = Index(knowledge.SYNTHETIC, products)
        self.compare(index, ["černé", "nepromokavé do 2000", "skladem vel M", "nejlevnější", "ne pánské",
                             "kromě helmy", "zateplené nebo vyhřívané"])

    def test_fallback_answers_with_the_reference_when_the_screen_disagrees(self):
        products = random_catalog(41, 80)
        index = Index(knowledge.SYNTHETIC, products)
        expected = index.search_reference("bunda", 24)
        original = index._screen

        def wrong(plan, candidates, word_ids):
            failed, events, survivors, _counts, _variants, fitted = original(plan, candidates, word_ids)
            # Claim every survivor is confirmed, with no variant chosen.
            return failed, events, survivors, {}, {i: None for i in survivors}, fitted

        with mock.patch.object(index, "_screen", wrong):
            answer = index.search("bunda", 24)
        self.assertEqual(dumped(answer), dumped(expected))
        self.assertEqual(index.engine_stats["fallbacks"], 1)


def replace_identifiers(plan, code):
    """A plan naming the code even when the parser would read it as words."""
    from dataclasses import replace
    return replace(plan, identifiers=(queryplan.compact(code),), terms=())


def product(pid, category="jacket", gender=None, variants=None, **values):
    values = dict(values, gender=gender)
    return {"id": pid, "sku": pid, "ean": None, "name": f"SYN Korvan {pid} {category}", "brand": "SYN Korvan",
            "model": "KV-" + pid, "category": category, "description": "", "url": "", "source_type": KNOWN,
            "source_ref": "test", "mpn": None, "name_alt": None, "images": [], "facts": _facts(values),
            "variants": variants if variants is not None else [
                {"id": pid + "-V", "sku": pid + "-V", "size": "L", "price_czk": 2000, "stock_qty": 2}]}


class GenderPolicyTests(unittest.TestCase):
    """Explicit gender matches exactly; unisex is never silently confirmed (CTO decision, 0.6.1)."""

    @classmethod
    def setUpClass(cls):
        cls.index = Index(knowledge.SYNTHETIC, [
            product("M1", gender="men"), product("W1", gender="women"), product("U1", gender="unisex"),
            product("K1", gender="kids"), product("N1"), product("X1", gender="female"),
            product("G1", "gloves", gender="unisex"), product("G2", "gloves", gender="men")])

    def ids(self, query, key="results"):
        both = [self.index.search(query), self.index.search_reference(query)]
        self.assertEqual(dumped(both[0]), dumped(both[1]), query)
        return sorted(r["id"] for r in both[0][key])

    def test_czech_and_slovak_positive_gender_is_exact(self):
        for query in ("pánská bunda", "pánska bunda", "bunda pro muže", "pánské bundy"):
            self.assertEqual(self.ids(query), ["M1"], query)
        for query in ("dámská bunda", "dámska bunda", "bunda pro ženy"):
            self.assertEqual(self.ids(query), ["W1"], query)
        for query in ("dětská bunda", "detská bunda"):
            self.assertEqual(self.ids(query), ["K1"], query)
        self.assertEqual(self.ids("pánske rukavice"), ["G2"])

    def test_unisex_is_excluded_and_unknown_stays_unconfirmed(self):
        answer = self.index.search("pánská bunda")
        self.assertNotIn("U1", [r["id"] for r in answer["results"] + answer["unconfirmed"]])
        # Missing and invalid values are unknown, never confirmed and never excluded.
        self.assertEqual(self.ids("pánská bunda", "unconfirmed"), ["N1", "X1"])
        self.assertEqual(answer["excluded_by"], {"gender:men": 3})

    def test_negation_still_excludes_only_its_value(self):
        self.assertEqual(self.ids("bunda ne pánská"), ["K1", "U1", "W1"])
        self.assertEqual(self.ids("nie pánska bunda"), ["K1", "U1", "W1"])
        self.assertEqual(self.ids("bunda kromě dámské"), ["K1", "M1", "U1"])

    def test_conflicting_gender_facts_are_unknown(self):
        with tempfile.TemporaryDirectory() as folder:
            db = Path(folder) / "c.sqlite3"
            attribute = lambda value, ref: {"value": value, "state": "known", "source_type": "feed", "source_ref": ref}
            record = {"id": "C1", "name": "SYN bunda C1", "category": "jacket", "source_type": "feed",
                      "source_ref": "t", "attributes": {"gender": attribute("men", "a")},
                      "variants": [{"id": "C1-V", "size": "L", "price_czk": 1000, "stock_qty": 1,
                                    "attributes": {"gender": attribute("women", "b")}}]}
            knowledge.update([record], db, knowledge.ACTUAL)
            index = Index.open(db)
        self.assertIn("gender", index.products[0]["conflicts"])
        for query in ("pánská bunda", "dámská bunda"):
            answer = index.search(query)
            self.assertEqual([r["id"] for r in answer["unconfirmed"]], ["C1"], query)
            self.assertEqual(answer["results"], [])


class SameVariantAndBoundaryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        v = lambda vid, size, price, stock, availability=None: {
            "id": vid, "sku": vid, "size": size, "price_czk": price, "stock_qty": stock, "availability": availability}
        cls.index = Index(knowledge.SYNTHETIC, [
            # Size L is cheap but out of stock; size XL is in stock but over the price.
            product("S1", variants=[v("S1-L", "L", 1900, 0), v("S1-XL", "XL", 2100, 3)]),
            product("S2", variants=[v("S2-L", "L", 2000, 1)]),
            product("S3", variants=[v("S3-L", "L", 2000, None, "in_stock")]),
            product("S4", variants=[v("S4-L", "L", 2000, None)]),
            product("S5", variants=[v("S5-L", "L", None, 4)]),
            product("S6", variants=[]),
        ])

    def answer(self, query, **options):
        fast, reference = self.index.search(query, **options), self.index.search_reference(query, **options)
        self.assertEqual(dumped(fast), dumped(reference), query)
        return fast

    def test_price_size_and_stock_must_hold_on_one_variant(self):
        found = self.answer("bunda do 2000 skladem")
        # S1: each condition holds on some variant, never both on one; neither is named alone.
        self.assertEqual([r["id"] for r in found["results"]], ["S2", "S3"])
        self.assertEqual(found["excluded_by"], {"same_variant": 1})
        self.assertNotIn("S1", [r["id"] for r in found["unconfirmed"]])
        self.assertEqual(self.answer("bunda do 2000 skladem vel XL")["results"], [])

    def test_price_boundaries_and_unknown_values(self):
        self.assertEqual([r["id"] for r in self.answer("bunda do 2000")["results"]], ["S1", "S2", "S3", "S4"])
        self.assertEqual([r["id"] for r in self.answer("bunda pod 2000")["results"]], ["S1"])
        unknown = self.answer("bunda do 2000")["unconfirmed"]
        self.assertEqual(sorted(r["id"] for r in unknown), ["S5", "S6"])
        stocked = self.answer("bunda skladem")
        self.assertEqual(sorted(r["id"] for r in stocked["results"]), ["S1", "S2", "S3", "S5"])
        self.assertEqual(sorted(r["id"] for r in stocked["unconfirmed"]), ["S4", "S6"])

    def test_filters_sort_and_paging_match_the_reference(self):
        for options in ({"sort": "price_desc"}, {"offset": 1, "limit": 1}, {"facets": True},
                        {"extra": [queryplan.Requirement("in_stock", True, "filtr")], "facets": True}):
            self.answer("bunda", **options)


class TenantGenerationTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.dir = Path(folder.name)

    def rows(self, prefix, count):
        return [{"id": f"{prefix}{i:03d}", "name": f"SYN {prefix} rukavice {i}", "category": "gloves",
                 "source_type": "feed", "source_ref": "t",
                 "variants": [{"id": f"{prefix}{i:03d}-V", "size": "L", "price_czk": 500 + i, "stock_qty": 1}]}
                for i in range(count)]

    def config(self, entry):
        knowledge.update(self.rows("A", 2), self.dir / "a.sqlite3", knowledge.ACTUAL)
        path = self.dir / "tenants.json"
        path.write_text(json.dumps({"tenants": [{"id": "shop-a", "db": "a.sqlite3"} | entry]}), encoding="utf-8")
        return path

    def test_a_configured_tenant_without_a_key_is_refused(self):
        for entry in ({}, {"key_sha256": ""}, {"key_sha256": None}, {"key_sha256": "A" * 64}):
            with self.assertRaises(ValueError, msg=entry):
                tenancy.load_tenants(self.config(entry), lambda db: None)

    def test_limits_must_be_finite_and_bounded(self):
        key = {"key_sha256": tenancy.key_hash("k")}
        for bad in ({"rate_per_minute": 0}, {"rate_per_minute": -5}, {"rate_per_minute": "fast"},
                    {"rate_per_minute": float("nan")}, {"rate_per_minute": 10**9}, {"burst": 0},
                    {"burst": 2.5}, {"burst": True}, {"origins": ["https://x.example"] * 50},
                    {"origins": "https://x.example"}):
            with self.assertRaises(ValueError, msg=bad):
                tenancy.load_tenants(self.config(key | bad), lambda db: None)
        with self.assertRaises(ValueError):
            path = self.dir / "list.json"
            path.write_text(json.dumps({"tenants": [1]}), encoding="utf-8")
            tenancy.load_tenants(path, lambda db: None)

    def test_a_request_uses_one_generation_for_answer_cache_and_completer(self):
        path = self.config({"key_sha256": tenancy.key_hash("k")})
        loaded = []

        def loader(db):
            service = adaptive.Adaptive(Index.open(db))
            loaded.append(service)
            return service

        tenant = tenancy.load_tenants(path, loader)["shop-a"]
        first = tenant.current
        self.assertEqual((first.number, first.service), (1, loaded[0]))
        completer = first.completer(complete.Completer)
        self.assertIs(first.completer(complete.Completer), completer)
        self.assertIs(completer.service, first.service)
        knowledge.update(self.rows("A", 4), tenant.db, knowledge.ACTUAL)
        os.utime(tenant.db, ns=(time.time_ns(), time.time_ns() + 10**9))
        tenant.checked = 0
        tenant.reload()
        deadline = time.time() + 10
        while tenant.current is first and time.time() < deadline:
            time.sleep(0.02)
        second = tenant.current
        self.assertEqual((second.number, second.service), (2, loaded[1]))
        # The old generation stays whole for requests that already hold it.
        self.assertIs(first.service, loaded[0])
        self.assertIsNot(second.completer(complete.Completer), completer)
        self.assertEqual(len(second.service.index.products), 4)

    def test_cache_key_and_answer_come_from_the_same_generation(self):
        """A reload between reading the service and the generation used to cache old answers under
        the new generation. Now the handler reads one Generation object."""
        path = self.config({"key_sha256": tenancy.key_hash("k")})
        tenants = tenancy.load_tenants(path, lambda db: adaptive.Adaptive(Index.open(db)))
        tenant = tenants["shop-a"]
        httpd = server.make_server(Index(knowledge.SYNTHETIC, []), 0, None, tenants=tenants)
        thread = threading.Thread(target=httpd.serve_forever)
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(httpd.server_close)
        self.addCleanup(httpd.shutdown)
        old = tenant.current
        knowledge.update(self.rows("A", 5), tenant.db, knowledge.ACTUAL)
        new = tenancy.Generation(old.number + 1, adaptive.Adaptive(Index.open(tenant.db)))
        real_respond = old.service.respond

        def respond_during_reload(*args, **kwargs):
            tenant.current = new  # A reload finishes while this request is being answered.
            return real_respond(*args, **kwargs)

        import http.client
        with mock.patch.object(old.service, "respond", respond_during_reload), \
                mock.patch.object(tenant, "reload", lambda *a, **k: False):
            connection = http.client.HTTPConnection("127.0.0.1", httpd.server_address[1], timeout=10)
            connection.request("GET", "/next/v1/search?q=rukavice", headers={"X-Sociai-Tenant": "shop-a", "X-Api-Key": "k"})
            body = json.loads(connection.getresponse().read())
            connection.close()
        self.assertEqual(body["total_confirmed"], 2)  # Answered by the generation the request took.
        keys = [k for k in httpd.cache.items if k[0] == "shop-a"]
        self.assertEqual([k[1] for k in keys], [old.number])  # Cached under that generation, not the new one.

    def test_local_development_tenant_stays_keyless_and_separate(self):
        service = adaptive.Adaptive(Index(knowledge.SYNTHETIC, []))
        local = server.Local(service)
        self.assertEqual((local.current.number, local.current.service, local.generation), (1, service, 1))
        self.assertFalse(local.reload())
        self.assertFalse(hasattr(local, "accepts"))  # Never consulted: no tenants file, loopback only.

    def test_metric_labels_are_bounded(self):
        metrics = tenancy.Metrics()
        for status in range(100, 1000):
            metrics.observe("/next/v1/search", status, 1.0)
        for route in range(100):
            metrics.observe(f"route-{route}", 200, 1.0)
        snapshot = metrics.snapshot()
        self.assertLessEqual(len(snapshot["requests"]), len(tenancy.METRIC_STATUSES) + 1 + tenancy.MAX_ROUTES + 1)
        self.assertLessEqual(len(snapshot["latency_ms_buckets"]["counts"]), tenancy.MAX_ROUTES + 1)


class ActualReferenceIsolationTests(unittest.TestCase):
    def test_variant_specific_fitment_is_never_confirmed(self):
        rows = [{"make": "Yamaha", "model": "MT-07", "variant": "ABS", "year_from": 2014, "year_to": 2024,
                 "position": None}]
        part = dict(product("P1", "brake_pads"), fitment=rows)
        index = Index(knowledge.ACTUAL, [part])
        answer = index.search("destičky Yamaha MT-07 2021")
        self.assertEqual(answer["results"], [])
        self.assertEqual(dumped(answer), dumped(index.search_reference("destičky Yamaha MT-07 2021")))

    def test_actual_data_never_loads_fixture_sources(self):
        with tempfile.TemporaryDirectory() as folder:
            db = Path(folder) / "a.sqlite3"
            knowledge.update([{"id": "R1", "name": "SYN rukavice", "category": "gloves", "source_type": "feed",
                               "source_ref": "t", "variants": [{"id": "R1-V", "price_czk": 1, "stock_qty": 1}]}],
                             db, knowledge.ACTUAL)
            index = Index.open(db)
            self.assertEqual(index.dataset, knowledge.ACTUAL)
            self.assertTrue(all(p["source_type"] in knowledge.FACT_SOURCES[knowledge.ACTUAL] for p in index.products))


if __name__ == "__main__":
    unittest.main()
