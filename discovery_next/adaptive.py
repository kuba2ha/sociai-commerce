"""Adaptive routing: cheapest safe reading first, local embeddings only when needed.

Confirmed results always come from a typed plan and the strict verifier. The
embedding model may order already verified products, propose a product type as a
question, or recognise a query outside the assortment. It never removes an unread
word, fills an attribute or substitutes an identifier.

A suggestion is never a rewritten query. The customer's follow-up sends the
original query again plus their explicit answer: the chosen product type, and
the exact conditions they agreed to drop. Everything else stays enforced.

respond() returns (public, internal). Only `public` is meant for a customer.
"""
import json
import math
import re
import threading
import time
from collections import OrderedDict
from dataclasses import replace
from pathlib import Path

import discovery as d
import hybrid_lab
import requirement_guard
from . import VERSION, knowledge, labels, needs, queryplan, semantic

SCHEMA = "adaptive-1"
CALIBRATION = Path(__file__).with_name("calibration.json")
CALIBRATION_KEYS = ("model", "model_digest", "doc_version", "corpus_digest")
BUDGET_SECONDS = 2.0
CACHE_SIZE = 256
MAX_PRODUCTS = 2000
HELMET_FAMILY = ("modular", "integral", "open")
# family -> (label in the question, words that ask the rules for it)
LABELS = {
    "helmet": ("helmu", "helma"), "modular": ("výklopnou helmu", "výklopná helma"),
    "integral": ("integrální helmu", "integrální helma"), "jacket": ("bundu", "bunda"),
    "pants": ("kalhoty", "kalhoty"), "gloves": ("rukavice", "rukavice"), "boots": ("boty", "boty"),
    "base_layer": ("funkční prádlo", "funkční prádlo"), "rainwear": ("pláštěnku", "pláštěnka"),
    "intercom": ("interkom", "interkom"), "luggage": ("brašnu nebo kufr", "brašna"),
    "brake_pads": ("brzdové destičky", "brzdové destičky"), "chain_kit": ("řetězovou sadu", "řetězová sada"),
    "oil_filter": ("olejový filtr", "olejový filtr"), "battery": ("baterii", "baterie"),
}
# Structured requirements already carry these requirement_guard labels.
GUARD_CARRIES = {"material": "materiál", "shell_material": "materiál", "gender": "určení",
                 "color": "barva", "water": "ochrana proti vodě", "heated": "vlastnost",
                 "certification": "certifikace", "certification_min": "certifikace"}
# Conditions a customer may switch off by hand. Certification and vehicle are safety relevant.
REMOVABLE = frozenset((
    "price_max", "price_min", "size", "in_stock", "color", "brand", "material", "shell_material",
    "gender", "season", "water", "warmth", "insulated", "heated", "breathable", "pinlock",
    "pinlock_ready", "pinlock_included", "sun_visor", "glasses_ready", "bluetooth", "mesh", "mesh_network",
))
# Unread words that change the meaning of their neighbours are never dropped.
BINDING_WORDS = frozenset("""alespon aspon max min maximalne minimalne nejvyse nejmene pod nad od do jen pouze
misto namisto jine jiny jina jineho vyjma""".split()) | queryplan.UNRESOLVED_NEGATION
EXCLUSION = requirement_guard.PROPERTIES[0][1]
SORTS = ("relevance", "price_asc", "price_desc")
ATTRIBUTE_NAMES = {
    "certification": "certifikace", "certification_min": "certifikace", "fitment": "kompatibilita s vozidlem",
    "water": "ochrana proti vodě", "material": "materiál", "shell_material": "materiál skořepiny",
    "color": "barva", "gender": "určení", "season": "sezona", "size": "velikost", "price_max": "cena",
    "price_min": "cena", "in_stock": "dostupnost", "warmth": "zateplení", "breathable": "prodyšnost",
    "insulated": "zateplení", "heated": "vyhřívání", "brand": "značka", "category": "typ výrobku",
}


