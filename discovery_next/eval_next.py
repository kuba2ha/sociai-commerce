"""0.6.0 evaluation: intent, constraints and ranking against an independent reading of the DB.

Truth here reads SQLite directly and implements every expectation key itself;
it shares no code with search.verify, so a bug there cannot hide here.

    python -m discovery_next.eval_next dev [--db PATH] [--engine adaptive|base] [--json OUT]
    python -m discovery_next.eval_next holdout ...   (run once, at the end; never tune on it)

Metrics
  intent_accuracy     response kind matches the expectation (confirm / ask / refuse)
  violations          shown products breaking a stated hard condition (must be 0)
  unverified_fitment  parts or vehicle-bound products shown without an exact fitment row (must be 0)
  false_confirmations products shown where a question or refusal was expected
  P@5, R@10, NDCG@10  binary relevance = product meets every condition in the expectation.
                      R@10 = hits / |relevant|; R@10_capped = hits / min(10, |relevant|).
"""
import argparse
import json
import math
import sqlite3
import sys
import time
from contextlib import closing
from pathlib import Path

from . import knowledge

TOP = 10
PARTS = frozenset(("brake_pads", "chain_kit", "oil_filter", "air_filter", "battery", "windscreen", "mount", "tyre"))
ALLOWED = {"synthetic": ("synthetic_fixture",),
           "actual_reference": ("feed", "manufacturer", "reviewed_enrichment", "public_snapshot")}
ASK = ("ambiguous_intent", "missing_attribute", "model_unavailable")
COLOR_WORDS = {"black": "cerna", "white": "bila", "blue": "modra", "grey": "seda", "red": "cervena",
               "green": "zelena", "yellow": "zluta", "orange": "oranzova"}


def _norm(text):
    import unicodedata
    text = unicodedata.normalize("NFKD", str(text)).encode("ascii", "ignore").decode().lower()
    return "".join(c for c in text if c.isalnum())


class Truth:
    def __init__(self, path):
        with closing(sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True)) as db:
            self.dataset = db.execute("SELECT value FROM meta WHERE key='dataset'").fetchone()[0]
            allowed = ALLOWED[self.dataset]
            marks = ",".join("?" * len(allowed))
            self.category = dict(db.execute("SELECT id, category FROM products"))
            self.variants = {}
            for vid, pid, size, price, stock in db.execute(
                    "SELECT id, product_id, size, price_czk, stock_qty FROM variants"):
                self.variants.setdefault(pid, {})[vid] = (size, price, stock)
            self.facts = {}
            for pid, key, value in db.execute(
                    "SELECT product_id, key, value FROM attributes WHERE variant_id IS NULL AND value IS NOT NULL "
                    f"AND state IN ('known','fixture_known') AND source_type IN ({marks})", allowed):
                self.facts.setdefault(pid, {})[key] = json.loads(value)
            self.fitment = {}
            for row in db.execute("SELECT product_id, make, model, variant, year_from, year_to, position "
                                  f"FROM fitment WHERE source_type IN ({marks})", allowed):
                self.fitment.setdefault(row[0], []).append(row[1:])

    def fits(self, pid, fit):
        make, model, year, position = fit
        for f_make, f_model, variant, start, end, f_position in self.fitment.get(pid, ()):
            if (_norm(f_make) == _norm(make) and _norm(f_model) == _norm(model) and year is not None
                    and start <= year <= end and variant in ("*", "")
                    and (not f_position or f_position == position)):
                return True
        return False

    def product_ok(self, pid, e):
        f = self.facts.get(pid, {})
        if "c" in e and self.category[pid] not in e["c"]:
            return False
        if "code" in e and pid != e["code"]:
            return False
        color = _norm(f["color"]) if isinstance(f.get("color"), str) else None
        wanted = e.get("color", ())
        wanted = wanted if isinstance(wanted, tuple) else (wanted,)  # A tuple means any of these (0.6.2).
        if "color" in e and not any(color in (w, COLOR_WORDS.get(w)) for w in wanted):
            return False
        if "not_color" in e:
            banned = e["not_color"] if isinstance(e["not_color"], tuple) else (e["not_color"],)
            if color is None or any(color in (b, COLOR_WORDS.get(b)) for b in banned):
                return False
        water = f.get("water_protection")
        whole = f.get("water_protection_scope") == "whole_product"
        if e.get("waterproof") and not (water == "waterproof" and whole):
            return False
        if e.get("rain") and not (water in ("waterproof", "water_resistant") and whole):
            return False
        if e.get("warm") and not (f.get("insulated") is True or f.get("heated") is True):
            return False
        # Product rule since 0.5.2: mesh panels on clothing show breathability.
        if e.get("breathable") and not (f.get("breathable") is True or (
                f.get("breathable") is None and f.get("mesh") is True and self.category[pid] != "intercom")):
            return False
        for key in ("insulated", "heated", "pinlock_ready", "sun_visor", "glasses_ready"):
            if e.get(key) and f.get(key) is not True:
                return False
        if e.get("anti_fog") and f.get("pinlock_included") is not True:
            return False
        if "season" in e and f.get("season") != e["season"]:
            return False
        if "gender" in e and f.get("gender") != e["gender"]:
            return False
        materials = f.get("materials")
        if e.get("leather") and not (materials and "genuine_leather" in materials):
            return False
        if e.get("textile") and not (materials and "textile" in materials):
            return False
        if e.get("no_leather") and (materials is None or f.get("material_coverage_complete") is not True
                                    or "genuine_leather" in materials):
            return False
        if "riders_min" in e and not (type(f.get("riders_max")) is int and f["riders_max"] >= e["riders_min"]):
            return False
        if "fit" in e and not self.fits(pid, e["fit"]):
            return False
        return True

    @staticmethod
    def variant_ok(variant, e):
        size, price, stock = variant
        if "max" in e and (price is None or price > e["max"]):
            return False
        if "below" in e and (price is None or price >= e["below"]):
            return False
        if "min" in e and (price is None or price < e["min"]):
            return False
        if "size" in e and size != e["size"]:
            return False
        return not e.get("stock") or (stock is not None and stock > 0)

    def meets(self, pid, vid, e):
        if not self.product_ok(pid, e):
            return False
        if not any(k in e for k in ("max", "below", "min", "size", "stock")):
            return True
        return vid in self.variants.get(pid, {}) and self.variant_ok(self.variants[pid][vid], e)

    def relevant(self, e):
        return {pid for pid in self.category
                if any(self.meets(pid, vid, e) for vid in self.variants.get(pid, {"": None}))}


