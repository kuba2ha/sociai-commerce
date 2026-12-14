"""Adaptive routing: cheapest safe reading first, local embeddings only when needed.

Confirmed results always come from a typed plan and the strict verifier. The
embedding model may order already verified products, propose a product type as a
question, or recognise a query outside the assortment. It never removes an unread
word, fills an attribute or substitutes an identifier.

respond() returns (public, internal). Only `public` is meant for a customer.
"""
import json
import math
import re
import threading
import time
from collections import OrderedDict
from pathlib import Path

import discovery as d
import hybrid_lab
import requirement_guard
from . import VERSION, knowledge, needs, queryplan, semantic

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
# A described need is offered back in words the rules understand.
NEED_WORDS = {"warmth": "teplé", "breathable": "prodyšné", "water": "do deště"}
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


class Adaptive:
    def __init__(self, index, ranker=None):
        self.index, self.semantic = index, ranker

    def respond(self, query, limit=24):
        """(public response, internal diagnostics)."""
        if type(limit) is not int or not 1 <= limit <= 50:
            raise ValueError("limit musí být 1–50.")
        plan = queryplan.parse(query, self.index.vocabulary)
        internal = {"route": "rules", "service_version": VERSION, "similarity": [], "fallback": "",
                    "index": {k: self.semantic.info.get(k) for k in CALIBRATION_KEYS} if self.semantic else {}}
        corrections = []
        if plan.identifiers:
            internal["route"] = "exact_identifier"
            return self.finish(query, plan, limit, corrections, internal), internal
        if needs.unread_words(plan):
            corrected, changes = needs.repair(query, self.index.vocabulary, plan)
            if changes:
                repaired = queryplan.parse(corrected, self.index.vocabulary)
                if len(needs.unread_words(repaired)) < len(needs.unread_words(plan)):
                    query_read, plan, corrections = corrected, repaired, changes
                    internal["route"] = "typo"
        if any(r.kind in ("negation", "relation") for r in plan.requirements):
            return self.reply("ambiguous_intent", plan, corrections,
                              "Nejsme si jistí, co chcete vyloučit nebo k čemu výrobek má být.",
                              question="Napište prosím, jaký typ výrobku hledáte, bez záporu?"), internal
        read_query = query_read if corrections else query
        need = needs.read(read_query, plan)
        if need:
            internal["route"] = "need"
            if need[0] == "ask":
                return self.reply("ambiguous_intent", plan, corrections, need[1], question=need[1]), internal
            return self.finish(query, need[1], limit, corrections, internal, need=True), internal
        return self.finish(query, plan, limit, corrections, internal), internal

    def reply(self, status, plan, corrections, message, question="", suggestions=(), results=(),
              total=0, notices=()):
        requirements = [r for r in plan.requirements if r.kind not in ("unread", "negation", "relation")]
        return {"schema_version": SCHEMA, "dataset": self.index.dataset, "status": status,
                "message": message, "question": question, "suggestions": list(suggestions),
                "results": list(results), "total_confirmed": total,
                "understood": {
                    "categories": list(plan.categories),
                    "requirements": [{"kind": r.kind, "label": r.label(), "text": r.text} for r in requirements],
                    "preferences": [] if plan.sort == "relevance" else [plan.sort],
                    "unresolved": needs.unread_words(plan),
                    "corrections": [{"from": a, "to": b} for a, b in corrections]},
                "notices": list(notices) or (["Smyšlená testovací data, nikoli nabídka obchodu."]
                                             if self.index.dataset == knowledge.SYNTHETIC else [])}

    def finish(self, query, plan, limit, corrections, internal, need=False):
        """Search a typed plan, or explain why nothing can be confirmed."""
        unread = needs.unread_words(plan)
        if plan.identifiers:
            found = self.index.search(query, limit, plan=plan)
            if found["results"]:
                return self.confirmed(plan, corrections, found)
            if found["unconfirmed"]:
                return self.unverifiable(plan, corrections, found)
            return self.reply("no_verified_product", plan, corrections,
                              "Výrobek s tímto kódem a podmínkami jsme nenašli. Jiný za něj nedosazujeme.",
                              question="Můžete kód zkontrolovat?", notices=found["notices"])
        if plan.vehicle:
            found = self.index.search(query, limit, plan=plan)
            return self.reply("missing_attribute", plan, corrections,
                              "Kompatibilitu s vozidlem neumíme ověřit, proto žádný díl nedoporučujeme.",
                              question="Máte katalogový kód dílu? Podle něj ho vyhledáme.",
                              notices=found["notices"])
        if any(c.isdigit() for word in unread for c in word):
            return self.reply("no_verified_product", plan, corrections,
                              "Číslu nebo kódu v dotazu nerozumíme. Jiný výrobek za něj nedosazujeme.",
                              question="Je to kód výrobku, cena, nebo velikost?")
        if unread:
            if plan.categories or plan.terms:
                return self.reply("missing_attribute", plan, corrections,
                                  "Tuto část požadavku neumíme ověřit: " + ", ".join(unread) + ". Nevypustili jsme ji.",
                                  question="Upřesníte ji, nebo máme hledat bez ní?")
            return self.suggest(query, plan, corrections, internal)
        if not plan.anchored():
            return self.reply("ambiguous_intent", plan, corrections, "Zatím nevíme, co hledáte.",
                              question="Jaký typ výrobku potřebujete?")
        scores = None
        if need and self.semantic:
            scores = self.similar(query, internal)
        found = self.index.search(query, limit, plan=plan, scores=scores)
        if found["results"]:
            if scores is not None:
                top = max(scores[item["id"]] for item in found["results"])
                internal["similarity"] = [{"id": item["id"], "rank": rank, "cosine": round(scores[item["id"]], 4)}
                                          for rank, item in enumerate(found["results"], 1)]
                # A slot reading the model finds unrelated to the products is only a question.
                if top < self.semantic.calibration["reject_below"]:
                    options = [self.option(plan.categories[0], plan)] if plan.categories[0] in LABELS else []
                    return self.reply("ambiguous_intent", plan, corrections, "Nejsme si jistí, jestli vám rozumíme.",
                                      question="Upřesníte prosím typ výrobku?", suggestions=options)
            return self.confirmed(plan, corrections, found)
        if found["unconfirmed"] or found["totals"]["hidden_parts"]:
            return self.unverifiable(plan, corrections, found)
        if any(c.isdigit() for term in plan.terms for c in term):
            return self.reply("no_verified_product", plan, corrections,
                              "Výrobek s tímto označením jsme nenašli. Jiný za něj nedosazujeme.",
                              question="Můžete kód zkontrolovat?")
        return self.reply("no_verified_product", plan, corrections,
                          "Nemáme žádný ověřený výrobek, který splní všechny podmínky. Podmínky jsme neuvolnili.",
                          question="Chcete některou podmínku změnit?", notices=found["notices"])

    def confirmed(self, plan, corrections, found):
        results = [{k: item[k] for k in ("id", "sku", "name", "brand", "category", "url", "variant", "checks")}
                   for item in found["results"]]
        total = found["totals"]["confirmed"]
        message = f"Ověřené shody: {total}."
        if corrections:
            message = "Hledali jsme „" + " ".join(b for _a, b in corrections) + "“. " + message
        return self.reply("confirmed", plan, corrections, message, results=results, total=total,
                          notices=found["notices"])

    def unverifiable(self, plan, corrections, found):
        missing = sorted({ATTRIBUTE_NAMES.get(c["requirement"].removeprefix("not_").split(":")[0], "vlastnost")
                          for item in found["unconfirmed"] for c in item["checks"] if c["status"] == "unknown"})
        if not missing:
            missing = ["kompatibilita s vozidlem"]
        return self.reply("missing_attribute", plan, corrections,
                          "U žádného výrobku neumíme ověřit: " + ", ".join(missing) + ".",
                          question="Chcete hledat bez této podmínky?", notices=found["notices"])

    def similar(self, query, internal):
        try:
            scores, info = self.semantic.similarities(query)
        except semantic.Unavailable:
            internal["fallback"] = "model_unavailable"
            return None
        internal.update(info)
        return scores

    def option(self, family, plan, typed=""):
        """A question the customer can accept; it carries every recognised constraint."""
        label, words = LABELS[family]
        kept = [NEED_WORDS.get(r.kind, r.text) if r.kind != "water" or r.value != "waterproof" else "nepromokavé"
                for r in plan.requirements if r.kind not in ("unread", "fitment", "negation", "relation")]
        # Constraints are matched without diacritics; offer them back as the customer typed them.
        spelled = {d.norm(w): w for w in re.findall(r"\w+", typed)}
        query = " ".join([words] + [" ".join(spelled.get(w, w) for w in text.split()) for text in kept])
        check = queryplan.parse(query, self.index.vocabulary)
        return {"label": label, "query": query,
                "verified_count": self.index.search(query, 1, plan=check)["totals"]["confirmed"]}

    def suggest(self, query, plan, corrections, internal):
        """Nothing recognisable but words: the model may only ask, or reject."""
        carried = {GUARD_CARRIES[r.kind] for r in plan.requirements if r.kind in GUARD_CARRIES}
        lost = [(label, words) for label, words in requirement_guard.unverified(query, carried)
                if label not in carried and label != "nerozpoznáno"]
        if lost:
            return self.reply("missing_attribute", plan, corrections, requirement_guard.question(query),
                              question="Jaký typ výrobku hledáte?")
        if not self.semantic:
            internal["fallback"] = "semantic_off"
        scores = self.similar(query, internal) if self.semantic else None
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
        options = [self.option(f, plan, query) for f, _score in families[:2 if close else 1]]
        question = "Hledáte " + ", nebo ".join(o["label"] for o in options) + "?"
        message = "Nejsme si jistí, co přesně potřebujete."
        unread = needs.unread_words(plan)
        if unread:
            message += " Zbytek dotazu neumíme ověřit: " + ", ".join(unread) + "."
        return self.reply("ambiguous_intent", plan, corrections, message, question=question, suggestions=options)
