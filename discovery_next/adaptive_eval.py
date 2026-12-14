"""Calibrate, evaluate and time the adaptive service. Synthetic data, local model only.

  python -m discovery_next.adaptive_eval calibrate            # DEV only, writes calibration.json
  python -m discovery_next.adaptive_eval evaluate --split holdout [--no-semantic]
  python -m discovery_next.adaptive_eval latency
  python -m discovery_next.adaptive_eval judgments            # empty form for a seller
"""
import argparse
import csv
import json
import math
import sys
import threading
import time
import urllib.parse
import urllib.request
from pathlib import Path

from . import DATA, VERSION, adaptive, adaptive_cases, benchmark, knowledge, queryplan, semantic, server
from .search import Index

OUT = DATA / "adaptive"
SPLITS = {"dev": adaptive_cases.DEV, "holdout": adaptive_cases.HOLDOUT}
TOP = 10
EXPECTED_STATUS = {"confirmed": "confirmed", "suggest": "ambiguous_intent", "ood": "out_of_domain",
                   "missing": "missing_attribute", "ambiguous": "ambiguous_intent", "none": "no_verified_product"}
JUDGMENT_FIELDS = ("query_id", "query", "status", "message", "question", "suggestions", "rank", "product_id",
                   "product_name", "relevance_0_3", "constraints_ok_yes_no", "response_ok_yes_no", "comment")


def meets(truth, pid, variant, spec):
    """Independent check of one shown product against the database."""
    facts = truth.facts.get(pid, {})
    if truth.category[pid] not in spec["categories"]:
        return False
    if spec.get("warm") and not (facts.get("insulated") is True or facts.get("heated") is True):
        return False
    base = {"category": truth.category[pid], **{k: spec[k] for k in ("not_color", "waterproof", "no_leather")
                                                if k in spec}}
    if not truth.product_ok(pid, base):
        return False
    limits = {k: spec[k] for k in ("max", "below", "size", "stock") if k in spec}
    if not limits:
        return True
    return variant is not None and truth.variant_ok(truth.variants[pid][variant["id"]], limits)


def relevant(truth, spec):
    return {pid for pid in truth.category
            if any(meets(truth, pid, {"id": vid}, spec) for vid in truth.variants.get(pid, {}))}


def ndcg(hits, total):
    ideal = sum(1 / math.log2(i + 2) for i in range(min(TOP, total)))
    return sum(1 / math.log2(i + 2) for i, hit in enumerate(hits) if hit) / ideal


def score(service, truth, cases):
    rows = []
    for group, query, expected, spec in cases:
        public, internal = service.respond(query, TOP)
        row = {"group": group, "query": query, "expected": expected, "status": public["status"],
               "route": internal["route"], "question": public["question"], "shown": len(public["results"]),
               "offered": [o["query"] for o in public["suggestions"]]}
        row["status_ok"] = public["status"] == EXPECTED_STATUS[expected]
        if expected == "suggest":
            offered = [queryplan.parse(o["query"], service.index.vocabulary).categories
                       for o in public["suggestions"]]
            row["status_ok"] = row["status_ok"] and any(set(c) & set(spec) for c in offered)
        if expected == "confirmed":
            wrong = sum(not meets(truth, r["id"], r["variant"], spec) for r in public["results"])
            wanted = relevant(truth, spec)
            hits = [r["id"] in wanted for r in public["results"]]
            row |= {"violations": wrong, "relevant": len(wanted),
                    "recall_at_10": sum(hits) / len(wanted) if wanted else None,
                    "ndcg_at_10": ndcg(hits, len(wanted)) if wanted else None}
            row["status_ok"] = public["status"] == "confirmed" and not wrong
        rows.append(row)
    return rows


