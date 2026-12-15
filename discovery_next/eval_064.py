"""0.6.4 owner regression: the ten sentences the owner tried on 2026-12-15 (synthetic demo).

These are regression cases, not an independent holdout and not proof of relevance. The
expected behaviour follows the CTO handoff (research/IMPLEMENTATION_0.6.4.md); the owner's
own rating stays in research/REPORT_0.6.4.md. Every shown product is re-checked against
the catalogue facts, so a "confirm" only passes when nothing shown breaks a condition.

    python -m discovery_next.eval_064 [--db PATH] [--json OUT]
"""
import argparse
import json
import sys
from pathlib import Path

from . import DATA, adaptive, knowledge
from .search import Index

HELMETS = {"modular", "integral", "open"}


def _facts(product):
    return {key: value[0] for key, value in product["facts"].items()}


def _no_leather(product):
    facts = _facts(product)
    return (facts.get("material_coverage_complete") is True and "genuine_leather" not in (facts.get("materials") or ())
            and facts.get("genuine_leather") is not True)


# (owner rating, sentence, expected status, check of every shown product, extra check of the answer)
CASES = (
    ("správně", "Mrznou mi prsty na motorce", "confirmed",
     lambda p, v: p["category"] == "gloves" and True in (_facts(p).get("insulated"), _facts(p).get("heated")), None),
    ("správně", "Vyklopna helma do 3000", "confirmed",
     lambda p, v: p["category"] == "modular" and v["price_czk"] is not None and v["price_czk"] <= 3000, None),
    ("správně", "Chci komunikovat se čtyřmi kamarády", "confirmed",
     lambda p, v: p["category"] == "intercom" and (_facts(p).get("riders_max") or 0) >= 5, None),
    ("správně", "Hledám boty velikost 44 do 4000 Kč", "confirmed",
     lambda p, v: p["category"] == "boots" and v["size"] == "44" and v["price_czk"] <= 4000, None),
    ("správně", "Pračka", "no_products", None, None),
    ("částečně", "Mlží se mi plexi na helmě", "ambiguous_intent", None,
     lambda r: len(r["suggestions"]) == 1 and "už máte" in r["question"]),
    ("částečně", "Chci jezdit v dešti", "ambiguous_intent", None,
     lambda r: {"bundu", "rukavice"} <= {s["label"] for s in r["suggestions"]}),
    ("částečně", "Pánská nebo dámská bunda", "ambiguous_intent", None,
     lambda r: [s["label"] for s in r["suggestions"]] == ["Pánské", "Dámské"]
     and not any("gender_choice" in c["label"] for c in r["chips"])),
    ("špatně", "Chci helmu na dálnici a nosím brýle", "missing_attribute", None,
     lambda r: "dálnici" in r["message"] and "pro brýle" in [c["label"] for c in r["chips"]]
     and r["relax"] and r["relax"]["drop"] == ["usage:highway"]),
    ("špatně", "Nechci rukavice z pravé kůže", "confirmed",
     lambda p, v: p["category"] == "gloves" and _no_leather(p), None),
)
# The follow-up the owner can take after the honest highway answer.
FOLLOW_UPS = (
    ("Chci helmu na dálnici a nosím brýle", {"drop": ["usage:highway"]},
     lambda p, v: p["category"] in HELMETS and _facts(p).get("glasses_ready") is True),
)


def run(db):
    index = Index.open(db)
    service = adaptive.Adaptive(index)
    products = {p["id"]: p for p in index.products}
    rows = []

    def check(query, expect, holds, extra, more=None):
        public = service.respond(query, 50, **(more or {}))[0]
        status = public["status"]
        broken = [r["id"] for r in public["results"]
                  if holds and not holds(products[r["id"]], r["variant"])]
        if expect == "no_products":
            ok = not public["results"] and status != "confirmed"
        else:
            ok = status == expect and not broken and (extra is None or bool(extra(public)))
            if expect == "confirmed":
                ok = ok and public["total_confirmed"] > 0 and public.get("recommendation") is not None
        reco = public.get("recommendation") or {}
        return {"query": query, "follow_up": more or {}, "expected": expect, "status": status,
                "total": public["total_confirmed"], "shown_checked": len(public["results"]), "violations": broken,
                "recommendation": reco.get("mode"), "message": public["message"], "question": public["question"],
                "ok": ok}

    for rating, query, expect, holds, extra in CASES:
        rows.append(check(query, expect, holds, extra) | {"owner_rating_0_6_3": rating})
    for query, more, holds in FOLLOW_UPS:
        rows.append(check(query, "confirmed", holds, None, more) | {"owner_rating_0_6_3": "navazující krok"})
    return {"database": Path(db).name, "dataset": index.dataset, "passed": sum(r["ok"] for r in rows),
            "cases": len(rows), "violations": sum(len(r["violations"]) for r in rows), "rows": rows}


def main(argv=None):
    parser = argparse.ArgumentParser(description="0.6.4 owner regression (synthetic demo)")
    parser.add_argument("--db", type=Path, default=knowledge.DATA / "synthetic-demo-v3.sqlite3")
    parser.add_argument("--json", type=Path, help="write the report here (outside Git, e.g. data/discovery-next/)")
    args = parser.parse_args(argv)
    if not args.db.is_file():
        print(f"Databáze nenalezena: {args.db}.")
        return 2
    report = run(args.db)
    for r in report["rows"]:
        print(f"{'OK ' if r['ok'] else 'CHYBA'} [{r['owner_rating_0_6_3']}] {r['query']}"
              f"{' ' + json.dumps(r['follow_up'], ensure_ascii=False) if r['follow_up'] else ''}"
              f" -> {r['status']} ({r['total']}; doporučení: {r['recommendation'] or '–'})")
    print(f"{report['passed']}/{report['cases']} chování podle zadání, porušení podmínek u zobrazených: {report['violations']}")
    if args.json:
        args.json.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    return 0 if report["passed"] == report["cases"] else 1


if __name__ == "__main__":
    sys.stdout.reconfigure(errors="replace")
    raise SystemExit(main())
