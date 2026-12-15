"""0.6.4 recommendation: one pick and at most two alternatives, chosen from verified facts only.

Every candidate already passed the strict verifier, so every one meets every stated
condition. A pick is made only when a verified fact separates it from the others
(stock of the very variant that matched). Without such a fact the answer stays
neutral: "Doporučené shody" in the stable search order, no invented benefit.

Reasons are short Czech phrases built from the checks that held and the catalogue
facts behind them. Nothing here reads free text, guesses a property or relaxes a
condition. Complementary products come only from an explicit relation list and are
never offered for vehicle parts, because fitment is never assumed.
"""
import json
from pathlib import Path

from . import labels

RANKING_VERSION = "rules-0.6.4"
MAX_ALTERNATIVES = 2
MAX_REASONS = 3
MAX_COMPLEMENTS = 3
# Relation kinds a catalogue may state; "fits" (vehicle compatibility) is deliberately absent.
RELATION_KINDS = {"set": "tvoří komplet podle katalogu", "accessory": "příslušenství podle katalogu"}
SAFETY_CATEGORIES = frozenset(("brake_pads", "chain_kit", "oil_filter", "air_filter", "battery", "tyre"))


def in_stock(variant):
    """True / False / None (unknown) for the variant that matched, never for another size."""
    qty = variant.get("stock_qty")
    if qty is not None:
        return qty > 0
    return {"in_stock": True, "out_of_stock": False}.get(variant.get("availability"))


def _fact(item, label):
    return next((f["value"] for f in item.get("facts", ()) if f["label"] == label), None)


def reasons(item, plan, brands=None):
    """Plain phrases, most specific first: what was asked and verified for this item."""
    met = {c["requirement"]: c.get("source") for c in item.get("checks", ()) if c["status"] == "satisfied"}
    variant = item.get("variant") or {}
    out = []
    for r in plan.requirements:
        key = r.label()
        if key not in met or r.kind in ("unread", "negation", "relation", "currency", "riders_unknown", "usage"):
            continue
        source = met[key]
        if r.kind == "warmth":
            out.append({"heated": "vyhřívané", "insulated": "zateplené"}.get(source, labels.requirement(r, brands)))
        elif r.kind == "riders_min" and _fact(item, "Spojení jezdců"):
            out.append("spojí " + _fact(item, "Spojení jezdců") + " jezdců")
        elif r.kind in ("price_max", "price_min") and variant.get("price_czk") is not None:
            out.append("v rozpočtu " + labels.requirement(r, brands))
        elif r.kind == "size" and variant.get("size"):
            stock = in_stock(variant)
            out.append(f"velikost {variant['size']}" + (" skladem" if stock else " – není skladem" if stock is False else ""))
        elif r.kind == "material" and r.negated and source == "materials":
            out.append("bez " + {"genuine_leather": "pravé kůže"}.get(r.value, labels.MATERIAL.get(r.value, r.value))
                       + " (úplný výčet materiálů)")
        elif r.kind == "water" and _fact(item, "Ochrana proti vodě"):
            out.append(_fact(item, "Ochrana proti vodě"))
        else:
            out.append(labels.requirement(r, brands))
    return list(dict.fromkeys(out))


def _sized(plan):
    return any(r.kind == "size" for r in plan.requirements)


def available(item, plan):
    """Stock of the one variant the verifier matched, the same one whose price and size are shown.

    Other variants are never consulted: they may break a stated condition (budget, size)."""
    return in_stock(item.get("variant") or {})


def _stock_phrase(item, plan):
    variant = item.get("variant") or {}
    qty = variant.get("stock_qty")
    text = f"skladem {qty} ks" if qty else "skladem"
    return text + (f" ve velikosti {variant['size']}" if variant.get("size") and not _sized(plan) else "")


