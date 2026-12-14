"""Reproducible local benchmark: counts, timing, memory and constraint violations.

The checker reads the database itself with its own rules, so it does not reuse
the code it is checking. It is still developer-authored: it measures constraint
handling, not relevance, and says nothing about competitors.

Usage: python -m discovery_next.benchmark --db FILE [--db FILE] [--queries 200]
"""
import argparse
import gc
import json
import platform
import random
import sqlite3
import time
import tracemalloc
from contextlib import closing
from pathlib import Path

from . import DATA, VERSION, knowledge
from .search import Index

SEED = 20261214
CATEGORY_WORDS = {"jacket": "bunda", "pants": "kalhoty", "gloves": "rukavice", "boots": "boty",
                  "modular": "výklopná helma", "integral": "integrální helma"}
COLOR_WORDS = {"černá": "černá", "bílá": "bílá", "modrá": "modrá"}


def cases(seed=SEED, count=200):
    """(query, expectation). Expectations are stated here, not read from the parser."""
    rng = random.Random(seed)
    out = []
    for number in range(count):
        category = rng.choice(tuple(CATEGORY_WORDS))
        word = CATEGORY_WORDS[category]
        limit = rng.choice((1000, 2000, 3000, 5000))
        color = rng.choice(tuple(COLOR_WORDS))
        kind = number % 8
        if kind == 0:
            out.append((f"{word} do {limit} Kč", {"category": category, "max": limit}))
        elif kind == 1:
            out.append((f"{word} pod {limit} skladem", {"category": category, "below": limit, "stock": True}))
        elif kind == 2:
            size = "43" if category == "boots" else rng.choice(("M", "L", "XL"))
            out.append((f"{word} velikost {size} do {limit} skladem",
                        {"category": category, "size": size, "max": limit, "stock": True}))
        elif kind == 3:
            out.append((f"{word} ne {color} do {limit}", {"category": category, "not_color": color, "max": limit}))
        elif kind == 4:
            out.append((f"nepromokavá {word}", {"category": category, "waterproof": True}))
        elif kind == 5:
            out.append((f"{word} bez kůže", {"category": category, "no_leather": True}))
        elif kind == 6:
            # Nothing may be confirmed: unverifiable requirement.
            tail = rng.choice(("ECE 22.06", "na Yamaha MT-07 2020", "tichá na dálnici"))
            out.append((f"{word} {tail}", {"empty": True}))
        else:
            tail = rng.choice(("zx999999", "velmor", "kv-999999999"))
            out.append((f"{word} {tail}", {"empty": True}))
    return out


class Truth:
    """Independent reading of the database: only facts with an allowed source."""

    def __init__(self, path):
        with closing(sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True)) as db:
            self.dataset = db.execute("SELECT value FROM meta WHERE key='dataset'").fetchone()[0]
            allowed = (("synthetic_fixture",) if self.dataset == "synthetic" else
                       ("feed", "manufacturer", "reviewed_enrichment", "public_snapshot"))
            self.category = dict(db.execute("SELECT id, category FROM products"))
            self.variants = {}
            for vid, pid, size, price, stock in db.execute(
                    "SELECT id, product_id, size, price_czk, stock_qty FROM variants"):
                self.variants.setdefault(pid, {})[vid] = (size, price, stock)
            self.facts = {}
            marks = ",".join("?" * len(allowed))
            for pid, key, value in db.execute(
                    "SELECT product_id, key, value FROM attributes WHERE variant_id IS NULL "
                    "AND value IS NOT NULL AND state IN ('known','fixture_known') "
                    f"AND source_type IN ({marks})", allowed):
                self.facts.setdefault(pid, {})[key] = json.loads(value)

    def product_ok(self, pid, e):
        facts = self.facts.get(pid, {})
        if self.category[pid] != e["category"]:
            return False
        if "not_color" in e and (facts.get("color") is None or facts["color"] == e["not_color"]):
            return False
        if e.get("waterproof") and (facts.get("water_protection") != "waterproof"
                                    or facts.get("water_protection_scope") != "whole_product"):
            return False
        if e.get("no_leather") and (facts.get("materials") is None
                                    or facts.get("material_coverage_complete") is not True
                                    or "genuine_leather" in facts["materials"]):
            return False
        return True

    @staticmethod
    def variant_ok(variant, e):
        size, price, stock = variant
        if "max" in e and (price is None or price > e["max"]):
            return False
        if "below" in e and (price is None or price >= e["below"]):
            return False
        if "size" in e and size != e["size"]:
            return False
        return not e.get("stock") or (stock is not None and stock > 0)

    def matches(self, e):
        if e.get("empty"):
            return set()
        needs_variant = any(k in e for k in ("max", "below", "size", "stock"))
        return {pid for pid in self.category if self.product_ok(pid, e) and (
            not needs_variant or any(self.variant_ok(v, e) for v in self.variants.get(pid, {}).values()))}

    def violations(self, results, e):
        """Confirmed results that break a stated expectation."""
        bad = 0
        for r in results:
            if e.get("empty") or not self.product_ok(r["id"], e):
                bad += 1
            elif any(k in e for k in ("max", "below", "size", "stock")):
                variant = r["variant"] and self.variants.get(r["id"], {}).get(r["variant"]["id"])
                bad += not variant or not self.variant_ok(variant, e)
        return bad


