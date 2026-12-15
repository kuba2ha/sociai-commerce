"""0.6.2 vector experiment: exact cosine against native Typesense HNSW, and candidate recall.

Synthetic catalogues of at most 2 000 products, the installed BGE-M3 (never pulled), a
loopback Typesense and one temporary, uniquely named collection that is always deleted.
Nothing here reaches the customer API; diagnostic candidates are never confirmed matches.

    $env:SOCIAI_TYPESENSE_KEY = "<local key of a lab instance>"
    python -m discovery_next.vector_eval --db data/discovery-next/synthetic-demo-v3.sqlite3 \
        --typesense-url http://127.0.0.1:8109 --json data/discovery-next/lab/vector-062.json

Similarities and distances are rank signals, not probabilities.
"""
import argparse
import json
import math
import os
import subprocess
import sys
import time
from pathlib import Path

import hybrid_lab
from . import eval_062, knowledge, lab, queryplan, ranking, semantic
from .search import Index

DEPTH = 50
EF_VALUES = (None, 16, 64, 256)
HNSW = {"M": 16, "ef_construction": 200}


def percentile(values, share):
    values = sorted(values)
    return round(values[min(len(values) - 1, int(len(values) * share))], 2) if values else None


def latency(values):
    return {"p50": percentile(values, 0.5), "p95": percentile(values, 0.95), "p99": percentile(values, 0.99),
            "n": len(values)}


def container_memory(name):
    """Memory of a local container as docker reports it, or None."""
    if not name:
        return None
    try:
        out = subprocess.run(["docker", "stats", "--no-stream", "--format", "{{.MemUsage}}", name],
                             capture_output=True, text=True, timeout=30)
        return out.stdout.strip().split(" / ")[0] or None
    except (OSError, subprocess.SubprocessError):
        return None


def exact_ranked(vectors, query, depth):
    ranked = sorted(((-math.sumprod(query, other), pid) for pid, other in vectors.items()))[:depth]
    return [(pid, -score) for score, pid in ranked]


def ndcg(hits, total, top=10):
    ideal = sum(1 / math.log2(i + 2) for i in range(min(top, total)))
    return sum(1 / math.log2(i + 2) for i, hit in enumerate(hits[:top]) if hit) / ideal if ideal else 0.0


def candidate_metrics(rankings, relevant, truth, conditions):
    out = {}
    for name, ids in rankings.items():
        hits = [pid in relevant for pid in ids]
        out[name] = {"recall_at_50_capped": sum(hits[:DEPTH]) / min(DEPTH, len(relevant)),
                     "recall_at_10_capped": sum(hits[:10]) / min(10, len(relevant)),
                     "ndcg_at_10": ndcg(hits, len(relevant)),
                     # Raw candidates are not verified: how many of the top 10 break a condition.
                     "raw_top10_breaking": sum(1 for pid in ids[:10] if not any(
                         truth.meets(pid, vid, conditions) for vid in truth.variants.get(pid, {"": None})))}
    return out


