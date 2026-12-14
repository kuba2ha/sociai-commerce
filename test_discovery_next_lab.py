"""Offline tests of the retrieval lab. The embedder here is a stand-in that counts
letters: it checks the plumbing, never the quality of any real embedding model.
"""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import hybrid_lab
from discovery_next import evaluate, generate, knowledge, lab, ranking, semantic
from discovery_next.search import Index
from isolated_env import setUpModule, tearDownModule
from test_discovery_next import product

INFO = {"model": "stand-in", "digest": "d1", "size_bytes": 1}


def embed(texts):
    return [[1.0 + text.lower().count(c) for c in "abcdefgh"] for text in texts]


PRODUCTS = [
    product("J1", "jacket", color="černá"),
    product("J2", "jacket", color="bílá"),
    product("G1", "gloves", color="černá"),
    product("B1", "brake_pads", model="BD-100"),
]
for item, word in zip(PRODUCTS, ("bunda", "bunda", "rukavice", "destičky")):
    item["name"] = f"SYN {item['model']} {word}"


class FixedDense:
    name = "exact"

    def __init__(self, ids):
        self.ids, self.calls = ids, 0

    def search(self, _vector, depth):
        self.calls += 1
        return self.ids[:depth]


class Temporary(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.dir = Path(folder.name)

    def database(self, products=120):
        generate.write(self.dir / "fixture", products)
        db = self.dir / "synthetic.sqlite3"
        knowledge.build(knowledge.fixture_records(self.dir / "fixture"), db, knowledge.SYNTHETIC)
        return db


class RetrievalTests(unittest.TestCase):
    def make(self, dense_ids=("G1", "B1", "J2", "J1")):
        self.dense = FixedDense(list(dense_ids))
        return lab.Lab(Index(knowledge.SYNTHETIC, PRODUCTS), self.dense, embed)

    def test_fusion_is_deterministic_and_bounded(self):
        self.assertEqual(ranking.fuse([["b", "a"], ["a", "b"]], 5), ["a", "b"])
        self.assertEqual(ranking.fuse([["x", "y", "z"], ["y"]], 2), ["y", "x"])
        self.assertEqual(ranking.fuse([["x", "x", "y"]], 5), ["x", "y"])

    def test_exact_identifier_is_never_displaced(self):
        retrieval = self.make()
        for mode in lab.MODES:
            for query in ("KV-J1", "bunda J1-V1", "SYN Korvan KV-J1"):
                self.assertEqual(retrieval.retrieve(query, mode), (["J1"], "exact_identifier"), (mode, query))
            self.assertEqual(retrieval.retrieve("bunda zx999999", mode)[0], [], mode)
        self.assertEqual(self.dense.calls, 0)

    def test_candidates_are_separate_from_confirmed(self):
        answer = self.make().search("tichá bunda", "hybrid")
        self.assertEqual(answer["confirmed"], [])
        self.assertTrue(answer["diagnostic_candidates"])
        self.assertNotIn("satisfied", {c["eligibility"] for c in answer["diagnostic_candidates"]})
        self.assertIn("nejsou potvrzené", answer["diagnostic_notice"])

    def test_semantic_neighbour_cannot_become_confirmed(self):
        answer = self.make().search("černá bunda", "dense")
        self.assertEqual([r["id"] for r in answer["confirmed"]], ["J1"])
        status = {c["id"]: c["eligibility"] for c in answer["diagnostic_candidates"]}
        self.assertEqual((status["G1"], status["J2"], status["J1"]), ("violated", "violated", "satisfied"))

    def test_unreadable_query_is_not_assessed(self):
        for query in ("něco proti zimě", "bunda bez membrány"):
            answer = self.make().search(query, "dense")
            self.assertEqual(answer["confirmed"], [], query)
            self.assertEqual({c["eligibility"] for c in answer["diagnostic_candidates"]}, {"not_assessed"})

    def test_no_part_is_offered_for_a_vehicle(self):
        retrieval = self.make(("B1", "J1"))
        for query in ("destičky na Yamaha MT-07", "brzdové destičky", "něco na Hondu"):
            for mode in lab.MODES:
                ids = [c["id"] for c in retrieval.search(query, mode)["diagnostic_candidates"]]
                self.assertNotIn("B1", ids, (query, mode))
        flagged = retrieval.search("něco na brzdění", "dense")["diagnostic_candidates"][0]
        self.assertIn("není ověřena", flagged["warning"])

    def test_bounds_and_missing_backend(self):
        retrieval = self.make()
        for depth in (0, 101, True):
            with self.assertRaises(ValueError):
                retrieval.retrieve("bunda", "lexical", depth)
        with self.assertRaises(ValueError):
            retrieval.retrieve("bunda", "magic")
        plain = lab.Lab(Index(knowledge.SYNTHETIC, PRODUCTS))
        self.assertEqual(plain.retrieve("bunda", "lexical")[0], ["J1", "J2"])
        with self.assertRaises(semantic.Unavailable):
            plain.retrieve("bunda", "dense")


class CacheTests(Temporary):
    def test_cache_is_versioned_by_model_and_text(self):
        calls = []

        def counting(texts):
            calls.extend(texts)
            return embed(texts)

        cache = self.dir / "cache.sqlite3"
        vectors, stats = semantic.document_vectors(PRODUCTS, INFO, cache, counting)
        self.assertEqual((stats["computed"], stats["from_cache"], len(vectors)), (4, 0, 4))
        again, stats = semantic.document_vectors(PRODUCTS, INFO, cache, counting)
        self.assertEqual((stats["computed"], stats["from_cache"], len(calls)), (0, 4, 4))
        self.assertEqual(again, vectors)
        changed = [dict(PRODUCTS[0], description="nový popis")] + PRODUCTS[1:]
        self.assertEqual(semantic.document_vectors(changed, INFO, cache, counting)[1]["computed"], 1)
        other = INFO | {"digest": "d2"}
        self.assertEqual(semantic.document_vectors(PRODUCTS, other, cache, counting)[1]["computed"], 4)

    def test_invalid_vectors_are_refused(self):
        for bad in ([], [0.0, 0.0], [float("nan"), 1.0], [float("inf")]):
            with self.assertRaises(ValueError):
                semantic.unit(bad)
        with self.assertRaises(ValueError):
            semantic.document_vectors(PRODUCTS, INFO, self.dir / "c.sqlite3", lambda texts: [[1.0]])

    def test_exact_dense_orders_ties_by_id(self):
        same = semantic.unit([1.0, 0.0])
        dense = semantic.ExactDense({"b": same, "a": same, "c": semantic.unit([0.0, 1.0])})
        self.assertEqual(dense.search(same, 2), ["a", "b"])

    def test_missing_model_is_reported_and_never_pulled(self):
        paths = []

        def request(base, path, *args, **kwargs):
            paths.append(path)
            return {"models": [{"name": "qwen2.5:7b", "digest": "x"}]}

        with patch.object(hybrid_lab, "request", request):
            with self.assertRaisesRegex(semantic.Unavailable, "souhlas"):
                semantic.model_info()
            with patch("builtins.print"):
                code = evaluate.main(["--db", str(self.database(30)), "--modes", "dense"])
        self.assertEqual(code, 2)
        self.assertEqual(set(paths), {"/api/tags"})

    def test_real_and_large_catalogues_are_refused_for_models(self):
        actual = self.dir / "real.sqlite3"
        knowledge.build([{"id": "A", "name": "SYN A", "source_type": "feed", "source_ref": "u"}],
                        actual, knowledge.ACTUAL)
        with self.assertRaisesRegex(ValueError, "syntetických"):
            lab.open_lab(actual, ("dense",))
        self.assertIsNone(lab.open_lab(actual, ("lexical",))[1])
        with patch.object(lab, "MAX_DENSE_PRODUCTS", 10), self.assertRaisesRegex(ValueError, "souhlas"):
            lab.open_lab(self.database(30), ("hybrid",))


class TypesenseTests(unittest.TestCase):
    def setUp(self):
        self.calls = []
        self.vectors = {p["id"]: semantic.unit(embed([p["name"]])[0]) for p in PRODUCTS}

    def request(self, base, path, body=None, method=None, key=None, raw=False, timeout=60):
        self.calls.append((path, method, body))
        if raw:
            return [{"success": self.succeed} for _line in body.splitlines()]
        if path == "/multi_search":
            return {"results": [{"hits": [{"document": {"id": "J1"}}]}]}
        return {}

    def test_only_its_own_collection_is_created_and_removed(self):
        self.succeed = True
        index = semantic.Typesense(PRODUCTS, self.vectors, "k", "http://127.0.0.1:1", self.request)
        self.assertTrue(index.collection.startswith(semantic.COLLECTION_PREFIX))
        self.assertEqual(index.search(self.vectors["J1"], 5), ["J1"])
        self.assertEqual(index.keyword(("bunda",), 5), ["J1"])
        self.assertEqual(index.keyword((), 5), [])
        index.close()
        index.close()
        deleted = [path for path, method, _body in self.calls if method == "DELETE"]
        self.assertEqual(deleted, ["/collections/" + index.collection])
        self.assertEqual(json.loads(self.calls[1][2].splitlines()[0])["id"], PRODUCTS[0]["id"])

    def test_failed_import_removes_the_partial_collection(self):
        self.succeed = False
        with self.assertRaises(ValueError):
            semantic.Typesense(PRODUCTS, self.vectors, "k", "http://127.0.0.1:1", self.request)
        self.assertEqual([m for _p, m, _b in self.calls].count("DELETE"), 1)

    def test_loopback_and_key_are_required(self):
        with self.assertRaises(ValueError):
            semantic.Typesense(PRODUCTS, self.vectors, "k", "http://example.invalid:8108", self.request)
        with self.assertRaises(semantic.Unavailable):
            semantic.Typesense(PRODUCTS, self.vectors, "", None, self.request)
        self.assertEqual(self.calls, [])


class EvaluationTests(Temporary):
    def test_metrics(self):
        perfect = evaluate.quality(["a", "b"], {"a", "b"})
        self.assertEqual(set(perfect.values()), {1.0})
        worse = evaluate.quality(["x", "a"], {"a"})
        self.assertLess(worse["ndcg_at_10"], 1)
        self.assertEqual((worse["recall_at_10_capped"], worse["precision_at_10"]), (1.0, 0.5))
        self.assertEqual(set(evaluate.quality([], {"a"}).values()), {0.0})

    def test_offline_lexical_smoke(self):
        report = evaluate.run(self.database(600), ("lexical",), rounds=1)
        result = report["per_mode"]["lexical"]
        self.assertEqual(result["constraint_violations"]["confirmed"], 0)
        self.assertEqual(result["constraint_violations"]["marked_eligible"], 0)
        self.assertEqual(result["by_group"]["identifier"]["ndcg_at_10"], 1.0)
        self.assertEqual(result["out_of_scope_with_candidates"], "0/4")
        self.assertIsNone(report["embedding_index"])


if __name__ == "__main__":
    unittest.main()
