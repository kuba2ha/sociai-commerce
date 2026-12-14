"""Discovery Next generator, importers, endpoint and benchmark. Invented data only."""
import http.client
import json
import os
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from discovery_next import benchmark, generate, knowledge, server
from discovery_next.search import Index
from isolated_env import setUpModule, tearDownModule


def jsonl(path, records):
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in records), encoding="utf-8")


class Temporary(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.dir = Path(folder.name)

    def database(self, products=300):
        generate.write(self.dir / "fixture", products)
        db = self.dir / "synthetic.sqlite3"
        knowledge.build(knowledge.fixture_records(self.dir / "fixture"), db, knowledge.SYNTHETIC)
        return db


class GeneratorTests(Temporary):
    def test_deterministic_and_seeded(self):
        a = generate.write(self.dir / "a", 200)
        b = generate.write(self.dir / "b", 200)
        c = generate.write(self.dir / "c", 200, seed=1)
        self.assertEqual(a, b)
        self.assertNotEqual(a["sha256"], c["sha256"])
        self.assertEqual((self.dir / "a/products.jsonl").read_bytes(), (self.dir / "b/products.jsonl").read_bytes())

    def test_content_rules(self):
        generate.write(self.dir, 600)
        records = list(knowledge.fixture_records(self.dir))
        prices = {v["price_czk"] for r in records for v in r["variants"]}
        self.assertTrue({999, 1000, 1001, 2999, 3000, 3001} <= prices)
        self.assertTrue(any(v["stock_qty"] is None for r in records for v in r["variants"]))
        self.assertTrue(any(len(r["attributes"].get("materials", {}).get("value") or []) > 1 for r in records))
        for r in records:
            self.assertEqual(r["source_type"], "synthetic_fixture")
            self.assertTrue(r["brand"].startswith("SYN "))
            self.assertIsNone(r["attributes"]["certification"]["value"])
            self.assertIsNone(r["attributes"].get("fitment", {}).get("value"))
            self.assertNotIn("fitment", r)
        self.assertEqual(len({r["id"] for r in records}), 600)

    def test_large_fixture_values_stay_importable(self):
        # Cheap categories once produced negative prices beyond the small default.
        for index in range(20000):
            for v in generate.product(index)["variants"]:
                self.assertTrue(v["price_czk"] is None or v["price_czk"] >= 0, index)

    def test_default_output_is_ignored_by_git(self):
        ignored = (Path(__file__).parent / ".gitignore").read_text(encoding="utf-8").split()
        self.assertIn("data/discovery-next/", ignored)


class ImportTests(Temporary):
    def record(self, **changes):
        return {"id": "A", "name": "SYN A", "category": "jacket", "source_type": "feed",
                "source_ref": "unit", "variants": [], **changes}

    def test_only_allowed_sources_become_facts(self):
        attribute = lambda source: {"value": "černá", "state": "known", "source_type": source, "source_ref": "u"}
        db = self.dir / "a.sqlite3"
        knowledge.build([self.record(attributes={"color": attribute("llm_candidate"),
                                                 "gender": attribute("synthetic_fixture"),
                                                 "season": attribute("manufacturer")})], db, knowledge.ACTUAL)
        _dataset, products = knowledge.load(db)
        self.assertEqual(list(products[0]["facts"]), ["season"])
        self.assertEqual(products[0]["facts"]["season"][1:], ("manufacturer", "u"))

    def test_datasets_stay_separate(self):
        db = self.database(20)
        with self.assertRaisesRegex(ValueError, "separate"):
            knowledge.build([self.record()], db, knowledge.ACTUAL)
        with self.assertRaisesRegex(ValueError, "does not belong"):
            knowledge.build([self.record()], self.dir / "b.sqlite3", knowledge.SYNTHETIC)
        with self.assertRaisesRegex(ValueError, "does not belong"):
            knowledge.build([self.record(source_type="synthetic_fixture")],
                            self.dir / "c.sqlite3", knowledge.ACTUAL)

    def test_failed_import_keeps_previous_database(self):
        db = self.database(20)
        before = db.read_bytes()
        bad = generate.product(1)
        for broken in ([generate.product(0), {**bad, "name": ""}],
                       [generate.product(0), generate.product(0)],
                       [{**bad, "variants": [{"id": "v", "price_czk": -1}]}], []):
            with self.assertRaises(ValueError):
                knowledge.build(broken, db, knowledge.SYNTHETIC)
        self.assertEqual(db.read_bytes(), before)
        self.assertEqual(sorted(p.name for p in self.dir.glob("*.sqlite3")), ["synthetic.sqlite3"])

    def test_moto_lab_adapter(self):
        known = {"value": "černá", "state": "fixture_known", "source_type": "synthetic_fixture", "source_ref": "lab"}
        jsonl(self.dir / "products.jsonl", [{
            "id": "LAB-1", "sku": "LAB-1", "name": "Lab bunda", "category": "jacket", "brand": "Lab",
            "source_kind": "synthetic_fixture", "source_ref": "lab", "attributes": {"color": known}}])
        jsonl(self.dir / "variants.jsonl", [{
            "id": "LAB-1-V1", "product_id": "LAB-1", "price_czk": 900, "size": "M", "stock_qty": None,
            "source_kind": "synthetic_fixture", "attributes": {}}])
        db = self.dir / "lab.sqlite3"
        counts = knowledge.build(knowledge.moto_lab_records(self.dir), db, knowledge.SYNTHETIC)
        self.assertEqual((counts["products"], counts["variants"]), (1, 1))
        self.assertEqual(Index.open(db).search("černá bunda do 900")["totals"]["confirmed"], 1)

    def test_snapshot_adapter_keeps_unknown_values(self):
        jsonl(self.dir / "products.jsonl", [{
            "source_url": "https://example.invalid/p1", "captured_at_utc": "2026-01-01T00:00:00Z",
            "source_kind": "public_snapshot", "title": "Vzorové rukavice černé", "sku": None, "brand": None,
            "description_text": "nepromokavé", "breadcrumbs": ["Úvod", "Rukavice na motorku"]}])
        db = self.dir / "real.sqlite3"
        knowledge.build(knowledge.snapshot_records(self.dir), db, knowledge.ACTUAL)
        index = Index.open(db)
        self.assertEqual(index.dataset, knowledge.ACTUAL)
        self.assertEqual(index.search("rukavice")["totals"]["confirmed"], 1)
        for query in ("rukavice do 5000", "nepromokavé rukavice", "rukavice skladem", "černé rukavice"):
            totals = index.search(query)["totals"]
            self.assertEqual((totals["confirmed"], totals["unconfirmed"]), (0, 1), query)

    def test_missing_input_is_reported(self):
        with patch("builtins.print") as printed:
            code = knowledge.main(["--source", "snapshot", "--input", str(self.dir / "nothing")])
        self.assertEqual(code, 2)
        self.assertIn("nenalezena", printed.call_args.args[0])


class EndpointTests(Temporary):
    def serve(self):
        httpd = server.make_server(Index.open(self.database()), 0)
        thread = threading.Thread(target=httpd.serve_forever)
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(httpd.server_close)
        self.addCleanup(httpd.shutdown)
        return httpd.server_address[1]

    def request(self, port, path, method="GET", headers=None):
        connection = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
        self.addCleanup(connection.close)
        connection.request(method, path, headers=headers or {})
        response = connection.getresponse()
        return response.status, json.loads(response.read())

    def test_read_only_local_api(self):
        port = self.serve()
        status, data = self.request(port, "/next/status")
        self.assertEqual((status, data["dataset"], data["products"]), (200, "synthetic", 300))
        status, data = self.request(port, "/next/search?q=bunda+do+3000&limit=2")
        self.assertEqual(status, 200)
        self.assertLessEqual(len(data["results"]), 2)
        for path in ("/next/search", "/next/search?q=bunda&limit=0", "/next/search?q=bunda&limit=abc"):
            self.assertEqual(self.request(port, path)[0], 400, path)
        self.assertEqual(self.request(port, "/api/search")[0], 404)
        for method in ("POST", "PUT", "PATCH", "DELETE"):
            self.assertEqual(self.request(port, "/next/search?q=bunda", method)[0], 405, method)
        for headers in ({"Origin": "https://example.invalid"}, {"Host": "example.invalid"}):
            self.assertEqual(self.request(port, "/next/status", headers=headers)[0], 403)

    def test_server_is_opt_in(self):
        with patch.dict(os.environ), patch("builtins.print"), patch.object(server, "make_server") as made:
            os.environ.pop("SOCIAI_NEXT", None)
            self.assertEqual(server.main(["--db", str(self.dir / "x.sqlite3")]), 2)
            made.assert_not_called()

    def test_legacy_app_has_no_next_route(self):
        self.assertNotIn("discovery_next", (Path(__file__).parent / "app.py").read_text(encoding="utf-8"))


class BenchmarkTests(Temporary):
    def test_reproducible_without_violations(self):
        db = self.database(900)
        self.assertEqual(benchmark.cases(5, 40), benchmark.cases(5, 40))
        result = benchmark.run(db, queries=80)
        self.assertEqual(result["confirmed_constraint_violations"], 0, result["failures"])
        self.assertEqual(result["confirmed_total_mismatches"], 0, result["failures"])
        self.assertEqual((result["dataset"], result["products"]), ("synthetic", 900))
        self.assertGreater(result["outcomes"]["with_confirmed"], 0)

    def test_checker_catches_a_broken_result(self):
        truth = benchmark.Truth(self.database(300))
        jacket = next(p for p, c in truth.category.items() if c == "jacket")
        fake = [{"id": jacket, "variant": None}]
        self.assertEqual(truth.violations(fake, {"category": "jacket", "max": 100}), 1)
        self.assertEqual(truth.violations(fake, {"empty": True}), 1)


if __name__ == "__main__":
    unittest.main()
