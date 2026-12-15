"""0.6.5 owner regression: the ten owner sentences and the advisor follow-ups (synthetic demo).

Regression cases, not an independent holdout and not proof of relevance. Expected behaviour
follows research/IMPLEMENTATION_0.6.5.md. eval_064 is left unchanged: its gender case keeps the
old 0.6.4 expectation (a forced question) and is reported here as a deliberate policy change.
Every shown product, including advisor previews and partial matches, is re-checked against
the catalogue facts.

    python -m discovery_next.eval_065 [--db PATH] [--json OUT]
"""
import argparse
import json
import sys
from pathlib import Path

from . import adaptive, eval_062, knowledge, queryplan
from .search import Index

HELMETS = {"modular", "integral", "open"}
DEMO_HELMET = "SYN Brisel BS-000001"  # a helmet of the synthetic demo catalogue


def _facts(product):
    return {key: value[0] for key, value in product["facts"].items()}


def _no_leather(product):
    facts = _facts(product)
    return (facts.get("material_coverage_complete") is True and "genuine_leather" not in (facts.get("materials") or ())
            and facts.get("genuine_leather") is not True)


def _shown(public):
    """Every product the customer can see: results and every advisor preview."""
    adv = public.get("advisor") or {}
    items = list(public["results"]) + list(adv.get("items") or [])
    for group in adv.get("groups") or ():
        items += group["items"]
    return items


def _follow(service, action, limit=24):
    return service.respond(action["query"], limit, choose=action["choose"], drop=action["drop"],
                           filters=action["filters"], owned=action["owned"])[0]


# (owner rating 0.6.4, sentence, expected status, check of every shown product, check of the answer)
CASES = (
    ("správně", "Mrznou mi prsty na motorce", "confirmed",
     lambda p: p["category"] == "gloves" and True in (_facts(p).get("insulated"), _facts(p).get("heated")), None),
    ("správně", "Vyklopna helma do 3000", "confirmed", lambda p: p["category"] == "modular", None),
    ("správně", "Chci komunikovat se čtyřmi kamarády", "confirmed",
     lambda p: p["category"] == "intercom" and (_facts(p).get("riders_max") or 0) >= 5, None),
    ("správně", "Hledám boty velikost 44 do 4000 Kč", "confirmed", lambda p: p["category"] == "boots", None),
    ("správně", "Pračka", "no_products", None, None),
    ("správně", "Nechci rukavice z pravé kůže", "confirmed", lambda p: p["category"] == "gloves" and _no_leather(p), None),
    ("částečně", "Mlží se mi plexi na helmě", "ambiguous_intent", None,
     lambda r: r["advisor"]["kind"] == "owned_problem" and r["advisor"]["tips"] and r["advisor"]["ask_model"]
     and len(r["advisor"]["actions"]) == 1 and not r["results"]),
    ("částečně", "Chci jezdit v dešti", "ambiguous_intent",
     lambda p: _facts(p).get("water_protection") in ("waterproof", "water_resistant"),
     lambda r: r["advisor"]["kind"] == "situation" and len(r["advisor"]["groups"]) >= 3
     and r["advisor"]["groups"][0]["key"] == "rainwear"),
    ("částečně", "Pánská nebo dámská bunda", "confirmed",
     lambda p: p["category"] == "jacket" and _facts(p).get("gender") in ("men", "women"),
     lambda r: r["advisor"]["kind"] == "groups" and sum(g["total"] for g in r["advisor"]["groups"]) == r["total_confirmed"]),
    ("špatně", "Chci helmu na dálnici a nosím brýle", "missing_attribute",
     lambda p: p["category"] in HELMETS and _facts(p).get("glasses_ready") is True,
     lambda r: r["advisor"]["kind"] == "partial" and r["advisor"]["items"] and not r["results"]
     and r["advisor"]["unverified"] == ["na dálnici"] and r["advisor"]["budget"]),
)