class Semantic:
    """Cosine similarity over one synthetic corpus, with a time budget and a small query cache."""

    def __init__(self, products, vectors, calibration, info=None, embed=None, budget=BUDGET_SECONDS):
        self.vectors = vectors
        self.family = {p["id"]: "helmet" if p["category"] in HELMET_FAMILY else p["category"] for p in products}
        self.calibration, self.info = calibration, info or {}
        self.budget, self._embed = budget, embed
        self._cache, self._lock = OrderedDict(), threading.Lock()
        self.stats = {"calls": 0, "cache_hits": 0, "failures": 0, "timeouts": 0}

    def embed(self, texts):
        if self._embed:
            return self._embed(texts)
        reply = hybrid_lab.request(hybrid_lab.OL, "/api/embed", {
            "model": hybrid_lab.MODEL, "input": texts, "keep_alive": "30m"}, timeout=self.budget)
        return reply["embeddings"]

    def similarities(self, query):
        """({product id: cosine}, {"cache_hit", "embedding_ms"}); raises semantic.Unavailable."""
        key = " ".join(query.lower().split())
        with self._lock:
            found = self._cache.get(key)
            if found is not None:
                self._cache.move_to_end(key)
                self.stats["cache_hits"] += 1
                return found, {"cache_hit": True, "embedding_ms": 0.0}
        started = time.perf_counter()
        try:
            vector = semantic.unit(self.embed([query])[0])
            scores = {pid: math.sumprod(vector, other) for pid, other in self.vectors.items()}
        except (OSError, ValueError, KeyError, IndexError, TypeError) as error:
            reason = getattr(error, "reason", error)
            self.stats["timeouts" if isinstance(reason, TimeoutError) else "failures"] += 1
            raise semantic.Unavailable("Lokální model neodpověděl.") from error
        elapsed = (time.perf_counter() - started) * 1000
        with self._lock:
            self.stats["calls"] += 1
            self._cache[key] = scores
            if len(self._cache) > CACHE_SIZE:
                self._cache.popitem(last=False)
        return scores, {"cache_hit": False, "embedding_ms": round(elapsed, 1)}

    def families(self, scores):
        """Product types ordered by the mean of their three closest products."""
        best = {}
        for pid, score in scores.items():
            best.setdefault(self.family[pid], []).append(score)
        means = {f: sum(sorted(v)[-3:]) / len(sorted(v)[-3:]) for f, v in best.items() if f in LABELS}
        return sorted(means.items(), key=lambda item: (-item[1], item[0]))


