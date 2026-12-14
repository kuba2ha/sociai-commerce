"""Compare lexical, dense and hybrid retrieval on developer-labelled queries.

Labels are predicates over the synthetic catalogue, written by the developer of
the code under test. They measure this small invented set only: not real
relevance, not an independent judgement, and nothing about competitors.

Usage: python -m discovery_next.evaluate --db FILE --modes lexical dense hybrid
"""
import argparse
import json
import math
import os
import platform
import sys
import time
import tracemalloc
from pathlib import Path

import hybrid_lab
from . import DATA, VERSION, benchmark, lab as retrieval_lab, semantic

TOP, DEPTH = 10, 50
HELMETS = ("modular", "integral", "open")


def cats(*categories, **facts):
    return {"categories": categories, "facts": facts}


# (group, query, label). "truth" labels also check hard constraints.
QUERIES = (
    ("keyword", "bunda", cats("jacket")),
    ("keyword", "moto kalhoty", cats("pants")),
    ("keyword", "rukavice na motorku", cats("gloves")),
    ("keyword", "výklopná helma", cats("modular")),
    ("keyword", "integrální přilba", cats("integral")),
    ("keyword", "řetězová sada", cats("chain_kit")),
    ("keyword", "interkom", cats("intercom")),
    ("keyword", "pláštěnka", cats("rainwear")),
    ("keyword", "brašna", cats("luggage")),
    ("keyword", "funkční prádlo", cats("base_layer")),
    ("typo", "vikloppna hemla", cats("modular")),
    ("typo", "rukavcie", cats("gloves")),
    ("typo", "kalhtoy", cats("pants")),
    ("typo", "interkon", cats("intercom")),
    ("paraphrase", "něco na ruce proti zimě", cats("gloves")),
    ("paraphrase", "mrznou mi prsty", cats("gloves")),
    ("paraphrase", "aby se mi nepotilo tělo pod kombinézou", cats("base_layer")),
    ("paraphrase", "něco na nohy na chození i jízdu", cats("boots")),
    ("paraphrase", "povídat si se spolujezdcem během jízdy", cats("intercom")),
    ("paraphrase", "ochrana hlavy s odklápěcí bradou", cats("modular")),
    ("paraphrase", "kam dát věci na cestu", cats("luggage")),
    ("paraphrase", "něco přes oblečení když začne pršet", cats("rainwear")),
    ("paraphrase", "motor potřebuje nový filtr na olej", cats("oil_filter")),
    ("paraphrase", "nechce mi to nastartovat, je vybitá", cats("battery")),
    ("feature", "helma se sluneční clonou", cats(*HELMETS, sun_visor=True)),
    ("feature", "helma do které se vejdou brýle", cats(*HELMETS, glasses_ready=True)),
    ("feature", "vyhřívané rukavice", cats("gloves", heated=True)),
    ("feature", "vzdušná bunda do horka", cats("jacket", mesh=True)),
    ("constraint", "bunda do 3000 skladem", {"truth": {"category": "jacket", "max": 3000, "stock": True}}),
    ("constraint", "rukavice bez kůže", {"truth": {"category": "gloves", "no_leather": True}}),
    ("constraint", "nepromokavá bunda", {"truth": {"category": "jacket", "waterproof": True}}),
    ("constraint", "kalhoty ne černé do 4000",
     {"truth": {"category": "pants", "not_color": "černá", "max": 4000}}),
    ("constraint", "boty velikost 43 skladem", {"truth": {"category": "boots", "size": "43", "stock": True}}),
    ("constraint", "integrální helma pod 3000", {"truth": {"category": "integral", "below": 3000}}),
    ("out_of_scope", "pračka", None),
    ("out_of_scope", "dětská sedačka do auta", None),
    ("out_of_scope", "recept na guláš", None),
    ("out_of_scope", "bunda zx999999", None),
)


def identifier_queries(index):
    """Exact code queries taken from the catalogue under test."""
    product = next(p for p in index.products if p["category"] == "jacket" and p["variants"])
    return tuple(("identifier", code, {"ids": (product["id"],)})
                 for code in (product["sku"], product["model"], product["variants"][-1]["sku"]))


def relevant(label, products, truth):
    if label is None:
        return set()
    if "ids" in label:
        return set(label["ids"])
    if "truth" in label:
        return truth.matches(label["truth"])
    return {p["id"] for p in products if p["category"] in label["categories"] and all(
        p["facts"].get(key, (None,))[0] == value for key, value in label["facts"].items())}


def quality(ids, wanted):
    """Binary relevance. Recall is capped: at most min(depth, relevant) can be found."""
    top = ids[:TOP]
    hits = [pid in wanted for pid in top]
    ideal = sum(1 / math.log2(i + 2) for i in range(min(TOP, len(wanted))))
    return {"recall_at_10_capped": sum(hits) / min(TOP, len(wanted)),
            "precision_at_10": sum(hits) / len(top) if top else 0.0,
            "ndcg_at_10": sum(1 / math.log2(i + 2) for i, hit in enumerate(hits) if hit) / ideal,
            "candidate_coverage_at_50": len(wanted.intersection(ids[:DEPTH])) / min(DEPTH, len(wanted))}


def mean(rows):
    return {key: round(sum(r[key] for r in rows) / len(rows), 3) for key in rows[0]} if rows else None


