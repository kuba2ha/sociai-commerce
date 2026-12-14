"""Where the time of one answer goes, in-process (no HTTP), per component.

    python -m discovery_next.components --db data/discovery-next/bench/bench-70000-v3.sqlite3
    python -m discovery_next.components --db data/discovery-next/synthetic-demo-v3.sqlite3 --semantic

Components measured on the dev queries: parse (language + query plan), verify (strict
check of every candidate, no ranking), rank (BM25-style ordering), facets, the whole
adaptive answer (questions included), and with --semantic the query embedding and the
cosine scan. Synthetic data; numbers depend on the machine and its power state.
"""
import argparse
import json
import sys
import time
from pathlib import Path


def stats(values):
    ordered = sorted(values)
    pick = lambda share: round(ordered[min(len(ordered) - 1, int(share * len(ordered)))], 2)
    return {"n": len(ordered), "p50": pick(0.5), "p95": pick(0.95), "p99": pick(0.99),
            "mean": round(sum(ordered) / len(ordered), 2)}


def timed(function):
    started = time.perf_counter()
    function()
    return (time.perf_counter() - started) * 1000


def measure(db, semantic_on=False):
    from . import adaptive, eval_dev, queryplan
    from .search import Index
    started = time.perf_counter()
    index = Index.open(db)
    report = {"db": str(db), "products": len(index.products), "index_open_s": round(time.perf_counter() - started, 2)}
    queries = [case[2] for case in eval_dev.DEV]
    ranker = adaptive.open_semantic(index) if semantic_on else None
    service = adaptive.Adaptive(index, ranker)
    for query in queries[:10]:  # Warm caches the way a running server has them.
        service.respond(query)
    parts = {"parse": [], "verify": [], "verify_rank": [], "verify_rank_facets": [], "adaptive_total": []}
    for query in queries:
        plan = queryplan.parse(query, index.vocabulary)
        parts["parse"].append(timed(lambda: queryplan.parse(query, index.vocabulary)))
        # An empty score table skips the BM25 ordering; every candidate is still verified.
        parts["verify"].append(timed(lambda: index.search(query, plan=plan, scores={})))
        parts["verify_rank"].append(timed(lambda: index.search(query, plan=plan)))
        parts["verify_rank_facets"].append(timed(lambda: index.search(query, plan=plan, facets=True)))
        parts["adaptive_total"].append(timed(lambda: service.respond(query)))
    report["components_ms"] = {name: stats(values) for name, values in parts.items() if values}
    if ranker:
        embed, scan = [], []
        for query in queries:
            started = time.perf_counter()
            vector = ranker.embed([query + " #fresh"])[0]
            embed.append((time.perf_counter() - started) * 1000)
            from . import semantic
            unit = semantic.unit(vector)
            import math
            scan.append(timed(lambda: {pid: math.sumprod(unit, other) for pid, other in ranker.vectors.items()}))
        report["semantic_ms"] = {"query_embedding": stats(embed), "cosine_scan": stats(scan),
                                 "documents": len(ranker.vectors)}
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--db", type=Path, required=True)
    parser.add_argument("--semantic", action="store_true")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args(argv)
    report = measure(args.db, args.semantic)
    text = json.dumps(report, ensure_ascii=False, indent=1)
    if args.out:
        args.out.write_text(text + "\n", encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(errors="replace")
    raise SystemExit(main())