def summarize(rows):
    expected = [r for r in rows if r["expected"] == "confirmed"]
    other = [r for r in rows if r["expected"] != "confirmed"]
    measured = [r for r in expected if r.get("recall_at_10") is not None]
    suggest = [r for r in rows if r["expected"] == "suggest"]
    ood = [r for r in rows if r["expected"] == "ood"]
    groups = {}
    for r in rows:
        good, total = groups.get(r["group"], (0, 0))
        groups[r["group"]] = (good + r["status_ok"], total + 1)
    return {
        "queries": len(rows),
        "response_correct": f"{sum(r['status_ok'] for r in rows)}/{len(rows)}",
        "confirmation_coverage": f"{sum(r['status'] == 'confirmed' for r in expected)}/{len(expected)}",
        "false_confirmations": f"{sum(r['status'] == 'confirmed' for r in other)}/{len(other)}",
        "missed_matches": f"{sum(r['status'] != 'confirmed' for r in expected)}/{len(expected)}",
        "hard_constraint_violations": sum(r.get("violations", 0) for r in rows),
        "shown_products": sum(r["shown"] for r in rows),
        "suggestion_correct": f"{sum(r['status_ok'] for r in suggest)}/{len(suggest)}",
        "out_of_domain_rejected": f"{sum(r['status'] == 'out_of_domain' for r in ood)}/{len(ood)}",
        "in_domain_wrongly_rejected": sum(r["status"] == "out_of_domain" for r in rows
                                          if r["expected"] != "ood"),
        "recall_at_10_mean": round(sum(r["recall_at_10"] for r in measured) / len(measured), 3) if measured else None,
        "ndcg_at_10_mean": round(sum(r["ndcg_at_10"] for r in measured) / len(measured), 3) if measured else None,
        "recall_denominator_queries": len(measured),
        "by_group": {g: f"{good}/{total}" for g, (good, total) in groups.items()},
    }


def choose(tops, singles):
    """(reject_below, single_margin) from DEV observations.

    tops: [(top cosine, in domain)]. singles: [(margin, first type is right)].
    """
    values = sorted({s for s, _in in tops})
    cuts = [(a + b) / 2 for a, b in zip(values, values[1:])] or values

    def balanced(cut):
        inside = [s >= cut for s, good in tops if good]
        outside = [s < cut for s, good in tops if not good]
        return sum(inside) / len(inside) + sum(outside) / len(outside), cut

    reject = max(cuts, key=balanced)
    # Smallest margin from which naming one type was right at least 9 times in 10.
    for margin in sorted({m for m, _ok in singles}):
        above = [ok for m, ok in singles if m >= margin]
        if sum(above) / len(above) >= 0.9:
            return reject, margin
    return reject, 1.0  # Never confident enough: always offer two.


def calibrate(index, cache=semantic.CACHE, out=adaptive.CALIBRATION, ranker=None):
    if ranker is None:
        info = semantic.model_info()
        vectors, stats = semantic.document_vectors(index.products, info, cache)
        ranker = adaptive.Semantic(index.products, vectors, {"reject_below": -1.0, "single_margin": 0.0}, stats,
                                   budget=60.0)
    service = adaptive.Adaptive(index, ranker)
    tops, singles = [], []
    for _group, query, expected, spec in adaptive_cases.DEV:
        _public, internal = service.respond(query, TOP)
        if internal["route"] not in ("semantic", "need") or not internal["similarity"]:
            continue
        tops.append((max(s["cosine"] for s in internal["similarity"]), expected != "ood"))
        families = internal.get("families")
        if expected == "suggest" and families:
            wanted = {"helmet" if c in adaptive.HELMET_FAMILY else c for c in spec}
            singles.append((families[0]["cosine"] - families[1]["cosine"], families[0]["family"] in wanted))
    reject, margin = choose(tops, singles)
    data = {k: ranker.info[k] for k in adaptive.CALIBRATION_KEYS} | {
        "reject_below": round(reject, 4), "single_margin": round(margin, 4),
        "split": "developer-authored DEV, synthetic corpus",
        "observations": {"in_domain": sum(g for _s, g in tops), "out_of_domain": sum(not g for _s, g in tops),
                         "min_in_domain_cosine": round(min(s for s, g in tops if g), 4),
                         "max_out_of_domain_cosine": round(max(s for s, g in tops if not g), 4),
                         "dev_in_domain_below": sum(g and s < reject for s, g in tops),
                         "dev_out_of_domain_accepted": sum(not g and s >= reject for s, g in tops),
                         "suggestions": len(singles), "first_type_right": sum(ok for _m, ok in singles)}}
    Path(out).write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    return data


def fetch(port, query, mode):
    url = f"http://127.0.0.1:{port}/next/search?limit={TOP}&mode={mode}&q=" + urllib.parse.quote(query)
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(url, timeout=30) as reply:
        return json.loads(reply.read())