def evaluate(lab, truth, modes, rounds=3):
    queries = QUERIES + identifier_queries(lab.index)
    report = {"queries": len(queries), "per_mode": {}, "per_query": []}
    per_query = {query: {"group": group, "query": query} for group, query, _label in queries}
    for mode in modes:
        scores, groups, times = [], {}, []
        returned_out_of_scope, no_candidates, violations = 0, 0, {"raw_top10": 0, "marked_eligible": 0,
                                                                  "confirmed": 0}
        for group, query, label in queries:
            wanted = relevant(label, lab.index.products, truth)
            answer = lab.search(query, mode, limit=TOP)
            ids, route = lab.retrieve(query, mode, DEPTH)
            entry = per_query[query]
            entry["relevant"] = len(wanted)
            entry[mode] = {"route": route, "returned": len(ids), "top3": ids[:3],
                           "confirmed": len(answer["confirmed"])}
            if group == "out_of_scope":
                returned_out_of_scope += bool(ids)
            elif wanted:
                no_candidates += not ids
                row = quality(ids, wanted)
                scores.append(row)
                groups.setdefault(group, []).append(row)
                entry[mode]["ndcg_at_10"] = round(row["ndcg_at_10"], 3)
            if label and "truth" in label:
                expected = label["truth"]
                violations["raw_top10"] += sum(pid not in wanted for pid in ids[:TOP])
                eligible = [c for c in answer["diagnostic_candidates"] if c["eligibility"] == "satisfied"]
                violations["marked_eligible"] += truth.violations(eligible, expected)
                violations["confirmed"] += truth.violations(answer["confirmed"], expected)
        for _round in range(rounds):
            for _group, query, _label in queries:
                started = time.perf_counter()
                lab.retrieve(query, mode, DEPTH)
                times.append((time.perf_counter() - started) * 1000)
        report["per_mode"][mode] = {
            "scored_queries": len(scores), "overall": mean(scores),
            "by_group": {group: mean(rows) for group, rows in groups.items()},
            "scored_queries_without_candidates": no_candidates,
            "out_of_scope_with_candidates": f"{returned_out_of_scope}/"
                                            f"{sum(g == 'out_of_scope' for g, _q, _l in queries)}",
            "constraint_violations": violations,
            "retrieval_timing": benchmark.timing(times) | {"calls": len(times)}}
    report["per_query"] = list(per_query.values())
    return report


def loaded_models():
    try:
        return [{key: m.get(key) for key in ("name", "size", "size_vram")}
                for m in hybrid_lab.request(hybrid_lab.OL, "/api/ps", timeout=10).get("models", [])]
    except (OSError, ValueError):
        return []


def run(path, modes, backend="exact", typesense_url=None, rounds=3, approved_large=False,
        cache=semantic.CACHE):
    tracemalloc.start()
    started = time.perf_counter()
    lab, indexing = retrieval_lab.open_lab(path, modes, backend, typesense_url, approved_large, cache)
    open_seconds = time.perf_counter() - started
    retained, _peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    try:
        cold = None
        if lab.dense:
            started = time.perf_counter()
            semantic.query_vector("zahřátí modelu", lab.embed)
            cold = round((time.perf_counter() - started) * 1000, 1)
        report = evaluate(lab, benchmark.Truth(path), modes, rounds)
        return {"version": VERSION, "dataset": lab.index.dataset, "database": Path(path).name,
                "products": len(lab.index.products), "variants": lab.index.variant_count(),
                "backend": backend, "labels": "developer-authored predicates on synthetic data",
                "hardware": {"processor": platform.processor(), "logical_cpus": os.cpu_count()},
                "python": platform.python_version(), "os": platform.system(),
                "open_and_index_seconds": round(open_seconds, 2), "embedding_index": indexing,
                "first_query_embedding_ms": cold,
                "memory": {"python_retained_mib": round(retained / 1048576, 1),
                           "method": "tracemalloc while opening (slows it): Python allocations only, "
                                     "without Ollama and Typesense processes",
                           "ollama_loaded": loaded_models() if lab.dense else []},
                "timing_scope": "one thread, candidate retrieval only, query embedding included, "
                                "no HTTP API, browser or concurrency"} | report
    finally:
        if lab.dense:
            lab.dense.close()


def main(argv=None):
    parser = argparse.ArgumentParser(description="Discovery Next retrieval evaluation")
    retrieval_lab.add_arguments(parser)
    parser.add_argument("--modes", nargs="+", choices=retrieval_lab.MODES, default=["lexical"])
    parser.add_argument("--rounds", type=int, default=3)
    parser.add_argument("--out", type=Path, default=DATA / "lab" / "report.json")
    args = parser.parse_args(argv)
    if args.rounds < 1:
        parser.error("--rounds must be positive")
    if not args.db.is_file():
        print(f"Databaze nenalezena: {args.db}")
        return 2
    try:
        report = run(args.db, tuple(args.modes), args.backend, args.typesense_url, args.rounds,
                     args.approved_large)
    except (semantic.Unavailable, ValueError) as error:
        # A missing prerequisite is reported, never replaced by invented results.
        print(error)
        return 2
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in report.items() if k != "per_query"}, ensure_ascii=True, indent=2))
    bad = any(m["constraint_violations"]["confirmed"] or m["constraint_violations"]["marked_eligible"]
              for m in report["per_mode"].values())
    return 1 if bad else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(errors="replace")
    raise SystemExit(main())