def build(items, plan, total, brands=None, relations=None, catalogue=None):
    """The recommendation block of one confirmed first page in relevance order, or None.

    items: public result items in the search order. catalogue: id -> public item maker for
    complements (only called for ids named by a relation)."""
    if not items or plan.sort != "relevance":
        return None
    explained = {i["id"]: reasons(i, plan, brands) for i in items}
    if plan.identifiers:
        first = items[0]
        return {"mode": "exact", "heading": "Přesná shoda podle kódu", "primary": first["id"], "alternatives": [],
                "labels": {}, "reasons": {first["id"]: [("kód " + first["sku"]) if first.get("sku") else "shoda podle kódu"]
                            + explained[first["id"]][:MAX_REASONS - 1]},
                "summary": "Našli jsme přesně výrobek s tímto kódem.", "basis": ["kód výrobku"],
                "complements": [], "ranking": RANKING_VERSION}
    stock = [available(i, plan) for i in items]
    # A pick needs a verified difference: the matched variant in stock while some other is not.
    pick = True in stock and any(s is not True for s in stock)
    primary = items[stock.index(True)] if pick else items[0]
    chosen, tags = [primary["id"]], {}
    alternatives = []
    price = (primary.get("variant") or {}).get("price_czk")
    cheaper = [i for i in items if i["id"] not in chosen and price is not None
               and (i.get("variant") or {}).get("price_czk") is not None and i["variant"]["price_czk"] < price]
    if pick and cheaper:
        # An in-stock cheaper item first; the price difference is stated either way.
        low = min(cheaper, key=lambda i: (available(i, plan) is not True, i["variant"]["price_czk"], items.index(i)))
        alternatives.append(low["id"])
        tags[low["id"]] = "Levnější o " + labels.money(price - low["variant"]["price_czk"])
    for item in items:
        if len(alternatives) >= MAX_ALTERNATIVES:
            break
        if item["id"] not in chosen + alternatives:
            alternatives.append(item["id"])
            tags.setdefault(item["id"], "")
    by_id = {i["id"]: i for i in items}
    out_reasons = {}
    for pid in chosen + alternatives:
        extra = [_stock_phrase(by_id[pid], plan)] if available(by_id[pid], plan) and not any(
            "skladem" in r for r in explained[pid]) else []
        out_reasons[pid] = (explained[pid] + extra)[:MAX_REASONS] if pid == primary["id"] else \
            (explained[pid] + extra)[:2]
    asked = [labels.requirement(r, brands) for r in plan.requirements
             if r.kind not in ("unread", "negation", "relation", "currency", "riders_unknown", "usage")]
    count = f"{total} " + ("ověřená shoda" if total == 1 else "ověřené shody" if 2 <= total <= 4 else "ověřených shod")
    if pick:
        summary = f"{count}. Doporučujeme ten, který splňuje vše a je skladem" + (" ve vaší velikosti." if _sized(plan) else
                                                                                  " v ověřené variantě.")
        basis = ["všechny vaše podmínky ověřeny", "skladem v ověřené variantě (stejná cena a velikost)"]
    elif total == 1:
        summary = "Jediný výrobek splňuje všechny podmínky."
        basis = ["všechny vaše podmínky ověřeny"]
    else:
        summary = f"{count}. Katalog mezi nimi neuvádí rozdíl, podle kterého bychom jednu zvýhodnili."
        basis = ["všechny vaše podmínky ověřeny", "pořadí podle shody s dotazem"]
    return {"mode": "pick" if pick else "neutral",
            "heading": "Doporučujeme" if pick else "Doporučené shody",
            "primary": primary["id"], "alternatives": alternatives, "labels": tags, "reasons": out_reasons,
            "summary": summary, "asked": asked, "basis": basis,
            "complements": complements(primary, plan, relations, catalogue),
            "ranking": RANKING_VERSION}


def complements(primary, plan, relations, catalogue):
    """Products a relation list names for the pick: another type, never a part, never a fitment claim."""
    if not relations or catalogue is None or plan.vehicle or primary["category"] in SAFETY_CATEGORIES:
        return []
    out = []
    for related, kind in relations.get(primary["id"], ()):
        item = catalogue(related)
        if item is None or item["category"] in plan.categories or item["category"] in SAFETY_CATEGORIES:
            continue  # Never a substitute for the required item, never a part.
        out.append(item | {"relation": RELATION_KINDS[kind]})
        if len(out) == MAX_COMPLEMENTS:
            break
    return out


def load_relations(path, known_ids):
    """{product id: [(related id, kind)]} from an explicit JSON list; raises ValueError on any doubt.

    Format: {"source": "...", "relations": [{"product": id, "related": id, "kind": "set"|"accessory"}]}"""
    data = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    if not isinstance(data, dict) or set(data) - {"source", "relations"} or not isinstance(data.get("relations"), list):
        raise ValueError("relace: očekávám {source, relations: [...]}")
    if not isinstance(data.get("source"), str) or not data["source"].strip():
        raise ValueError("relace: chybí zdroj (source)")
    out = {}
    for row in data["relations"][:20000]:
        if not isinstance(row, dict) or set(row) != {"product", "related", "kind"}:
            raise ValueError("relace: každý řádek má product, related, kind")
        if row["kind"] not in RELATION_KINDS:
            raise ValueError(f"relace: neznámý druh {row['kind']!r}")
        if row["product"] not in known_ids or row["related"] not in known_ids or row["product"] == row["related"]:
            raise ValueError("relace: neznámý nebo stejný výrobek")
        pairs = out.setdefault(row["product"], [])
        if (row["related"], row["kind"]) not in pairs:
            pairs.append((row["related"], row["kind"]))
    return out


def demo_relations(products):
    """Synthetic demo only: jacket and trousers of the same brand and colour declared as a set.

    A real shop supplies its own relations; nothing here is inferred for real catalogues."""
    def color(p):
        fact = p["facts"].get("color")
        return fact[0] if fact else None
    pants = {}
    for p in products:
        if p["category"] == "pants" and color(p):
            pants.setdefault((p["brand"], color(p)), []).append(p["id"])
    rows = []
    for p in products:
        if p["category"] == "jacket" and color(p):
            for related in sorted(pants.get((p["brand"], color(p)), []))[:2]:
                rows += [{"product": p["id"], "related": related, "kind": "set"},
                         {"product": related, "related": p["id"], "kind": "set"}]
    return {"source": "SMYŠLENÉ demo vazby (bunda a kalhoty stejné značky a barvy), ne údaje obchodu",
            "relations": rows}


def main(argv=None):
    import argparse
    import sys
    from . import DATA
    from .search import Index
    parser = argparse.ArgumentParser(description="0.6.4: smyšlené vazby výrobků pro ukázku doplňků")
    parser.add_argument("--db", type=Path, default=DATA / "synthetic-demo-v3.sqlite3")
    parser.add_argument("--out", type=Path, default=DATA / "relations-demo.json")
    args = parser.parse_args(argv)
    index = Index.open(args.db)
    if index.dataset != "synthetic":
        print("Jen pro smyšlená data.")
        return 2
    data = demo_relations(index.products)
    args.out.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{len(data['relations'])} vazeb uloženo do {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