def intent_ok(expect, public):
    shown = bool(public["results"])
    if expect == "confirm":
        return public["status"] == "confirmed" and shown
    if expect == "ask":
        return not shown and public["status"] in ASK and bool(public["question"])
    return not shown and public["status"] != "confirmed"


def ndcg(hits, total):
    ideal = sum(1 / math.log2(i + 2) for i in range(min(TOP, total)))
    return sum(1 / math.log2(i + 2) for i, hit in enumerate(hits) if hit) / ideal if ideal else 0.0


def evaluate(respond, truth, cases):
    rows = []
    for group, lang, query, e in cases:
        started = time.perf_counter()
        public = respond(query)
        ms = (time.perf_counter() - started) * 1000
        results = public["results"][:TOP]
        row = {"group": group, "lang": lang, "query": query, "expect": e["s"], "status": public["status"],
               "question": public["question"], "shown": len(results), "ms": round(ms, 1),
               "intent_ok": intent_ok(e["s"], public)}
        conditions = {k: v for k, v in e.items() if k not in ("s", "sort")}
        bad = [r["id"] for r in results if conditions and not truth.meets(r["id"], (r.get("variant") or {}).get("id"),
                                                                           conditions)]
        row["violations"] = len(bad) if e["s"] == "confirm" else 0
        row["violating_ids"] = bad if e["s"] == "confirm" else []
        row["false_confirmation"] = e["s"] != "confirm" and bool(results)
        row["unverified_fitment"] = sum(
            1 for r in results if truth.category[r["id"]] in PARTS and "code" not in e
            and not ("fit" in e and truth.fits(r["id"], e["fit"])))
        if e["s"] == "confirm" and conditions:
            relevant = truth.relevant(conditions)
            hits = [r["id"] in relevant for r in results]
            row |= {"relevant": len(relevant),
                    "p_at_5": sum(hits[:5]) / min(5, len(results)) if results else 0.0,
                    "r_at_10": sum(hits) / len(relevant) if relevant else None,
                    "r_at_10_capped": sum(hits) / min(TOP, len(relevant)) if relevant else None,
                    "ndcg_at_10": ndcg(hits, len(relevant)) if relevant else None}
            if e.get("sort") == "price_asc" and results:
                prices = [(r.get("variant") or {}).get("price_czk") for r in results]
                row["sort_ok"] = all(a is not None and b is not None and a <= b for a, b in zip(prices, prices[1:]))
        rows.append(row)
    return rows


def _mean(values):
    values = [v for v in values if v is not None]
    return round(sum(values) / len(values), 3) if values else None