def load_calibration(stats, path=CALIBRATION):
    """Thresholds frozen for exactly this model and corpus, else Unavailable."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        if any(data[key] != stats[key] for key in CALIBRATION_KEYS):
            raise semantic.Unavailable("Kalibrace patří k jinému modelu nebo sortimentu; spusťte ji znovu.")
        return {"reject_below": float(data["reject_below"]), "single_margin": float(data["single_margin"])}
    except (OSError, KeyError, ValueError) as error:
        raise semantic.Unavailable("Kalibrace sémantiky chybí.") from error


def open_semantic(index, cache=semantic.CACHE, calibration=CALIBRATION, budget=BUDGET_SECONDS):
    """A warmed-up Semantic for a small synthetic index; raises semantic.Unavailable."""
    if index.dataset != knowledge.SYNTHETIC:
        raise semantic.Unavailable("Sémantika je povolena jen na syntetických datech.")
    if len(index.products) > MAX_PRODUCTS:
        raise semantic.Unavailable(f"Víc než {MAX_PRODUCTS} produktů se sémanticky neindexuje.")
    info = semantic.model_info()
    try:
        vectors, stats = semantic.document_vectors(index.products, info, cache)
        ranker = Semantic(index.products, vectors, load_calibration(stats, calibration), stats, budget=budget)
        hybrid_lab.embed(["zahřátí modelu"])  # Cold load happens at start, outside the query budget.
    except (OSError, ValueError) as error:
        raise semantic.Unavailable("Lokální model neodpověděl.") from error
    return ranker


def droppable(plan):
    """Unread words the customer may agree to ignore; empty when any of them binds another."""
    words = needs.unread_words(plan)
    safe = all(w.isalpha() and w not in BINDING_WORDS and not w.startswith("ne") and not EXCLUSION.fullmatch(w)
               for w in words)
    return words if safe else []


def as_typed(query, words):
    """Words to show the customer, spelled as they wrote them. A bare "si" says nothing."""
    spelled = {d.norm(w): w for w in re.findall(r"\w+", query)}
    return [spelled.get(w, w) for w in words if w != "si"] or list(words)


def members(family):
    return knowledge.HELMETS if family == "helmet" else (family,)


class Adaptive:
    def __init__(self, index, ranker=None):
        self.index, self.semantic = index, ranker
        self.products = {p["id"]: p for p in index.products}
        self.brand_names = {d.norm(p["brand"]): p["brand"] for p in index.products if p["brand"]}

    def respond(self, query, limit=24, choose="", drop=(), filters=None, rank=True):
        """(public response, internal diagnostics). rank=False never calls the model.

        choose: product type the customer confirmed. drop: requirement keys or
        unread words they explicitly gave up. filters: extra conditions from the UI.
        """
        if type(limit) is not int or not 1 <= limit <= 50:
            raise ValueError("limit musí být 1–50.")
        if choose and choose not in LABELS:
            raise ValueError("Neznámý typ výrobku.")
        extra, sort = self.requirements_from(filters or {})
        plan = queryplan.parse(query, self.index.vocabulary)
        internal = {"route": "rules", "service_version": VERSION, "similarity": [], "fallback": "",
                    "index": {k: self.semantic.info.get(k) for k in CALIBRATION_KEYS} if self.semantic else {}}
        corrections, read_query = [], query
        if plan.identifiers:
            internal["route"] = "exact_identifier"
        elif needs.unread_words(plan):
            corrected, changes = needs.repair(query, self.index.vocabulary, plan)
            if changes:
                repaired = queryplan.parse(corrected, self.index.vocabulary)
                if len(needs.unread_words(repaired)) < len(needs.unread_words(plan)):
                    read_query, plan, corrections = corrected, repaired, changes
                    internal["route"] = "typo"
        if choose:
            if plan.categories and not set(members(choose)) & set(plan.categories):
                raise ValueError("Zvolený typ neodpovídá dotazu.")
            plan = replace(plan, categories=plan.categories or members(choose))
        if not plan.identifiers and any(r.kind in ("negation", "relation") for r in plan.requirements):
            if drop:
                raise ValueError("Tuto podmínku nelze vypustit.")
            return self.reply("ambiguous_intent", plan, corrections,
                              "Nejsme si jistí, co chcete vyloučit nebo k čemu výrobek má být.",
                              question="Napište prosím, jaký typ výrobku hledáte, bez záporu?"), internal
        need = None if plan.identifiers else needs.read(read_query, plan, chosen=bool(choose))
        if need:
            internal["route"] = "need"
            if need[0] == "ask":
                options = [] if choose or drop else self.options(need[2], query)
                return self.reply("ambiguous_intent", plan, corrections, need[1], question=need[1],
                                  suggestions=options), internal
            plan = need[1]
        plan, removed = self.without(plan, drop, query)
        state = {"choose": choose, "drop": list(drop), "removed": removed, "extra": extra, "sort": sort,
                 "model": rank}
        public = self.finish(query, plan, limit, corrections, internal, state, need=bool(need) and rank)
        return public, internal

    def requirements_from(self, filters):
        """UI filters as ordinary requirements; they can only narrow the query."""
        if set(filters) - {"price_max", "size", "color", "brand", "stock", "sort"}:
            raise ValueError("Neznámý filtr.")
        extra, sort = [], filters.get("sort") or ""
        if sort and sort not in SORTS:
            raise ValueError("Neznámé řazení.")
        price = filters.get("price_max")
        if price:
            if not re.fullmatch(r"[0-9]{1,7}", price):
                raise ValueError("Cena musí být číslo.")
            extra.append(queryplan.Requirement("price_max", (float(price), False), "filtr"))
        size = (filters.get("size") or "").upper()
        if size:
            if not re.fullmatch(r"XS|S|M|L|XL|[23]XL|[0-9]{2}", size):
                raise ValueError("Neznámá velikost.")
            extra.append(queryplan.Requirement("size", (size,), "filtr"))
        color = filters.get("color")
        if color:
            if color not in dict(queryplan.COLOR_PATTERNS):
                raise ValueError("Neznámá barva.")
            extra.append(queryplan.Requirement("color", (color,), "filtr"))
        brand = filters.get("brand")
        if brand:
            if brand not in self.index.vocabulary.brands:
                raise ValueError("Neznámá značka.")
            extra.append(queryplan.Requirement("brand", (brand,), "filtr"))
        if filters.get("stock"):
            extra.append(queryplan.Requirement("in_stock", True, "filtr"))
        return extra, sort

    def without(self, plan, drop, query):
        """The plan minus exactly what the customer gave up, and labels of what that was."""
        if not drop:
            return plan, []
        words = set(droppable(plan))
        kept, removed, left = [], [], set(drop)
        for r in plan.requirements:
            key = r.value if r.kind == "unread" else r.label()
            if key in left and (r.value in words if r.kind == "unread" else r.kind in REMOVABLE):
                label = ("„" + as_typed(query, [r.value])[0] + "“" if r.kind == "unread"
                         else labels.requirement(r, self.brand_names))
                removed.append({"key": key, "label": label})
            else:
                kept.append(r)
        if left - {item["key"] for item in removed}:
            raise ValueError("Tuto podmínku nelze vypustit.")
        return replace(plan, requirements=tuple(kept)), removed

    def options(self, families, query, drop=()):
        """Answers the customer may pick. Each is verified by running that exact follow-up."""
        out = []
        for family in families:
            public, _internal = self.respond(query, 1, choose=family, drop=drop, rank=False)
            if not public["total_confirmed"]:
                continue  # Never a button that leads to nothing.
            words = as_typed(query, drop)
            out.append({"label": LABELS[family][0], "query": query, "choose": family, "drop": list(drop),
                        "confirmation": ("Bez ověření: " + ", ".join(words)) if drop else "",
                        "verified_count": public["total_confirmed"]})
        return out

    def chips(self, plan, extra=()):
        out = []
        if plan.categories:
            out.append({"key": "category", "label": labels.categories(plan.categories), "removable": False,
                        "source": "query"})
        out += [{"key": "not_category:" + c, "label": "ne " + labels.categories((c,)), "removable": False,
                 "source": "query"} for c in plan.excluded_categories]
        for source, group in (("query", plan.requirements), ("filter", extra)):
            out += [{"key": r.label(), "label": labels.requirement(r, self.brand_names), "source": source,
                     "removable": source == "filter" or r.kind in REMOVABLE}
                    for r in group if r.kind not in ("unread", "negation", "relation")]
        return out

    def reply(self, status, plan, corrections, message, question="", suggestions=(), results=(),
              total=0, notices=(), state=None, facets=None):
        state = state or {}
        requirements = [r for r in plan.requirements if r.kind not in ("unread", "negation", "relation")]
        notices = list(notices) or (["Smyšlená testovací data, nikoli nabídka obchodu."]
                                    if self.index.dataset == knowledge.SYNTHETIC else [])
        return {"schema_version": SCHEMA, "dataset": self.index.dataset, "status": status,
                "message": message, "question": question, "suggestions": list(suggestions),
                "results": list(results), "total_confirmed": total,
                "choose": state.get("choose", ""), "removed": state.get("removed", []),
                "relax": state.get("relax"), "chips": self.chips(plan, state.get("extra", ())),
                "facets": facets, "sort": state.get("sort") or plan.sort,
                "understood": {
                    "categories": list(plan.categories),
                    "requirements": [{"kind": r.kind, "label": r.label(), "text": r.text} for r in requirements],
                    "preferences": [] if plan.sort == "relevance" else [plan.sort],
                    "unresolved": needs.unread_words(plan),
                    "corrections": [{"from": a, "to": b} for a, b in corrections]},
                "notices": notices}

    def finish(self, query, plan, limit, corrections, internal, state, need=False):
        """Search a typed plan, or explain why nothing can be confirmed."""
        def reply(status, message, **more):
            return self.reply(status, plan, corrections, message, state=state, **more)

        refined = replace(plan, requirements=plan.requirements + tuple(state["extra"]),
                          sort=state["sort"] or plan.sort)
        unread = needs.unread_words(plan)
        if plan.identifiers:
            found = self.index.search(query, limit, plan=refined)
            if found["results"]:
                return self.confirmed(plan, corrections, found, state, self.facets(query, plan))
            facets = self.facets(query, plan) if state["extra"] else None
            if facets:
                return self.filtered_out(plan, corrections, state, facets)
            if found["unconfirmed"]:
                return self.unverifiable(plan, corrections, found, state)
            return reply("no_verified_product",
                         "Výrobek s tímto kódem a podmínkami jsme nenašli. Jiný za něj nedosazujeme.",
                         question="Můžete kód zkontrolovat?", notices=found["notices"])
        if plan.vehicle:
            found = self.index.search(query, limit, plan=refined)
            return reply("missing_attribute",
                         "Kompatibilitu s vozidlem neumíme ověřit, proto žádný díl nedoporučujeme.",
                         question="Máte katalogový kód dílu? Podle něj ho vyhledáme.", notices=found["notices"])
        if any(c.isdigit() for word in unread for c in word):
            return reply("no_verified_product",
                         "Číslu nebo kódu v dotazu nerozumíme. Jiný výrobek za něj nedosazujeme.",
                         question="Je to kód výrobku, cena, nebo velikost?")
        if unread:
            if plan.categories or plan.terms:
                words = droppable(plan)
                if words:
                    state["relax"] = {"drop": state["drop"] + words, "words": as_typed(query, words)}
                return reply("missing_attribute",
                             "Tuto část požadavku neumíme ověřit: " + ", ".join(as_typed(query, unread))
                             + ". Nevypustili jsme ji.",
                             question="Upřesníte ji, nebo máme hledat bez ní?" if words
                             else "Napíšete ji prosím jinak?")
            return self.suggest(query, plan, corrections, internal, state["model"])
        if not plan.anchored():
            return reply("ambiguous_intent", "Zatím nevíme, co hledáte.",
                         question="Jaký typ výrobku potřebujete?")
        # The reading is already strict: similarity only orders verified products,
        # a low value never turns a verified answer into a question.
        scores = self.similar(query, internal) if need and self.semantic else None
        found = self.index.search(query, limit, plan=refined, scores=scores)
        if found["results"]:
            if scores is not None:
                internal["similarity"] = [{"id": item["id"], "rank": rank, "cosine": round(scores[item["id"]], 4)}
                                          for rank, item in enumerate(found["results"], 1)]
            return self.confirmed(plan, corrections, found, state, self.facets(query, plan))
        facets = self.facets(query, plan) if state["extra"] else None
        if facets:
            return self.filtered_out(plan, corrections, state, facets)
        if found["unconfirmed"] or found["totals"]["hidden_parts"]:
            return self.unverifiable(plan, corrections, found, state)
        if any(c.isdigit() for term in plan.terms for c in term):
            return reply("no_verified_product",
                         "Výrobek s tímto označením jsme nenašli. Jiný za něj nedosazujeme.",
                         question="Můžete kód zkontrolovat?")
        return reply("no_verified_product",
                     "Nemáme žádný ověřený výrobek, který splní všechny podmínky. Podmínky jsme neuvolnili.",
                     question="Chcete některou podmínku změnit?", notices=found["notices"])

    def facets(self, query, plan):
        """Filter values of the query without UI filters; None when nothing is confirmed."""
        found = self.index.search(query, 1, plan=plan, facets=True)
        return found["facets"] if found["results"] else None

    def filtered_out(self, plan, corrections, state, facets):
        return self.reply("no_verified_product", plan, corrections,
                          "Vybraným filtrům neodpovídá žádný ověřený výrobek. Upravte nebo zrušte filtry.",
                          state=state, facets=facets)

    def item(self, found):
        """A result for display: only catalogue values that count as facts."""
        product = self.products[found["id"]]
        return {k: found[k] for k in ("id", "sku", "name", "brand", "category", "url", "variant", "checks")} | {
            "facts": labels.facts(product), "provenance": product["source_type"],
            "variants": [{k: v[k] for k in ("size", "price_czk", "stock_qty")} for v in product["variants"]]}

    def confirmed(self, plan, corrections, found, state, facets):
        total = found["totals"]["confirmed"]
        message = f"Ověřené shody: {total}."
        if corrections:
            message = "Hledali jsme „" + " ".join(b for _a, b in corrections) + "“. " + message
        notices = list(found["notices"])
        if state["removed"]:
            notices.insert(0, "Na váš pokyn nezohledňujeme: " + ", ".join(i["label"] for i in state["removed"]) + ".")
        return self.reply("confirmed", plan, corrections, message, results=[self.item(i) for i in found["results"]],
                          total=total, notices=notices, state=state, facets=facets)

    def unverifiable(self, plan, corrections, found, state):
        missing = sorted({ATTRIBUTE_NAMES.get(c["requirement"].removeprefix("not_").split(":")[0], "vlastnost")
                          for item in found["unconfirmed"] for c in item["checks"] if c["status"] == "unknown"})
        if not missing:
            missing = ["kompatibilita s vozidlem"]
        return self.reply("missing_attribute", plan, corrections,
                          "U žádného výrobku neumíme ověřit: " + ", ".join(missing) + ".",
                          question="Chcete některou podmínku změnit?", notices=found["notices"], state=state)

    def similar(self, query, internal):
        try:
            scores, info = self.semantic.similarities(query)
        except semantic.Unavailable:
            internal["fallback"] = "model_unavailable"
            return None
        internal.update(info)
        return scores


    def suggest(self, query, plan, corrections, internal, model):
        """Nothing recognisable but words: the model may only ask, or reject."""
        carried = {GUARD_CARRIES[r.kind] for r in plan.requirements if r.kind in GUARD_CARRIES}
        lost = [(label, words) for label, words in requirement_guard.unverified(query, carried)
                if label not in carried and label != "nerozpoznáno"]
        if lost:
            return self.reply("missing_attribute", plan, corrections, requirement_guard.question(query),
                              question="Jaký typ výrobku hledáte?")
        if not self.semantic:
            internal["fallback"] = "semantic_off"
        scores = self.similar(query, internal) if self.semantic and model else None
        if scores is None:
            return self.reply("model_unavailable", plan, corrections,
                              "Takto popsanému dotazu teď neumíme porozumět.",
                              question="Napište prosím typ výrobku, například rukavice nebo helma.")
        internal["route"] = "semantic"
        ranked = sorted(scores.items(), key=lambda item: (-item[1], item[0]))[:10]
        internal["similarity"] = [{"id": pid, "rank": rank, "cosine": round(score, 4)}
                                  for rank, (pid, score) in enumerate(ranked, 1)]
        families = self.semantic.families(scores)
        internal["families"] = [{"family": f, "cosine": round(s, 4)} for f, s in families[:3]]
        if not families or ranked[0][1] < self.semantic.calibration["reject_below"]:
            return self.reply("out_of_domain", plan, corrections,
                              "K tomuhle jsme v sortimentu nic nenašli. Nabízíme vybavení pro motorkáře.",
                              question="Hledáte něco na motorku? Napište prosím typ výrobku.")
        close = len(families) > 1 and families[0][1] - families[1][1] < self.semantic.calibration["single_margin"]
        words = droppable(plan)
        # A guessed type would leave these words unchecked, so the customer must say so.
        options = self.options([f for f, _score in families[:2 if close else 1]], query, words) if words else []
        question = ("Hledáte " + ", nebo ".join(o["label"] for o in options) + "?") if options \
            else "Jaký typ výrobku hledáte?"
        message = "Nejsme si jistí, co přesně potřebujete."
        unread = needs.unread_words(plan)
        if unread:
            message += " Část dotazu neumíme ověřit: " + ", ".join(as_typed(query, unread)) + "."
        return self.reply("ambiguous_intent", plan, corrections, message, question=question, suggestions=options)
