"""0.6.3 customer-intent evaluation: purchase need vs. problem with an owned product.

INTENT063 was written by the developer AFTER the intent rule existed but BEFORE it was run;
it is frozen (SHA-256 via `hash`) and run once per engine. It is not a blind set and not an
independent seller judgment. TEST062 stays a regression set only. Scoring is eval_062's.

    python -m discovery_next.eval_063 run|hash [--engine rules] [--db PATH] [--json OUT] [--failures]
"""
import argparse
import json
import sys
from pathlib import Path

from . import eval_062
from .eval_062 import H

G, ASK = ("gloves",), "ask"

INTENT063 = (
    # --- a problem with an owned product: ask, show nothing --------------------------------
    ("complaint", "cs", "plexi se mi pořád mlží", {"s": ASK}),
    ("complaint", "cs", "mlží se mi helma při jízdě na semaforech", {"s": ASK}),
    ("complaint", "cs", "moje helma se zamlžuje, když prší", {"s": ASK}),
    ("complaint", "cs", "zamlžuje se mi štít a nevidím", {"s": ASK}),
    ("complaint", "cs", "mám helmu, která se mlží", {"s": ASK}),
    ("complaint", "cs", "plexi na staré helmě se mi rosí", {"s": ASK}),
    ("complaint", "cs", "zamlžuje se mi plexi, mám budget do 5000", {"s": ASK}),
    ("complaint", "cs", "mlží se mi plexi na helmě do 6000 bez černé", {"s": ASK, "q": ("helm",)}),
    ("complaint", "cs", "promokají mi rukavice", {"s": ASK, "q": ("rukav",)}),
    ("complaint", "cs", "moje rukavice propouštějí vodu", {"s": ASK}),
    ("complaint", "cs", "tlačí mi brýle v helmě", {"s": ASK, "q": ("helm",)}),
    ("complaint", "cs", "brýle mě tlačí pod helmou", {"s": ASK}),
    ("complaint", "sk", "zahmlieva sa mi plexi na prilbe", {"s": ASK}),
    ("complaint", "sk", "moja prilba sa zahmlieva", {"s": ASK}),
    ("complaint", "sk", "rosí sa mi hledí", {"s": ASK}),
    ("complaint", "sk", "premokajú mi rukavice", {"s": ASK}),
    ("complaint", "sk", "tlačia ma okuliare v prilbe", {"s": ASK}),
    # --- an explicit need or purchase: confirm verified products ---------------------------
    ("purchase", "cs", "hledám helmu, ve které se plexi nemlží", {"s": "confirm", "c": H, "anti_fog": True}),
    ("purchase", "cs", "chci novou helmu proti mlžení do 8000", {"s": "confirm", "c": H, "anti_fog": True, "max": 8000}),
    ("purchase", "cs", "koupit helmu, která se nemlží, bílá", {"s": "confirm", "c": H, "anti_fog": True, "color": "white"}),
    ("purchase", "cs", "potřebuju helmu aby se mi nemlžilo plexi", {"s": "confirm", "c": H, "anti_fog": True}),
    ("purchase", "cs", "výklopná helma co se nemlží", {"s": "confirm", "c": ("modular",), "anti_fog": True}),
    ("purchase", "cs", "integrální helma proti mlžení bez černé", {"s": "confirm", "c": ("integral",), "anti_fog": True}),
    ("purchase", "cs", "plexi se mi mlží, chci novou helmu s Pinlockem", {"s": "confirm", "c": H}),
    ("purchase", "cs", "mám starou helmu a mlží se mi, chci jinou do 7000", {"s": "confirm", "c": H, "max": 7000}),
    ("purchase", "cs", "nepromokavé rukavice do 3000", {"s": "confirm", "c": G, "waterproof": True, "max": 3000}),
    ("purchase", "cs", "helma pro nositele brýlí", {"s": "confirm", "c": H}),
    ("purchase", "sk", "hľadám prilbu, ktorá sa nezahmlieva", {"s": "confirm", "c": H, "anti_fog": True}),
    ("purchase", "sk", "chcem novú prilbu proti zahmlievaniu", {"s": "confirm", "c": H, "anti_fog": True}),
    ("purchase", "sk", "zahmlieva sa mi prilba, chcem inú", {"s": "confirm", "c": H}),
    ("purchase", "sk", "nepremokavé rukavice do 3000", {"s": "confirm", "c": G, "waterproof": True, "max": 3000}),
    # --- a bare need without ownership is still a need -------------------------------------
    ("bare_need", "cs", "mrznou mi prsty na motorce", {"s": "confirm", "c": G, "warm": True}),
    ("bare_need", "cs", "v zimě mi je zima na ruce", {"s": "confirm", "c": G, "warm": True}),
    ("bare_need", "cs", "mokré ruce v dešti, co s tím", {"s": "ask"}),
    ("bare_need", "cs", "rukavice do deště", {"s": "confirm", "c": G, "waterproof": True}),
    ("bare_need", "sk", "v zime mi mrznú prsty", {"s": "confirm", "c": G, "warm": True}),
    # --- ambiguity, negation and compounds -------------------------------------------------
    ("ambiguous", "cs", "mlží se mi", {"s": ASK}),
    ("ambiguous", "cs", "zamlžuje se", {"s": "ask_or_confirm", "c": H}),
    ("ambiguous", "cs", "něco proti mlžení", {"s": "ask_or_confirm", "c": H}),
    ("ambiguous", "sk", "nieco proti zahmlievaniu", {"s": "ask_or_confirm", "c": H}),
    ("ambiguous", "cs", "pinlock", {"s": "confirm", "c": H}),
    ("negation", "cs", "helma co se nemlží, ne výklopná", {"s": "confirm", "c": ("integral", "open"), "anti_fog": True}),
    ("negation", "cs", "ne integrální, ale s ochranou proti mlžení", {"s": "confirm", "c": ("modular", "open"), "anti_fog": True}),
    ("negation", "cs", "helma bez pinlocku, co se mlží", {"s": "refuse"}),
    ("compound", "cs", "bílá integrální helma proti mlžení do 6000", {"s": "confirm", "c": ("integral",), "anti_fog": True,
                                                                  "color": "white", "max": 6000}),
    ("compound", "cs", "mlží se mi plexi a chci i interkom", {"s": "ask_or_confirm", "c": H + ("intercom",)}),
    ("compound", "cs", "pánská bunda a helma proti mlžení", {"s": "ask_or_confirm", "c": H + ("jacket",)}),
    # --- fitment and exact codes must not be touched by the intent rule --------------------
    ("code", "cs", "plexi se mi mlží, kód XYZ-99999", {"s": "refuse"}),
    ("code", "cs", "pinlock pro Yamaha MT-07", {"s": "refuse"}),
    ("code", "cs", "zamlžuje se mi plexi na helmě Shoei NXR2", {"s": ASK}),
)