def percentile(values, share):
    """Nearest-rank percentile."""
    ordered = sorted(values)
    return ordered[max(0, -(-len(ordered) * share // 100) - 1)]


def timing(values):
    return {"p50_ms": round(percentile(values, 50), 2), "p95_ms": round(percentile(values, 95), 2),
            "max_ms": round(max(values), 2)}


def run(path, seed=SEED, queries=200):
    started = time.perf_counter()
    index = Index.open(path)
    build_seconds = time.perf_counter() - started
    del index
    gc.collect()
    tracemalloc.start()
    index = Index.open(path)
    retained, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    truth = Truth(path)
    suite = cases(seed, queries)
    first, repeat = [], []
    violations = mismatches = confirmed_queries = unconfirmed_only = empty = 0
    failures = []
    for query, expected in suite:
        started = time.perf_counter()
        answer = index.search(query)
        first.append((time.perf_counter() - started) * 1000)
        bad = truth.violations(answer["results"], expected)
        wrong_total = answer["totals"]["confirmed"] != len(truth.matches(expected))
        violations += bad
        mismatches += wrong_total
        if (bad or wrong_total) and len(failures) < 10:
            failures.append({"query": query, "violations": bad,
                             "confirmed": answer["totals"]["confirmed"],
                             "expected": len(truth.matches(expected))})
        if answer["totals"]["confirmed"]:
            confirmed_queries += 1
        elif answer["totals"]["unconfirmed"]:
            unconfirmed_only += 1
        else:
            empty += 1
    for query, _expected in suite:
        started = time.perf_counter()
        index.search(query)
        repeat.append((time.perf_counter() - started) * 1000)
    return {
        "dataset": index.dataset, "database": Path(path).name, "version": VERSION, "seed": seed,
        "queries": len(suite), "products": len(index.products), "variants": index.variant_count(),
        "python": platform.python_version(), "os": platform.system(),
        "load_and_index_seconds": round(build_seconds, 2),
        "memory_mib": {"retained": round(retained / 1048576, 1), "peak": round(peak / 1048576, 1),
                       "method": "tracemalloc during a second load: Python allocations only, "
                                 "not the interpreter or SQLite native memory"},
        "first_pass": timing(first), "repeat_pass": timing(repeat),
        "timing_scope": "one thread, in-process Index.search; no HTTP, browser or concurrency",
        "outcomes": {"with_confirmed": confirmed_queries, "unconfirmed_only": unconfirmed_only,
                     "nothing": empty},
        "confirmed_constraint_violations": violations,
        "confirmed_total_mismatches": mismatches,
        "failures": failures,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description="Discovery Next benchmark")
    parser.add_argument("--db", type=Path, action="append", help="repeat for separate datasets")
    parser.add_argument("--queries", type=int, default=200)
    parser.add_argument("--seed", type=int, default=SEED)
    parser.add_argument("--out", type=Path, default=DATA / "benchmark.json")
    args = parser.parse_args(argv)
    if args.queries < 1:
        parser.error("--queries must be positive")
    # Datasets are reported separately and never averaged together.
    report = {"synthetic": [], "actual_reference": [], "missing": []}
    for path in args.db or [knowledge.default_db("synthetic")]:
        if not path.is_file():
            report["missing"].append(path.name)
            continue
        result = run(path, args.seed, args.queries)
        report[result["dataset"]].append(result)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=True, indent=2))
    measured = report["synthetic"] + report["actual_reference"]
    failed = any(r["confirmed_constraint_violations"] or r["confirmed_total_mismatches"] for r in measured)
    return 1 if failed else 0 if measured else 2


if __name__ == "__main__":
    raise SystemExit(main())
