"""Versioned v1 API: tenants, keys, origins, rate limit, cache, metrics, paging and reload.

Loopback only; invented data.
"""
import http.client
import json
import os
import tempfile
import threading
import time
import unittest
from pathlib import Path

from discovery_next import adaptive, knowledge, server, tenancy
from discovery_next.search import Index
from isolated_env import setUpModule, tearDownModule


def records(prefix, count, category="gloves"):
    return [{"id": f"{prefix}{i:03d}", "name": f"SYN {prefix} rukavice {i}", "category": category,
             "source_type": "feed", "source_ref": "t",
             "variants": [{"id": f"{prefix}{i:03d}-V", "size": "L", "price_czk": 500 + i, "stock_qty": 1}]}
            for i in range(count)]


class Base(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.dir = Path(folder.name)

    def serve(self, service=None, **options):
        index = service.index if service else Index(knowledge.SYNTHETIC, [])
        httpd = server.make_server(index, 0, service, **options)
        thread = threading.Thread(target=httpd.serve_forever)
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(httpd.server_close)
        self.addCleanup(httpd.shutdown)
        return httpd

    def call(self, httpd, path, headers=None, method="GET"):
        connection = http.client.HTTPConnection("127.0.0.1", httpd.server_address[1], timeout=10)
        self.addCleanup(connection.close)
        connection.request(method, path, headers=headers or {})
        response = connection.getresponse()
        body = response.read()
        return response.status, dict(response.getheaders()), json.loads(body) if body else None

    def db(self, name, rows):
        path = self.dir / name
        knowledge.update(rows, path, knowledge.ACTUAL)
        return path


class LocalTests(Base):
    def test_paging_returns_the_next_verified_products(self):
        service = adaptive.Adaptive(Index.open(self.db("a.sqlite3", records("A", 30))))
        httpd = self.serve(service)
        _s, _h, first = self.call(httpd, "/next/v1/search?q=rukavice&limit=10&sort=price_asc")
        _s, _h, second = self.call(httpd, "/next/v1/search?q=rukavice&limit=10&offset=10&sort=price_asc")
        self.assertEqual((first["total_confirmed"], second["offset"]), (30, 10))
        ids = [r["id"] for r in first["results"]] + [r["id"] for r in second["results"]]
        self.assertEqual(ids, [f"A{i:03d}" for i in range(20)])
        status, _h, last = self.call(httpd, "/next/v1/search?q=rukavice&limit=10&offset=30")
        self.assertEqual((status, last["results"]), (200, []))

    def test_cache_and_metrics_never_keep_query_text(self):
        service = adaptive.Adaptive(Index.open(self.db("a.sqlite3", records("A", 3))))
        httpd = self.serve(service, metrics=True)
        for _ in range(3):
            self.call(httpd, "/next/v1/search?q=tajn%C3%A1%20rukavice")
        status, _h, metrics = self.call(httpd, "/next/v1/metrics")
        self.assertEqual(status, 200)
        self.assertEqual((metrics["cache"]["hits"], metrics["cache"]["misses"]), (2, 1))
        self.assertNotIn("tajn", json.dumps(metrics, ensure_ascii=False))
        self.assertEqual(metrics["requests"]["/next/v1/search 200"], 3)

    def test_metrics_are_opt_in_and_input_is_bounded(self):
        service = adaptive.Adaptive(Index.open(self.db("a.sqlite3", records("A", 1))))
        httpd = self.serve(service)
        self.assertEqual(self.call(httpd, "/next/v1/metrics")[0], 404)
        self.assertEqual(self.call(httpd, "/next/v1/search?q=" + "a" * 301)[0], 400)
        self.assertEqual(self.call(httpd, "/next/v1/search?q=x&offset=-1")[0], 400)
        self.assertEqual(self.call(httpd, "/next/v1/search?q=x&offset=5000")[0], 400)
        self.assertEqual(self.call(httpd, "/next/v1/search?q=x", method="POST")[0], 405)
        self.assertEqual(tenancy.clean_query("a\x00b\nc"), "a b c")

    def test_v1_does_not_exist_without_the_adaptive_opt_in(self):
        httpd = self.serve()
        self.assertEqual(self.call(httpd, "/next/v1/search?q=x")[0], 404)


class TenantTests(Base):
    def tenants(self, **extra):
        a = self.db("a.sqlite3", records("A", 3))
        b = self.db("b.sqlite3", records("B", 2))
        config = {"tenants": [
            {"id": "shop-a", "key_sha256": tenancy.key_hash("key-a"), "db": a.name,
             "origins": ["https://a.example"], **extra},
            {"id": "shop-b", "key_sha256": tenancy.key_hash("key-b"), "db": b.name, "origins": ["https://b.example"]}]}
        path = self.dir / "tenants.json"
        path.write_text(json.dumps(config), encoding="utf-8")
        return tenancy.load_tenants(path, lambda db: adaptive.Adaptive(Index.open(db)))

    def test_each_shop_sees_only_its_own_catalogue(self):
        httpd = self.serve(tenants=self.tenants())
        for tenant, key, prefix, count in (("shop-a", "key-a", "A", 3), ("shop-b", "key-b", "B", 2)):
            status, _h, body = self.call(httpd, "/next/v1/search?q=rukavice",
                                         {"X-Sociai-Tenant": tenant, "X-Api-Key": key})
            self.assertEqual(status, 200)
            self.assertEqual({r["id"][0] for r in body["results"]}, {prefix})
            self.assertEqual(body["total_confirmed"], count)

    def test_keys_and_origins_are_checked(self):
        httpd = self.serve(tenants=self.tenants())
        path = "/next/v1/search?q=rukavice"
        for headers in ({}, {"X-Sociai-Tenant": "shop-a"}, {"X-Sociai-Tenant": "shop-a", "X-Api-Key": "key-b"},
                        {"X-Sociai-Tenant": "nobody", "X-Api-Key": "key-a"}):
            self.assertEqual(self.call(httpd, path, headers)[0], 401, headers)
        good = {"X-Sociai-Tenant": "shop-a", "X-Api-Key": "key-a"}
        self.assertEqual(self.call(httpd, path, good | {"Origin": "https://b.example"})[0], 403)
        status, headers, _body = self.call(httpd, path, good | {"Origin": "https://a.example"})
        self.assertEqual((status, headers.get("Access-Control-Allow-Origin")), (200, "https://a.example"))
        # Old routes stay local-only even with tenants.
        self.assertEqual(self.call(httpd, "/next/status", {"Origin": "https://a.example"})[0], 403)
        status, headers, _body = self.call(httpd, path, {"Origin": "https://a.example"}, method="OPTIONS")
        self.assertEqual((status, headers.get("Access-Control-Allow-Origin")), (204, "https://a.example"))
        self.assertEqual(self.call(httpd, path, {"Origin": "https://evil.example"}, method="OPTIONS")[0], 404)

    def test_rate_limit_answers_429(self):
        httpd = self.serve(tenants=self.tenants(rate_per_minute=1, burst=2))
        good = {"X-Sociai-Tenant": "shop-a", "X-Api-Key": "key-a"}
        statuses = [self.call(httpd, "/next/v1/status", good)[0] for _ in range(3)]
        self.assertEqual(statuses, [200, 200, 429])
        self.assertEqual(self.call(httpd, "/next/v1/status", {"X-Sociai-Tenant": "shop-b",
                                                              "X-Api-Key": "key-b"})[0], 200)

    def test_bad_configuration_is_refused(self):
        for entry in ({"id": "Bad Id", "db": "x"}, {"id": "a", "db": "x", "key_sha256": "abc"},
                      {"id": "a", "db": "x", "origins": ["javascript:x"]}):
            path = self.dir / "t.json"
            path.write_text(json.dumps({"tenants": [entry]}), encoding="utf-8")
            with self.assertRaises((ValueError, OSError)):
                tenancy.load_tenants(path, lambda db: None)

    def test_a_changed_database_is_picked_up_without_restart(self):
        tenants = self.tenants()
        httpd = self.serve(tenants=tenants)
        good = {"X-Sociai-Tenant": "shop-b", "X-Api-Key": "key-b"}
        self.assertEqual(self.call(httpd, "/next/v1/search?q=rukavice", good)[2]["total_confirmed"], 2)
        knowledge.update(records("B", 5), self.dir / "b.sqlite3", knowledge.ACTUAL)
        tenant = tenants["shop-b"]
        os.utime(tenant.db, ns=(time.time_ns(), time.time_ns() + 10**9))
        tenant.checked = 0
        tenant.reload()
        deadline = time.time() + 10
        while tenant.generation < 2 and time.time() < deadline:
            time.sleep(0.05)
        self.assertEqual(tenant.generation, 2)
        self.assertEqual(self.call(httpd, "/next/v1/search?q=rukavice", good)[2]["total_confirmed"], 5)


class LimiterTests(unittest.TestCase):
    def test_tokens_refill_over_time(self):
        limiter = tenancy.RateLimiter()
        self.assertEqual([limiter.allow("k", 1.0, 2, now=0) for _ in range(3)], [True, True, False])
        self.assertTrue(limiter.allow("k", 1.0, 2, now=1.5))

    def test_memory_is_bounded(self):
        limiter = tenancy.RateLimiter(max_clients=10)
        for i in range(100):
            limiter.allow(i, 1.0, 1, now=0)
        self.assertEqual(len(limiter.buckets), 10)


if __name__ == "__main__":
    unittest.main()