def digest():
    return eval_062.digest(INTENT063)


def main(argv=None):
    from . import knowledge
    parser = argparse.ArgumentParser(description="Discovery Next 0.6.3 intent evaluation")
    parser.add_argument("action", choices=("run", "hash"))
    parser.add_argument("--db", type=Path, default=knowledge.DATA / f"synthetic-demo-v{knowledge.SCHEMA_VERSION}.sqlite3")
    parser.add_argument("--engine", default="rules")
    parser.add_argument("--json", type=Path)
    parser.add_argument("--failures", action="store_true")
    args = parser.parse_args(argv)
    if args.action == "hash":
        print(json.dumps({"intent063": digest(), "cases": len(INTENT063)}, indent=1))
        return 0
    rows = eval_062.evaluate(eval_062.engines(args.engine, args.db), eval_062.truth_class()(args.db), INTENT063)
    summary = eval_062.summarize(rows) | {"engine": args.engine, "cases_sha256": digest()}
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    if args.failures:
        for r in rows:
            if not r["kind_ok"] or r["violations"] or r["false_confirmation"] or r["question_ok"] is False:
                print(f"- [{r['group']}/{r['lang']}] {r['query']!r} expect={r['expect']} got={r['status']} "
                      f"shown={r['shown']} viol={r['violating_ids'][:3]} qok={r['question_ok']} q={r['question']!r}")
    if args.json:
        args.json.write_text(json.dumps({"summary": summary, "rows": rows}, ensure_ascii=False, indent=1), encoding="utf-8")
    return 1 if summary["hard_violations"] or summary["unverified_fitment_shown"] else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(errors="replace")
    raise SystemExit(main())
