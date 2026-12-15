"""Lexical autocomplete. No model, no rewriting.

A completion only finishes the word being typed; everything before it stays
exactly as written, so no condition can disappear. Product matches are offered
only when every typed word belongs to the product's own name or code.
"""
import re

import discovery as d
from . import labels, queryplan, textnorm

# Phrases the rules or need slots understand. Shown with a count only when one is verified.
TERMS = (
    "rukavice", "bunda", "kalhoty", "boty", "helma", "výklopná helma", "integrální helma", "otevřená helma",
    "funkční prádlo", "pláštěnka", "interkom", "brašna", "kufr",
    "nepromokavé rukavice", "nepromokavá bunda", "nepromokavé kalhoty", "nepromokavé boty",
    "zateplené rukavice", "vyhřívané rukavice", "prodyšné", "nepromokavé", "zateplené", "skladem",
    "černá", "bílá", "modrá", "šedá", "červená", "textilní", "kožené", "dámské", "pánské", "dětské",
    "s Pinlockem", "se sluneční clonou",
    "mrznou mi prsty", "mrznou mi ruce", "zebou mě ruce", "potím se",
    "povídat si se spolujezdcem", "interkom pro 2 jezdce", "interkom pro 4 jezdce", "helma proti mlžení",
    "letní bunda", "zimní rukavice", "zimní boty", "kufry na motorku", "nepromokavé kalhoty do deště",
)
MAX_COUNTED = 5000  # Counting runs a search per candidate; a large catalogue needs an index instead.
MAX_TEXT = 100


def _norm(text):
    return textnorm.norm(text)


class Completer:
    def __init__(self, service):
        self.service, self.index = service, service.index
        brands = sorted(set(service.brand_names.values()))
        self.terms = [(_norm(term), term) for term in (*TERMS, *brands)]
        self.products = [(set(re.findall(r"[a-z0-9]+", _norm(p["name"] + " " + p["brand"] + " " + p["model"]))),
                          {queryplan.compact(c) for c in (p["sku"], p["model"], p["id"], p["ean"]) if c}, p)
                         for p in self.index.products]

    def suggest(self, text, limit=6):
        if not isinstance(text, str) or len(text) > MAX_TEXT:
            raise ValueError("Text našeptávače je příliš dlouhý.")
        text = text.lstrip()
        if len(text.strip()) < 2:
            return {"completions": [], "products": []}
        return {"completions": self.completions(text, limit), "products": self.matches(text)}

    def completions(self, text, limit):
        words = list(re.finditer(r"\S+", text))
        if not words or text[-1].isspace():
            return []
        found, seen = [], {_norm(text)}
        # Longest tail first: "mrznou mi prs" should complete the whole phrase.
        for size in (3, 2, 1):
            if len(words) < size:
                continue
            start = words[-size].start()
            head, partial = text[:start], _norm(text[start:])
            if len(partial) < 3 or partial in queryplan.UNRESOLVED_NEGATION:
                continue
            for key, term in self.terms:
                if key.startswith(partial) and key != partial and _norm(head + term) not in seen:
                    seen.add(_norm(head + term))
                    found.append(head + term)
        out = []
        for query in found:
            item = {"text": query, "count": None}
            if len(self.index.products) <= MAX_COUNTED:
                public, _internal = self.service.respond(query, 1, rank=False, advise=False)
                if public["status"] != "confirmed":
                    continue  # Do not lead the customer into a dead end.
                item["count"] = public["total_confirmed"]
            out.append(item)
            if len(out) == limit:
                break
        return out

    def matches(self, text, limit=4):
        typed = re.findall(r"[a-z0-9]+", _norm(text))
        code = queryplan.compact(text)
        if sum(map(len, typed)) < 3:
            return []
        out = []
        for words, codes, product in self.products:
            named = all(w in words or (len(w) >= 3 and any(x.startswith(w) for x in words)) for w in typed)
            if not (named or (len(code) >= 6 and code in codes)):
                continue
            variants = [v["price_czk"] for v in product["variants"] if v["price_czk"] is not None]
            out.append({"id": product["id"], "sku": product["sku"] or product["id"], "name": product["name"],
                        "brand": product["brand"], "category": labels.categories((product["category"],)),
                        "category_key": product["category"], "price_from": min(variants, default=None)})
            if len(out) == limit:
                break
        return out
