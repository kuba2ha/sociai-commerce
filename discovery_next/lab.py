"""Candidate retrieval lab: lexical, dense and hybrid. Separate from eligibility.

Confirmed matches come only from Index.search (typed QueryPlan and strict
verifier). Retrieval produces diagnostic candidates, which are never confirmed
matches and never merged into them.

Usage: python -m discovery_next.lab --db FILE --mode hybrid --query "..."
"""
import argparse
import json
import os
import sys
from pathlib import Path

import hybrid_lab
from . import knowledge, queryplan, ranking, semantic
from .search import Index, verify

MODES = ("lexical", "dense", "hybrid")
DEPTH = 50
MAX_DEPTH = 100
# Bigger dense indexing needs the owner's approval of the time and memory cost.
MAX_DENSE_PRODUCTS = 2000
NOTICE = "Diagnostičtí kandidáti nejsou potvrzené shody ani doporučení."


class Lab:
    """Retrieval over one Index. Without a dense backend only lexical mode works."""

    def __init__(self, index, dense=None, embed=None):
        self.index, self.dense, self.embed = index, dense, embed
        self.products = {p["id"]: p for p in index.products}

    def exact(self, plan):
        """Products holding every identifier of the query."""
        found = []
        for i in sorted(set.intersection(*(set(self.index.by_identifier.get(code, ()))
                                           for code in plan.identifiers))):
            found.append(self.index.products[i]["id"])
        return found

    def lexical(self, plan, depth):
        if getattr(self.dense, "name", "") == "typesense":
            # Typesense does its own matching, so it gets whole normalised words.
            return self.dense.keyword(ranking.search_words(plan), depth)
        return self.index.lexical.top(ranking.query_tokens(plan), depth)

    def retrieve(self, query, mode, depth=DEPTH):
        """(ranked product ids, route). An identifier query never reaches the model."""
        if mode not in MODES:
            raise ValueError("unknown mode")
        if type(depth) is not int or not 1 <= depth <= MAX_DEPTH:
            raise ValueError(f"depth must be 1–{MAX_DEPTH}")
        plan = queryplan.parse(query, self.index.vocabulary)
        if plan.identifiers:
            # Unknown code: nothing. Semantic neighbours must not replace it.
            return self.exact(plan)[:depth], "exact_identifier"
        if mode == "lexical":
            return self.lexical(plan, depth), mode
        if self.dense is None:
            raise semantic.Unavailable("Sémantický režim nemá index ani model.")
        nearest = self.dense.search(semantic.query_vector(query, self.embed), depth)
        if mode == "dense":
            return nearest, mode
        return ranking.fuse([self.lexical(plan, depth), nearest], depth), mode

    def search(self, query, mode="lexical", limit=10, depth=DEPTH):
        confirmed = self.index.search(query, limit)
        plan = queryplan.parse(query, self.index.vocabulary)
        ids, route = self.retrieve(query, mode, depth)
        part_query = bool(plan.categories) and set(plan.categories) <= knowledge.PART_CATEGORIES
        candidates = []
        for rank, pid in enumerate(ids, 1):
            product = self.products[pid]
            part = product["category"] in knowledge.PART_CATEGORIES
            # No part is offered for a vehicle or a bare part type.
            if part and (plan.vehicle or (part_query and not plan.identifiers)):
                continue
            # Without a recognised anchor there is nothing to verify against.
            status, checks, variant = verify(product, plan) if plan.anchored() else ("not_assessed", [], None)
            candidates.append({"id": pid, "name": product["name"], "category": product["category"],
                               "retrieval_rank": rank, "eligibility": status, "checks": checks,
                               "variant": variant,
                               "warning": "Kompatibilita s vozidlem není ověřena." if part else ""})
            if len(candidates) == limit:
                break
        return {"mode": mode, "route": route, "dataset": self.index.dataset, "plan": plan.to_dict(),
                "confirmed": confirmed["results"], "message": confirmed["message"],
                "notices": confirmed["notices"], "diagnostic_notice": NOTICE,
                "diagnostic_candidates": candidates}


def open_lab(path, modes, backend="exact", typesense_url=None, approved_large=False,
             cache=semantic.CACHE):
    """(lab, stats). Model experiments run on synthetic data only."""
    index = Index.open(path)
    if set(modes) <= {"lexical"} and backend == "exact":
        return Lab(index), None
    if index.dataset != knowledge.SYNTHETIC:
        raise ValueError("Modelové experimenty jsou povolené jen na syntetických datech.")
    if len(index.products) > MAX_DENSE_PRODUCTS and not approved_large:
        raise ValueError(f"Víc než {MAX_DENSE_PRODUCTS} produktů: sémantické indexování vyžaduje souhlas "
                         "vlastníka (--approved-large).")
    info = semantic.model_info()
    vectors, stats = semantic.document_vectors(index.products, info, cache)
    if backend == "typesense":
        dense = semantic.Typesense(index.products, vectors, os.environ.get("SOCIAI_TYPESENSE_KEY"),
                                   typesense_url)
        stats["typesense_import_seconds"] = dense.build_seconds
    else:
        dense = semantic.ExactDense(vectors)
    stats["model_size_bytes"] = info["size_bytes"]
    return Lab(index, dense), stats


def add_arguments(parser):
    parser.add_argument("--db", type=Path, default=knowledge.default_db("synthetic"))
    parser.add_argument("--backend", choices=("exact", "typesense"), default="exact")
    parser.add_argument("--typesense-url", default=hybrid_lab.TS)
    parser.add_argument("--approved-large", action="store_true",
                        help="owner approved dense indexing of a large catalogue")


def main(argv=None):
    parser = argparse.ArgumentParser(description="Discovery Next retrieval lab (diagnostic)")
    add_arguments(parser)
    parser.add_argument("--mode", choices=MODES, default="lexical")
    parser.add_argument("--query", required=True, help="invented test query; no personal data")
    parser.add_argument("--limit", type=int, default=10)
    args = parser.parse_args(argv)
    if not args.db.is_file():
        print(f"Databáze nenalezena: {args.db}. Nejdřív spusťte generátor a import (DISCOVERY_NEXT.md).")
        return 2
    try:
        lab, _stats = open_lab(args.db, (args.mode,), args.backend, args.typesense_url, args.approved_large)
        try:
            print(json.dumps(lab.search(args.query, args.mode, args.limit), ensure_ascii=False, indent=2))
        finally:
            if lab.dense:
                lab.dense.close()
    except (semantic.Unavailable, ValueError) as error:
        print(error)
        return 2
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(errors="replace")  # redirected Windows output is not UTF-8
    raise SystemExit(main())
