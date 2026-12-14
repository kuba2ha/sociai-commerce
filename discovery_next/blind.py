"""Blind side-by-side judgment by a real motorcycle-gear seller.

The seller sees, for each query, two anonymous answers "A" and "B" (two versions,
order shuffled per query) and grades every shown product 0–3 and every question
as fitting or not. Which version is A is kept in a separate key file that the
seller never receives. Nothing here is a judgment by the developer.

    # answers of this tree, and of a baseline tree (run the same command there)
    python -m discovery_next.blind dump --db DB --out data/discovery-next/blind/v060.json [--queries FILE]
    # the seller's sheet and the hidden key
    python -m discovery_next.blind prepare --a v054.json --b v060.json --out data/discovery-next/blind/
    # after the seller filled grade / question_ok columns
    python -m discovery_next.blind score --sheet .../blind-sheet.csv --key .../blind-key.json

Grades: 3 exactly what I would sell for this query, 2 good, 1 weak, 0 wrong or unsafe.
question_ok: ano = a fair question for this query, ne = it should have shown products or asked differently.
Queries default to the frozen holdout; a seller's own list (one query per line) is better.
"""
import argparse
import csv
import json
import math
import random
import sys
from pathlib import Path

TOP = 10
COLUMNS = ("query_id", "query", "answer", "position", "kind", "shown", "facts", "price", "grade", "question_ok",
           "comment")


def dump(db, queries, out):
    from . import VERSION, adaptive, search
    service = adaptive.Adaptive(search.Index.open(db))
    rows = []
    for number, query in enumerate(queries, 1):
        public = service.respond(query, TOP)[0]
        rows.append({"query_id": f"Q{number:03d}", "query": query, "status": public["status"],
                     "question": public.get("question", ""), "message": public.get("message", ""),
                     "products": [{"id": r["id"], "name": r["name"],
                                   "facts": "; ".join(f"{f['label']}: {f['value']}" for f in r.get("facts", [])),
                                   "price": (r.get("variant") or {}).get("price_czk")} for r in public["results"]]})
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    Path(out).write_text(json.dumps({"version": VERSION, "db": str(db), "answers": rows}, ensure_ascii=False,
                                    indent=1), encoding="utf-8")
    return len(rows)


def prepare(a, b, out, seed=6060):
    first, second = (json.loads(Path(p).read_text(encoding="utf-8")) for p in (a, b))
    pairs = list(zip(first["answers"], second["answers"]))
    if any(x["query"] != y["query"] for x, y in pairs) or len(first["answers"]) != len(second["answers"]):
        raise ValueError("both dumps must answer the same queries in the same order")
    rng = random.Random(seed)
    key, rows = {}, []
    for x, y in pairs:
        swapped = rng.random() < 0.5
        shown = {"A": y if swapped else x, "B": x if swapped else y}
        key[x["query_id"]] = {"A": second["version"] if swapped else first["version"],
                              "B": first["version"] if swapped else second["version"]}
        for label in ("A", "B"):
            answer = shown[label]
            if not answer["products"]:
                rows.append({"query_id": x["query_id"], "query": x["query"], "answer": label, "position": 0,
                             "kind": "question", "shown": answer["question"] or answer["message"]})
            for position, product in enumerate(answer["products"], 1):
                rows.append({"query_id": x["query_id"], "query": x["query"], "answer": label, "position": position,
                             "kind": "product", "shown": product["name"], "facts": product["facts"],
                             "price": "" if product["price"] is None else product["price"]})
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    sheet = out / "blind-sheet.csv"
    if sheet.exists():
        raise FileExistsError(f"{sheet} exists; a filled sheet is never overwritten")
    with open(sheet, "w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, COLUMNS, delimiter=";")
        writer.writeheader()
        writer.writerows(rows)
    (out / "blind-key.json").write_text(json.dumps(key, indent=1), encoding="utf-8")
    return sheet


def score(sheet, key):
    key = json.loads(Path(key).read_text(encoding="utf-8"))
    per = {}
    with open(sheet, encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle, delimiter=";"):
            version = key[row["query_id"]][row["answer"]]
            entry = per.setdefault(version, {"grades": {}, "questions": [0, 0], "ungraded": 0})
            if row["kind"] == "question":
                answer = row["question_ok"].strip().lower()
                if answer in ("ano", "ne"):
                    entry["questions"][0] += answer == "ano"
                    entry["questions"][1] += 1
                else:
                    entry["ungraded"] += 1
                continue
            if row["grade"].strip() not in ("0", "1", "2", "3"):
                entry["ungraded"] += 1
                continue
            entry["grades"].setdefault(row["query_id"], []).append((int(row["position"]), int(row["grade"])))
    out = {}
    for version, entry in per.items():
        ndcgs, precisions, wrong = [], [], 0
        for grades in entry["grades"].values():
            ordered = [g for _p, g in sorted(grades)]
            dcg = sum((2 ** g - 1) / math.log2(i + 2) for i, g in enumerate(ordered[:TOP]))
            ideal = sum((2 ** g - 1) / math.log2(i + 2) for i, g in enumerate(sorted(ordered, reverse=True)[:TOP]))
            ndcgs.append(dcg / ideal if ideal else 0.0)
            precisions.append(sum(g >= 2 for g in ordered[:5]) / min(5, len(ordered)))
            wrong += sum(g == 0 for g in ordered)
        good, total = entry["questions"]
        out[version] = {"queries_with_products": len(ndcgs),
                        "ndcg_at_10_seller": round(sum(ndcgs) / len(ndcgs), 3) if ndcgs else None,
                        "p_at_5_seller (grade>=2)": round(sum(precisions) / len(precisions), 3) if precisions else None,
                        "products_graded_wrong_or_unsafe": wrong,
                        "questions_fair": f"{good}/{total}", "ungraded_rows": entry["ungraded"]}
    return out


def main(argv=None):
    parser = argparse.ArgumentParser(description="Blind seller judgment of two versions")
    sub = parser.add_subparsers(dest="command", required=True)
    d = sub.add_parser("dump")
    d.add_argument("--db", type=Path, required=True)
    d.add_argument("--out", type=Path, required=True)
    d.add_argument("--queries", type=Path, help="one query per line (UTF-8); default: frozen holdout")
    p = sub.add_parser("prepare")
    p.add_argument("--a", type=Path, required=True)
    p.add_argument("--b", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    s = sub.add_parser("score")
    s.add_argument("--sheet", type=Path, required=True)
    s.add_argument("--key", type=Path, required=True)
    args = parser.parse_args(argv)
    if args.command == "dump":
        if args.queries:
            queries = [line.strip() for line in args.queries.read_text(encoding="utf-8-sig").splitlines() if line.strip()]
        else:
            from . import eval_holdout
            queries = [q for _g, _l, q, _e in eval_holdout.HOLDOUT]
        print(dump(args.db, queries, args.out), "odpovědí")
    elif args.command == "prepare":
        print(prepare(args.a, args.b, args.out))
    else:
        print(json.dumps(score(args.sheet, args.key), ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(errors="replace")
    raise SystemExit(main())