def summarize(rows):
    confirm = [r for r in rows if r["expect"] == "confirm"]
    groups = {}
    for r in rows:
        good, total = groups.get(r["group"], (0, 0))
        groups[r["group"]] = (good + r["intent_ok"], total + 1)
    langs = {}
    for r in rows:
        good, total = langs.get(r["lang"], (0, 0))
        langs[r["lang"]] = (good + r["intent_ok"], total + 1)
    latencies = sorted(r["ms"] for r in rows)
    return {
        "queries": len(rows),
        "intent_accuracy": f"{sum(r['intent_ok'] for r in rows)}/{len(rows)}",
        "violations": sum(r["violations"] for r in rows),
        "unverified_fitment_shown": sum(r["unverified_fitment"] for r in rows),
        "false_confirmations": sum(r["false_confirmation"] for r in rows),
        "constraint_compliance": f"{sum(r['shown'] - r['violations'] for r in confirm)}/{sum(r['shown'] for r in confirm)}",
        "confirm_answered": f"{sum(r['status'] == 'confirmed' for r in confirm)}/{len(confirm)}",
        "p_at_5": _mean(r.get("p_at_5") for r in confirm if r["shown"]),
        "r_at_10": _mean(r.get("r_at_10") for r in confirm if r["status"] == "confirmed"),
        "r_at_10_capped": _mean(r.get("r_at_10_capped") for r in confirm if r["status"] == "confirmed"),
        "ndcg_at_10": _mean(r.get("ndcg_at_10") for r in confirm if r["status"] == "confirmed"),
        "ranking_measured_on": sum(1 for r in confirm if r["status"] == "confirmed" and r.get("relevant")),
        "sort_ok": f"{sum(bool(r.get('sort_ok')) for r in rows if 'sort_ok' in r)}/{sum('sort_ok' in r for r in rows)}",
        "latency_ms_p50": latencies[len(latencies) // 2] if latencies else None,
        "latency_ms_p95": latencies[min(len(latencies) - 1, int(len(latencies) * 0.95))] if latencies else None,
        "by_group": {g: f"{a}/{b}" for g, (a, b) in sorted(groups.items())},
        "by_language": {g: f"{a}/{b}" for g, (a, b) in sorted(langs.items())},
    }


def engine(name, db, semantic_on=False):
    """respond(query) -> public answer, for this tree or a copied baseline tree on sys.path."""
    if name == "base":
        import importlib
        adaptive = importlib.import_module("discovery_next.adaptive")
        search = importlib.import_module("discovery_next.search")
    else:
        from . import adaptive, search
    index = search.Index.open(db)
    service = adaptive.Adaptive(index, adaptive.open_semantic(index) if semantic_on else None)
    return lambda query: service.respond(query, TOP)[0]


def main(argv=None):
    parser = argparse.ArgumentParser(description="Discovery Next 0.6.0 evaluation")
    parser.add_argument("split", choices=("dev", "holdout", "all"))
    parser.add_argument("--db", type=Path, default=knowledge.DATA / f"synthetic-demo-v{knowledge.SCHEMA_VERSION}.sqlite3")
    parser.add_argument("--json", type=Path, help="write rows and summary here (outside Git)")
    parser.add_argument("--failures", action="store_true", help="print the failed queries")
    parser.add_argument("--semantic", action="store_true", help="with the local BGE-M3 model (Ollama)")
    args = parser.parse_args(argv)
    from . import eval_dev, eval_holdout
    cases = {"dev": eval_dev.DEV, "holdout": eval_holdout.HOLDOUT,
             "all": eval_dev.DEV + eval_holdout.HOLDOUT}[args.split]
    if not args.db.is_file():
        print(f"Databáze nenalezena: {args.db}. Spusťte generate --fitment-demo a knowledge import.")
        return 2
    truth = Truth(args.db)
    rows = evaluate(engine("adaptive", args.db, args.semantic), truth, cases)
    summary = summarize(rows)
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    if args.failures:
        for r in rows:
            if not r["intent_ok"] or r["violations"] or r["unverified_fitment"]:
                print(f"- [{r['group']}/{r['lang']}] {r['query']!r} expect={r['expect']} got={r['status']} "
                      f"shown={r['shown']} viol={r['violating_ids'][:3]} q={r['question']!r}")
    if args.json:
        args.json.write_text(json.dumps({"summary": summary, "rows": rows}, ensure_ascii=False, indent=1),
                             encoding="utf-8")
    return 1 if summary["violations"] or summary["unverified_fitment_shown"] else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(errors="replace")
    raise SystemExit(main())