def latency(index, cache=semantic.CACHE, rounds=3):
    """Final response time over loopback HTTP, per mode and route, on one corpus."""
    ranker = adaptive.open_semantic(index, cache)
    queries = [q for _g, q, _e, _s in adaptive_cases.HOLDOUT]
    report = {"queries": len(queries), "rounds": rounds}
    services = {"rules": None, "adaptive_rules": adaptive.Adaptive(index),
                "adaptive_semantic": adaptive.Adaptive(index, ranker)}
    for name, service in services.items():
        httpd = server.make_server(index, 0, service, diagnostics=True)
        thread = threading.Thread(target=httpd.serve_forever)
        thread.start()
        try:
            mode = "rules" if service is None else "adaptive"
            phases = {}
            for number in range(rounds + 1):
                for query in queries:
                    started = time.perf_counter()
                    reply = fetch(httpd.server_address[1], query, mode)
                    elapsed = (time.perf_counter() - started) * 1000
                    info = reply.get("diagnostics", {})
                    route = info.get("route", "rules")
                    # Round 0 starts with an empty query cache; later rounds hit it.
                    phase = "cold" if number == 0 else "warm"
                    phases.setdefault((phase, "all"), []).append(elapsed)
                    phases.setdefault((phase, route), []).append(elapsed)
                    if info.get("embedding_ms"):
                        phases.setdefault((phase, "candidate_embedding"), []).append(info["embedding_ms"])
            report[name] = {f"{phase}/{route}": benchmark.timing(times) | {"calls": len(times)}
                            for (phase, route), times in sorted(phases.items())}
        finally:
            httpd.shutdown()
            thread.join()
            httpd.server_close()
    report["semantic_stats"] = dict(ranker.stats)
    # A model that is too slow must end in a fallback, not in a hanging request.
    slow = adaptive.Semantic(index.products, ranker.vectors, ranker.calibration, ranker.info, budget=0.001)
    public, internal = adaptive.Adaptive(index, slow).respond("kam dát věci na cestu")
    report["forced_timeout"] = {"status": public["status"], "fallback": internal["fallback"], "stats": slow.stats}
    return report


def judgments(service, path):
    """Blank relevance form: a seller fills the last four columns without seeing our labels."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, JUDGMENT_FIELDS, delimiter=";")
        writer.writeheader()
        for number, (_group, query, _expected, _spec) in enumerate(adaptive_cases.HOLDOUT, 1):
            public, _internal = service.respond(query, TOP)
            base = {"query_id": f"H{number:02d}", "query": query, "status": public["status"],
                    "message": public["message"], "question": public["question"],
                    "suggestions": " | ".join(o["query"] for o in public["suggestions"])}
            for rank, item in enumerate(public["results"] or [None], 1):
                writer.writerow(base | ({} if item is None else
                                        {"rank": rank, "product_id": item["id"], "product_name": item["name"]}))


def main(argv=None):
    parser = argparse.ArgumentParser(description="Adaptive service: calibrate, evaluate, time")
    parser.add_argument("action", choices=("calibrate", "evaluate", "latency", "judgments"))
    parser.add_argument("--db", type=Path, default=knowledge.default_db("synthetic"))
    parser.add_argument("--split", choices=sorted(SPLITS), default="holdout")
    parser.add_argument("--no-semantic", action="store_true")
    args = parser.parse_args(argv)
    if not args.db.is_file():
        print(f"Databaze nenalezena: {args.db}")
        return 2
    index = Index.open(args.db)
    if index.dataset != knowledge.SYNTHETIC:
        print("Jen synteticka data.")
        return 2
    OUT.mkdir(parents=True, exist_ok=True)
    try:
        if args.action == "calibrate":
            report, name = calibrate(index), "calibration-run.json"
        elif args.action == "latency":
            report, name = latency(index), "latency.json"
        else:
            ranker = None if args.no_semantic else adaptive.open_semantic(index)
            service = adaptive.Adaptive(index, ranker)
            if args.action == "judgments":
                judgments(service, OUT / "judgments-holdout.csv")
                print(OUT / "judgments-holdout.csv")
                return 0
            rows = score(service, benchmark.Truth(args.db), SPLITS[args.split])
            name = f"{args.split}-{'rules' if args.no_semantic else 'semantic'}.json"
            report = {"version": VERSION, "split": args.split, "semantic": not args.no_semantic,
                      "labels": "developer-authored, not independent", "summary": summarize(rows),
                      "failures": [r for r in rows if not r["status_ok"]], "rows": rows}
    except semantic.Unavailable as error:
        print(error)
        return 2
    (OUT / name).write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in report.items() if k != "rows"}, ensure_ascii=False, indent=2))
    summary = report.get("summary", {})
    # Only safety properties fail the run; missed matches are findings.
    unsafe = summary.get("hard_constraint_violations") or int(summary.get("false_confirmations", "0/0").split("/")[0])
    return 1 if unsafe else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(errors="replace")
    raise SystemExit(main())