def run(db):
    index = Index.open(db)
    service = adaptive.Adaptive(index)
    products = {p["id"]: p for p in index.products}
    rows = []

    def check(label, public, expect, holds, extra, rating):
        broken = [i["id"] for i in _shown(public) if holds and not holds(products[i["id"]])]
        if expect == "no_products":
            ok = not _shown(public) and public["status"] != "confirmed"
        else:
            ok = public["status"] == expect and not broken and (extra is None or bool(extra(public)))
            if expect == "confirmed":
                ok = ok and public["total_confirmed"] > 0
        adv = public.get("advisor") or {}
        rows.append({"query": label, "owner_rating_0_6_4": rating, "expected": expect, "status": public["status"],
                     "total": public["total_confirmed"], "advisor": adv.get("kind"), "shown_checked": len(_shown(public)),
                     "violations": broken, "ok": ok})
        return public

    for rating, query, expect, holds, extra in CASES:
        check(query, service.respond(query, 24)[0], expect, holds, extra, rating)

    # Follow-ups the customer can take; each one is a button or field in both prototypes.
    fog = service.respond("Mlží se mi plexi na helmě", 24)[0]["advisor"]
    check("mlžení → vlastní helma " + DEMO_HELMET, service.respond("Mlží se mi plexi na helmě", 24, owned=DEMO_HELMET)[0],
          "ambiguous_intent", None, lambda r: r["advisor"]["owned"]["status"] == "found", "navazující krok")
    check("mlžení → nová helma", _follow(service, fog["actions"][0]), "confirmed",
          lambda p: p["category"] in HELMETS and _facts(p).get("pinlock_included") is True, None, "navazující krok")
    rain = service.respond("Chci jezdit v dešti", 24)[0]["advisor"]
    check("déšť → jen nepromokavé", _follow(service, rain["actions"][0]), "ambiguous_intent",
          lambda p: _facts(p).get("water_protection") == "waterproof", None, "navazující krok")
    check("déšť → všechny pláštěnky", _follow(service, rain["groups"][0]["action"]), "confirmed",
          lambda p: p["category"] == "rainwear", None, "navazující krok")
    gender = service.respond("Pánská nebo dámská bunda", 24)[0]["advisor"]
    for group in gender["groups"]:
        check("pohlaví → " + group["title"], _follow(service, group["action"]), "confirmed",
              lambda p, g=group["key"]: _facts(p).get("gender") == g, None, "navazující krok")
    highway = service.respond("Chci helmu na dálnici a nosím brýle", 24)[0]["advisor"]
    check("dálnice → rozpočet " + highway["budget"][0]["label"], _follow(service, highway["budget"][0]), "missing_attribute",
          lambda p: _facts(p).get("glasses_ready") is True and all(
              v["price_czk"] is not None for v in p["variants"]), lambda r: r["advisor"]["items"], "navazující krok")
    check("dálnice → souhlas zobrazit vše", _follow(service, highway["actions"][0]), "confirmed",
          lambda p: p["category"] in HELMETS and _facts(p).get("glasses_ready") is True, None, "navazující krok")
    return {"database": Path(db).name, "dataset": index.dataset, "passed": sum(r["ok"] for r in rows),
            "cases": len(rows), "violations": sum(len(r["violations"]) for r in rows), "rows": rows,
            "or_policy": or_policy(service, products)}


def or_policy(service, products):
    """The explicit OR cases of the frozen 0.6.2 sets under both semantics, side by side.

    Old (0.6.2–0.6.4, labels in eval_062 unchanged): one forced question. New (0.6.5): the
    union of exactly the named groups, no unisex, union count = sum of the groups."""
    out = []
    for _group, _lang, query, expect in eval_062.DEV062 + eval_062.TEST062:
        if _group != "or":
            continue
        plan = queryplan.parse(query, service.index.vocabulary)
        asked = next((r.value for r in plan.requirements if r.kind == "gender_choice"), ())
        if not asked:
            continue  # colour, type or single-gender cases of the same group keep their old meaning
        public = service.respond(query, 50)[0]
        groups = (public.get("advisor") or {}).get("groups") or []
        exact = all(products[r["id"]]["facts"].get("gender", [None])[0] in asked for r in public["results"])
        out.append({"query": query, "old_label": expect["s"], "old_label_met": eval_062.kind_ok(expect["s"], public, True),
                    "new_status": public["status"], "union_total": public["total_confirmed"],
                    "groups": {g["key"]: g["total"] for g in groups},
                    "new_semantics_ok": public["status"] == "confirmed" and exact
                    and sum(g["total"] for g in groups) == public["total_confirmed"]})
    return out


def main(argv=None):
    parser = argparse.ArgumentParser(description="0.6.5 owner regression (synthetic demo)")
    parser.add_argument("--db", type=Path, default=knowledge.DATA / "synthetic-demo-v3.sqlite3")
    parser.add_argument("--json", type=Path, help="write the report here (outside Git, e.g. data/discovery-next/)")
    args = parser.parse_args(argv)
    if not args.db.is_file():
        print(f"Databáze nenalezena: {args.db}.")
        return 2
    report = run(args.db)
    for r in report["rows"]:
        print(f"{'OK ' if r['ok'] else 'CHYBA'} [{r['owner_rating_0_6_4']}] {r['query']} -> {r['status']} "
              f"({r['total']}; poradce: {r['advisor'] or '–'}; zkontrolováno {r['shown_checked']})")
    print(f"{report['passed']}/{report['cases']} chování podle zadání, porušení podmínek u zobrazených: {report['violations']}")
    print("Výslovné NEBO (sady 0.6.2), stará vs. nová sémantika:")
    for r in report["or_policy"]:
        print(f"  {r['query']}: starý štítek {r['old_label']} {'splněn' if r['old_label_met'] else 'nesplněn'}; "
              f"nově {r['new_status']} {r['union_total']} = {r['groups']} -> {'OK' if r['new_semantics_ok'] else 'CHYBA'}")
    if args.json:
        args.json.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    return 0 if report["passed"] == report["cases"] and all(r["new_semantics_ok"] for r in report["or_policy"]) else 1


if __name__ == "__main__":
    sys.stdout.reconfigure(errors="replace")
    raise SystemExit(main())