def run(db, typesense_url=None, key=None, container=None, depth=DEPTH, ef_values=EF_VALUES):
    index = Index.open(db)
    if index.dataset != knowledge.SYNTHETIC or len(index.products) > lab.MAX_DENSE_PRODUCTS:
        raise ValueError("Jen syntetický katalog do 2 000 výrobků.")
    info = semantic.model_info()
    vectors, stats = semantic.document_vectors(index.products, info)
    cases = [("dev",) + c for c in eval_062.DEV062] + [("test",) + c for c in eval_062.TEST062]
    queries = list(dict.fromkeys(c[3] for c in cases))
    report = {"db": Path(db).name, "products": len(index.products), "index": stats, "depth": depth,
              "queries": len(queries), "hnsw_params": HNSW}

    query_vectors, embed_ms = {}, []
    for query in queries:
        started = time.perf_counter()
        query_vectors[query] = semantic.query_vector(query)
        embed_ms.append((time.perf_counter() - started) * 1000)
    report["query_embedding_ms"] = latency(embed_ms)

    exact, exact_ms = {}, []
    for query in queries:
        started = time.perf_counter()
        exact[query] = exact_ranked(vectors, query_vectors[query], depth)
        exact_ms.append((time.perf_counter() - started) * 1000)
    report["exact_cosine_ms"] = latency(exact_ms)

    ann = {}
    if typesense_url and key:
        report["typesense_memory_before"] = container_memory(container)
        backend = semantic.Typesense(index.products, vectors, key, typesense_url, hnsw=HNSW)
        try:
            report["typesense_build_seconds"] = backend.build_seconds
            report["typesense_memory_after"] = container_memory(container)
            sweeps = {}
            cosine = {q: dict(exact_ranked(vectors, query_vectors[q], len(vectors))) for q in queries}
            for ef in ef_values:
                results, ms = {}, []
                for query in queries:
                    started = time.perf_counter()
                    results[query] = backend.nearest(query_vectors[query], depth, ef)
                    ms.append((time.perf_counter() - started) * 1000)
                recall10 = [len({p for p, _ in results[q][:10]} & {p for p, _ in exact[q][:10]}) / 10 for q in queries]
                recall50 = [len({p for p, _ in results[q]} & {p for p, _ in exact[q]}) / depth for q in queries]
                gaps = [abs((1 - cosine[q][pid]) - distance) for q in queries for pid, distance in results[q]
                        if distance is not None]
                sweeps["default" if ef is None else f"ef={ef}"] = {
                    "ann_recall_at_10_vs_exact": round(sum(recall10) / len(recall10), 4),
                    "ann_recall_at_50_vs_exact": round(sum(recall50) / len(recall50), 4),
                    "queries_with_identical_top10": sum(
                        [p for p, _ in results[q][:10]] == [p for p, _ in exact[q][:10]] for q in queries),
                    "max_abs_distance_minus_one_minus_cosine": round(max(gaps), 6) if gaps else None,
                    "search_ms_http_without_embedding": latency(ms)}
                if ef is None:
                    ann = {q: [p for p, _ in results[q]] for q in queries}
            report["typesense"] = sweeps
            report["typesense_memory_after_queries"] = container_memory(container)
        finally:
            backend.close()

    truth = eval_062.truth_class()(db)
    per_split = {}
    for split, _group, _lang, query, e in cases:
        e = eval_062.expectation(query, e)
        if e["s"] != "confirm":
            continue
        conditions = {k: v for k, v in e.items() if k not in ("s", "sort", "q")}
        relevant = truth.relevant(conditions)
        if not relevant:
            continue
        plan = queryplan.parse(query, index.vocabulary)
        if plan.identifiers:
            continue  # Identifiers never reach the model (lab.retrieve); exact match only.
        lexical = index.lexical.top(ranking.query_tokens(plan), depth)
        dense = [p for p, _ in exact[query]]
        rankings = {"lexical_bm25": lexical, "dense_exact": dense,
                    "hybrid_rrf_exact": ranking.fuse([lexical, dense], depth)}
        if ann:
            rankings["dense_hnsw"] = ann[query]
            rankings["hybrid_rrf_hnsw"] = ranking.fuse([lexical, ann[query]], depth)
        per_split.setdefault(split, []).append(candidate_metrics(rankings, relevant, truth, conditions))
    report["candidate_retrieval"] = {}
    for split, rows in per_split.items():
        report["candidate_retrieval"][split] = {
            name: {metric: round(sum(r[name][metric] for r in rows) / len(rows), 4) for metric in rows[0][name]}
            | {"queries": len(rows)} for name in rows[0]}
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description="0.6.2 exact vs HNSW vector experiment (synthetic only)")
    parser.add_argument("--db", type=Path, default=knowledge.DATA / "synthetic-demo-v3.sqlite3")
    parser.add_argument("--typesense-url", default=hybrid_lab.TS)
    parser.add_argument("--container", help="docker container name, to read its memory")
    parser.add_argument("--json", type=Path, help="report file (outside Git)")
    args = parser.parse_args(argv)
    try:
        report = run(args.db, args.typesense_url, os.environ.get("SOCIAI_TYPESENSE_KEY"), args.container)
    except (semantic.Unavailable, ValueError) as error:
        print(error)
        return 2
    text = json.dumps(report, ensure_ascii=False, indent=1)
    print(text)
    if args.json:
        args.json.write_text(text, encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(errors="replace")
    raise SystemExit(main())
